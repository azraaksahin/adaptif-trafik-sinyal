# Deney sonuçları (2026-12-21 02:06)

Backend: **docker** (realtime factor 30)
Seed'ler: 11, 22, 33. Değerler: ortalama ± standart sapma. Bekleme, zaman kaybı ve duruş, simülasyon sonunda yolda kalan araçları da kapsar.

## normal

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 61.7 ± 5.6 | 53.3 ± 4.2 | -13.7% (iyi) |
| Ort. bekleme (s) | 31.7 ± 3.7 | 26.7 ± 4.1 | -15.7% (iyi) |
| Ort. duruş | 1.4 ± 0.2 | 1.1 ± 0.1 | -24.2% (iyi) |
| Biten yolculuk | 2247.3 ± 3.2 | 2238.0 ± 24.0 | -0.4% (kötü) |
| Sonda yolda kalan | 151.0 ± 28.2 | 160.3 ± 29.7 | +6.2% (kötü) |
| Işınlanma | 0.0 ± 0.0 | 1.7 ± 2.1 |  |
| Plan değişikliği | 0.0 ± 0.0 | 8.3 ± 2.5 |  |

## surge

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 84.0 ± 20.3 | 67.0 ± 9.7 | -20.3% (iyi) |
| Ort. bekleme (s) | 43.5 ± 11.9 | 33.5 ± 7.1 | -22.9% (iyi) |
| Ort. duruş | 2.1 ± 0.8 | 1.4 ± 0.2 | -33.0% (iyi) |
| Biten yolculuk | 2437.3 ± 26.6 | 2463.3 ± 6.7 | +1.1% (iyi) |
| Sonda yolda kalan | 166.7 ± 33.3 | 140.7 ± 15.8 | -15.6% (iyi) |
| Işınlanma | 2.7 ± 3.8 | 3.0 ± 2.0 | +12.5% (kötü) |
| Plan değişikliği | 0.0 ± 0.0 | 12.0 ± 7.2 |  |

## lane_closure

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 138.3 ± 15.3 | 118.8 ± 21.6 | -14.1% (iyi) |
| Ort. bekleme (s) | 74.1 ± 7.7 | 67.9 ± 15.0 | -8.4% (iyi) |
| Ort. duruş | 4.3 ± 0.8 | 2.9 ± 0.6 | -32.1% (iyi) |
| Biten yolculuk | 2165.7 ± 13.5 | 2210.7 ± 23.2 | +2.1% (iyi) |
| Sonda yolda kalan | 232.7 ± 36.9 | 187.7 ± 46.2 | -19.3% (iyi) |
| Işınlanma | 0.0 ± 0.0 | 1.0 ± 1.0 |  |
| Plan değişikliği | 0.0 ± 0.0 | 17.7 ± 2.9 |  |
