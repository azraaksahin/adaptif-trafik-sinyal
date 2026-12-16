# Deney sonuçları (2026-12-16 18:18)

Backend: **docker** (realtime factor 30)
Seed'ler: 11, 22, 33. Değerler: ortalama ± standart sapma. Bekleme, zaman kaybı ve duruş, simülasyon sonunda yolda kalan araçları da kapsar.

## normal

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 61.7 ± 5.6 | 49.7 ± 0.4 | -19.4% (iyi) |
| Ort. bekleme (s) | 31.7 ± 3.7 | 23.3 ± 0.6 | -26.6% (iyi) |
| Ort. duruş | 1.4 ± 0.2 | 1.0 ± 0.0 | -28.5% (iyi) |
| Biten yolculuk | 2247.3 ± 3.2 | 2258.7 ± 12.1 | +0.5% (iyi) |
| Sonda yolda kalan | 151.0 ± 28.2 | 139.7 ± 16.9 | -7.5% (iyi) |
| Işınlanma | 0.0 ± 0.0 | 0.0 ± 0.0 |  |
| Plan değişikliği | 0.0 ± 0.0 | 15.0 ± 8.2 |  |

## surge

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 84.0 ± 20.3 | 58.9 ± 4.5 | -29.8% (iyi) |
| Ort. bekleme (s) | 43.5 ± 11.9 | 27.7 ± 3.5 | -36.2% (iyi) |
| Ort. duruş | 2.1 ± 0.8 | 1.2 ± 0.1 | -41.7% (iyi) |
| Biten yolculuk | 2437.3 ± 26.6 | 2463.0 ± 4.4 | +1.1% (iyi) |
| Sonda yolda kalan | 166.7 ± 33.3 | 141.0 ± 13.5 | -15.4% (iyi) |
| Işınlanma | 2.7 ± 3.8 | 0.3 ± 0.6 | -87.5% (iyi) |
| Plan değişikliği | 0.0 ± 0.0 | 22.0 ± 11.1 |  |

## lane_closure

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 138.3 ± 15.3 | 120.3 ± 35.6 | -13.0% (iyi) |
| Ort. bekleme (s) | 74.1 ± 7.7 | 73.4 ± 26.4 | -0.9% (iyi) |
| Ort. duruş | 4.3 ± 0.8 | 2.6 ± 0.8 | -40.0% (iyi) |
| Biten yolculuk | 2165.7 ± 13.5 | 2192.0 ± 76.0 | +1.2% (iyi) |
| Sonda yolda kalan | 232.7 ± 36.9 | 206.3 ± 98.2 | -11.3% (iyi) |
| Işınlanma | 0.0 ± 0.0 | 3.0 ± 4.4 |  |
| Plan değişikliği | 0.0 ± 0.0 | 31.7 ± 4.7 |  |
