"""Karar servisi: Spark'ın ürettiği pencereli göstergelerden sinyal planı seçer.

Spark içinde kontrol YAPILMAZ; analiz ve kontrol katmanı ayrıdır. Kural ayrıntıları
engine.py içindedir (eşik + hysteresis + ardışık pencere + en kısa kontrol aralığı).

Girdi : 'junction-metrics'  (Spark çıktısı; kavşak başına kayan pencere)
  Kullanılan alanlar: run_id, junction_id, window_end (ya da sim_time), avg_queue,
  avg_queue_main, avg_queue_side, current_plan, max_source_ts_ms
Çıktı : 'signal-commands'
  { "run_id", "junction_id", "new_plan", "old_plan", "level", "sim_time",
    "source_ts_ms", "decision_ts_ms", "avg_queue" }

CONTROL_MODE=fixed iken kararlar hesaplanır ve günlüğe yazılır ama komut gönderilmez
(sabit süreli koşularla karşılaştırırken "adaptif olsaydı ne yapardı" görülebilir).

Ortam değişkenleri: CONTROL_MODE, CONFIG_PATH (varsayılan /config/config.yaml),
KAFKA_BOOTSTRAP (config'deki adresi ezer).
"""
import json
import logging
import os
import pathlib
import signal
import time

import yaml
from confluent_kafka import Consumer, Producer

from engine import DecisionEngine

log = logging.getLogger("decision")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = yaml.safe_load(pathlib.Path(os.environ.get("CONFIG_PATH", "/config/config.yaml"))
                         .read_text(encoding="utf-8"))
    mode = os.environ.get("CONTROL_MODE", cfg["experiment"]["control_mode"])
    topics = cfg["kafka"]["topics"]
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP", cfg["kafka"]["bootstrap_servers"])
    # Spark 'update' modunda pencereleri yarım ve tekrarlı gönderir: motor tamamlanmasını bekler
    engine = DecisionEngine(cfg["decision"], cfg["plans"], window_seconds=cfg["spark"]["window_seconds"])
    names = {j["id"]: j["name"] for j in cfg["junctions"]}

    consumer = Consumer({
        "bootstrap.servers": bootstrap,
        "group.id": "decision-service",
        "auto.offset.reset": "latest",   # yeniden başlarken eski pencereler işlenmez
    })
    consumer.subscribe([topics["metrics"]])
    producer = Producer({"bootstrap.servers": bootstrap})

    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log.info("Karar servisi başladı (mod=%s, girdi=%s, çıktı=%s)", mode, topics["metrics"], topics["commands"])

    try:
        while running:
            msg = consumer.poll(0.5)
            if msg is None:
                continue
            if msg.error():
                log.warning("Kafka hatası: %s", msg.error())
                continue
            try:
                metric = json.loads(msg.value())
            except ValueError:
                log.warning("Bozuk mesaj atlandı: %r", msg.value()[:200])
                continue

            for command in engine.process(metric, int(time.time() * 1000)):
                name = names.get(command["junction_id"], command["junction_id"])
                if mode != "adaptive":
                    log.info("[fixed, gönderilmedi] t=%.0f %s: %s -> %s (kuyruk %.1f, %s)", command["sim_time"],
                             name, command["old_plan"], command["new_plan"], command["avg_queue"], command["level"])
                    continue
                producer.produce(topics["commands"], key=command["junction_id"],
                                 value=json.dumps(command, ensure_ascii=False))
                producer.poll(0)
                log.info("t=%.0f %s: %s -> %s (kuyruk %.1f, %s)", command["sim_time"], name,
                         command["old_plan"], command["new_plan"], command["avg_queue"], command["level"])
    finally:
        producer.flush(5)
        consumer.close()


if __name__ == "__main__":
    main()
