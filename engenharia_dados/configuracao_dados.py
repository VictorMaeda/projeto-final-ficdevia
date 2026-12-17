# Configuracoes centralizadas da camada de Engenharia de Dados
from functools import lru_cache
from ipaddress import ip_address

from sqlalchemy.engine import make_url
from pydantic import Field, HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfiguracaoDados(BaseSettings):
    """Carrega configuracoes de banco, Silo, OpenAI e limites de pipeline."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
        hide_input_in_errors=True,
    )

    ambiente: str = Field(default="desenvolvimento", alias="AMBIENTE")

    # PostgreSQL
    url_banco: str = Field(default="sqlite:///./seduc_dev.db", alias="DATABASE_URL", repr=False)
    exibir_sql: bool = Field(default=False, alias="EXIBIR_SQL")

    # Silo (pgsty/silo - S3 compativel)
    silo_endpoint: str = Field(default="http://localhost:9000", alias="SILO_ENDPOINT")
    silo_access_key: str = Field(default="seduc_silo_admin", alias="SILO_ACCESS_KEY")
    silo_secret_key: SecretStr = Field(
        default=SecretStr("seduc_silo_dev_secret"), alias="SILO_SECRET_KEY"
    )
    silo_region: str = Field(default="us-east-1", alias="SILO_REGION")
    bucket_landing: str = Field(default="landing", alias="SILO_BUCKET_LANDING")
    bucket_bronze: str = Field(default="bronze", alias="SILO_BUCKET_BRONZE")
    bucket_silver: str = Field(default="silver", alias="SILO_BUCKET_SILVER")
    bucket_anexos: str = Field(default="anexos", alias="SILO_BUCKET_ANEXOS")
    bucket_quarentena: str = Field(default="quarentena", alias="SILO_BUCKET_QUARENTENA")

    # OpenAI (opcional, via ambiente; nunca hardcoded)
    openai_api_key: SecretStr | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_audio_model: str = Field(default="whisper-1", alias="OPENAI_AUDIO_MODEL")
    openai_vision_model: str = Field(default="gpt-4o-mini", alias="OPENAI_VISION_MODEL")
    openai_extraction_model: str = Field(default="gpt-4o-mini", alias="OPENAI_EXTRACTION_MODEL")
    openai_embedding_model: str = Field(
        default="text-embedding-3-small", alias="OPENAI_EMBEDDING_MODEL"
    )
    openai_embedding_dimensions: int = Field(
        default=1536, ge=1, alias="OPENAI_EMBEDDING_DIMENSIONS"
    )

    # Extracao e limites operacionais (RF02 / RF03 / RF12)
    extraction_audio_provider: str = Field(default="auto", alias="EXTRACTION_AUDIO_PROVIDER")
    extraction_ocr_provider: str = Field(default="auto", alias="EXTRACTION_OCR_PROVIDER")
    extraction_max_file_mb: int = Field(default=50, ge=1, alias="EXTRACTION_MAX_FILE_MB")
    extraction_ocr_min_chars_per_page: int = Field(
        default=40, ge=0, alias="EXTRACTION_OCR_MIN_CHARS_PER_PAGE"
    )
    pipeline_http_timeout_seconds: int = Field(
        default=30, ge=1, alias="PIPELINE_HTTP_TIMEOUT_SECONDS"
    )
    pipeline_max_retries: int = Field(default=3, ge=1, alias="PIPELINE_MAX_RETRIES")

    @model_validator(mode="after")
    def validar_ambiente_producao(self) -> "ConfiguracaoDados":
        """Impede que defaults locais sejam usados acidentalmente em produção."""
        if self.ambiente.strip().lower() not in {"producao", "production", "prod"}:
            return self
        if not self.url_banco.startswith(("postgresql://", "postgresql+")):
            raise ValueError("AMBIENTE=producao exige DATABASE_URL PostgreSQL")
        if make_url(self.url_banco).password in {"seduc_dev_password", "secret"}:
            raise ValueError("DATABASE_URL usa uma senha de desenvolvimento.")
        try:
            endpoint = HttpUrl(self.silo_endpoint)
        except ValueError as exc:
            raise ValueError("AMBIENTE=producao exige um SILO_ENDPOINT HTTPS válido") from exc
        host = (endpoint.host or "").strip("[]").rstrip(".")
        try:
            local = ip_address(host).is_loopback
        except ValueError:
            local = host == "localhost" or host.endswith(".localhost")
        if endpoint.scheme != "https" or endpoint.username or endpoint.password or local:
            raise ValueError("AMBIENTE=producao exige SILO_ENDPOINT HTTPS externo")
        if self.silo_access_key.strip() in {"", "seduc_silo_admin"}:
            raise ValueError("AMBIENTE=producao exige SILO_ACCESS_KEY configurada")
        if self.silo_secret_key.get_secret_value().strip() in {"", "seduc_silo_dev_secret"}:
            raise ValueError("AMBIENTE=producao exige SILO_SECRET_KEY configurada")
        return self

    @property
    def todos_buckets(self) -> tuple[str, ...]:
        return (
            self.bucket_landing,
            self.bucket_bronze,
            self.bucket_silver,
            self.bucket_anexos,
            self.bucket_quarentena,
        )


@lru_cache(maxsize=1)
def carregar_configuracao_dados() -> ConfiguracaoDados:
    return ConfiguracaoDados()
