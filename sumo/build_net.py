"""OpenStreetMap'ten İzmit merkez ağını indirip SUMO ağına çevirir.

Kullanım (SUMO kurulu ve netconvert PATH'te olmalı):
    python sumo/build_net.py

Çıktı: sumo/net/map.net.xml
Bölge: İzmit merkez, D100 ile Oramiral Salim Dervişoğlu Caddesi'nin kesiştiği aks.
Başka bir harita için BBOX değerini değiştirmek yeterli.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.request

# Ham OSM indirme alanı (lon_min, lat_min, lon_max, lat_max)
DOWNLOAD_BBOX = (29.920, 40.758, 29.952, 40.770)
# SUMO ağında tutulacak alan
KEEP_BBOX = (29.934, 40.7585, 29.950, 40.7665)

HERE = pathlib.Path(__file__).resolve().parent
OSM_FILE = HERE / "net" / "izmit.osm"
NET_FILE = HERE / "net" / "map.net.xml"

ROAD_TYPES = [
    "highway.trunk", "highway.trunk_link",
    "highway.primary", "highway.primary_link",
    "highway.secondary", "highway.secondary_link",
    "highway.tertiary", "highway.tertiary_link",
    "highway.residential", "highway.unclassified",
]


def download() -> None:
    if OSM_FILE.exists():
        print(f"{OSM_FILE.name} zaten var, indirme atlandı")
        return
    bbox = ",".join(str(v) for v in DOWNLOAD_BBOX)
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={bbox}"
    print("OSM indiriliyor:", url)
    req = urllib.request.Request(url, headers={"User-Agent": "sumo-net-builder/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        OSM_FILE.write_bytes(r.read())


def convert() -> None:
    netconvert = shutil.which("netconvert")
    if not netconvert and os.environ.get("SUMO_HOME"):
        netconvert = shutil.which("netconvert", path=os.path.join(os.environ["SUMO_HOME"], "bin"))
    if not netconvert:
        sys.exit("netconvert bulunamadı: SUMO kurulu mu, PATH'te ya da SUMO_HOME ayarlı mı?")
    cmd = [
        netconvert,
        "--osm-files", str(OSM_FILE),
        "-o", str(NET_FILE),
        "--keep-edges.in-geo-boundary", ",".join(str(v) for v in KEEP_BBOX),
        "--keep-edges.by-type", ",".join(ROAD_TYPES),
        "--remove-edges.by-vclass", "pedestrian,bicycle,rail,tram",
        "--remove-edges.isolated",
        "--keep-edges.components", "1",
        "--geometry.remove",
        "--roundabouts.guess",
        "--ramps.guess",
        "--junctions.join",
        "--tls.guess-signals",
        "--tls.discard-simple",
        "--tls.join",
        "--tls.default-type", "static",
        "--output.street-names",
        "--no-warnings",
    ]
    subprocess.run(cmd, check=True)
    print("Ağ yazıldı:", NET_FILE)


if __name__ == "__main__":
    download()
    convert()
