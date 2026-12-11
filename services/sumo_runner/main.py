"""SUMO runner: simülasyonu TraCI ile adım adım yürütür.

Görevler:
  1. Her adımda her kavşak için ölçüm topla -> Kafka 'traffic-raw'
  2. 'signal-commands' topic'ini dinle, gelen planı trafficlight.setProgram ile uygula
     (CONTROL_MODE=fixed ise komutları yok say)
  3. Uygulanan kararı gecikme bilgisiyle 'signal-applied' topic'ine yaz
  4. Koşu bitince tripinfo çıktısından özet metrikleri hesapla

traffic-raw mesaj şeması (JSON):
  {
    "run_id": str, "junction_id": str, "sim_time": float, "source_ts_ms": int,
    "queue_len": int,        # gelen şeritlerde duran araç sayısı
    "mean_wait": float,      # gelen şeritlerdeki araçların ortalama bekleme süresi (s)
    "mean_speed": float,     # m/s
    "occupancy": float,      # 0-100
    "vehicle_count": int,
    "current_plan": str
  }
"""

# TODO (Kişi A): TraCI döngüsü + Kafka producer/consumer


def main() -> None:
    raise NotImplementedError("sumo_runner henüz yazılmadı")


if __name__ == "__main__":
    main()
