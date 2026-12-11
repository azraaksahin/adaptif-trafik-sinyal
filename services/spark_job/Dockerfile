FROM apache/spark:3.5.3-scala2.12-java17-python3-ubuntu
USER root
RUN pip install --no-cache-dir PyYAML==6.0.2
WORKDIR /app
COPY . .
USER spark
ENV SPARK_KAFKA_PKG=org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.3
CMD ["sh", "-c", "/opt/spark/bin/spark-submit --master local[*] --conf spark.jars.ivy=/tmp/.ivy2 --packages $SPARK_KAFKA_PKG /app/stream.py"]
