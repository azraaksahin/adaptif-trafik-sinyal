# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

Gerçek bir kentsel yol ağında (OpenStreetMap → SUMO), en az üç bağlantılı sinyalize kavşaktan
gelen trafik verisini Kafka + Spark Structured Streaming ile gerçek zamanlı işleyip, eşik tabanlı
bir karar servisiyle sinyal planlarını uyarlayan prototip sistem.

## Mimari

```
SUMO (TraCI) ── sumo-runner ──► Kafka: traffic-raw
                                      │
                                      ▼
                            Spark Structured Streaming
                                      │
                                      ▼
                           Kafka: junction-metrics ──► ClickHouse ──► Grafana
                                      │
                                      ▼
                               decision (eşik + hysteresis)
                                      │
                                      ▼
                           Kafka: signal-commands ──► sumo-runner (setProgram)
                                                          │
                                                          ▼
                                             Kafka: signal-applied ──► ClickHouse
```

| Servis | Görev |
|---|---|
| `sumo-runner` | SUMO'yu TraCI ile yürütür, ölçümleri yayınlar, gelen planları uygular |
| `kafka` / `kafka-init` | Mesaj kuyruğu; topic'ler açıkça oluşturulur |
| `spark` | Kavşak başına pencereli göstergeler (kuyruk, bekleme, hız, doluluk) |
| `decision` | Düşük/orta/yüksek düzey, ardışık pencere, hysteresis, min. kontrol aralığı |
| `clickhouse` | Kafka motoru ile göstergeleri ve kararları zaman serisi olarak saklar |
| `grafana` | Canlı dashboard |

## Kurulum

Gereksinim: Docker Desktop (Docker Compose v2).

Seçilen konum: **İzmit merkez**, D100 ile Oramiral Salim Dervişoğlu Caddesi aksı üzerindeki 3 bağlantılı sinyalize kavşak (OpenStreetMap). Ağı yeniden üretmek için: `python sumo/build_net.py` (SUMO gerekir).
Rota dosyalarını (`sumo/routes/normal.rou.xml`, `sumo/routes/surge.rou.xml`) yeniden üretmek için: `python sumo/build_routes.py`.
Sinyal planlarını (`sumo/tls/programs.add.xml`: her kavşakta `fixed`, `main_priority`, `side_priority`) yeniden üretmek için: `python sumo/build_tls.py`.

```bash
cp .env.example .env
docker compose up --build
```

Grafana: http://localhost:3000 (`admin` / `admin` -> `Dashboards -> Trafik -> Adaptif Trafik Sinyal Kontrol Sistemi`)

ClickHouse deney verilerini kaybetmeden servisleri durdurmak için `-v` bayrağı olmadan:

```bash
docker compose stop
```

### SUMO runner'ı Docker'sız denemek

SUMO kuruluysa (`SUMO_HOME` ayarlı) simülasyon tarafı Kafka olmadan da çalışır. PowerShell'de, proje kökünden:

```powershell
$env:CONFIG_PATH="config/config.yaml"; $env:SUMO_DIR="sumo"; $env:OUTPUT_DIR="experiments/output"
$env:KAFKA_ENABLED="0"; $env:SCENARIO="surge"; $env:CONTROL_MODE="fixed"; $env:SEED="11"
python services/sumo_runner/main.py
```

Her koşu `experiments/output/<run_id>/` altına `tripinfo.xml`, `statistics.xml`, `applied.jsonl`
(uygulanan plan değişiklikleri) ve `summary.json` (karşılaştırma metrikleri) yazar.
Özetteki bekleme ve zaman kaybı, simülasyon sonunda ağda kalan araçları da kapsar.

## Karar servisi

`services/decision/engine.py` her kavşak için ayrı bir durum makinesi işletir (ayarlar `config.yaml -> decision`):

1. **Düzey:** pencere ortalama kuyruğu `medium` (8) ve `high` (15) eşiklerine göre low / medium / high.
   Düzey düşerken eşiğin `hysteresis` (3) kadar altına inilmesi gerekir.
2. **Hedef plan:** `high` en az `consecutive_windows` (3) ardışık pencere sürerse kuyruğu uzun olan yöne
   öncelik veren plan (`main_priority` / `side_priority`); `low` aynı süre sürerse `fixed`; `medium` iken plan korunur.
3. **Sınır:** aynı kavşakta iki plan değişikliği arasında en az `min_control_interval` (60) simülasyon saniyesi.

**Pencere tamponu:** Spark `update` modunda bir pencereyi verisi tamamlanmadan, her mikro-yığında
güncelleyerek tekrar tekrar ve sırasız gönderir. Karar servisi her pencerenin en son halini saklar ve
pencereyi ancak tamamlandığı kesinleşince, zaman sırasıyla işler: aynı koşu ve kavşaktan, bitişi
`pencere bitişi + spark.window_seconds + finalize_margin_seconds` (30 + 30 s) anına ulaşan bir pencere
geldiğinde. Bekleme koşu başına ayrıdır; ardışık koşular birbirini etkilemez.

`CONTROL_MODE=fixed` iken kararlar yalnızca günlüğe yazılır, komut gönderilmez.
Birim testleri: `cd services/decision` ve `python -m unittest`.

## Yapılandırma

Tüm parametreler `config/config.yaml` ve `.env` içindedir (topic adları, eşikler, pencere
boyutları, kavşak ID'leri, senaryo, seed). Başka bir harita için `sumo/` altındaki ağ ve rota
dosyalarını değiştirip `config.yaml` içindeki `network` ve `junctions` alanlarını güncellemek yeterlidir.

## Deneyler

Senaryolar `sumo/scenarios/` altındadır; her biri tek başına `sumo -c sumo/scenarios/<senaryo>.sumocfg` ile çalışır:

| Senaryo | Açıklama |
|---|---|
| `normal` | Gün içi olağan yoğunluk (~2360 araç/saat) |
| `surge` | 1200-2400 s arasında Salim Dervişoğlu aksında (K1, K3) talep 1,5 katına çıkar |
| `lane_closure` | 1200-2400 s arasında K2 çıkışında bir şerit kapanır, açık şeritte hız 20 km/s'e düşer |

Her senaryo (normal, surge, lane_closure) hem `CONTROL_MODE=fixed` hem `CONTROL_MODE=adaptive`
ile, en az üç farklı seed ile çalıştırılır (`config.yaml -> experiment`). Tüm kombinasyonları koşturmak için:

```bash
python experiments/run_experiments.py                   # Docker'da gerçek hat: Kafka -> Spark -> karar servisi
python experiments/run_experiments.py --backend local   # Docker'sız ön doğrulama
```

- `docker`: altyapı bir kez başlatılır, her koşu `docker compose run sumo-runner` ile sırayla çalışır.
  Simülasyon `--realtime-factor` hızında akar (varsayılan 10). 0 verilirse simülasyon Spark'tan çok hızlı
  ilerler ve adaptif kararlar geç kalır.
- `local`: SUMO ve karar motoru tek süreçte; Spark yerine `experiments/local_pipeline.py` içindeki basit
  pencere hesabı kullanılır. `--batch` (varsayılan 30) Spark'ın `update` modunu taklit eder: her mikro-yığında
  verisi değişen pencereler yarım haliyle ve karışık sırada gönderilir (`--batch 0`: her pencere bir kez, tam).
  Komutlar `--lag` (varsayılan 10) simülasyon saniyesi gecikmeyle uygulanır.
  Yalnızca geliştirme ve ön doğrulama içindir, rapordaki sonuçlar `docker` ile alınır.

Sonuçlar `experiments/results/<zaman>_<backend>/` altına yazılır: `results.csv` (tüm koşular) ve
`summary.md` (senaryo x mod ortalama ± standart sapma, adaptif kontrolün sabit plana göre farkı).

Karşılaştırma grafiklerini (`plots/`) üretmek ve ClickHouse analiz sorgularını çalıştırmak için:

```bash
python experiments/plot_results.py
docker exec -i clickhouse clickhouse-client --user traffic --password traffic --database traffic --multiquery < clickhouse/queries.sql
```

Doğrulanan iki 18 koşuluk Docker deney kümesi `experiments/results/20261216-173922_docker/` (pencere tamponu öncesi) ve `experiments/results/20261221-012422_docker/` (`finalize_margin_seconds: 30` tamponlu) dizinlerindedir.

## Klasör yapısı

```
config/          ortak yapılandırma
sumo/            ağ, rotalar, senaryolar, sinyal planları
services/        sumo_runner, spark_job, decision
clickhouse/      şema ve analiz sorguları (queries.sql)
grafana/         datasource ve dashboard provisioning
experiments/     deney betikleri, grafik üretimi (plot_results.py) ve çıktılar
docs/            rapor, diyagramlar ve teknik dokümanlar
```

## Dokümantasyon

- `docs/architecture.md` — sistem mimarisi, veri akışı ve pencere tamponu tasarımı
- `docs/performance_analysis.md` — tamponsuz ve tamponlu 18 koşuluk Docker sonuçları ile gecikme analizi
- `docs/monitoring.md` — Grafana panosu ve ClickHouse izleme/doğrulama rehberi
- `docs/demo_guide.md` — canlı demo akışı, sunum planı ve teslim öncesi kontrol listesi
- `docs/rapor.docx` — proje raporu (`docs/figures/` diyagramları ile)

## Kullanılan üçüncü taraf araçlar

SUMO, OpenStreetMap, Apache Kafka, Apache Spark, ClickHouse, Grafana, Docker,
confluent-kafka (Python), PyYAML.
