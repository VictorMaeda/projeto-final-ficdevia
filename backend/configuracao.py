# carrega configuracao do banco e do portal web pelo ambiente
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

    url_banco: str = Field(
        default="postgresql+psycopg://seduc_admin:seduc_dev_password@localhost:5432/seduc_dados",
        alias="DATABASE_URL",
    )
    exibir_sql: bool = Field(default=False, alias="EXIBIR_SQL")

    admin_nome: str = Field(default="Administrador SEDUC", alias="ADMIN_NOME")
    admin_email: str = Field(default="admin@seduc.mt.gov.br", alias="ADMIN_EMAIL")
    admin_senha: str = Field(default="", alias="ADMIN_SENHA")
    ativar_contas_demo: bool = Field(default=False, alias="ATIVAR_CONTAS_DEMO")
    sessao_horas: int = Field(default=8, ge=1, alias="SESSAO_HORAS")
    cookie_seguro: bool = Field(default=False, alias="COOKIE_SEGURO")
    agente_ativo: bool = Field(default=True, alias="AGENTE_ATIVO")
    agente_modelo: str = Field(default="gpt-4o-mini", alias="AGENTE_MODELO")
    agente_limite_ferramentas: int = Field(default=6, ge=1, le=12, alias="AGENTE_LIMITE_FERRAMENTAS")
    agente_timeout: float = Field(default=25, ge=1, le=60, alias="AGENTE_TIMEOUT")


@lru_cache(maxsize=1)
def carregar_configuracao() -> Configuracao:
    return Configuracao()
