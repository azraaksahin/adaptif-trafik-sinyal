# Deney sonuçları (2026-12-20 10:54)

Backend: **local** (Spark yerine yerel pencere hesabı: mikro-yığın 30 sim. s, komut gecikmesi 10 sim. s)
Seed'ler: 11, 22, 33. Değerler: ortalama ± standart sapma. Bekleme, zaman kaybı ve duruş, simülasyon sonunda yolda kalan araçları da kapsar.

## normal

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 61.7 ± 5.6 | 51.7 ± 0.5 | -16.2% (iyi) |
| Ort. bekleme (s) | 31.7 ± 3.7 | 24.8 ± 0.3 | -21.8% (iyi) |
| Ort. duruş | 1.4 ± 0.2 | 1.1 ± 0.0 | -23.8% (iyi) |
| Biten yolculuk | 2247.3 ± 3.2 | 2261.3 ± 19.6 | +0.6% (iyi) |
| Sonda yolda kalan | 151.0 ± 28.2 | 137.0 ± 8.7 | -9.3% (iyi) |
| Işınlanma | 0.0 ± 0.0 | 0.0 ± 0.0 |  |
| Plan değişikliği | 0.0 ± 0.0 | 10.0 ± 2.0 |  |

## surge

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 84.0 ± 20.3 | 65.6 ± 4.8 | -21.9% (iyi) |
| Ort. bekleme (s) | 43.5 ± 11.9 | 31.7 ± 3.3 | -27.2% (iyi) |
| Ort. duruş | 2.1 ± 0.8 | 1.4 ± 0.1 | -31.3% (iyi) |
| Biten yolculuk | 2437.3 ± 26.6 | 2461.0 ± 9.0 | +1.0% (iyi) |
| Sonda yolda kalan | 166.7 ± 33.3 | 143.0 ± 14.1 | -14.2% (iyi) |
| Işınlanma | 2.7 ± 3.8 | 1.3 ± 1.5 | -50.0% (iyi) |
| Plan değişikliği | 0.0 ± 0.0 | 11.3 ± 6.0 |  |

## lane_closure

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 138.3 ± 15.3 | 109.6 ± 20.7 | -20.8% (iyi) |
| Ort. bekleme (s) | 74.1 ± 7.7 | 59.1 ± 12.6 | -20.2% (iyi) |
| Ort. duruş | 4.3 ± 0.8 | 2.9 ± 0.7 | -32.2% (iyi) |
| Biten yolculuk | 2165.7 ± 13.5 | 2221.7 ± 21.5 | +2.6% (iyi) |
| Sonda yolda kalan | 232.7 ± 36.9 | 176.7 ± 43.6 | -24.1% (iyi) |
| Işınlanma | 0.0 ± 0.0 | 0.3 ± 0.6 |  |
| Plan değişikliği | 0.0 ± 0.0 | 16.7 ± 2.1 |  |
