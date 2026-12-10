FROM apache/spark:3.5.1-scala2.12-java11-python3-ubuntu

USER root

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --no-cache-dir \
    pyspark==3.5.1 \
    delta-spark==3.2.0 \
    "psycopg[binary]>=3.2.0" \
    sqlalchemy>=2.0.36 \
    pydantic>=2.10.0 \
    pydantic-settings>=2.7.0 \
    boto3>=1.35.0 \
    httpx>=0.28.0

# Baixa dependencias Maven essenciais (Delta Lake, S3A/Hadoop-AWS, Postgres JDBC, OpenLineage)
RUN curl -fsSL -o /opt/spark/jars/postgresql-42.7.4.jar \
    https://repo1.maven.org/maven2/org/postgresql/postgresql/42.7.4/postgresql-42.7.4.jar

COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf

WORKDIR /app
USER spark
