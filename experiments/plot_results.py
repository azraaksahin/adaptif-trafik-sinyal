import csv, glob, pathlib
import matplotlib.pyplot as plt
import numpy as np

latest = sorted(glob.glob("experiments/results/*_docker"))[-1]
rows = list(csv.DictReader(open(f"{latest}/results.csv", encoding="utf-8")))
out_dir = pathlib.Path(latest) / "plots"
out_dir.mkdir(exist_ok=True)

label_map = {
    "normal": "Normal",
    "surge": "Ani Talep (Surge)",
    "lane_closure": "Serit Kapanmasi",
}
present = {r["scenario"] for r in rows}
scenarios = [s for s in ["normal", "surge", "lane_closure"] if s in present]
labels = [label_map.get(s, s) for s in scenarios]

metrics = [
    ("avg_wait", "Ortalama Bekleme Suresi (s)", "wait_comparison.png"),
    ("avg_time_loss", "Ortalama Zaman Kaybi (s)", "timeloss_comparison.png"),
    ("avg_stops", "Ortalama Durus Sayisi", "stops_comparison.png"),
    ("throughput", "Tamamlanan Yolculuk (Arac)", "throughput_comparison.png"),
]

for key, ylabel, fname in metrics:
    f_means, f_stds, a_means, a_stds = [], [], [], []
    for sc in scenarios:
        fv = [float(r[key]) for r in rows if r["scenario"] == sc and r["control_mode"] == "fixed"]
        av = [float(r[key]) for r in rows if r["scenario"] == sc and r["control_mode"] == "adaptive"]
        f_means.append(np.mean(fv)); f_stds.append(np.std(fv))
        a_means.append(np.mean(av)); a_stds.append(np.std(av))

    x = np.arange(len(scenarios))
    w = 0.35
    fig, ax = plt.subplots(figsize=(8, 4.8))
    b1 = ax.bar(x - w / 2, f_means, w, yerr=f_stds, capsize=4, label="Sabit Zamanli (Fixed)", color="#64748b")
    b2 = ax.bar(x + w / 2, a_means, w, yerr=a_stds, capsize=4, label="Adaptif Kontrol (Adaptive)", color="#2563eb")
    ax.set_ylabel(ylabel)
    ax.set_title(f"Sabit Zamanli vs. Adaptif Kontrol - {ylabel}")
    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.legend(); ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.bar_label(b1, fmt="%.1f", padding=3, fontsize=8)
    ax.bar_label(b2, fmt="%.1f", padding=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / fname, dpi=200)
    plt.close(fig)

print("Grafikler olusturuldu:", out_dir)
