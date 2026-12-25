# Deneysel Performans ve Gecikme Analizi

Bu doküman, gerçek Kafka + Spark + ClickHouse Docker hattında yürütülen iki 18 koşuluk deney kümesinin — pencere tamponu öncesi (`20261216-173922_docker`) ve pencere tamponu sonrası (`20261221-012422_docker`) — trafik performansını, uçtan uca akış gecikmesini ve senaryo bazlı kararlılık farklarını değerlendirir.

## 1. Deney Düzeni

- **Kapsam:** 3 senaryo (`normal`, `surge`, `lane_closure`) x 2 kontrol modu (`fixed`, `adaptive`) x 3 rastgele tohum (`seed = 11, 22, 33`) = **18 koşu**.
- **Simülasyon süresi ve hızı:** Her koşu 3600 simülasyon saniyesi boyunca `realtime-factor 30` ile yürütülmüştür (~121-123 saniye duvar saati).
- **Mesaj akışı:** Koşu başına ~10.800-10.837 mesaj (~88,0-89,3 mesaj/sn) Kafka üzerinden işlenmiş, her iki deney kümesindeki tüm 36 koşuda yoksayılan komut sayısı (`ignored_commands`) **0** olarak ölçülmüştür.

## 2. Tampon Öncesi Trafik Performansı (`20261216-173922_docker`)

Değerler 3 tohumun ortalaması ve standart sapmasıdır (`ortalama ± std`); simülasyon sonunda ağda kalan araçlar da dahildir.

| Senaryo | Metrik | Sabit Zamanlı (`fixed`) | Adaptif (`adaptive`) | Değişim |
|---|---|---:|---:|---:|
| `normal` | Ort. bekleme süresi (s) | 31.7 ± 3.7 | 23.3 ± 0.6 | **-26.6%** |
| `normal` | Ort. zaman kaybı (s) | 61.7 ± 5.6 | 49.7 ± 0.4 | **-19.4%** |
| `normal` | Ort. duruş sayısı | 1.4 ± 0.2 | 1.0 ± 0.0 | **-28.5%** |
| `normal` | Tamamlanan yolculuk | 2247.3 ± 3.2 | 2258.7 ± 12.1 | **+0.5%** |
| `surge` | Ort. bekleme süresi (s) | 43.5 ± 11.9 | 27.7 ± 3.5 | **-36.2%** |
| `surge` | Ort. zaman kaybı (s) | 84.0 ± 20.3 | 58.9 ± 4.5 | **-29.8%** |
| `surge` | Ort. duruş sayısı | 2.1 ± 0.8 | 1.2 ± 0.1 | **-41.7%** |
| `surge` | Işınlanma (`teleports`) | 2.7 ± 3.8 | 0.3 ± 0.6 | **-87.5%** |
| `lane_closure` | Ort. bekleme süresi (s) | 74.1 ± 7.7 | 73.4 ± 26.4 | **-0.9%** |
| `lane_closure` | Ort. zaman kaybı (s) | 138.3 ± 15.3 | 120.3 ± 35.6 | **-13.0%** |
| `lane_closure` | Ort. duruş sayısı | 4.3 ± 0.8 | 2.6 ± 0.8 | **-40.0%** |
| `lane_closure` | Tamamlanan yolculuk | 2165.7 ± 13.5 | 2192.0 ± 76.0 | **+1.2%** |

## 3. Tampon Sonrası Trafik Performansı (`20261221-012422_docker`, `finalize_margin_seconds: 30`)

Karar servisine Spark `update` modundaki yarım ve sırasız pencereleri eleyen pencere tamponu eklendikten sonra alınan 18 koşuluk Docker sonuçları:

| Senaryo | Metrik | Sabit Zamanlı (`fixed`) | Adaptif (`adaptive`) | Değişim |
|---|---|---:|---:|---:|
| `normal` | Ort. bekleme süresi (s) | 31.7 ± 3.7 | 26.7 ± 4.1 | **-15.7%** |
| `normal` | Ort. zaman kaybı (s) | 61.7 ± 5.6 | 53.3 ± 4.2 | **-13.7%** |
| `normal` | Ort. duruş sayısı | 1.4 ± 0.2 | 1.1 ± 0.1 | **-24.2%** |
| `normal` | Tamamlanan yolculuk | 2247.3 ± 3.2 | 2238.0 ± 24.0 | -0.4% |
| `surge` | Ort. bekleme süresi (s) | 43.5 ± 11.9 | 33.5 ± 7.1 | **-22.9%** |
| `surge` | Ort. zaman kaybı (s) | 84.0 ± 20.3 | 67.0 ± 9.7 | **-20.3%** |
| `surge` | Ort. duruş sayısı | 2.1 ± 0.8 | 1.4 ± 0.2 | **-33.0%** |
| `surge` | Sonda yolda kalan | 166.7 ± 33.3 | 140.7 ± 15.8 | **-15.6%** |
| `lane_closure` | Ort. bekleme süresi (s) | 74.1 ± 7.7 | 67.9 ± 15.0 | **-8.4%** |
| `lane_closure` | Ort. zaman kaybı (s) | 138.3 ± 15.3 | 118.8 ± 21.6 | **-14.1%** |
| `lane_closure` | Ort. duruş sayısı | 4.3 ± 0.8 | 2.9 ± 0.6 | **-32.1%** |
| `lane_closure` | Tamamlanan yolculuk | 2165.7 ± 13.5 | 2210.7 ± 23.2 | **+2.1%** |
| `lane_closure` | Sonda yolda kalan | 232.7 ± 36.9 | 187.7 ± 46.2 | **-19.3%** |

Karşılaştırma grafikleri her iki deney klasörünün `plots/` dizininde üretilmiştir (`wait_comparison.png`, `timeloss_comparison.png`, `stops_comparison.png`, `throughput_comparison.png`).

## 4. Uçtan Uca Gecikme ve Kavşak Dağılımı Karşılaştırması

ClickHouse `signal_applied` tablosundan çekilen iki Docker deney kümesinin gecikme (`e2e_latency_ms`) ve geçiş sayısı özeti:

| Deney Kümesi | Senaryo | Geçiş | Ort. (ms) | p50 (ms) | p95 (ms) | Min - Maks (ms) |
|---|---|---:|---:|---:|---:|---|
| Tamponsuz (`1216`) | `normal` | 45 | 278.1 | 270.0 | 366.4 | 204 - 877 |
| Tamponsuz (`1216`) | `surge` | 66 | 257.9 | 237.0 | 306.8 | 203 - 1009 |
| Tamponsuz (`1216`) | `lane_closure` | 95 | 232.8 | 236.0 | 272.0 | 202 - 774 |
| **Tamponsuz Toplam** | **Genel (9 koşu)** | **206** | **250.7** | **-** | **-** | **202 - 1009** |
| Tamponlu (`1221`) | `normal` | 25 | 1792.5 | 1828.0 | 2039.2 | 1524 - 2242 |
| Tamponlu (`1221`) | `surge` | 36 | 1908.8 | 1851.5 | 2477.0 | 1556 - 2579 |
| Tamponlu (`1221`) | `lane_closure` | 53 | 1886.4 | 1840.0 | 2418.0 | 1556 - 2528 |
| **Tamponlu Toplam** | **Genel (9 koşu)** | **114** | **1872.9** | **-** | **-** | **1524 - 2579** |

Kavşak bazlı tetiklenme dağılımı:

| Kavşak | Tamponsuz (`1216`) | Tamponlu (`1221`) | Tamponlu Ort. / p95 (ms) |
|---|---:|---:|---|
| `K2_D100` | 188 (%91.3) | 110 (%96.5) | 1869.9 / 2390.8 |
| `K3_SalimDervisoglu_Dogu` | 18 (%8.7) | 4 (%3.5) | 1954.8 / 2467.5 |
| `K1_SalimDervisoglu_Bati` | 0 (%0.0) | 0 (%0.0) | - |

Temel sistem gözlemleri:

- **Tampon gecikmesi matematiği:** Tamponlu motorda `e2e_latency_ms` değerinin ~250 ms düzeyinden ~1873 ms düzeyine çıkmasının ~1000 ms'si pencere kesinleşme beklemesidir: bitişi `window_seconds (30) + finalize_margin_seconds (30) = 60` saniye sonraya ulaşan pencere ilk ölçümüyle birlikte yayınlandığından koşul, pencere bitişinden en az 30 simülasyon saniyesi sonra sağlanır (`realtime-factor 30`). Kalan ~900 ms'nin Spark mikro-yığın çevrimi ve Kafka iletiminden geldiği değerlendirilmektedir (ayrıca ölçülmemiştir).
- **Gereksiz anahtarlama azalması:** Yarım pencerelerin filtrelenmesiyle toplam plan geçişi **206 → 114 (-%44,7)** düşmüş, `K3_SalimDervisoglu_Dogu` üzerindeki geçişler 18 → 4 seviyesine inmiştir.

## 5. Tepkisellik – Kararlılık Ödünleşimi ve `lane_closure` Varyansı

İki Docker deneyi birlikte incelendiğinde pencere tamponunun sistem davranışında belirgin bir **tepkisellik – kararlılık** ödünleşimi oluşturduğu görülmektedir:

- **`normal` ve `surge` senaryoları:** Pencere bitişinden sonra en az 30 simülasyon saniyelik bekleme tamponu, ani kuyruk artışlarına müdahaleyi geciktirdiği için ortalama bekleme iyileşmesi `normal` senaryosunda -%26,6 → -%15,7 ve `surge` senaryosunda -%36,2 → -%22,9 düzeyine gerilemiştir.
- **`lane_closure` senaryosu:** Şerit kapanması altındaki salınım ve tohum varyansı tampon sayesinde ciddi biçimde bastırılmıştır; bekleme standart sapması `±26.4 s` düzeyinden `±15.0 s` düzeyine inmiş, ortalama bekleme iyileşmesi **-%0,9 → -%8,4** seviyesine çıkmış ve tamamlanan yolculuk artışı **+%2,1** olmuştur.

Tohum bazlı `lane_closure` karşılaştırması:

| Seed | Tamponsuz Bekleme (`fixed` -> `adaptive`) | Tamponlu Bekleme (`fixed` -> `adaptive`) | Tamponlu Zaman Kaybı | Işınlanma (Tamponsuz -> Tamponlu) |
|---:|---|---|---|---:|
| 11 | 82.6 s -> 102.6 s (+24.2%) | 82.6 s -> 82.6 s (0.0%) | 154.4 s -> 140.1 s (-9.2%) | 8 -> **1** |
| 22 | 67.7 s -> 51.3 s (-24.3%) | 67.7 s -> 52.7 s (-22.2%) | 123.8 s -> 97.0 s (-21.7%) | 0 -> **0** |
| 33 | 71.9 s -> 66.3 s (-7.8%) | 71.9 s -> 68.3 s (-5.1%) | 136.7 s -> 119.4 s (-12.7%) | 1 -> **2** |

Eski tamponsuz motorda `seed = 11` koşusunda daralan koridorda salınıma ve 8 ışınlanmaya yol açan erken anahtarlama problemi, yeni tamponlu motorla ortadan kalkmış; yolda kalan araç sayısı da 319 → 241 seviyesine düşmüştür.

## 6. Yerel Taklit (`--batch 30`) ve Gerçek Docker Hattı Tutarlılığı

Yeni tamponlu motorun yerel Spark taklidiyle (`20261220-104857_local`, `--batch 30`) verdiği zaman kaybı iyileşmeleri (`normal` -%16, `surge` -%22, `lane_closure` -%21) ile gerçek Docker hattı (`20261221-012422_docker`: `normal` -%13,7, `surge` -%20,3, `lane_closure` -%14,1) aynı yönelimde ve birbirine yakın seyretmiştir. Aradaki küçük fark, gerçek Spark mikro-yığın zamanlamasının yerel sabit periyotlu taklide göre daha değişken olmasından kaynaklanmaktadır.
