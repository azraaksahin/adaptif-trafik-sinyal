# Deneysel Performans ve Gecikme Analizi

Bu doküman, `20261216-173922_docker` deney kümesindeki 18 uçtan uca Docker koşusunun trafik performansını, akış gecikmesi dağılımını ve senaryo bazlı davranış farklarını değerlendirir.

## 1. Deney Düzeni

- **Kapsam:** 3 senaryo (`normal`, `surge`, `lane_closure`) x 2 kontrol modu (`fixed`, `adaptive`) x 3 rastgele tohum (`seed = 11, 22, 33`) = **18 koşu**.
- **Simülasyon süresi ve hızı:** Her koşu 3600 simülasyon saniyesi boyunca `realtime-factor 30` ile yürütülmüştür (~121 saniye duvar saati).
- **Mesaj akışı:** Koşu başına yaklaşık 10.800-10.837 mesaj (~89,3 mesaj/sn) Kafka üzerinden işlenmiş, tüm koşularda yoksayılan komut sayısı (`ignored_commands`) **0** olarak ölçülmüştür.

## 2. Trafik Performansı (Sabit Zamanlı vs. Adaptif)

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

Karşılaştırma grafikleri `experiments/results/20261216-173922_docker/plots/` altında üretilmiştir (`wait_comparison.png`, `timeloss_comparison.png`, `stops_comparison.png`, `throughput_comparison.png`).

## 3. Uçtan Uca Gecikme ve Kavşak Dağılımı

ClickHouse `signal_applied` tablosundan elde edilen 206 plan geçişinin senaryo bazlı uçtan uca gecikme (`e2e_latency_ms`) özeti:

| Senaryo | Koşu | Plan Geçişi | Ort. (ms) | p50 (ms) | p95 (ms) | Min - Maks (ms) |
|---|---:|---:|---:|---:|---:|---|
| `normal` | 3 | 45 | 278.1 | 270.0 | 366.4 | 204 - 877 |
| `surge` | 3 | 66 | 257.9 | 237.0 | 306.8 | 203 - 1009 |
| `lane_closure` | 3 | 95 | 232.8 | 236.0 | 272.0 | 202 - 774 |
| **Genel** | **9** | **206** | **250.7** | **-** | **-** | **202 - 1009** |

Kavşak bazlı tetiklenme dağılımı:

| Kavşak | Toplam Geçiş | Pay | Ort. Gecikme (ms) | p95 (ms) |
|---|---:|---:|---:|---:|
| `K2_D100` | 188 | 91.3% | 252.2 | 307.0 |
| `K3_SalimDervisoglu_Dogu` | 18 | 8.7% | 235.7 | 271.6 |
| `K1_SalimDervisoglu_Bati` | 0 | 0.0% | - | - |

Temel sistem gözlemleri:

- **İlk komut ısınması:** Üç senaryodaki en yüksek gecikmeler (`877 ms`, `1009 ms`, `774 ms`) yalnızca ilgili senaryonun ilk adaptif geçişinde gözlenmiş, sonraki geçişler ağırlıklı olarak `202-374 ms` bandında dengelenmiştir.
- **33 ms adımlanma:** Medyan değerlerin `236-270 ms` aralığında ~33 ms katlarına yakın kümelenmesi, `realtime-factor 30` hızında 1 simülasyon saniyesinin yaklaşık `33.3 ms` duvar saatine karşılık gelmesiyle uyumludur.
- **Darboğaz yoğunlaşması:** Tüm plan değişikliklerinin %91,3'ü `K2_D100` kavşağında gerçekleşmiş, `K3_SalimDervisoglu_Dogu` yalnızca `surge` talebinde eşiği aşmıştır.

## 4. Şerit Kapanması (`lane_closure`) Varyans Değerlendirmesi

`lane_closure` senaryosunda ortalama duruş sayısı %40,0 ve zaman kaybı %13,0 azalmasına karşın ortalama bekleme süresindeki standart sapma yükselmiştir (`±26.4 s`). Tohum bazlı dağılım farkın nedenini açıkça göstermektedir:

| Seed | Bekleme (`fixed` -> `adaptive`) | Zaman Kaybı (`fixed` -> `adaptive`) | Yolda Kalan | Işınlanma |
|---:|---|---|---:|---:|
| 11 | 82.6 s -> 102.6 s (+24.2%) | 154.4 s -> 160.1 s (+3.7%) | 275 -> 319 | 0 -> 8 |
| 22 | 67.7 s -> 51.3 s (-24.3%) | 123.8 s -> 91.6 s (-26.0%) | 216 -> 139 | 0 -> 0 |
| 33 | 71.9 s -> 66.3 s (-7.8%) | 136.7 s -> 109.3 s (-20.1%) | 207 -> 161 | 0 -> 1 |

`seed = 22` ve `seed = 33` koşularında adaptif kontrol hem bekleme süresini hem de yolda kalan araç sayısını belirgin biçimde iyileştirmiştir. `seed = 11` koşusunda ise daralan ana koridorun üzerinde `K2_D100` kavşağında art arda `side_priority` ve `main_priority` geçişleri yaşanması kuyruk birikimini geçici olarak artırmış ve 8 ışınlanmaya yol açmıştır. Bu durum, fiziksel kapasite daralması (şerit kapanması) altında eşik tabanlı kuralın tek başına yön dengesini korumakta zorlanabileceğini göstermektedir.

## 5. Yerel Ön Doğrulama ve Gerçek Docker Hattı Karşılaştırması

Yerel pencere hesabıyla yapılan ön doğrulama (`20261215-183800_local`, sabit 10 sim. s gecikme) ile gerçek Kafka + Spark + ClickHouse Docker hattı (`20261216-173922_docker`) karşılaştırıldığında:

- `normal` senaryosunda bekleme süresi iyileşmesi yerel (-%26,0) ve Docker (-%26,6) ortamlarında neredeyse özdeş kalmıştır.
- `surge` senaryosunda gerçek akış hattı daha hızlı tepki süresi sayesinde beklemeyi -%36,2 azaltarak yerel ön testin (-%34,1) de üzerine çıkmıştır.
- `lane_closure` senaryosunda gerçek zamanlı akış gecikmesi ve pencere zamanlamasındaki farklar `seed = 11` üzerinde salınım yaratarak toplam bekleme iyileşmesini yerel teste (-%23,6) kıyasla sınırlamıştır.
