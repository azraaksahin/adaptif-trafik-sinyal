"""Docker'sız yerel koşu: sumo_runner + karar motoru, Kafka ve Spark olmadan tek süreçte.

YALNIZCA GELİŞTİRME VE ÖN DOĞRULAMA İÇİNDİR. Asıl deney sonuçları Docker üzerindeki gerçek
hatla (Kafka -> Spark -> karar servisi) alınır; bkz. run_experiments.py --backend docker.

Spark'ın yerine burada basit bir pencere hesabı vardır:
  - config.yaml -> spark.window_seconds uzunluğunda, slide_seconds aralıkla kayan pencereler
  - pencere ortalamaları: avg_queue, avg_queue_main, avg_queue_side (+ current_plan, max_source_ts_ms)
  - karar motoru (services/decision/engine.py) gerçek servisle aynıdır
  - komut, pencere bitiminden 'lag' simülasyon saniyesi sonra SUMO'ya ulaşır
    (gerçek hattaki Kafka + Spark + karar gecikmesinin yaklaşık karşılığı)
"""
import collections
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "sumo_runner"))
sys.path.append(str(ROOT / "services" / "decision"))

# İki serviste de main.py olduğu için sumo_runner'ınki ayrı adla yüklenir
_spec = importlib.util.spec_from_file_location("sumo_runner_main", ROOT / "services" / "sumo_runner" / "main.py")
runner_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner_main)

import traci  # noqa: E402  (runner_main SUMO_HOME/tools yolunu ekledi)
from bus import NullBus  # noqa: E402
from engine import DecisionEngine  # noqa: E402


class LocalPipelineBus(NullBus):
    """traffic-raw mesajlarını pencereler, karar motoruna verir, komutları gecikmeli döndürür."""

    def __init__(self, cfg, lag):
        super().__init__()
        self.window = cfg["spark"]["window_seconds"]
        self.slide = cfg["spark"]["slide_seconds"]
        self.lag = lag
        self.engine = DecisionEngine(cfg["decision"], cfg["plans"])
        self.buffer = collections.defaultdict(list)
        self.pending_commands = []  # (teslim simülasyon zamanı, komut)

    def publish(self, topic_key, key, message):
        self.sent += 1
        if topic_key != "raw":
            return
        rows = self.buffer[message["junction_id"]]
        rows.append(message)
        t = message["sim_time"]
        if t < self.window or t % self.slide != 0:
            return
        rows[:] = [r for r in rows if t - self.window < r["sim_time"] <= t]

        def avg(field):
            return sum(r[field] for r in rows) / len(rows)

        metric = {
            "run_id": message["run_id"], "junction_id": message["junction_id"], "sim_time": t,
            "avg_queue": avg("queue_len"), "avg_queue_main": avg("queue_main"),
            "avg_queue_side": avg("queue_side"), "current_plan": rows[-1]["current_plan"],
            "max_source_ts_ms": max(r["source_ts_ms"] for r in rows),
        }
        command = self.engine.process(metric, runner_main.now_ms())
        if command:
            self.pending_commands.append((t + self.lag, command))

    def poll_commands(self, max_messages=100):
        now = traci.simulation.getTime()
        due = [c for t, c in self.pending_commands if t <= now]
        self.pending_commands = [(t, c) for t, c in self.pending_commands if t > now]
        return due[:max_messages]


def run(cfg, scenario, mode, seed, run_id, out_root, lag):
    """Tek koşu; summary.json yolunu döndürür."""
    import json
    import time

    out_dir = pathlib.Path(out_root) / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    bus = LocalPipelineBus(cfg, lag)
    runner = runner_main.Runner(cfg, mode, scenario, seed, run_id, bus, out_dir)
    start = time.time()
    wall = runner.run()
    summary = runner_main.build_summary(out_dir / "tripinfo.xml", out_dir / "statistics.xml", {
        "run_id": run_id, "scenario": scenario, "control_mode": mode, "seed": seed,
        "msgs_per_sec": round(bus.sent / wall, 1) if wall > 0 else 0.0,
        "wall_seconds": round(time.time() - start, 1),
        "ignored_commands": runner.ignored_commands,
        "backend": f"local(lag={lag:g}s)",
    })
    summary["plan_switches"] = sum(1 for _ in open(out_dir / "applied.jsonl", encoding="utf-8"))
    path = out_dir / "summary.json"
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
