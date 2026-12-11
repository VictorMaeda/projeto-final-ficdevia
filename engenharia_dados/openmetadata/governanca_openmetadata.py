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
    {
        "name": "FNDE",
        "displayName": "Fundo Nacional de Desenvolvimento da Educacao",
        "description": "Dados abertos da Plataforma Antonieta de Barros e OData do FNDE filtrados para SEDUC-MT.",
    },
    {
        "name": "FUNDEB",
        "displayName": "FUNDEB (Matriculas e Repasses)",
        "description": "Matriculas da rede estadual de MT consideradas no calculo e repasses do FUNDEB.",
    },
    {
        "name": "SIOPE",
        "displayName": "SIOPE (Orcamento Educacional)",
        "description": "Sistema de Informacoes sobre Orcamentos Publicos em Educacao (receitas, despesas e indicadores estaduais).",
    },
    {
        "name": "CNPJ_SEDUC_MT",
        "displayName": "CNPJ SEDUC-MT (03.507.415/0008-10)",
        "description": "Identificador fiscal da Secretaria de Estado de Educacao de Mato Grosso.",
    },
    {
        "name": "PROJETO_SEDUC",
        "displayName": "Projetos e Programas Atuantes SEDUC-MT",
        "description": (
            "Catalogo estruturado de projetos e programas educacionais ativos da SEDUC-MT "
            "(Pre-Enem Digit@l, Transporte Escolar/Transcolar, Tempo Integral, Alfabetiza MT, PADIS, etc.)."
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


_TAGS_TABELAS: dict[str, tuple[str, ...]] = {
    "catalogo_local.fontes_acervo": ("Vigencia.Vigente", "LGPD.Conteudo_Nao_Confiavel"),
    "acervo_estruturado.documentos_versoes": ("Vigencia.Vigente", "LGPD.PII_Mascarado", "LGPD.Conteudo_Nao_Confiavel"),
    "acervo_estruturado.documentos_elementos": ("Vigencia.Vigente", "LGPD.PII_Mascarado", "LGPD.Conteudo_Nao_Confiavel"),
    "analytics_gold.dim_dre": ("Vigencia.Vigente", "SEDUC_MT_Glossario.DRE"),
    "analytics_gold.dim_escola_mt": ("Vigencia.Vigente", "SEDUC_MT_Glossario.CO_ENTIDADE"),
    "analytics_gold.dim_projeto_seduc": ("Vigencia.Vigente", "SEDUC_MT_Glossario.PROJETO_SEDUC"),
    "analytics_gold.dim_servico_seduc": ("Vigencia.Vigente",),
    "analytics_gold.fato_censo_escolar_mt": ("Vigencia.Vigente", "SEDUC_MT_Glossario.CO_ENTIDADE"),
    "analytics_gold.fato_orcamento_seduc": ("Vigencia.Vigente", "SEDUC_MT_Glossario.UO_14101"),
    "analytics_gold.fato_agenda_secretario": ("Vigencia.Vigente",),
    "analytics_gold.fato_contratacoes_pncp": ("Vigencia.Vigente",),
    "analytics_gold.fato_solicitacoes_metricas": ("Vigencia.Vigente",),
    "analytics_gold.fato_fnde_repasses_seduc": ("Vigencia.Vigente", "SEDUC_MT_Glossario.FNDE", "SEDUC_MT_Glossario.CNPJ_SEDUC_MT", "LGPD.PII_Mascarado"),
    "analytics_gold.fato_fnde_siope_seduc": ("Vigencia.Vigente", "SEDUC_MT_Glossario.FNDE", "SEDUC_MT_Glossario.SIOPE"),
    "analytics_gold.fato_fnde_matriculas_fundeb_seduc": ("Vigencia.Vigente", "SEDUC_MT_Glossario.FNDE", "SEDUC_MT_Glossario.FUNDEB"),
    "public.solicitantes": ("LGPD.PII_Mascarado",),
    "public.solicitacoes": ("LGPD.PII_Mascarado", "LGPD.Conteudo_Nao_Confiavel"),
    "public.anexos": ("LGPD.Conteudo_Nao_Confiavel",),
    "public.dicionarios_resposta": ("SEDUC_MT_Glossario.DicionarioResposta", "LGPD.PII_Mascarado"),
}

_TAGS_COLUNAS: dict[str, tuple[str, ...]] = {
    "catalogo_local.fontes_acervo.status_vigencia": ("Vigencia.Vigente",),
    "acervo_estruturado.documentos_versoes.vigente": ("Vigencia.Vigente",),
    "acervo_estruturado.documentos_versoes.pii_detectado": ("LGPD.PII_Mascarado",),
    "acervo_estruturado.documentos_versoes.nao_confiavel": ("LGPD.Conteudo_Nao_Confiavel",),
    "acervo_estruturado.documentos_elementos.conteudo_texto": ("LGPD.PII_Mascarado", "LGPD.Conteudo_Nao_Confiavel"),
    "analytics_gold.dim_dre.codigo_dre": ("SEDUC_MT_Glossario.DRE",),
    "analytics_gold.dim_dre.vigente": ("Vigencia.Vigente",),
    "analytics_gold.dim_projeto_seduc.codigo_projeto": ("SEDUC_MT_Glossario.PROJETO_SEDUC",),
    "analytics_gold.dim_projeto_seduc.status_vigencia": ("Vigencia.Vigente",),
    "analytics_gold.dim_escola_mt.co_entidade": ("SEDUC_MT_Glossario.CO_ENTIDADE",),
    "analytics_gold.fato_censo_escolar_mt.co_entidade": ("SEDUC_MT_Glossario.CO_ENTIDADE",),
    "analytics_gold.fato_orcamento_seduc.uo": ("SEDUC_MT_Glossario.UO_14101",),
    "analytics_gold.fato_fnde_repasses_seduc.cnpj_entidade": ("SEDUC_MT_Glossario.CNPJ_SEDUC_MT",),
    "analytics_gold.fato_fnde_repasses_seduc.dados_extras": ("LGPD.PII_Mascarado",),
    "analytics_gold.fato_fnde_siope_seduc.codigo_item": ("SEDUC_MT_Glossario.SIOPE",),
    "analytics_gold.fato_fnde_matriculas_fundeb_seduc.qtd_matricula": ("SEDUC_MT_Glossario.FUNDEB",),
    "public.solicitantes.nome": ("LGPD.PII_Mascarado",),
    "public.solicitantes.identificador_externo": ("LGPD.PII_Mascarado",),
    "public.solicitantes.email": ("LGPD.PII_Mascarado",),
    "public.solicitantes.telefone": ("LGPD.PII_Mascarado",),
    "public.solicitacoes.texto_solicitacao": ("LGPD.PII_Mascarado", "LGPD.Conteudo_Nao_Confiavel"),
    "public.dicionarios_resposta.dados_json": ("SEDUC_MT_Glossario.DicionarioResposta", "LGPD.PII_Mascarado"),
}


def _construir_tag_labels(tag_fqns: tuple[str, ...]) -> list[dict[str, str]]:
    return [
        {
            "tagFQN": fqn,
            "source": "Glossary" if fqn.startswith(f"{GLOSSARIO_NOME}.") else "Classification",
            "labelType": "Automated",
            "state": "Confirmed",
        }
        for fqn in tag_fqns
    ]


@dataclass(frozen=True)
class PayloadGovernancaOM:
    glossario: dict[str, Any]
    termos: list[dict[str, Any]]
    classificacoes: list[dict[str, Any]]
    tags: list[dict[str, Any]]
    pipeline_hop: dict[str, Any]
    pipelines_spark: list[dict[str, Any]]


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
        "description": "Orquestra coleta Silo Landing/Bronze, extracao multiformato, DREs, solicitacoes, jobs Spark Silver/Gold e validacao Postgres.",
        "service": "seduc_apache_hop",
        "tasks": [
            {"name": "preparar_ambiente", "displayName": "Preparar Schemas e Buckets Silo"},
            {"name": "sincronizar_acervo", "displayName": "Sincronizar Acervo Local e Web (Bronze)"},
            {"name": "sincronizar_projetos", "displayName": "Sincronizar Projetos SEDUC-MT (Bronze e Gold)"},
            {"name": "coletar_fontes_abertas", "displayName": "Coletar Fontes Abertas Acessiveis"},
            {"name": "popular_dres", "displayName": "Popular DREs Portaria 902"},
            {"name": "coletar_inep_e_convenios", "displayName": "Coletar INEP 2025 e Convenios (Bronze)"},
            {"name": "coletar_fnde_fundeb", "displayName": "Coletar FNDE FUNDEB (Antonieta de Barros)"},
            {"name": "coletar_fnde_repasses", "displayName": "Coletar FNDE Repasses e CACS"},
            {"name": "coletar_fnde_siope", "displayName": "Coletar FNDE SIOPE e Contas"},
            {"name": "coletar_fnde_apis", "displayName": "Coletar FNDE APIs REST e OData"},
            {"name": "spark_orcamento", "displayName": "Executar Spark Orcamento"},
            {"name": "spark_censo_inep", "displayName": "Executar Spark Censo INEP"},
            {"name": "spark_fnde", "displayName": "Executar Spark FNDE SEDUC-MT"},
            {"name": "processar_solicitacoes", "displayName": "Processar Solicitacoes Pendentes"},
            {"name": "consolidar_gold", "displayName": "Consolidar Camada Gold"},
            {"name": "sincronizar_openmetadata", "displayName": "Sincronizar OpenMetadata"},
            {"name": "pl_validacao_gold_postgres", "displayName": "Validacao Gold Postgres"},
        ],
    }
    pipelines_spark = [
        {
            "name": "spark_orcamento_seduc",
            "displayName": "Spark Delta Orcamento SEDUC-MT",
            "description": "Normaliza convenios/orcamento UO 14101 da Bronze para Silver Delta e Gold Postgres.",
            "service": "seduc_apache_spark",
            "tasks": [
                {"name": "ler_bronze_orcamento", "displayName": "Ler CSV Bronze Orcamento"},
                {"name": "merge_silver_orcamento", "displayName": "MERGE INTO Silver Delta"},
                {"name": "upsert_gold_orcamento", "displayName": "UPSERT Gold fato_orcamento_seduc"},
            ],
        },
        {
            "name": "spark_censo_escolar_mt",
            "displayName": "Spark Delta Censo Escolar MT",
            "description": "Processa escolas estaduais MT do INEP 2025 para Silver Delta e Gold dim_escola_mt / fato_censo_escolar_mt.",
            "service": "seduc_apache_spark",
            "tasks": [
                {"name": "ler_bronze_censo", "displayName": "Ler CSV Bronze INEP MT"},
                {"name": "merge_silver_censo", "displayName": "MERGE INTO Silver Delta"},
                {"name": "upsert_gold_censo", "displayName": "UPSERT Gold dim_escola_mt e fato_censo_escolar_mt"},
            ],
        },
        {
            "name": "spark_fnde_seduc",
            "displayName": "Spark Delta FNDE SEDUC-MT",
            "description": "Processa bases FNDE (FUNDEB, Salario-Educacao, PNAE, PNATE, PDDE, Caminho da Escola, SIOPE) para Silver Delta e Gold Postgres.",
            "service": "seduc_apache_spark",
            "tasks": [
                {"name": "ler_bronze_fnde", "displayName": "Ler CSVs Bronze FNDE SEDUC-MT"},
                {"name": "merge_silver_fnde", "displayName": "MERGE INTO Silver Delta FNDE"},
                {"name": "upsert_gold_fnde", "displayName": "UPSERT Gold fato_fnde_*_seduc"},
            ],
        },
    ]
    return PayloadGovernancaOM(
        glossario=glossario,
        termos=termos,
        classificacoes=classificacoes,
        tags=tags,
        pipeline_hop=pipeline_hop,
        pipelines_spark=pipelines_spark,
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
    ) -> tuple[int, int, dict[str, str]]:
        """Registra Postgres e aplica tags LGPD/Vigencia/Glossario nas tabelas e colunas."""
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
        tags_aplicadas = 0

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
                chave_tab = f"{schema}.{nome_tab}"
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
                    tags_col = _TAGS_COLUNAS.get(f"{chave_tab}.{col['name']}", ())
                    if tags_col:
                        col_def["tags"] = _construir_tag_labels(tags_col)
                        tags_aplicadas += len(tags_col)
                    colunas_om.append(col_def)

                payload_tab: dict[str, Any] = {
                    "name": nome_tab,
                    "databaseSchema": schema_fqn,
                    "columns": colunas_om,
                }
                tags_tab = _TAGS_TABELAS.get(chave_tab, ())
                if tags_tab:
                    payload_tab["tags"] = _construir_tag_labels(tags_tab)
                    tags_aplicadas += len(tags_tab)

                r_tab = cliente.put(f"{base}/tables", json=payload_tab)
                r_tab.raise_for_status()
                tabela_json = r_tab.json()
                tabelas_fqn[chave_tab] = tabela_json["id"]
                total_tabelas += 1

        return total_tabelas, tags_aplicadas, tabelas_fqn

    def _registrar_silo_e_linhagem(
        self,
        cliente: Any,
        base: str,
        tabelas_fqn: dict[str, str],
        pipelines_id: dict[str, str],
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
        for bucket in ("landing", "bronze", "silver", "anexos", "quarentena"):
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

        hop_id = pipelines_id["wf_ingestao_mestre"]
        orc_id = pipelines_id.get("spark_orcamento_seduc", hop_id)
        censo_id = pipelines_id.get("spark_censo_escolar_mt", hop_id)
        fnde_id = pipelines_id.get("spark_fnde_seduc", hop_id)

        arestas = [
            ("container", containers_id.get("landing"), "container", containers_id.get("bronze"), hop_id, "Extracao da Landing para Bronze (INEP 2025 e pacotes brutos)"),
            ("container", containers_id.get("bronze"), "container", containers_id.get("silver"), orc_id, "Transformacao Bronze -> Silver Delta (Apache Spark)"),
            ("container", containers_id.get("bronze"), "table", tabelas_fqn.get("catalogo_local.fontes_acervo"), hop_id, "Catalogacao do acervo e manifestos no Postgres"),
            ("container", containers_id.get("bronze"), "table", tabelas_fqn.get("acervo_estruturado.documentos_versoes"), hop_id, "Versionamento e controle de hash SHA-256"),
            ("table", tabelas_fqn.get("acervo_estruturado.documentos_versoes"), "table", tabelas_fqn.get("acervo_estruturado.documentos_elementos"), hop_id, "Extracao multiformato em blocos estruturados com mascara PII"),
            ("container", containers_id.get("bronze"), "table", tabelas_fqn.get("analytics_gold.dim_dre"), hop_id, "Extracao tabular da Portaria 902/2026 e e-mails DRE"),
            ("container", containers_id.get("bronze"), "table", tabelas_fqn.get("analytics_gold.fato_agenda_secretario"), hop_id, "Coleta iCal da agenda institucional"),
            ("container", containers_id.get("bronze"), "table", tabelas_fqn.get("analytics_gold.fato_contratacoes_pncp"), hop_id, "Coleta API PNCP para camada Gold"),
            ("table", tabelas_fqn.get("catalogo_local.fontes_acervo"), "table", tabelas_fqn.get("analytics_gold.dim_servico_seduc"), hop_id, "Catalogo oficial de servicos SED01-SED10"),
            ("container", containers_id.get("bronze"), "table", tabelas_fqn.get("analytics_gold.dim_projeto_seduc"), hop_id, "Catalogacao de projetos e programas atuantes SEDUC-MT"),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.dim_escola_mt"), censo_id, "Dimensao de escolas estaduais MT via Spark Delta"),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.fato_censo_escolar_mt"), censo_id, "Indicadores reais de matriculas e docentes via Spark Delta"),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.fato_orcamento_seduc"), orc_id, "Convenios/Orcamento UO 14101 via Spark Delta"),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.fato_fnde_repasses_seduc"), fnde_id, "Repasses e execucao financeira FNDE SEDUC-MT via Spark Delta"),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.fato_fnde_siope_seduc"), fnde_id, "Indicadores, receitas e despesas SIOPE MT Estadual via Spark Delta"),
            ("container", containers_id.get("silver"), "table", tabelas_fqn.get("analytics_gold.fato_fnde_matriculas_fundeb_seduc"), fnde_id, "Matriculas FUNDEB da rede estadual de MT via Spark Delta"),
            ("container", containers_id.get("anexos"), "table", tabelas_fqn.get("public.anexos"), hop_id, "Persistencia SHA-256 de anexos RF02"),
            ("container", containers_id.get("anexos"), "container", containers_id.get("quarentena"), hop_id, "Rota de quarentena RF02 para arquivos rejeitados/invalidos"),
            ("table", tabelas_fqn.get("public.anexos"), "table", tabelas_fqn.get("public.dicionarios_resposta"), hop_id, "Extracao e estruturacao de contrato RF10"),
            ("table", tabelas_fqn.get("public.solicitacoes"), "table", tabelas_fqn.get("public.dicionarios_resposta"), hop_id, "Consolidacao de texto da solicitacao no DicionarioResposta RF10"),
            ("table", tabelas_fqn.get("public.solicitacoes"), "table", tabelas_fqn.get("analytics_gold.fato_solicitacoes_metricas"), hop_id, "Agregacao de metricas operacionais na Gold"),
        ]
        linhagens = 0
        for from_type, from_id, to_type, to_id, pipe_id, desc in arestas:
            if not from_id or not to_id:
                continue
            r_lin = cliente.put(
                f"{base}/lineage",
                json={
                    "edge": {
                        "fromEntity": {"id": from_id, "type": from_type},
                        "toEntity": {"id": to_id, "type": to_type},
                        "lineageDetails": {
                            "pipeline": {"id": pipe_id, "type": "pipeline"},
                            "description": desc,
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

            for svc_nome in ("seduc_apache_hop", "seduc_apache_spark"):
                cliente.put(
                    f"{base}/services/pipelineServices",
                    json={
                        "name": svc_nome,
                        "serviceType": "CustomPipeline",
                        "connection": {"config": {"type": "CustomPipeline"}},
                    },
                ).raise_for_status()

            pipelines_id: dict[str, str] = {}
            for pip_payload in (payloads.pipeline_hop, *payloads.pipelines_spark):
                r_pip = cliente.put(f"{base}/pipelines", json=pip_payload)
                r_pip.raise_for_status()
                pipelines_id[pip_payload["name"]] = r_pip.json()["id"]

            tabelas_ok = 0
            tags_aplicadas = 0
            linhagens_ok = 0
            if engine is not None:
                tabelas_ok, tags_aplicadas, tabelas_fqn = self._registrar_catalogo_postgres(
                    cliente, base, engine
                )
                linhagens_ok = self._registrar_silo_e_linhagem(
                    cliente, base, tabelas_fqn, pipelines_id
                )

        return {
            "glossarios": 1,
            "termos": termos_ok,
            "classificacoes": cls_ok,
            "tags": tags_ok,
            "tags_aplicadas": tags_aplicadas,
            "pipelines": len(pipelines_id),
            "tabelas_postgres": tabelas_ok,
            "linhagens": linhagens_ok,
        }
