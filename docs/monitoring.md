# İzleme ve Görselleştirme Rehberi (ClickHouse ve Grafana)

Bu doküman, canlı trafik metriklerinin ClickHouse üzerinde doğrulanması ve Grafana panosu üzerinden izlenmesi için gerekli adımları özetler.

## 1. Grafana Erişimi

Docker Compose yığını ayağa kaldırıldığında Grafana hazır veri kaynağı ve pano yapılandırmasıyla başlar:

- **Adres:** `http://localhost:3000`
- **Varsayılan giriş:** `admin` / `admin`
- **Pano yolu:** `Dashboards -> Trafik -> Adaptif Trafik Sinyal Kontrol Sistemi`
- **Pano tanım dosyası:** `grafana/provisioning/dashboards/json/trafik_dashboard.json`

## 2. ClickHouse Veri Kaynağı ve Tablolar

Grafana, ClickHouse servisine `traffic` veritabanı üzerinden (`9000` native port; HTTP erişimi `8123`, kullanıcı/şifre: `traffic` / `traffic`) bağlanır. Sistemdeki üç ana tablo şunlardır:

| Tablo | Veri Kaynağı | İçerik |
|---|---|---|
| `junction_metrics` | Kafka (`junction-metrics` -> MV) | Spark pencerelerinden gelen kavşak bazlı ortalama kuyruk, bekleme, hız ve doluluk ölçümleri |
| `signal_applied` | Kafka (`signal-applied` -> MV) | SUMO üzerinde uygulanan plan geçişleri (`old_plan`, `new_plan`) ve uçtan uca gecikme (`e2e_latency_ms`) |
| `run_summary` | `sumo-runner` (`summary.py`, HTTP `8123`) | Tamamlanan her koşunun özet trafik metrikleri (`avg_wait`, `avg_travel_time`, `avg_speed`, `avg_stops`, `throughput`) ve mesaj hızı (`msgs_per_sec`) |

## 3. Pano Görünümleri ve İzlenen Metrikler

Pano üç sinyalize kavşağın anlık durumunu ve adaptif kontrol tepkilerini takip eder:

- **Aktif sinyal planı:** Kavşak başına uygulanan son plan (`fixed`, `main_priority`, `side_priority`).
- **Trafik akış serileri:** Kuyruk uzunluğu, ortalama bekleme süresi ve hız değerlerinin zaman eksenindeki değişimi.
- **Karar ve gecikme takibi:** Plan değişim zamanları, kavşak bazlı geçiş sıklığı ve `e2e_latency_ms` gecikme değerleri.
- **Koşu özeti karşılaştırması:** Farklı `run_id` değerlerine ait toplam tamamlanan yolculuk (`throughput`) ve ortalama zaman kaybı metrikleri.

## 4. Kavşak Kimlik Eşleştirmesi

Sorgularda ve panoda kullanılan kısa adlar ile SUMO kavşak kimlikleri:

| Kısa Ad | SUMO Kavşak Kimliği |
|---|---|
| `K1_SalimDervisoglu_Bati` | `GS_cluster_1690962129_2373663215_2373663216_968511708` |
| `K2_D100` | `GS_cluster_1295374356_2042981016_968511734` |
| `K3_SalimDervisoglu_Dogu` | `GS_cluster_11599236585_11599236586_2247600934_9650156336` |

## 5. Komut Satırından Veri Doğrulama ve Veri Koruma

Hazır analiz ve doğrulama sorgularını (`clickhouse/queries.sql`) tek komutla çalıştırmak için:

```bash
docker exec -i clickhouse clickhouse-client --user traffic --password traffic --database traffic --multiquery < clickhouse/queries.sql
```

Deney verilerinin bulunduğu ClickHouse kalıcı birimini (`volume`) kaybetmeden servisleri durdurmak için `-v` bayrağı kullanılmadan şu komut tercih edilmelidir:

```bash
docker compose stop
```
