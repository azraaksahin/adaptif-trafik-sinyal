"""Spark Structured Streaming işi.

Girdi : 'traffic-raw'
Çıktı : 'junction-metrics' (ClickHouse bu topic'i kendisi okur)

Her kavşak için kayan pencerede (config.yaml -> spark):
  avg_queue, avg_wait, avg_speed, avg_occupancy, vehicle_count, current_plan
  max_source_ts_ms (gecikme ölçümü için), spark_ts_ms

Olay zamanı: simülasyon zamanı (sim_time) -> timestamp'e çevrilir,
böylece simülasyon hızından bağımsız pencereler oluşur.
"""

# TODO (Kişi B): readStream(kafka) -> from_json -> window/groupBy -> writeStream(kafka)


def main() -> None:
    raise NotImplementedError("spark işi henüz yazılmadı")


if __name__ == "__main__":
    main()
