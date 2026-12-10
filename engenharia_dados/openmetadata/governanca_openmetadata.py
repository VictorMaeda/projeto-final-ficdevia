# Cliente de governanca OpenMetadata: Glossario, Classificacoes (Vigencia/LGPD), Catalogo Postgres/Silo e Linhagem
import base64
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, inspect

from engenharia_dados.banco.conexao_dados import SCHEMAS_DADOS
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.pipelines.coleta.coletores import CATALOGO_SERVICOS_SEDUC

GLOSSARIO_NOME = "SEDUC_MT_Glossario"

TERMOS_DOMINIO: list[dict[str, str]] = [
    *[
        {
            "name": item["codigo"],
            "displayName": f"{item['codigo']} - {item['nome']}",
            "description": f"{item['descricao']} Publico-alvo: {item['publico_alvo']}.",
        }
        for item in CATALOGO_SERVICOS_SEDUC
    ],
    {
        "name": "UO_14101",
        "displayName": "Unidade Orcamentaria 14101",
        "description": "Codigo orcamentario oficial da SEDUC-MT no Portal Transparencia MT.",
    },
    {
        "name": "CO_ENTIDADE",
        "displayName": "Codigo INEP da Escola",
        "description": "Chave unica nacional de identificacao de estabelecimento escolar no Censo INEP.",
    },
    {
        "name": "DRE",
        "displayName": "Diretoria Regional de Educacao",
        "description": "Unidade regional de atendimento e gestao escolar da SEDUC-MT (Portaria 902/2026).",
    },
    {
        "name": "DicionarioResposta",
        "displayName": "Dicionario de Resposta (RF10)",
        "description": (
            "Contrato JSON versionado de uma solicitacao e sua analise estruturada; "
            "distinto do dicionario de metadados do OpenMetadata."
        ),
    },
]

CLASSIFICACOES_E_TAGS: dict[str, list[tuple[str, str]]] = {
    "Vigencia": [
        ("Vigente", "Documento ou dado em vigor para o ciclo atual."),
        ("Desatualizado", "Versao superada por norma posterior; nao usar como regra vigente."),
        ("Minuta", "Versao preliminar sem confirmacao de publicacao final."),
        ("Historico", "Dado ou norma de ciclos anteriores mantido apenas para serie historica."),
    ],
    "LGPD": [
        ("PII_Mascarado", "Coluna ou elemento que passou por deteccao e mascaramento de dados pessoais."),
        ("Conteudo_Nao_Confiavel", "Entrada externa sujeita a sanitizacao contra prompt injection."),
    ],
}

_MAPA_TIPOS_OM: dict[str, str] = {
    "INTEGER": "INT",
    "BIGINT": "BIGINT",
    "SMALLINT": "SMALLINT",
    "VARCHAR": "VARCHAR",
    "STRING": "VARCHAR",
    "TEXT": "TEXT",
    "BOOLEAN": "BOOLEAN",
    "DATE": "DATE",
    "DATETIME": "TIMESTAMP",
    "TIMESTAMP": "TIMESTAMP",
    "NUMERIC": "DECIMAL",
    "DECIMAL": "DECIMAL",
    "FLOAT": "FLOAT",
    "DOUBLE": "DOUBLE",
    "JSON": "JSON",
    "JSONB": "JSON",
}


def _mapear_tipo_coluna_om(tipo_sql: Any) -> str:
    nome = type(tipo_sql).__name__.upper()
    return _MAPA_TIPOS_OM.get(nome, "VARCHAR")


@dataclass(frozen=True)
class PayloadGovernancaOM:
    glossario: dict[str, Any]
    termos: list[dict[str, Any]]
    classificacoes: list[dict[str, Any]]
    tags: list[dict[str, Any]]
    pipeline_hop: dict[str, Any]


def construir_payloads_governanca() -> PayloadGovernancaOM:
    """Constroi payloads deterministicos compativeis com a API REST v1 do OpenMetadata."""
    glossario = {
        "name": GLOSSARIO_NOME,
        "displayName": "Glossario de Dados SEDUC-MT",
        "description": "Termos oficiais de negocio, servicos SED01-SED10 e chaves institucionais.",
    }
    termos = [
        {
            "glossary": GLOSSARIO_NOME,
            "name": t["name"],
            "displayName": t["displayName"],
            "description": t["description"],
        }
        for t in TERMOS_DOMINIO
    ]
    classificacoes = [
        {
            "name": nome_cls,
            "description": f"Classificacao de governanca {nome_cls} do projeto SEDUC-MT.",
        }
        for nome_cls in CLASSIFICACOES_E_TAGS
    ]
    tags = [
        {
            "classification": nome_cls,
            "name": nome_tag,
            "description": desc,
        }
        for nome_cls, lista in CLASSIFICACOES_E_TAGS.items()
        for nome_tag, desc in lista
    ]
    pipeline_hop = {
        "name": "wf_ingestao_mestre",
        "displayName": "Workflow Mestre Apache Hop SEDUC-MT",
        "description": "Orquestra coleta Silo Bronze, extracao multiformato, Spark Gold e validacao Postgres.",
        "service": "seduc_apache_hop",
        "tasks": [
            {"name": "preparar_ambiente", "displayName": "Preparar Schemas e Buckets Silo"},
            {"name": "sincronizar_acervo", "displayName": "Sincronizar Acervo Local (Bronze)"},
            {"name": "coletar_fontes_abertas", "displayName": "Coletar Fontes Abertas Acessiveis"},
            {"name": "consolidar_gold", "displayName": "Consolidar Camada Gold"},
            {"name": "pl_validacao_gold_postgres", "displayName": "Validacao Gold Postgres"},
        ],
    }
    return PayloadGovernancaOM(
        glossario=glossario,
        termos=termos,
        classificacoes=classificacoes,
        tags=tags,
        pipeline_hop=pipeline_hop,
    )


class ClienteOpenMetadata:
    """Sincroniza glossario, tags, catalogo Postgres/Silo e linhagem com OpenMetadata."""

    def __init__(self, config: ConfiguracaoDados | None = None) -> None:
        self.config = config or carregar_configuracao_dados()

    def _obter_token(self, cliente: Any) -> str | None:
        if self.config.openmetadata_jwt_token is not None:
            token = self.config.openmetadata_jwt_token.get_secret_value().strip()
            if token:
                return token

        base = self.config.openmetadata_api_url.rstrip("/")
        senha_b64 = base64.b64encode(
            self.config.openmetadata_admin_password.get_secret_value().encode("utf-8")
        ).decode("ascii")
        resp = cliente.post(
            f"{base}/users/login",
            json={"email": self.config.openmetadata_admin_email, "password": senha_b64},
        )
        if resp.status_code == 200:
            return str(resp.json().get("accessToken") or "")
        return None

    def _registrar_catalogo_postgres(
        self,
        cliente: Any,
        base: str,
        engine: Engine,
    ) -> tuple[int, dict[str, str]]:
        """Registra DatabaseService, Database, Schemas e Tabelas do Postgres via SQLAlchemy Inspect."""
        cliente.put(
            f"{base}/services/databaseServices",
            json={
                "name": "seduc_postgres",
                "serviceType": "Postgres",
                "connection": {
                    "config": {
                        "type": "Postgres",
                        "username": "seduc_admin",
                        "hostPort": "postgres:5432",
                        "database": "seduc_dados",
                    }
                },
            },
        ).raise_for_status()

        cliente.put(
            f"{base}/databases",
            json={"name": "seduc_dados", "service": "seduc_postgres"},
        ).raise_for_status()

        insp = inspect(engine)
        tabelas_fqn: dict[str, str] = {}
        total_tabelas = 0

        schemas_alvo = (*SCHEMAS_DADOS, "public")
        for schema in schemas_alvo:
            try:
                nomes_tabelas = insp.get_table_names(schema=schema)
            except Exception:
                continue
            if not nomes_tabelas:
                continue

            schema_fqn = f"seduc_postgres.seduc_dados.{schema}"
            cliente.put(
                f"{base}/databaseSchemas",
                json={"name": schema, "database": "seduc_postgres.seduc_dados"},
            ).raise_for_status()

            for nome_tab in nomes_tabelas:
                colunas_om = []
                for col in insp.get_columns(nome_tab, schema=schema):
                    tipo_om = _mapear_tipo_coluna_om(col["type"])
                    col_def: dict[str, Any] = {
                        "name": col["name"],
                        "dataType": tipo_om,
                        "constraint": "NULL" if col.get("nullable", True) else "NOT_NULL",
                    }
                    if tipo_om == "VARCHAR":
                        col_def["dataLength"] = getattr(col["type"], "length", None) or 255
                    colunas_om.append(col_def)

                r_tab = cliente.put(
                    f"{base}/tables",
                    json={
                        "name": nome_tab,
                        "databaseSchema": schema_fqn,
                        "columns": colunas_om,
                    },
                )
                r_tab.raise_for_status()
                tabela_json = r_tab.json()
                tabelas_fqn[f"{schema}.{nome_tab}"] = tabela_json["id"]
                total_tabelas += 1

        return total_tabelas, tabelas_fqn

    def _registrar_silo_e_linhagem(
        self,
        cliente: Any,
        base: str,
        tabelas_fqn: dict[str, str],
        pipeline_id: str,
    ) -> int:
        cliente.put(
            f"{base}/services/storageServices",
            json={
                "name": "seduc_silo",
                "serviceType": "S3",
                "connection": {
                    "config": {
                        "type": "S3",
                        "awsConfig": {
                            "awsRegion": self.config.silo_region,
                            "endPointURL": self.config.silo_endpoint,
                        },
                    }
                },
            },
        ).raise_for_status()

        containers_id: dict[str, str] = {}
        for bucket in ("landing", "bronze", "silver", "anexos"):
            r_cnt = cliente.put(
                f"{base}/containers",
                json={
                    "name": bucket,
                    "service": "seduc_silo",
                    "prefix": f"/{bucket}",
                    "description": f"Bucket Silo S3 '{bucket}' da arquitetura Medallion SEDUC-MT.",
                },
            )
            r_cnt.raise_for_status()
            containers_id[bucket] = r_cnt.json()["id"]

        arestas = [
            ("container", containers_id.get("bronze"), "table", tabelas_fqn.get("acervo_estruturado.documentos_versoes")),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.dim_escola_mt")),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.fato_censo_escolar_mt")),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.fato_orcamento_seduc")),
            ("table", tabelas_fqn.get("public.solicitacoes"), "table", tabelas_fqn.get("analytics_gold.fato_solicitacoes_metricas")),
        ]
        linhagens = 0
        for from_type, from_id, to_type, to_id in arestas:
            if not from_id or not to_id:
                continue
            r_lin = cliente.put(
                f"{base}/lineage",
                json={
                    "edge": {
                        "fromEntity": {"id": from_id, "type": from_type},
                        "toEntity": {"id": to_id, "type": to_type},
                        "lineageDetails": {
                            "pipeline": {"id": pipeline_id, "type": "pipeline"},
                            "description": "Fluxo Medallion Apache Hop + Spark + Worker Python SEDUC-MT",
                        },
                    }
                },
            )
            r_lin.raise_for_status()
            linhagens += 1
        return linhagens

    def sincronizar_governanca(self, engine: Engine | None = None) -> dict[str, int]:
        import httpx

        payloads = construir_payloads_governanca()
        base = self.config.openmetadata_api_url.rstrip("/")
        timeout = max(float(self.config.pipeline_http_timeout_seconds), 60.0)

        with httpx.Client(timeout=timeout) as cliente:
            token = self._obter_token(cliente)
            if token:
                cliente.headers.update({"Authorization": f"Bearer {token}"})

            cliente.put(f"{base}/glossaries", json=payloads.glossario).raise_for_status()

            termos_ok = 0
            for termo in payloads.termos:
                cliente.put(f"{base}/glossaryTerms", json=termo).raise_for_status()
                termos_ok += 1

            cls_ok = 0
            for cls in payloads.classificacoes:
                cliente.put(f"{base}/classifications", json=cls).raise_for_status()
                cls_ok += 1

            tags_ok = 0
            for tag in payloads.tags:
                cliente.put(f"{base}/tags", json=tag).raise_for_status()
                tags_ok += 1

            cliente.put(
                f"{base}/services/pipelineServices",
                json={
                    "name": "seduc_apache_hop",
                    "serviceType": "CustomPipeline",
                    "connection": {"config": {"type": "CustomPipeline"}},
                },
            ).raise_for_status()

            r_pip = cliente.put(f"{base}/pipelines", json=payloads.pipeline_hop)
            r_pip.raise_for_status()
            pipeline_id = r_pip.json()["id"]

            tabelas_ok = 0
            linhagens_ok = 0
            if engine is not None:
                tabelas_ok, tabelas_fqn = self._registrar_catalogo_postgres(cliente, base, engine)
                linhagens_ok = self._registrar_silo_e_linhagem(
                    cliente, base, tabelas_fqn, pipeline_id
                )

        return {
            "glossarios": 1,
            "termos": termos_ok,
            "classificacoes": cls_ok,
            "tags": tags_ok,
            "pipelines": 1,
            "tabelas_postgres": tabelas_ok,
            "linhagens": linhagens_ok,
        }
