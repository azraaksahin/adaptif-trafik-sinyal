CREATE DATABASE IF NOT EXISTS traffic;
USE traffic;

-- ClickHouse, Kafka topic'lerini doğrudan Kafka tablo motoruyla okur.
-- Her topic için: Kafka kuyruğu tablosu -> Materialized View -> MergeTree hedef tablo.

-- ===== Pencereli kavşak göstergeleri (Spark çıktısı) =====
CREATE TABLE IF NOT EXISTS junction_metrics
(
    run_id          String,
    junction_id     String,
    window_start    DateTime64(3),
    window_end      DateTime64(3),
    avg_queue       Float64,
    avg_wait        Float64,
    avg_speed       Float64,
    avg_occupancy   Float64,
    vehicle_count   UInt32,
    current_plan    String,
    max_source_ts_ms UInt64,
    spark_ts_ms     UInt64
)
ENGINE = MergeTree
ORDER BY (run_id, junction_id, window_start);

CREATE TABLE IF NOT EXISTS junction_metrics_queue AS junction_metrics
ENGINE = Kafka
SETTINGS kafka_broker_list = 'kafka:9092',
         kafka_topic_list = 'junction-metrics',
         kafka_group_name = 'clickhouse-metrics',
         kafka_format = 'JSONEachRow',
         kafka_skip_broken_messages = 10;

CREATE MATERIALIZED VIEW IF NOT EXISTS junction_metrics_mv TO junction_metrics
AS SELECT * FROM junction_metrics_queue;

-- ===== Uygulanan kontrol kararları (SUMO runner çıktısı) =====
CREATE TABLE IF NOT EXISTS signal_applied
(
    run_id          String,
    junction_id     String,
    old_plan        String,
    new_plan        String,
    level           String,
    sim_time        Float64,
    source_ts_ms    UInt64,   -- ölçümün SUMO'da üretildiği an
    decision_ts_ms  UInt64,   -- karar servisinin kararı verdiği an
    applied_ts_ms   UInt64,   -- kararın SUMO'da uygulandığı an
    e2e_latency_ms  Int64     -- applied_ts_ms - source_ts_ms
)
ENGINE = MergeTree
ORDER BY (run_id, junction_id, applied_ts_ms);

CREATE TABLE IF NOT EXISTS signal_applied_queue AS signal_applied
ENGINE = Kafka
SETTINGS kafka_broker_list = 'kafka:9092',
         kafka_topic_list = 'signal-applied',
         kafka_group_name = 'clickhouse-applied',
         kafka_format = 'JSONEachRow',
         kafka_skip_broken_messages = 10;

CREATE MATERIALIZED VIEW IF NOT EXISTS signal_applied_mv TO signal_applied
AS SELECT * FROM signal_applied_queue;

-- ===== Koşu sonu özetleri (deney karşılaştırması için) =====
CREATE TABLE IF NOT EXISTS run_summary
(
    run_id          String,
    scenario        String,
    control_mode    String,
    seed            UInt32,
    avg_wait        Float64,
    avg_travel_time Float64,
    avg_speed       Float64,
    avg_stops       Float64,
    throughput      UInt32,
    msgs_per_sec    Float64,
    finished_at     DateTime DEFAULT now()
)
ENGINE = MergeTree
ORDER BY (scenario, control_mode, seed);
