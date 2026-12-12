FROM apache/spark:3.5.1-scala2.12-java11-python3-ubuntu AS spark_base

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SPARK_HOME=/opt/spark \
    PYSPARK_PYTHON=python3 \
    PYSPARK_DRIVER_PYTHON=python3 \
    PATH="/opt/spark/bin:/opt/spark/sbin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
    openjdk-17-jre-headless \
    curl \
    procps \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=spark_base /opt/spark /opt/spark

RUN pip install --no-cache-dir \
    pyspark==3.5.1 \
    delta-spark==3.2.0 \
    "psycopg[binary]>=3.2.0" \
    sqlalchemy>=2.0.36 \
    pydantic>=2.10.0 \
    pydantic-settings>=2.7.0 \
    boto3>=1.35.0 \
    httpx>=0.28.0

# Baixa driver JDBC Postgres e pre-aquece cache Ivy (Delta Lake + Hadoop-AWS/S3A)
RUN curl -fsSL -o /opt/spark/jars/postgresql-42.7.4.jar \
    https://repo1.maven.org/maven2/org/postgresql/postgresql/42.7.4/postgresql-42.7.4.jar && \
    mkdir -p /root/.ivy2 && \
    python -c "from delta import configure_spark_with_delta_pip; from pyspark.sql import SparkSession; b = SparkSession.builder.master('local[1]').appName('warmup').config('spark.sql.extensions', 'io.delta.sql.DeltaSparkSessionExtension').config('spark.sql.catalog.spark_catalog', 'org.apache.spark.sql.delta.catalog.DeltaCatalog'); configure_spark_with_delta_pip(b, extra_packages=['org.apache.hadoop:hadoop-aws:3.3.4', 'com.amazonaws:aws-java-sdk-bundle:1.12.262']).getOrCreate().stop()"

COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf

WORKDIR /app
