# Fabrica de SparkSession configurada com Delta Lake, Silo (S3A) e OpenLineage -> OpenMetadata
from typing import Any

from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados


def criar_sessao_spark(
    app_name: str,
    *,
    master: str | None = None,
    config: ConfiguracaoDados | None = None,
) -> Any:
    """Inicializa SparkSession com Delta Lake, S3A para Silo e OpenLineage opcional."""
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

    if cfg.openmetadata_jwt_token is not None and cfg.openmetadata_jwt_token.get_secret_value().strip():
        extra_packages.append("io.openlineage:openlineage-spark_2.12:1.24.2")
        base_om = cfg.openmetadata_api_url.removesuffix("/api/v1")
        builder = (
            builder.config(
                "spark.extraListeners",
                "io.openlineage.spark.agent.OpenLineageSparkListener",
            )
            .config("spark.openlineage.transport.type", "http")
            .config("spark.openlineage.transport.url", base_om)
            .config("spark.openlineage.transport.endpoint", "/api/v1/openlineage/lineage")
            .config("spark.openlineage.transport.auth.type", "api_key")
            .config(
                "spark.openlineage.transport.auth.apiKey",
                cfg.openmetadata_jwt_token.get_secret_value(),
            )
            .config("spark.openlineage.namespace", "seduc_mt_spark")
        )

    return configure_spark_with_delta_pip(builder, extra_packages=extra_packages).getOrCreate()
