"""Spark Structured Streaming işi.

Girdi : 'traffic-raw'
Çıktı : 'junction-metrics' (ClickHouse bu topic'i kendisi okur)

Her kavşak için kayan pencerede (config.yaml -> spark):
  avg_queue, avg_wait, avg_speed, avg_occupancy, vehicle_count, current_plan
  max_source_ts_ms (gecikme ölçümü için), spark_ts_ms

Olay zamanı: simülasyon zamanı (sim_time) -> timestamp'e çevrilir,
böylece simülasyon hızından bağımsız pencereler oluşur.
"""

# TODO (Kişi B): readStream(kafka) -> from_json -> window/groupBy -> writeStream(kafka)


import os
import pathlib
import yaml
from pyspark.sql import SparkSession, functions as F, types as T


def load_config():
    cfg_path = pathlib.Path(os.environ.get("CONFIG_PATH", "/config/config.yaml"))
    return yaml.safe_load(cfg_path.read_text(encoding="utf-8"))


def main() -> None:
    cfg = load_config()
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP", cfg["kafka"]["bootstrap_servers"])
    raw_topic = cfg["kafka"]["topics"]["raw"]
    metrics_topic = cfg["kafka"]["topics"]["metrics"]

    spark_cfg = cfg["spark"]
    window_sec = int(spark_cfg["window_seconds"])
    slide_sec = int(spark_cfg["slide_seconds"])
    watermark_sec = int(spark_cfg["watermark_seconds"])

    spark = (
        SparkSession.builder.appName("traffic-streaming")
        .config("spark.sql.shuffle.partitions", "3")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    raw_schema = T.StructType([
        T.StructField("run_id", T.StringType()),
        T.StructField("junction_id", T.StringType()),
        T.StructField("junction_name", T.StringType()),
        T.StructField("sim_time", T.DoubleType()),
        T.StructField("source_ts_ms", T.LongType()),
        T.StructField("queue_len", T.IntegerType()),
        T.StructField("queue_main", T.IntegerType()),
        T.StructField("queue_side", T.IntegerType()),
        T.StructField("mean_wait", T.DoubleType()),
        T.StructField("mean_speed", T.DoubleType()),
        T.StructField("occupancy", T.DoubleType()),
        T.StructField("vehicle_count", T.IntegerType()),
        T.StructField("current_plan", T.StringType()),
    ])

    raw_df = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", bootstrap)
        .option("subscribe", raw_topic)
        .option("startingOffsets", "earliest")
        .load()
    )

    parsed = (
        raw_df.select(F.from_json(F.col("value").cast("string"), raw_schema).alias("d"))
        .select("d.*")
        .filter(F.col("run_id").isNotNull() & F.col("sim_time").isNotNull())
        .withColumn("event_time", F.timestamp_seconds(F.col("sim_time")))
    )

    agg = (
        parsed.groupBy(
            F.col("run_id"),
            F.col("junction_id"),
            F.window(F.col("event_time"), f"{window_sec} seconds", f"{slide_sec} seconds").alias("w"),
        )
        .agg(
            F.avg("queue_len").alias("avg_queue"),
            F.avg("queue_main").alias("avg_queue_main"),
            F.avg("queue_side").alias("avg_queue_side"),
            F.avg("mean_wait").alias("avg_wait"),
            F.avg("mean_speed").alias("avg_speed"),
            F.avg("occupancy").alias("avg_occupancy"),
            F.round(F.avg("vehicle_count")).cast("int").alias("vehicle_count"),
            F.last("current_plan", ignorenulls=True).alias("current_plan"),
            F.max("source_ts_ms").alias("max_source_ts_ms"),
        )
        .select(
            F.col("run_id"),
            F.col("junction_id"),
            F.date_format(F.col("w.start"), "yyyy-MM-dd HH:mm:ss.SSS").alias("window_start"),
            F.date_format(F.col("w.end"), "yyyy-MM-dd HH:mm:ss.SSS").alias("window_end"),
            F.col("w.end").cast("double").alias("sim_time"),
            F.round(F.col("avg_queue"), 3).alias("avg_queue"),
            F.round(F.col("avg_queue_main"), 3).alias("avg_queue_main"),
            F.round(F.col("avg_queue_side"), 3).alias("avg_queue_side"),
            F.round(F.col("avg_wait"), 3).alias("avg_wait"),
            F.round(F.col("avg_speed"), 3).alias("avg_speed"),
            F.round(F.col("avg_occupancy"), 3).alias("avg_occupancy"),
            F.col("vehicle_count"),
            F.coalesce(F.col("current_plan"), F.lit("fixed")).alias("current_plan"),
            F.col("max_source_ts_ms"),
            (F.unix_timestamp(F.current_timestamp()) * 1000).cast("long").alias("spark_ts_ms"),
        )
    )

    out_df = agg.select(
        F.col("junction_id").cast("string").alias("key"),
        F.to_json(F.struct(*agg.columns)).alias("value"),
    )

    query = (
        out_df.writeStream.format("kafka")
        .option("kafka.bootstrap.servers", bootstrap)
        .option("topic", metrics_topic)
        .option("checkpointLocation", "/tmp/spark-checkpoint")
        .outputMode("update")
        .start()
    )

    query.awaitTermination()


if __name__ == "__main__":
    main()
