# Canlı Demo ve Son Doğrulama Rehberi

Bu doküman, teslim öncesi hızlı kontrol adımlarını ve canlı sunum sırasında çevrimdışı, tekrarlanabilir biçimde yürütülecek demo akışını özetler.

## 1. Teslim Öncesi Hızlı Kontrol Listesi

- **Birim testleri (17 test):**

```bash
cd services/decision
python3 -m unittest -v
```

- **Temiz yapılandırma doğrulaması:**

```bash
cp .env.example .env
docker compose config --quiet && echo "compose config OK"
```

## 2. Demo Öncesi Hazırlık

Mevcut Docker imajları ve ClickHouse üzerindeki 36 deney koşusu verisi diskte saklıdır. Demo günü veri kaybı ve bekleme yaşamamak için `docker compose down -v` veya gereksiz `--build` çalıştırılmamalıdır.

```bash
docker compose start
docker compose ps
```

Kontrol edilecekler:

- `kafka`, `clickhouse`, `grafana`, `spark` ve `decision` konteynerlerinin `Up` / `healthy` görünmesi (`kafka-init` çıkış yapmış halde kalır).
- Grafana arayüzü: `http://localhost:3000` (`admin` / `admin`) -> `Dashboards -> Trafik -> Adaptif Trafik Sinyal Kontrol Sistemi`.
- Pano simülasyon zamanını (`1970-01-01 00:00 - 01:00:30 UTC`) ve `5s` yenilemeyi varsayılan olarak açar; tarayıcıda eski tarih parametresi kalırsa doğrudan `http://localhost:3000/d/adaptif-trafik-main/adaptif-trafik-sinyal-kontrol-sistemi?orgId=1&from=0&to=3630000&refresh=5s&var-run_id=canli_demo_surge_s33_v2` adresi açılabilir.

## 3. Canlı Demo Koşusu (~2 dakika)

Canlı gösterim için en verimli kombinasyon **`SCENARIO=surge` ve `SEED=33`** seçkisidir (`20261221-012422_docker` doğrulama sonuçlarına göre):

- Başladıktan yaklaşık 15 saniye sonra (`t=404`) `K2_D100` üzerinde `fixed -> side_priority` geçişi gerçekleşir.
- Yaklaşık 58 saniye sonra (`t=1687`) `K3_SalimDervisoglu_Dogu` üzerinde `fixed -> main_priority` geçişi tetiklenir; böylece çoklu kavşak kontrolü aynı koşuda canlı gözlenir.
- Aynı tohumda sabit zamanlıya göre ortalama bekleme `56.6 s -> 35.8 s`, zaman kaybı `107.1 s -> 69.7 s`, duruş sayısı `3.0 -> 1.5` olarak iyileşir (`ignored_commands: 0`).

Ağ gerektirmeden ve mevcut imajlarla başlatma komutu:

```bash
docker compose run --rm --no-deps   -e CONTROL_MODE=adaptive   -e SCENARIO=surge   -e SEED=33   -e RUN_ID=canli_demo_surge_s33   -e REALTIME_FACTOR=30   sumo-runner
```

*(Aynı demoyu ikinci kez çalıştırmak gerekirse `RUN_ID` sonuna `_v2` eklenmelidir. İkinci bir terminalde `docker logs -f decision --tail 15` ile karar servisi eşzamanlı izlenebilir.)*

## 4. Koşu Sonrası ClickHouse Doğrulaması

Demo tamamlandığında kaydedilen satırı doğrudan görmek için:

```bash
docker exec clickhouse clickhouse-client --user traffic --password traffic --database traffic -q "
SELECT run_id, scenario, control_mode, round(avg_wait, 2) AS ort_bekleme_s, round(avg_travel_time, 2) AS ort_seyahat_s, round(avg_stops, 2) AS durus, throughput, round(msgs_per_sec, 1) AS msg_sn
FROM run_summary
WHERE run_id = 'canli_demo_surge_s33'
FORMAT PrettyCompact"
```

Hazır analiz ve gecikme sorgularını (`clickhouse/queries.sql`) topluca çalıştırmak için:

```bash
docker exec -i clickhouse clickhouse-client --user traffic --password traffic --database traffic --multiquery < clickhouse/queries.sql
```

## 5. Önerilen 5 Dakikalık Sunum Akışı

| Dakika | Adım | Ekranda Gösterilenler |
|---|---|---|
| 0:00 - 1:00 | Mimari ve aktif servisler | `docs/figures/mimari.png` ve `docker compose ps` çıktısı |
| 1:00 - 3:00 | Canlı adaptif koşu | `canli_demo_surge_s33` terminal logları ve solda canlı Grafana panosu |
| 3:00 - 4:00 | ClickHouse doğrulaması | `ignored_commands: 0` ve `run_summary` sorgu çıktısı |
| 4:00 - 5:00 | Deneysel sonuçlar | `experiments/results/20261221-012422_docker/plots/` ve tampon öncesi/sonrası karşılaştırma |

## 6. B Planı ve Sık Sorulan Noktalar

- **B planı:** Canlı koşu ortam kaynaklı yavaşlarsa ClickHouse üzerinde kalıcı olan `20261216-173922` ve `20261221-012422` deneylerine ait 36 koşu Grafana `run_id` filtresi ve `clickhouse/queries.sql` ile doğrudan sunulabilir.
- **Gecikme neden ~1873 ms (tamponlu)?** Spark `update` modundaki yarım pencereleri elemek için eklenen tampon, pencere bitişinden sonra en az 30 simülasyon saniyesi bekler (`realtime-factor 30` hızında ~1000 ms): bitişi 60 saniye sonraya ulaşan pencere ilk ölçümüyle birlikte yayınlanır. Kalan ~900 ms'nin Spark mikro-yığın çevrimi ve Kafka iletiminden geldiği değerlendirilmektedir (tamponsuz ort. gecikme ~250.7 ms).
- **K1 kavşağı neden sabit kalıyor?** `K1_SalimDervisoglu_Bati` kuyruk uzunluğu 3 ardışık pencerede `high (15)` eşiğini aşmadığından `fixed` planda kalması beklenen davranıştır.
- **Tamponun temel katkısı:** Gereksiz plan geçişleri `206 -> 114` (-%44.7) düşmüş, `lane_closure` bekleme iyileşmesi -%0.9 (`±26.4 s`) düzeyinden -%8.4 (`±15.0 s`) düzeyine yükselmiş ve `seed = 11` ışınlanmaları `8 -> 1` inmiştir.
- **Güvenli kapatma:** Verileri korumak için `docker compose stop` tercih edilmelidir.
