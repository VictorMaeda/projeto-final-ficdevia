# carrega configuracao basica do banco pelo ambiente
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    url_banco: str = Field(default="sqlite:///./seduc_dev.db", alias="DATABASE_URL")
    exibir_sql: bool = Field(default=False, alias="EXIBIR_SQL")


@lru_cache(maxsize=1)
def carregar_configuracao() -> Configuracao:
    return Configuracao()
