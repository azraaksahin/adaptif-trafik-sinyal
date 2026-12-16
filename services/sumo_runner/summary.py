"""Koşu sonu özeti: SUMO çıktılarından karşılaştırma metrikleri.

Tıkanık koşularda yalnızca yolculuğunu bitiren araçların ortalaması yanıltıcıdır (en çok
bekleyenler ortalamaya girmez). Bu yüzden bekleme ve zaman kaybı, simülasyon bittiğinde
ağda kalan araçlar da dahil edilerek hesaplanır; ağa hiç giremeyen araçların giriş
gecikmesi de zaman kaybına eklenir.
"""
import json
import os
import logging
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

log = logging.getLogger("sumo_runner")


def _mean(values):
    return round(sum(values) / len(values), 3) if values else 0.0


def build_summary(tripinfo_file, statistics_file, base):
    finished, unfinished = [], []
    for _, el in ET.iterparse(tripinfo_file):
        if el.tag != "tripinfo":
            continue
        t = {k: float(el.get(k, 0)) for k in
             ("duration", "routeLength", "waitingTime", "waitingCount", "timeLoss", "departDelay")}
        (unfinished if float(el.get("arrival", -1)) < 0 else finished).append(t)
        el.clear()
    everyone = finished + unfinished

    stats = ET.parse(statistics_file).getroot()
    vehicles = stats.find("vehicles")
    teleports = stats.find("teleports")
    not_inserted = int(vehicles.get("loaded", 0)) - int(vehicles.get("inserted", 0))

    return {
        **base,
        # tüm araçlar (bitmeyenler dahil)
        "avg_wait": _mean([t["waitingTime"] for t in everyone]),
        "avg_time_loss": _mean([t["timeLoss"] + t["departDelay"] for t in everyone]),
        "avg_stops": _mean([t["waitingCount"] for t in everyone]),
        # yalnızca yolculuğunu bitirenler
        "avg_travel_time": _mean([t["duration"] for t in finished]),
        "avg_speed": _mean([t["routeLength"] / t["duration"] for t in finished if t["duration"] > 0]),
        "throughput": len(finished),
        "unfinished": len(unfinished),
        "not_inserted": not_inserted,
        "teleports": int(teleports.get("total", 0)) if teleports is not None else 0,
    }


def save_to_clickhouse(url, user, password, summary):
    """run_summary tablosuna yazar; tabloda olmayan alanlar atlanır."""
    query = "INSERT INTO run_summary FORMAT JSONEachRow"
    params = urllib.parse.urlencode({"query": query, "database": os.environ.get("CLICKHOUSE_DB", "traffic"), "input_format_skip_unknown_fields": 1})
    req = urllib.request.Request(f"{url}/?{params}", data=json.dumps(summary).encode(),
                                 method="POST")
    req.add_header("X-ClickHouse-User", user)
    req.add_header("X-ClickHouse-Key", password)
    try:
        urllib.request.urlopen(req, timeout=10).read()
        log.info("Özet ClickHouse run_summary tablosuna yazıldı")
    except Exception as exc:  # özet dosyası zaten yazıldı, koşu başarısız sayılmaz
        log.warning("Özet ClickHouse'a yazılamadı: %s", exc)
