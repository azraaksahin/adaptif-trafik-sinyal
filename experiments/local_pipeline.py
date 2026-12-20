"""Docker'sız yerel koşu: sumo_runner + karar motoru, Kafka ve Spark olmadan tek süreçte.

YALNIZCA GELİŞTİRME VE ÖN DOĞRULAMA İÇİNDİR. Asıl deney sonuçları Docker üzerindeki gerçek
hatla (Kafka -> Spark -> karar servisi) alınır; bkz. run_experiments.py --backend docker.

Spark'ın yerine burada basit bir pencere hesabı vardır:
  - config.yaml -> spark.window_seconds uzunluğunda, slide_seconds aralıkla kayan pencereler
  - pencere ortalamaları: avg_queue, avg_queue_main, avg_queue_side (+ current_plan, max_source_ts_ms)
  - karar motoru (services/decision/engine.py) gerçek servisle aynı ayarlarla çalışır
  - batch > 0 (varsayılan): Spark'ın 'update' modu taklit edilir. Her 'batch' simülasyon
    saniyesinde (bir mikro-yığın) o yığında verisi değişen bütün pencereler, o ana kadarki
    veriyle (yani henüz bitmemişse yarım olarak) karışık sırada gönderilir.
    Gerçek hatta 30x hızda ~1 sn'lik mikro-yığın ~30 simülasyon saniyesine denk gelir.
  - batch = 0: her pencere bir kez, tamamlandığı anda ve sırayla gönderilir (ideal durum)
  - komut, gönderildiği andan 'lag' simülasyon saniyesi sonra SUMO'ya ulaşır
"""
import collections
import importlib.util
import pathlib
import random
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

    def __init__(self, cfg, lag, batch, seed):
        super().__init__()
        self.window = cfg["spark"]["window_seconds"]
        self.slide = cfg["spark"]["slide_seconds"]
        self.lag = lag
        self.batch = batch
        self.rng = random.Random(seed)
        # Gerçek karar servisiyle aynı: update modunda pencerelerin tamamlanmasını bekler
        self.engine = DecisionEngine(cfg["decision"], cfg["plans"],
                                     window_seconds=self.window if batch else 0)
        self.rows = collections.defaultdict(list)       # kavşak -> ham ölçümler
        self.new_since = collections.defaultdict(list)  # kavşak -> son yığından beri gelenlerin zamanı
        self.pending_commands = []                      # (teslim simülasyon zamanı, komut)

    def window_metric(self, rows, run_id, junction_id, end):
        inside = [r for r in rows if end - self.window < r["sim_time"] <= end]
        if not inside:
            return None

        def avg(field):
            return sum(r[field] for r in inside) / len(inside)

        return {
            "run_id": run_id, "junction_id": junction_id, "sim_time": end,
            "avg_queue": avg("queue_len"), "avg_queue_main": avg("queue_main"),
            "avg_queue_side": avg("queue_side"), "current_plan": inside[-1]["current_plan"],
            "max_source_ts_ms": max(r["source_ts_ms"] for r in inside),
        }

    def emit(self, metrics, now):
        for m in metrics:
            for command in self.engine.process(m, runner_main.now_ms()):
                self.pending_commands.append((now + self.lag, command))

    def publish(self, topic_key, key, message):
        self.sent += 1
        if topic_key != "raw":
            return
        jid, t = message["junction_id"], message["sim_time"]
        rows = self.rows[jid]
        rows.append(message)

        if not self.batch:  # ideal: pencere bitiminde bir kez, tam olarak
            if t >= self.window and t % self.slide == 0:
                rows[:] = [r for r in rows if r["sim_time"] > t - self.window]
                self.emit([self.window_metric(rows, message["run_id"], jid, t)], t)
            return

        # update modu: yığın sonunda, yeni veri gören tüm pencereler (bitmemişler dahil)
        self.new_since[jid].append(t)
        if t % self.batch != 0:
            return
        first, last = min(self.new_since[jid]), t
        self.new_since[jid] = []
        ends = range(int(first // self.slide) * self.slide, int(last + self.window), self.slide)
        metrics = [self.window_metric(rows, message["run_id"], jid, e)
                   for e in ends if e > 0 and e - self.window < last and e >= first]
        metrics = [m for m in metrics if m]
        self.rng.shuffle(metrics)  # Spark yığın içindeki satır sırasını garanti etmez
        self.emit(metrics, t)
        rows[:] = [r for r in rows if r["sim_time"] > t - self.window - self.batch]

    def poll_commands(self, max_messages=100):
        now = traci.simulation.getTime()
        due = [c for t, c in self.pending_commands if t <= now]
        self.pending_commands = [(t, c) for t, c in self.pending_commands if t > now]
        return due[:max_messages]


def run(cfg, scenario, mode, seed, run_id, out_root, lag, batch=30):
    """Tek koşu; summary.json yolunu döndürür."""
    import json
    import time

    out_dir = pathlib.Path(out_root) / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    bus = LocalPipelineBus(cfg, lag, batch, seed)
    runner = runner_main.Runner(cfg, mode, scenario, seed, run_id, bus, out_dir)
    start = time.time()
    wall = runner.run()
    summary = runner_main.build_summary(out_dir / "tripinfo.xml", out_dir / "statistics.xml", {
        "run_id": run_id, "scenario": scenario, "control_mode": mode, "seed": seed,
        "msgs_per_sec": round(bus.sent / wall, 1) if wall > 0 else 0.0,
        "wall_seconds": round(time.time() - start, 1),
        "ignored_commands": runner.ignored_commands,
        "backend": f"local(batch={batch:g}s,lag={lag:g}s)",
    })
    summary["plan_switches"] = sum(1 for _ in open(out_dir / "applied.jsonl", encoding="utf-8"))
    path = out_dir / "summary.json"
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
