"""Her sinyalize kavşak için önceden tanımlı sinyal planlarını üretir.

Kullanım (SUMO kurulu, SUMO_HOME ayarlı olmalı):
    python sumo/build_tls.py

Çıktı: sumo/tls/programs.add.xml

Her kavşakta config.yaml -> plans.options içindeki üç plan (programID) tanımlanır:
  fixed          ağın varsayılan sabit süreli planı (karşılaştırma tabanı)
  main_priority  yan yönden ana yöne yeşil süre aktarılır
  side_priority  ana yönden yan yöne yeşil süre aktarılır

Kurallar:
  - Faz sırası ve sarı süreleri değişmez, yalnızca yeşil süreler yeniden dağıtılır.
  - Döngü süresi her planda aynı kalır (kavşaklar arası koordinasyon bozulmaz).
  - Hiçbir yeşil faz MIN_GREEN saniyenin altına inmez.

Ana yön: kavşağa giren kenarlar arasında yol önceliği (priority) en yüksek olanlar.
Bir yeşil faz yan yöndeki herhangi bir bağlantıya yeşil veriyorsa "yan faz", vermiyorsa
"ana faz" sayılır. Böylece başka bir haritada da kod değiştirmeden çalışır.
"""
import os
import pathlib
import sys
import xml.etree.ElementTree as ET

import yaml

if "SUMO_HOME" not in os.environ:
    sys.exit("SUMO_HOME ayarlı değil")
sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
import sumolib  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
CONFIG = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
NET_FILE = HERE / "net" / "map.net.xml"
OUT_FILE = HERE / "tls" / "programs.add.xml"

SHIFT = 0.25    # öncelikli planlarda karşı yönün yeşil süresinin aktarılan oranı
MIN_GREEN = 8    # saniye


def is_green_phase(state):
    return "y" not in state and any(c in "Gg" for c in state)


def side_link_indices(tls):
    """Yan yöndeki (önceliği en yüksek olmayan) giriş kenarlarına ait bağlantı indeksleri."""
    links = tls.getLinks()  # indeks -> [(gelen şerit, giden şerit, iç şerit)]
    prio = {i: max(a.getEdge().getPriority() for a, _, _ in ls) for i, ls in links.items()}
    top = max(prio.values())
    return {i for i, p in prio.items() if p < top}


def classify(phases, side_idx):
    """Her faz için 'main', 'side' ya da None (sarı/ara faz)."""
    kinds = []
    for ph in phases:
        if not is_green_phase(ph.state):
            kinds.append(None)
        elif any(ph.state[i] in "Gg" for i in side_idx):
            kinds.append("side")
        else:
            kinds.append("main")
    return kinds


def shifted_durations(phases, kinds, gain):
    """'gain' grubuna karşı gruptan yeşil süre aktarır; döngü süresi sabit kalır."""
    lose = "side" if gain == "main" else "main"
    durs = [ph.duration for ph in phases]
    lose_idx = [i for i, k in enumerate(kinds) if k == lose]
    gain_idx = [i for i, k in enumerate(kinds) if k == gain]
    if not lose_idx or not gain_idx:
        return durs

    moved = 0.0
    for i in lose_idx:
        cut = min(durs[i] * SHIFT, max(durs[i] - MIN_GREEN, 0))
        durs[i] -= cut
        moved += cut
    gain_total = sum(durs[i] for i in gain_idx)
    for i in gain_idx:
        durs[i] += moved * durs[i] / gain_total

    # Tam saniyeye yuvarla, yuvarlama farkını en uzun kazanan faza ekle
    rounded = [round(d) for d in durs]
    longest = max(gain_idx, key=lambda i: rounded[i])
    rounded[longest] += round(sum(ph.duration for ph in phases)) - sum(rounded)
    return rounded


def add_program(root, tls_id, program_id, offset, phases, durations):
    logic = ET.SubElement(root, "tlLogic", id=tls_id, type="static",
                          programID=program_id, offset=str(int(offset)))
    for ph, d in zip(phases, durations):
        ET.SubElement(logic, "phase", duration=str(int(d)), state=ph.state)


def main():
    net = sumolib.net.readNet(str(NET_FILE), withPrograms=True)
    plan_ids = CONFIG["plans"]["options"]
    default_id = CONFIG["plans"]["default"]
    root = ET.Element("additional")

    for j in CONFIG["junctions"]:
        tls = net.getTLS(j["id"])
        base = next(iter(tls.getPrograms().values()))
        phases = base.getPhases()
        kinds = classify(phases, side_link_indices(tls))
        durations = {
            "fixed": [ph.duration for ph in phases],
            "main_priority": shifted_durations(phases, kinds, "main"),
            "side_priority": shifted_durations(phases, kinds, "side"),
        }
        missing = set(plan_ids) - set(durations)
        if missing:
            sys.exit(f"config.yaml'daki planlar tanımlı değil: {missing}")

        # SUMO en son yüklenen programı etkin yapar: varsayılan plan en sona yazılır
        order = [p for p in plan_ids if p != default_id] + [default_id]
        root.append(ET.Comment(f" {j['name']} "))
        for pid in order:
            add_program(root, j["id"], pid, base._offset, phases, durations[pid])

        print(f"{j['name']} (döngü {sum(durations['fixed']):.0f} s)")
        for pid in plan_ids:
            green = " ".join(f"{k[0].upper()}{d:.0f}" for k, d in zip(kinds, durations[pid]) if k)
            print(f"  {pid:14s} yeşil fazlar: {green}")

    ET.indent(root)
    OUT_FILE.parent.mkdir(exist_ok=True)
    OUT_FILE.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!-- build_tls.py ile üretildi, elle düzenlemeyin -->\n"
        + ET.tostring(root, encoding="unicode") + "\n",
        encoding="utf-8",
    )
    print("Yazıldı:", OUT_FILE)


if __name__ == "__main__":
    main()
