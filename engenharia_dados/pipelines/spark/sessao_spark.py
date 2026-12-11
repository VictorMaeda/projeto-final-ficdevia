# Fabrica de SparkSession configurada com Delta Lake e Silo (S3A)
from typing import Any

from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados


def criar_sessao_spark(
    app_name: str,
    *,
    master: str | None = None,
    config: ConfiguracaoDados | None = None,
) -> Any:
    """Inicializa SparkSession com Delta Lake e S3A para o Silo."""
    from delta import configure_spark_with_delta_pip
    from pyspark.sql import SparkSession

    cfg = config or carregar_configuracao_dados()
    extra_packages = [
        "org.apache.hadoop:hadoop-aws:3.3.4",
        "com.amazonaws:aws-java-sdk-bundle:1.12.262",
    ]

    builder = (
        SparkSession.builder.appName(app_name)
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
        .config("spark.hadoop.fs.s3a.endpoint", cfg.silo_endpoint)
        .config("spark.hadoop.fs.s3a.access.key", cfg.silo_access_key)
        .config("spark.hadoop.fs.s3a.secret.key", cfg.silo_secret_key.get_secret_value())
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
        .config(
            "spark.hadoop.fs.s3a.aws.credentials.provider",
            "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider",
        )
    )
    if master:
        builder = builder.master(master)

    return configure_spark_with_delta_pip(builder, extra_packages=extra_packages).getOrCreate()
