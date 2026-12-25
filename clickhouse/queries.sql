-- Adaptif Trafik Sinyal Kontrol Sistemi - ClickHouse Analiz Sorgulari
-- Veritabani: traffic
-- Ornek calistirma:
--   docker exec -i clickhouse clickhouse-client --user traffic --password traffic --database traffic --multiquery < clickhouse/queries.sql

-- 1. Tablo satir sayilari (veri akisi dogrulama)
SELECT 'junction_metrics' AS tablo, count() AS satir_sayisi FROM junction_metrics
UNION ALL
SELECT 'signal_applied' AS tablo, count() AS satir_sayisi FROM signal_applied
UNION ALL
SELECT 'run_summary' AS tablo, count() AS satir_sayisi FROM run_summary
FORMAT PrettyCompact;

-- 2. Senaryo bazli uctan uca karar gecikmesi (tamponsuz 1216 vs tamponlu 1221 Docker deneyleri)
SELECT
    s.deney_kumesi,
    s.scenario AS senaryo,
    uniqExact(s.run_id) AS kosu,
    count() AS plan_gecisi,
    round(avg(a.e2e_latency_ms), 1) AS ort_ms,
    round(quantile(0.5)(a.e2e_latency_ms), 1) AS p50_ms,
    round(quantile(0.95)(a.e2e_latency_ms), 1) AS p95_ms,
    min(a.e2e_latency_ms) AS min_ms,
    max(a.e2e_latency_ms) AS maks_ms
FROM signal_applied AS a
INNER JOIN (
    SELECT DISTINCT
        run_id,
        scenario,
        if(run_id LIKE '%20261221-012422', 'tamponlu_20261221', 'tamponsuz_20261216') AS deney_kumesi
    FROM run_summary
    WHERE run_id LIKE '%20261216-173922' OR run_id LIKE '%20261221-012422'
) AS s ON a.run_id = s.run_id
GROUP BY s.deney_kumesi, s.scenario
ORDER BY s.deney_kumesi, s.scenario
FORMAT PrettyCompact;

-- 3. Kavsak bazli plan gecis dagilimi ve gecikme ozeti
SELECT
    if(run_id LIKE '%20261221-012422', 'tamponlu_20261221', 'tamponsuz_20261216') AS deney_kumesi,
    multiIf(
        junction_id = 'GS_cluster_1690962129_2373663215_2373663216_968511708', 'K1_SalimDervisoglu_Bati',
        junction_id = 'GS_cluster_1295374356_2042981016_968511734', 'K2_D100',
        junction_id = 'GS_cluster_11599236585_11599236586_2247600934_9650156336', 'K3_SalimDervisoglu_Dogu',
        junction_id
    ) AS kavsak,
    count() AS toplam_gecis,
    round(avg(e2e_latency_ms), 1) AS ort_gecikme_ms,
    round(quantile(0.95)(e2e_latency_ms), 1) AS p95_ms
FROM signal_applied
WHERE run_id LIKE '%20261216-173922' OR run_id LIKE '%20261221-012422'
GROUP BY deney_kumesi, kavsak
ORDER BY deney_kumesi, toplam_gecis DESC
FORMAT PrettyCompact;

-- 4. Senaryo ve kontrol moduna gore trafik metrikleri ve mesaj hizi ozeti
SELECT
    if(run_id LIKE '%20261221-012422', 'tamponlu_20261221', 'tamponsuz_20261216') AS deney_kumesi,
    scenario AS senaryo,
    control_mode AS mod,
    count() AS kosu,
    round(avg(avg_wait), 2) AS ort_bekleme_s,
    round(avg(avg_travel_time), 2) AS ort_seyahat_s,
    round(avg(avg_speed), 2) AS ort_hiz,
    round(avg(avg_stops), 2) AS ort_durus,
    round(avg(throughput), 1) AS ort_biten_yolculuk,
    round(avg(msgs_per_sec), 1) AS ort_mesaj_sn
FROM run_summary
WHERE run_id LIKE '%20261216-173922' OR run_id LIKE '%20261221-012422'
GROUP BY deney_kumesi, scenario, control_mode
ORDER BY deney_kumesi, scenario, control_mode
FORMAT PrettyCompact;

-- 5. Yuksek gecikmeli uc deger plan gecisleri (tamponsuz >= 500 ms, tamponlu >= 2300 ms)
SELECT
    if(run_id LIKE '%20261221-012422', 'tamponlu_20261221', 'tamponsuz_20261216') AS deney_kumesi,
    run_id,
    junction_id,
    e2e_latency_ms
FROM signal_applied
WHERE (run_id LIKE '%20261216-173922' AND e2e_latency_ms >= 500)
   OR (run_id LIKE '%20261221-012422' AND e2e_latency_ms >= 2300)
ORDER BY deney_kumesi, e2e_latency_ms DESC
FORMAT PrettyCompact;

-- 6. Senaryo ve kontrol moduna gore ortalama kuyruk uzunlugu (tekillestirilmis avg_queue)
SELECT
    s.deney_kumesi,
    s.scenario AS senaryo,
    s.control_mode AS mod,
    count() AS kosu,
    round(avg(w.kosu_ort_kuyruk), 2) AS ort_kuyruk,
    round(stddevSamp(w.kosu_ort_kuyruk), 2) AS ss,
    round(avg(w.kosu_maks_kuyruk), 2) AS ort_maks_kuyruk
FROM (
    SELECT
        run_id,
        avg(pencere_kuyruk) AS kosu_ort_kuyruk,
        max(pencere_kuyruk) AS kosu_maks_kuyruk
    FROM (
        SELECT
            run_id,
            junction_id,
            window_end,
            argMax(avg_queue, spark_ts_ms) AS pencere_kuyruk
        FROM junction_metrics
        WHERE run_id LIKE '%20261216-173922' OR run_id LIKE '%20261221-012422'
        GROUP BY run_id, junction_id, window_end
    )
    GROUP BY run_id
) AS w
INNER JOIN (
    SELECT DISTINCT
        run_id,
        scenario,
        control_mode,
        if(run_id LIKE '%20261221-012422', 'tamponlu_20261221', 'tamponsuz_20261216') AS deney_kumesi
    FROM run_summary
    WHERE run_id LIKE '%20261216-173922' OR run_id LIKE '%20261221-012422'
) AS s ON w.run_id = s.run_id
GROUP BY s.deney_kumesi, s.scenario, s.control_mode
ORDER BY s.deney_kumesi, s.scenario, s.control_mode
FORMAT PrettyCompact;
