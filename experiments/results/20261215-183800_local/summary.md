# Deney sonuçları (2026-12-15 18:42)

Backend: **local** (komut gecikmesi 10 sim. s, Spark yerine yerel pencere hesabı)
Seed'ler: 11, 22, 33. Değerler: ortalama ± standart sapma. Bekleme, zaman kaybı ve duruş, simülasyon sonunda yolda kalan araçları da kapsar.

## normal

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 61.7 ± 5.6 | 49.9 ± 1.2 | -19.2% (iyi) |
| Ort. bekleme (s) | 31.7 ± 3.7 | 23.5 ± 0.6 | -26.0% (iyi) |
| Ort. duruş | 1.4 ± 0.2 | 1.0 ± 0.0 | -27.5% (iyi) |
| Biten yolculuk | 2247.3 ± 3.2 | 2261.3 ± 17.5 | +0.6% (iyi) |
| Sonda yolda kalan | 151.0 ± 28.2 | 137.0 ± 9.8 | -9.3% (iyi) |
| Işınlanma | 0.0 ± 0.0 | 0.0 ± 0.0 |  |
| Plan değişikliği | 0.0 ± 0.0 | 10.3 ± 2.1 |  |

## surge

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 84.0 ± 20.3 | 60.6 ± 1.5 | -27.8% (iyi) |
| Ort. bekleme (s) | 43.5 ± 11.9 | 28.6 ± 1.4 | -34.1% (iyi) |
| Ort. duruş | 2.1 ± 0.8 | 1.3 ± 0.0 | -38.3% (iyi) |
| Biten yolculuk | 2437.3 ± 26.6 | 2465.0 ± 7.5 | +1.1% (iyi) |
| Sonda yolda kalan | 166.7 ± 33.3 | 139.0 ± 18.4 | -16.6% (iyi) |
| Işınlanma | 2.7 ± 3.8 | 0.3 ± 0.6 | -87.5% (iyi) |
| Plan değişikliği | 0.0 ± 0.0 | 13.0 ± 7.9 |  |

## lane_closure

| Metrik | fixed | adaptive | Adaptif farkı |
|---|---|---|---|
| Ort. zaman kaybı (s) | 138.3 ± 15.3 | 103.8 ± 16.8 | -24.9% (iyi) |
| Ort. bekleme (s) | 74.1 ± 7.7 | 56.6 ± 9.7 | -23.6% (iyi) |
| Ort. duruş | 4.3 ± 0.8 | 2.5 ± 0.6 | -41.6% (iyi) |
| Biten yolculuk | 2165.7 ± 13.5 | 2239.0 ± 26.5 | +3.4% (iyi) |
| Sonda yolda kalan | 232.7 ± 36.9 | 159.3 ± 51.2 | -31.5% (iyi) |
| Işınlanma | 0.0 ± 0.0 | 0.0 ± 0.0 |  |
| Plan değişikliği | 0.0 ± 0.0 | 18.7 ± 4.5 |  |
