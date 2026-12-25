# Sistem Mimarisi ve Veri Akışı

Bu doküman, uyarlanabilir trafik sinyal kontrol sisteminin bileşenlerini, servisler arası veri akışını, pencere tamponlama mekanizmasını ve Docker Compose tabanlı çalışma düzenini özetler.

Sistem diyagramı ve İzmit merkez yol ağı haritası `docs/figures/mimari.png` ve `docs/figures/ag_haritasi.png` dosyalarında yer almaktadır.

## 1. Bileşen Mimarisi

```mermaid
flowchart LR
    SUMO["SUMO + TraCI<br/>(sumo-runner)"] -->|traffic-raw| KAFKA["Apache Kafka"]
    KAFKA -->|traffic-raw| SPARK["Spark Structured Streaming<br/>(stream.py)"]
    SPARK -->|junction-metrics| KAFKA
    KAFKA -->|junction-metrics| DEC["Karar Servisi + Pencere Tamponu<br/>(engine.py)"]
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
| `spark` | `apache/spark:3.5.3-scala2.12-java17-python3-ubuntu` (`services/spark_job/stream.py`) | `spark-sql-kafka-0-10_2.12:3.5.3` ile `traffic-raw` akışını `startingOffsets=earliest` ayarında okur ve `update` modunda 30 saniyelik pencere agregasyonu üretir. |
| `decision` | `python:3.11-slim` (`services/decision/engine.py`) | `(run_id, junction_id)` bazlı pencere tamponunu ve durum makinesini çalıştırır. Tamamlanan pencereleri zaman sırasıyla işleyip eşik (`queue_thresholds`), `hysteresis`, `consecutive_windows` ve `min_control_interval` kurallarına göre `fixed`, `main_priority` veya `side_priority` komutunu `signal-commands` başlığına yazar. |
| `clickhouse` | ClickHouse (`clickhouse/init.sql`) | `traffic` veritabanında `junction_metrics`, `signal_applied` ve `run_summary` tablolarını tutar. |
| `grafana` | Grafana (`grafana/provisioning/dashboards/json/trafik_dashboard.json`) | `http://localhost:3000` üzerinden `traffic` veritabanına bağlanarak canlı trafik ve gecikme metriklerini gösterir. |

## 3. İzlenen Kavşaklar

| Kısa Ad | SUMO Kavşak Kimliği |
|---|---|
| `K1_SalimDervisoglu_Bati` | `GS_cluster_1690962129_2373663215_2373663216_968511708` |
| `K2_D100` | `GS_cluster_1295374356_2042981016_968511734` |
| `K3_SalimDervisoglu_Dogu` | `GS_cluster_11599236585_11599236586_2247600934_9650156336` |

## 4. Temel Tasarım Kararları

- **Ardışık koşu izolasyonu:** Tüm deney koşuları tek `spark` süreci üzerinden yürütüldüğü için, ilk koşudaki `sim_time=3600` değerinin filigranı kilitlemesini önlemek amacıyla `stream.py` içinde global `withWatermark` kaldırılmış ve karar durumu `(run_id, junction_id)` anahtarıyla ayrılmıştır.
- **Pencere tamponu (`finalize_margin_seconds: 30`):** Spark `update` modunda pencereleri verisi tamamlanmadan, tekrarlı ve sırasız yayınladığı için karar servisi her pencerenin en son halini tamponlar. Bir pencere ancak aynı koşu ve kavşaktan gelen yeni pencere bitişi `pencere_bitişi + window_seconds (30) + finalize_margin_seconds (30)` eşiğine ulaştığında kesinleşmiş sayılır ve zaman sırasıyla değerlendirilir.
- **Veritabanı tutarlılığı:** `clickhouse/init.sql`, `summary.py` ve Grafana veri kaynağı ortak olarak `traffic` veritabanını hedefler.
- **Ortam ve derleme uyumluluğu:** Windows ve Linux arasında satır sonu tutarlılığı `.gitattributes` (`eol=lf`) ile sağlanmış; `sumo-runner` imajında `eclipse-sumo 1.29` Linux paketindeki `libFOX` paylaşımlı kütüphane bağı derleme aşamasında doğrulanacak biçimde düzeltilmiştir.

## 5. Doğrulanan Akış Özeti (`realtime-factor 30`)

### Pencere Tamponu Öncesi (`20261216-173922_docker`)

| Senaryo | Koşu | Plan Geçişi | Ort. (ms) | p50 (ms) | p95 (ms) | Min - Maks (ms) |
|---|---:|---:|---:|---:|---:|---|
| `normal` | 3 | 45 | 278.1 | 270.0 | 366.4 | 204 - 877 |
| `surge` | 3 | 66 | 257.9 | 237.0 | 306.8 | 203 - 1009 |
| `lane_closure` | 3 | 95 | 232.8 | 236.0 | 272.0 | 202 - 774 |

### Pencere Tamponu Sonrası (`20261221-012422_docker`, `finalize_margin_seconds: 30`)

| Senaryo | Koşu | Plan Geçişi | Ort. (ms) | p50 (ms) | p95 (ms) | Min - Maks (ms) |
|---|---:|---:|---:|---:|---:|---|
| `normal` | 3 | 25 | 1792.5 | 1828.0 | 2039.2 | 1524 - 2242 |
| `surge` | 3 | 36 | 1908.8 | 1851.5 | 2477.0 | 1556 - 2579 |
| `lane_closure` | 3 | 53 | 1886.4 | 1840.0 | 2418.0 | 1556 - 2528 |

Tampon eklenmesiyle ortalama gecikme ~1873 ms olmuştur: `pencere_bitişi + 60` ile biten pencere ilk ölçümüyle birlikte yayınlandığından kesinleşme, pencere bitişinden en az 30 simülasyon saniyesi sonra (`realtime-factor 30` hızında ~1000 ms) gerçekleşir; kalan ~900 ms'nin Spark mikro-yığın çevrimi ve mesaj iletiminden geldiği değerlendirilmektedir. Buna karşılık toplam plan geçişi sayısı **206 → 114** (-%44,7) seviyesine inerek yarım pencere kaynaklı erken anahtarlamalar elenmiştir.
