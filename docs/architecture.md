# Sistem Mimarisi ve Veri Akışı

Bu doküman, uyarlanabilir trafik sinyal kontrol sisteminin bileşenlerini, servisler arası veri akışını ve Docker Compose tabanlı çalışma düzenini özetler.

## 1. Bileşen Mimarisi

```mermaid
flowchart LR
    SUMO["SUMO + TraCI<br/>(sumo-runner)"] -->|traffic-raw| KAFKA["Apache Kafka"]
    KAFKA -->|traffic-raw| SPARK["Spark Structured Streaming<br/>(stream.py)"]
    SPARK -->|junction-metrics| KAFKA
    KAFKA -->|junction-metrics| DEC["Karar Servisi<br/>(engine.py)"]
    DEC -->|signal-commands| KAFKA
    KAFKA -->|signal-commands| SUMO
    KAFKA -->|junction_metrics_queue / MV| CH["ClickHouse<br/>(db: traffic)"]
    KAFKA -->|signal_applied_queue / MV| CH
    SUMO -->|HTTP 8123 run_summary| CH
    CH -->|Native 9000| GRAF["Grafana"]
```

## 2. Servisler ve Sorumluluklar

| Servis | Temel İmaj / Dosya | Görevi |
|---|---|---|
| `sumo-runner` | `python:3.11-slim` (`services/sumo_runner/Dockerfile`, `summary.py`) | SUMO simülasyonunu TraCI ile yürütür, kavşak verilerini `traffic-raw` başlığına üretir, `signal-commands` komutlarını uygular ve koşu özetini ClickHouse `run_summary` tablosuna yazar. |
| `kafka` / `kafka-init` | Apache Kafka | Servisler arası asenkron mesaj omurgasıdır; `kafka-init` gerekli başlıkları oluşturur. |
| `spark` | `apache/spark:3.5.3-scala2.12-java17-python3-ubuntu` (`services/spark_job/stream.py`) | `spark-sql-kafka-0-10_2.12:3.5.3` ile `traffic-raw` akışını `startingOffsets=earliest` ayarında okur ve pencereleme agregasyonunu üretir. Ardışık koşuların birbirini etkilememesi için global `withWatermark` kaldırılmıştır. |
| `decision` | `python:3.11-slim` (`services/decision/engine.py`) | `(run_id, junction_id)` bazlı durum makinesini çalıştırır. `junction-metrics` verisini okuyup eşik (`queue_thresholds`), `hysteresis`, `consecutive_windows` ve `min_control_interval` kurallarına göre `fixed`, `main_priority` veya `side_priority` komutunu `signal-commands` başlığına yazar. |
| `clickhouse` | ClickHouse (`clickhouse/init.sql`) | `traffic` veritabanında `junction_metrics`, `signal_applied` ve `run_summary` tablolarını tutar. |
| `grafana` | Grafana (`grafana/provisioning/dashboards/json/trafik_dashboard.json`) | `http://localhost:3000` üzerinden `traffic` veritabanına bağlanarak canlı trafik ve gecikme metriklerini gösterir. |

## 3. İzlenen Kavşaklar

| Kısa Ad | SUMO Kavşak Kimliği |
|---|---|
| `K1_SalimDervisoglu_Bati` | `GS_cluster_1690962129_2373663215_2373663216_968511708` |
| `K2_D100` | `GS_cluster_1295374356_2042981016_968511734` |
| `K3_SalimDervisoglu_Dogu` | `GS_cluster_11599236585_11599236586_2247600934_9650156336` |

## 4. Temel Tasarım Kararları

- **Ardışık koşu izolasyonu:** Tüm deney koşuları tek `spark` süreci üzerinden yürütüldüğü için, ilk koşudaki `sim_time=3600` değerinin filigranı kilitlemesini önlemek amacıyla `stream.py` içinde `withWatermark` kaldırılmış ve karar durumu `(run_id, junction_id)` anahtarıyla ayrılmıştır.
- **Veritabanı tutarlılığı:** `clickhouse/init.sql`, `summary.py` ve Grafana veri kaynağı ortak olarak `traffic` veritabanını hedefler.
- **Platform uyumu:** Windows ve Linux ortamları arasında satır sonu farklarını önlemek için `.gitattributes` üzerinden `eol=lf` uygulanmıştır.

## 5. Doğrulanan Akış Özeti (`20261216-173922`, `realtime-factor 30`)

| Senaryo | Koşu | Plan Geçişi | Ort. (ms) | p50 (ms) | p95 (ms) | Min - Maks (ms) |
|---|---:|---:|---:|---:|---:|---|
| `normal` | 3 | 45 | 278.1 | 270.0 | 366.4 | 204 - 877 |
| `surge` | 3 | 66 | 257.9 | 237.0 | 306.8 | 203 - 1009 |
| `lane_closure` | 3 | 95 | 232.8 | 236.0 | 272.0 | 202 - 774 |

Kavşak dağılımı: `K2_D100` 188 geçiş (ort. `252.2 ms`, p95 `307.0 ms`), `K3_SalimDervisoglu_Dogu` 18 geçiş (ort. `235.7 ms`, p95 `271.6 ms`), `K1_SalimDervisoglu_Bati` 0 geçiş.
