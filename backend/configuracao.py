# carrega configuracao do banco e do portal web pelo ambiente
from functools import lru_cache

from pydantic import Field, HttpUrl, SecretStr, field_validator, model_validator
from sqlalchemy.engine import make_url
from pydantic_settings import BaseSettings, SettingsConfigDict

_SENHAS_FRACAS_ADMIN = {
    "",
    "admin",
    "admin123",
    "password",
    "12345678",
    "demo1234",
    "altere-esta-senha-admin",
}


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
        hide_input_in_errors=True,
    )

    ambiente: str = Field(default="desenvolvimento", alias="AMBIENTE")
    url_banco: str = Field(
        default="postgresql+psycopg://seduc_admin:seduc_dev_password@localhost:5432/seduc_dados",
        alias="DATABASE_URL",
        repr=False,
    )
    exibir_sql: bool = Field(default=False, alias="EXIBIR_SQL")

    admin_nome: str = Field(default="Administrador SEDUC", alias="ADMIN_NOME")
    admin_email: str = Field(default="admin@seduc.mt.gov.br", alias="ADMIN_EMAIL")
    admin_senha: str = Field(default="", alias="ADMIN_SENHA", repr=False)
    ativar_contas_demo: bool = Field(default=False, alias="ATIVAR_CONTAS_DEMO")
    sessao_horas: int = Field(default=8, ge=1, alias="SESSAO_HORAS")
    cookie_seguro: bool = Field(default=False, alias="COOKIE_SEGURO")
    agente_ativo: bool = Field(default=True, alias="AGENTE_ATIVO")
    agente_modelo: str = Field(default="gpt-4o-mini", alias="AGENTE_MODELO")
    agente_limite_ferramentas: int = Field(default=6, ge=1, le=12, alias="AGENTE_LIMITE_FERRAMENTAS")
    agente_timeout: float = Field(default=25, ge=1, le=60, alias="AGENTE_TIMEOUT")
    permitir_texto_cidadao_ia_externa: bool = Field(default=True, alias="PERMITIR_TEXTO_CIDADAO_IA_EXTERNA")
    portal_origin: str = Field(default="", alias="PORTAL_ORIGIN")
    superset_portal_secret: SecretStr = Field(default=SecretStr(""), alias="SUPERSET_PORTAL_SECRET")
    superset_url: str = Field(default="", alias="SUPERSET_URL")

    @field_validator("superset_url", "portal_origin")
    @classmethod
    def validar_origem_superset(cls, valor: str) -> str:
        if not valor.strip():
            return ""
        url = HttpUrl(valor)
        if url.username or url.password or url.path not in {None, "/"} or url.query or url.fragment:
            raise ValueError("Configure somente esquema, host e porta na origem.")
        return str(url).rstrip("/")

    @property
    def eh_producao(self) -> bool:
        return self.ambiente.strip().lower() in {"producao", "production", "prod"}

    @property
    def origem_superset(self) -> str:
        return self.superset_url or ("" if self.eh_producao else "http://127.0.0.1:8088")

    @model_validator(mode="after")
    def validar_seguranca_producao(self) -> "Configuracao":
        if not self.eh_producao:
            return self
        if self.ativar_contas_demo:
            raise ValueError("ATIVAR_CONTAS_DEMO deve ser false em producao.")
        if make_url(self.url_banco).password in {"seduc_dev_password", "secret"}:
            raise ValueError("DATABASE_URL usa uma senha de desenvolvimento.")
        if self.portal_origin and not self.portal_origin.startswith("https://"):
            raise ValueError("PORTAL_ORIGIN deve usar HTTPS em producao.")
        if not self.cookie_seguro:
            raise ValueError("COOKIE_SEGURO deve ser true quando AMBIENTE=producao.")
        senha_limpa = self.admin_senha.strip()
        if len(senha_limpa) < 12 or senha_limpa.lower() in _SENHAS_FRACAS_ADMIN:
            raise ValueError("ADMIN_SENHA deve ter ao menos 12 caracteres fortes em produção.")
        return self


@lru_cache(maxsize=1)
def carregar_configuracao() -> Configuracao:
    return Configuracao()
