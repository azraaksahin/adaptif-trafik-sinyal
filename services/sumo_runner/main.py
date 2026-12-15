"""SUMO runner: simülasyonu TraCI ile adım adım yürütür.

Görevler:
  1. Her adımda her kavşak için ölçüm topla -> Kafka 'traffic-raw'
  2. 'signal-commands' topic'ini dinle, gelen planı trafficlight.setProgram ile uygula
     (CONTROL_MODE=fixed ise komutları yok say)
  3. Uygulanan kararı gecikme bilgisiyle 'signal-applied' topic'ine yaz
  4. Koşu bitince SUMO çıktılarından özet metrikleri hesapla (summary.json, ClickHouse)

traffic-raw mesaj şeması (JSON):
  {
    "run_id": str, "junction_id": str, "junction_name": str,
    "sim_time": float, "source_ts_ms": int,
    "queue_len": int,        # gelen şeritlerde duran araç sayısı
    "queue_main": int,       # bunun ana yöndeki kısmı
    "queue_side": int,       # bunun yan yöndeki kısmı
    "mean_wait": float,      # gelen şeritlerdeki araçların ortalama bekleme süresi (s)
    "mean_speed": float,     # m/s
    "occupancy": float,      # 0-100
    "vehicle_count": int,
    "current_plan": str
  }

signal-commands (karar servisinden beklenen):
  { "run_id", "junction_id", "new_plan", "level", "sim_time", "source_ts_ms", "decision_ts_ms" }

signal-applied (ClickHouse signal_applied tablosu):
  { "run_id", "junction_id", "old_plan", "new_plan", "level", "sim_time",
    "source_ts_ms", "decision_ts_ms", "applied_ts_ms", "e2e_latency_ms" }

Ortam değişkenleri:
  CONTROL_MODE, SCENARIO, SEED   config.yaml -> experiment değerlerini ezer
  RUN_ID         koşu kimliği (verilmezse senaryo_mod_sSEED_zaman)
  REALTIME_FACTOR  config.yaml -> network.realtime_factor değerini ezer
  CONFIG_PATH    (varsayılan /config/config.yaml)
  SUMO_DIR       config'deki /sumo/... yollarının gerçek yeri (varsayılan /sumo)
  OUTPUT_DIR     koşu çıktıları (varsayılan /output)
  KAFKA_ENABLED  0 ise Kafka kullanılmaz (yerel deneme)
  KAFKA_BOOTSTRAP  config'deki adresi ezer (ör. host'tan localhost:29092)
  CLICKHOUSE_URL, CLICKHOUSE_USER, CLICKHOUSE_PASSWORD  verilirse özet run_summary'ye yazılır

Yerel çalıştırma (proje kökünden, SUMO kurulu):
  set SUMO_DIR=sumo & set OUTPUT_DIR=experiments/output & set KAFKA_ENABLED=0
  python services/sumo_runner/main.py
"""
import json
import logging
import os
import pathlib
import sys
import time
from datetime import datetime

import yaml

if "SUMO_HOME" in os.environ:  # yerelde traci/sumolib SUMO kurulumundan gelir
    sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
import sumolib  # noqa: E402
import traci  # noqa: E402

from bus import KafkaBus, NullBus  # noqa: E402
from junctions import load_junctions, measure  # noqa: E402
from summary import build_summary, save_to_clickhouse  # noqa: E402

log = logging.getLogger("sumo_runner")


def now_ms():
    return int(time.time() * 1000)


def resolve(path):
    """config.yaml'daki konteyner yolunu (/sumo/...) SUMO_DIR'e göre çözer."""
    sumo_dir = os.environ.get("SUMO_DIR", "/sumo")
    if path.startswith("/sumo/"):
        return str(pathlib.Path(sumo_dir) / path[len("/sumo/"):])
    return path


def load_settings():
    cfg = yaml.safe_load(pathlib.Path(os.environ.get("CONFIG_PATH", "/config/config.yaml"))
                         .read_text(encoding="utf-8"))
    exp = cfg["experiment"]
    mode = os.environ.get("CONTROL_MODE", exp["control_mode"])
    if mode not in ("fixed", "adaptive"):
        sys.exit(f"Geçersiz CONTROL_MODE: {mode}")
    scenario = os.environ.get("SCENARIO", exp["scenario"])
    seed = int(os.environ.get("SEED", exp["seeds"][0]))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_id = os.environ.get("RUN_ID") or f"{scenario}_{mode}_s{seed}_{stamp}"
    return cfg, mode, scenario, seed, run_id


class Runner:
    def __init__(self, cfg, mode, scenario, seed, run_id, bus, out_dir):
        self.cfg, self.mode, self.scenario, self.seed = cfg, mode, scenario, seed
        self.run_id, self.bus, self.out_dir = run_id, bus, out_dir
        net_cfg = cfg["network"]
        self.step_length = float(net_cfg["step_length"])
        self.duration = float(net_cfg["sim_duration"])
        self.realtime_factor = float(os.environ.get("REALTIME_FACTOR", net_cfg.get("realtime_factor", 0)))
        self.plans = set(cfg["plans"]["options"])
        self.default_plan = cfg["plans"]["default"]
        net = sumolib.net.readNet(resolve(net_cfg["net_file"]))
        self.junctions = load_junctions(net, cfg["junctions"])
        self.by_id = {j.id: j for j in self.junctions}
        self.applied_log = open(out_dir / "applied.jsonl", "w", encoding="utf-8")
        self.ignored_commands = 0

    def sumo_cmd(self):
        scenario_cfg = pathlib.Path(resolve(self.cfg["network"]["scenarios_dir"])) / f"{self.scenario}.sumocfg"
        if not scenario_cfg.exists():
            sys.exit(f"Senaryo bulunamadı: {scenario_cfg}")
        return [
            sumolib.checkBinary("sumo"), "-c", str(scenario_cfg),
            "--seed", str(self.seed),
            "--step-length", str(self.step_length),
            "--end", str(self.duration),
            "--tripinfo-output", str(self.out_dir / "tripinfo.xml"),
            "--tripinfo-output.write-unfinished",
            "--statistic-output", str(self.out_dir / "statistics.xml"),
            "--no-warnings",
        ]

    # ---- 1. ölçüm ----
    def publish_measurements(self, sim_time):
        ts = now_ms()
        for j in self.junctions:
            msg = {
                "run_id": self.run_id, "junction_id": j.id, "junction_name": j.name,
                "sim_time": sim_time, "source_ts_ms": ts,
                **measure(j),
                "current_plan": traci.trafficlight.getProgram(j.id),
            }
            self.bus.publish("raw", j.id, msg)

    # ---- 2-3. komut uygulama ----
    def apply_commands(self, sim_time):
        for cmd in self.bus.poll_commands():
            if cmd.get("run_id") != self.run_id:
                continue  # başka bir koşunun komutu
            jid, plan = cmd.get("junction_id"), cmd.get("new_plan")
            if jid not in self.by_id or plan not in self.plans:
                log.warning("Geçersiz komut atlandı: %s", cmd)
                continue
            if self.mode == "fixed":
                self.ignored_commands += 1
                continue
            old = traci.trafficlight.getProgram(jid)
            if old == plan:
                continue
            # Planların faz dizisi aynı, yalnızca süreler farklı: mevcut fazda kalınarak
            # geçiş yapılır, böylece sarı ara faz atlanmaz.
            phase = traci.trafficlight.getPhase(jid)
            traci.trafficlight.setProgram(jid, plan)
            traci.trafficlight.setPhase(jid, phase)
            applied = now_ms()
            source_ts = int(cmd.get("source_ts_ms", applied))
            msg = {
                "run_id": self.run_id, "junction_id": jid, "old_plan": old, "new_plan": plan,
                "level": cmd.get("level", ""), "sim_time": sim_time,
                "source_ts_ms": source_ts, "decision_ts_ms": int(cmd.get("decision_ts_ms", 0)),
                "applied_ts_ms": applied, "e2e_latency_ms": applied - source_ts,
            }
            self.bus.publish("applied", jid, msg)
            self.applied_log.write(json.dumps(msg, ensure_ascii=False) + "\n")
            log.info("t=%.0f %s: %s -> %s (%s, gecikme %d ms)", sim_time,
                     self.by_id[jid].name, old, plan, msg["level"], msg["e2e_latency_ms"])

    def run(self):
        traci.start(self.sumo_cmd())
        for j in self.junctions:
            traci.trafficlight.setProgram(j.id, self.default_plan)
        wall_start = time.time()
        wall_step = self.step_length / self.realtime_factor if self.realtime_factor > 0 else 0
        next_report = 300
        try:
            while traci.simulation.getTime() < self.duration:
                step_start = time.time()
                traci.simulationStep()
                sim_time = traci.simulation.getTime()
                self.publish_measurements(sim_time)
                self.apply_commands(sim_time)
                if sim_time >= next_report:
                    log.info("t=%.0f s, ağdaki araç: %d, gönderilen mesaj: %d", sim_time,
                             traci.vehicle.getIDCount(), self.bus.sent)
                    next_report += 300
                if wall_step:
                    time.sleep(max(0.0, wall_step - (time.time() - step_start)))
        finally:
            traci.close()
            self.bus.close()
            self.applied_log.close()
        return time.time() - wall_start


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg, mode, scenario, seed, run_id = load_settings()
    out_dir = pathlib.Path(os.environ.get("OUTPUT_DIR", "/output")) / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    if os.environ.get("KAFKA_ENABLED", "1") == "0":
        bus = NullBus()
        log.info("Kafka kapalı (KAFKA_ENABLED=0): mesajlar gönderilmeyecek")
    else:
        bootstrap = os.environ.get("KAFKA_BOOTSTRAP", cfg["kafka"]["bootstrap_servers"])
        bus = KafkaBus(bootstrap, cfg["kafka"]["topics"], run_id)

    log.info("Koşu %s başlıyor (senaryo=%s, mod=%s, seed=%d)", run_id, scenario, mode, seed)
    runner = Runner(cfg, mode, scenario, seed, run_id, bus, out_dir)
    wall = runner.run()

    summary = build_summary(out_dir / "tripinfo.xml", out_dir / "statistics.xml", {
        "run_id": run_id, "scenario": scenario, "control_mode": mode, "seed": seed,
        "msgs_per_sec": round(bus.sent / wall, 1) if wall > 0 else 0.0,
        "wall_seconds": round(wall, 1),
        "ignored_commands": runner.ignored_commands,
    })
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                                          encoding="utf-8")
    log.info("Özet: %s", json.dumps(summary, ensure_ascii=False))

    if os.environ.get("CLICKHOUSE_URL"):
        save_to_clickhouse(os.environ["CLICKHOUSE_URL"], os.environ.get("CLICKHOUSE_USER", "default"),
                           os.environ.get("CLICKHOUSE_PASSWORD", ""), summary)


if __name__ == "__main__":
    main()
