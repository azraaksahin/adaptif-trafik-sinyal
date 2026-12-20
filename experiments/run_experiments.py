"""Deney koşturucu: her senaryo x kontrol modu x seed kombinasyonunu çalıştırır ve sonuçları özetler.

Kullanım (proje kökünden):
    python experiments/run_experiments.py                    # Docker'da gerçek hat (varsayılan)
    python experiments/run_experiments.py --backend local    # Docker'sız ön doğrulama (bkz. local_pipeline.py)
    python experiments/run_experiments.py --scenarios surge --seeds 11 22   # alt küme

Senaryolar, modlar ve seed'ler varsayılan olarak config.yaml -> experiment bölümünden okunur.

Backend'ler:
  docker  Altyapı (Kafka, Spark, karar servisi, ClickHouse, Grafana) bir kez ayağa kaldırılır,
          her koşu için 'docker compose run sumo-runner' çalıştırılır. Koşular sıralıdır.
          Simülasyon --realtime-factor hızında akar (varsayılan 10 = gerçek zamanın 10 katı);
          0 verilirse simülasyon Spark'tan çok hızlı ilerler ve adaptif kontrol geç kalır.
  local   SUMO + karar motoru tek süreçte, Spark yerine basit pencere hesabıyla (--lag simülasyon
          saniyesi komut gecikmesi; --batch ile Spark'ın 'update' modundaki yarım/tekrarlı
          pencereleri taklit eder). Koşular --jobs kadar paralel çalışır. Rapor için değil,
          geliştirme ve ön doğrulama içindir.

Çıktılar:
  experiments/output/<run_id>/            her koşunun SUMO çıktıları ve summary.json
  experiments/results/<zaman>/results.csv tüm koşuların metrikleri
  experiments/results/<zaman>/summary.md  senaryo x mod ortalamaları ve adaptif iyileşme oranı
"""
import argparse
import csv
import json
import os
import pathlib
import statistics
import subprocess
import sys
import time
from datetime import datetime

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "config.yaml"
OUTPUT_DIR = ROOT / "experiments" / "output"
RESULTS_DIR = ROOT / "experiments" / "results"
INFRA_SERVICES = ["kafka", "kafka-init", "clickhouse", "grafana", "spark", "decision"]

# summary.md'deki metrikler: (alan, başlık, düşük mü iyi)
METRICS = [
    ("avg_time_loss", "Ort. zaman kaybı (s)", True),
    ("avg_wait", "Ort. bekleme (s)", True),
    ("avg_stops", "Ort. duruş", True),
    ("throughput", "Biten yolculuk", False),
    ("unfinished", "Sonda yolda kalan", True),
    ("teleports", "Işınlanma", True),
    ("plan_switches", "Plan değişikliği", None),
]


def load_config():
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def parse_args(cfg):
    exp = cfg["experiment"]
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", choices=["docker", "local"], default="docker")
    p.add_argument("--scenarios", nargs="+", default=exp.get("scenarios", ["normal", "surge", "lane_closure"]))
    p.add_argument("--modes", nargs="+", choices=["fixed", "adaptive"], default=exp.get("modes", ["fixed", "adaptive"]))
    p.add_argument("--seeds", nargs="+", type=int, default=exp["seeds"])
    p.add_argument("--realtime-factor", type=float, default=10, help="docker: simülasyon hızı (x gerçek zaman)")
    p.add_argument("--lag", type=float, default=10, help="local: komut gecikmesi (simülasyon saniyesi)")
    p.add_argument("--batch", type=float, default=30,
                   help="local: Spark mikro-yığın süresi (simülasyon saniyesi); 0 = ideal, her pencere bir kez")
    p.add_argument("--jobs", type=int, default=3, help="local: paralel koşu sayısı")
    p.add_argument("--single", nargs=4, metavar=("SCENARIO", "MODE", "SEED", "RUN_ID"), help=argparse.SUPPRESS)
    return p.parse_args()


# ---------- docker ----------
def compose(*args, env=None):
    cmd = ["docker", "compose", *args]
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT, env=env).returncode


def run_docker(runs, args):
    if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode != 0:
        sys.exit("Docker Compose bulunamadı. Docker Desktop kurulu ve çalışıyor mu? "
                 "Docker'sız ön doğrulama için: --backend local")
    if compose("up", "-d", "--build", *INFRA_SERVICES) != 0:
        sys.exit("Altyapı başlatılamadı")
    for i, (scenario, mode, seed, run_id) in enumerate(runs, 1):
        print(f"\n[{i}/{len(runs)}] {run_id}", flush=True)
        env = {**os.environ, "CONTROL_MODE": mode, "SCENARIO": scenario, "SEED": str(seed)}
        code = compose("run", "--rm", "--build",
                       "-e", f"CONTROL_MODE={mode}", "-e", f"SCENARIO={scenario}", "-e", f"SEED={seed}",
                       "-e", f"RUN_ID={run_id}", "-e", f"REALTIME_FACTOR={args.realtime_factor:g}",
                       "sumo-runner", env=env)
        if code != 0:
            print(f"UYARI: {run_id} başarısız (çıkış kodu {code})", flush=True)
    print("\nAltyapı çalışmaya devam ediyor (Grafana: http://localhost:3000). Kapatmak için: docker compose down")


# ---------- local ----------
def run_local(runs, args):
    """Her koşu ayrı süreçte (TraCI süreç başına tek bağlantı); --jobs kadar paralel."""
    queue, active = list(runs), []
    env = {**os.environ, "CONFIG_PATH": str(CONFIG_PATH), "SUMO_DIR": str(ROOT / "sumo"),
           "OUTPUT_DIR": str(OUTPUT_DIR), "PYTHONIOENCODING": "utf-8"}
    done = 0
    while queue or active:
        while queue and len(active) < args.jobs:
            scenario, mode, seed, run_id = queue.pop(0)
            cmd = [sys.executable, __file__, "--backend", "local", "--lag", str(args.lag), "--batch", str(args.batch),
                   "--single", scenario, mode, str(seed), run_id]
            log = open(OUTPUT_DIR / f"{run_id}.log", "w", encoding="utf-8")
            active.append((run_id, subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT), log))
        for item in list(active):
            run_id, proc, log = item
            if proc.poll() is None:
                continue
            log.close()
            active.remove(item)
            done += 1
            status = "tamam" if proc.returncode == 0 else f"HATA (bkz. experiments/output/{run_id}.log)"
            print(f"[{done}/{len(runs)}] {run_id}: {status}", flush=True)
        time.sleep(0.5)


def run_single(cfg, args):
    import logging

    logging.basicConfig(level=logging.WARNING)
    sys.path.insert(0, str(ROOT / "experiments"))
    import local_pipeline

    scenario, mode, seed, run_id = args.single
    local_pipeline.run(cfg, scenario, mode, int(seed), run_id, OUTPUT_DIR, args.lag, args.batch)


# ---------- özet ----------
def collect(runs):
    rows = []
    for scenario, mode, seed, run_id in runs:
        path = OUTPUT_DIR / run_id / "summary.json"
        if not path.exists():
            print(f"UYARI: {run_id} için summary.json yok, özete alınmadı")
            continue
        row = json.loads(path.read_text(encoding="utf-8"))
        if "plan_switches" not in row:
            applied = OUTPUT_DIR / run_id / "applied.jsonl"
            row["plan_switches"] = sum(1 for _ in open(applied, encoding="utf-8")) if applied.exists() else 0
        rows.append(row)
    return rows


def fmt(values):
    if not values:
        return "-"
    mean = statistics.mean(values)
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{mean:.1f} ± {sd:.1f}"


def write_results(rows, args, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for r in rows for k in r}, key=lambda k: (k not in ("run_id", "scenario", "control_mode", "seed"), k))
    with open(out_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    lines = [f"# Deney sonuçları ({datetime.now():%Y-%m-%d %H:%M})", "",
             f"Backend: **{args.backend}**" + (f" (Spark yerine yerel pencere hesabı: mikro-yığın {args.batch:g} sim. s, komut gecikmesi {args.lag:g} sim. s)"
                                               if args.backend == "local" else f" (realtime factor {args.realtime_factor:g})"),
             f"Seed'ler: {', '.join(map(str, args.seeds))}. Değerler: ortalama ± standart sapma. "
             "Bekleme, zaman kaybı ve duruş, simülasyon sonunda yolda kalan araçları da kapsar.", ""]
    for scenario in args.scenarios:
        lines += [f"## {scenario}", "", "| Metrik | " + " | ".join(args.modes) + (" | Adaptif farkı |" if len(args.modes) == 2 else " |"),
                  "|---|" + "---|" * len(args.modes) + ("---|" if len(args.modes) == 2 else "")]
        for key, title, lower_better in METRICS:
            vals = {m: [r[key] for r in rows if r["scenario"] == scenario and r["control_mode"] == m and key in r]
                    for m in args.modes}
            cells = [fmt(vals[m]) for m in args.modes]
            diff = ""
            if len(args.modes) == 2 and lower_better is not None and vals["fixed"] and vals["adaptive"]:
                f_mean, a_mean = statistics.mean(vals["fixed"]), statistics.mean(vals["adaptive"])
                if f_mean:
                    change = 100 * (a_mean - f_mean) / f_mean
                    better = change < 0 if lower_better else change > 0
                    diff = f"{change:+.1f}% {'(iyi)' if better else '(kötü)' if change else ''}".strip()
            lines.append(f"| {title} | " + " | ".join(cells) + (f" | {diff} |" if len(args.modes) == 2 else " |"))
        lines.append("")
    (out_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    return out_dir / "summary.md"


def main():
    cfg = load_config()
    args = parse_args(cfg)
    if args.single:
        run_single(cfg, args)
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    runs = [(sc, mode, seed, f"{sc}_{mode}_s{seed}_{stamp}")
            for sc in args.scenarios for mode in args.modes for seed in args.seeds]
    print(f"{len(runs)} koşu ({args.backend}): {args.scenarios} x {args.modes} x seed {args.seeds}", flush=True)

    start = time.time()
    (run_docker if args.backend == "docker" else run_local)(runs, args)
    rows = collect(runs)
    if not rows:
        sys.exit("Hiç koşu tamamlanmadı")
    summary = write_results(rows, args, RESULTS_DIR / f"{stamp}_{args.backend}")
    print(f"\n{len(rows)}/{len(runs)} koşu tamamlandı ({(time.time() - start) / 60:.1f} dk). Özet: {summary.relative_to(ROOT)}")
    print(summary.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
