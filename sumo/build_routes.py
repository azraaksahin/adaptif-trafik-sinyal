"""Senaryolar için trafik talebini (rota dosyalarını) üretir.

Kullanım (SUMO kurulu, SUMO_HOME ayarlı olmalı):
    python sumo/build_routes.py

Çıktılar:
    sumo/routes/normal.rou.xml   normal gün içi yoğunluk (normal ve lane_closure senaryoları)
    sumo/routes/surge.rou.xml    normal talep + ana aksta geçici yoğunluk artışı

Yöntem:
  1. Ağın giriş (kaynak) ve çıkış (hedef) kenarları otomatik bulunur.
  2. Her kaynak-hedef çifti için en kısa yol hesaplanır; yalnızca config.yaml'daki
     sinyalize kavşaklardan en az birinden geçen çiftler tutulur.
  3. Kaynağın talebi (yol sınıfı x şerit sayısı) hedeflere, hedeflerin kapasitesiyle
     orantılı dağıtılır.
  4. Araçlar Poisson geliş süreciyle üretilir (period="exp(...)"). Rota dosyası sabittir;
     koşular arasındaki rastgelelik SUMO'nun --seed parametresinden gelir.

Başka bir harita için kodu değiştirmek gerekmez: ağ ve kavşaklar config.yaml'dan okunur.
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
OUT_DIR = HERE / "routes"

SIM_END = CONFIG["network"]["sim_duration"]

# Giriş kenarlarının şerit başına saatlik talebi (araç/saat), yol sınıfına göre
SOURCE_VPH_PER_LANE = {
    "highway.trunk": 300,
    "highway.trunk_link": 200,
    "highway.primary": 220,
    "highway.primary_link": 150,
    "highway.secondary": 220,
    "highway.secondary_link": 120,
    "highway.tertiary": 100,
    "highway.tertiary_link": 80,
    "highway.residential": 40,
    "highway.unclassified": 40,
}
# Tüm talebi tek yerden ölçeklemek için (kalibrasyon)
DEMAND_SCALE = 0.4  # 0.4: normal senaryo akıcı; ~0.55 üstünde sabit planlarla ağ kilitleniyor

# Yoğunluk artışı (surge): bu zaman aralığında, ana aks kavşaklarından geçen akışlar çarpılır
SURGE_BEGIN = 1200
SURGE_END = 2400
SURGE_FACTOR = 1.5   # 2.0 ve 1.75 ile sabit planlarda ağ kilitlenip toparlanmıyordu
# Artışın uygulanacağı kavşaklar (config'deki "name" alanı)
SURGE_JUNCTIONS = ["K1_SalimDervisoglu_Bati", "K3_SalimDervisoglu_Dogu"]

# Araç tipleri: (id, olasılık, özellikler)
VTYPES = [
    ("car", 0.92, {"vClass": "passenger", "length": "4.5", "accel": "2.6",
                   "decel": "4.5", "sigma": "0.5", "maxSpeed": "16.7"}),
    ("bus", 0.03, {"vClass": "bus", "length": "12", "accel": "1.2",
                   "decel": "4.0", "sigma": "0.5", "maxSpeed": "13.9"}),
    ("truck", 0.05, {"vClass": "truck", "length": "8", "accel": "1.3",
                     "decel": "4.0", "sigma": "0.5", "maxSpeed": "13.9"}),
]

MIN_ROUTE_EDGES = 2  # tek kenarlık (giriş = çıkış) rotaları at


def junction_incoming_edges(net):
    """Kavşak adı -> o kavşağa giren kenar ID'leri."""
    result = {}
    for j in CONFIG["junctions"]:
        tls = net.getTLS(j["id"])
        result[j["name"]] = {c[0].getEdge().getID() for c in tls.getConnections()}
    return result


def allows_all_types(edge):
    return all(edge.allows(attrs["vClass"]) for _, _, attrs in VTYPES)


def build_od_pairs(net):
    """Kavşaklardan geçen kaynak-hedef çiftlerini ve saatlik taleplerini döndürür."""
    tls_in = junction_incoming_edges(net)
    sources = [e for e in net.getEdges() if not e.getIncoming() and allows_all_types(e)]
    sinks = [e for e in net.getEdges() if not e.getOutgoing() and allows_all_types(e)]

    pairs = []
    for src in sources:
        candidates = []
        for snk in sinks:
            if src.getID() == snk.getID():
                continue
            path, _ = net.getShortestPath(src, snk, vClass="passenger")
            if not path or len(path) < MIN_ROUTE_EDGES:
                continue
            if not all(allows_all_types(e) for e in path):  # otobüs/kamyon da geçebilmeli
                continue
            edge_ids = [e.getID() for e in path]
            crossed = [name for name, inc in tls_in.items() if inc.intersection(edge_ids)]
            if not crossed:
                continue
            candidates.append((snk, edge_ids, crossed))
        if not candidates:
            continue

        src_vph = SOURCE_VPH_PER_LANE.get(src.getType(), 60) * src.getLaneNumber() * DEMAND_SCALE
        total_cap = sum(snk.getLaneNumber() for snk, _, _ in candidates)
        for snk, edge_ids, crossed in candidates:
            vph = src_vph * snk.getLaneNumber() / total_cap
            pairs.append({"src": src.getID(), "snk": snk.getID(), "edges": edge_ids,
                          "crossed": crossed, "vph": vph})
    return pairs


def add_vtypes(root):
    dist = ET.SubElement(root, "vTypeDistribution", id="mix")
    for vid, prob, attrs in VTYPES:
        ET.SubElement(dist, "vType", id=vid, probability=str(prob), **attrs)


def add_flow(root, fid, route_id, begin, end, vph):
    # Poisson gelişi: exp(lambda), lambda = araç/saniye
    ET.SubElement(root, "flow", id=fid, type="mix", route=route_id,
                  begin=str(begin), end=str(end), period=f"exp({vph / 3600:.5f})",
                  departLane="best", departSpeed="max", departPos="base")


def write_routes(path, pairs, surge):
    root = ET.Element("routes")
    add_vtypes(root)
    for i, p in enumerate(pairs):
        ET.SubElement(root, "route", id=f"r{i}", edges=" ".join(p["edges"]))

    flows = []  # (begin, element args) -> SUMO flow'ların begin'e göre sıralı olmasını ister
    for i, p in enumerate(pairs):
        flows.append((0, f"f{i}", f"r{i}", 0, SIM_END, p["vph"]))
        if surge and set(p["crossed"]).intersection(SURGE_JUNCTIONS):
            extra = p["vph"] * (SURGE_FACTOR - 1)
            flows.append((SURGE_BEGIN, f"f{i}_surge", f"r{i}", SURGE_BEGIN, SURGE_END, extra))
    for _, fid, rid, begin, end, vph in sorted(flows, key=lambda f: f[0]):
        add_flow(root, fid, rid, begin, end, vph)

    ET.indent(root)
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!-- build_routes.py ile üretildi, elle düzenlemeyin -->\n"
        + ET.tostring(root, encoding="unicode") + "\n",
        encoding="utf-8",
    )


def main():
    net = sumolib.net.readNet(str(NET_FILE))
    pairs = build_od_pairs(net)
    if not pairs:
        sys.exit("Kavşaklardan geçen hiç kaynak-hedef çifti bulunamadı")
    OUT_DIR.mkdir(exist_ok=True)
    write_routes(OUT_DIR / "normal.rou.xml", pairs, surge=False)
    write_routes(OUT_DIR / "surge.rou.xml", pairs, surge=True)

    total = sum(p["vph"] for p in pairs)
    print(f"{len(pairs)} kaynak-hedef çifti, toplam talep ~{total:.0f} araç/saat")
    for name in junction_incoming_edges(net):
        vph = sum(p["vph"] for p in pairs if name in p["crossed"])
        print(f"  {name}: ~{vph:.0f} araç/saat")


if __name__ == "__main__":
    main()
