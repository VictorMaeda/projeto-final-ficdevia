from __future__ import annotations

from typing import Any

# Mapeamento semantico das tabelas estruturadas do banco seduc_dados
# para orientar o modelo de IA na geracao de consultas SQL somente leitura.
TABELAS_MAPEADAS: dict[str, dict[str, Any]] = {
    "analytics_gold.dim_escola_mt": {
        "descricao": (
            "Cadastro das escolas estaduais de Mato Grosso (823 escolas). "
            "Contem codigo INEP (co_entidade), nome da escola (no_entidade), "
            "municipio (no_municipio), situacao_funcionamento ('1'=ativa), "
            "etapas_ofertadas (JSON), tempo_integral (boolean) e unidade_certificadora_eja (boolean)."
        ),
        "quando_usar": "Listar escolas por municipio, verificar tempo integral, EJA ou etapas ofertadas.",
        "chave": "co_entidade",
    },
    "analytics_gold.fato_censo_escolar_mt": {
        "descricao": (
            "Dados quantitativos do Censo Escolar por escola (823 linhas). "
            "Inclui ano_censo, co_entidade, matriculas totais (qt_mat_bas), "
            "fundamental (qt_mat_fund), medio (qt_mat_med), EJA (qt_mat_eja), "
            "educacao especial (qt_mat_esp) e docentes (qt_doc_bas)."
        ),
        "quando_usar": "Contar matriculas ou docentes por escola ou municipio (fazendo JOIN com dim_escola_mt).",
        "chave": "co_entidade",
    },
    "analytics_gold.fato_ideb_escola_mt": {
        "descricao": (
            "Serie historica do IDEB por escola de Mato Grosso (20.922 registros, 2005-2025): "
            "etapa (anos_iniciais, anos_finais, ensino_medio), ano, rede (Estadual, Municipal, Federal, Privada), "
            "no_escola, no_municipio, ideb_observado, meta_ideb, taxa_aprovacao_total, "
            "indicador_rendimento, nota_saeb_matematica, nota_saeb_portugues e nota_saeb_media_padronizada."
        ),
        "quando_usar": "Consultar notas do IDEB, metas, taxa de aprovacao ou notas SAEB por escola, municipio, rede ou etapa.",
        "chave": "(co_entidade, etapa, ano)",
    },
    "analytics_gold.dim_dre": {
        "descricao": (
            "Diretorias Regionais de Educacao (15 DREs) da SEDUC-MT. "
            "Contem codigo_dre, nome, municipio_sede, endereco, telefone, email e vigente."
        ),
        "quando_usar": "Informar endereco, telefone, e-mail ou municipio sede das DREs.",
        "chave": "codigo_dre",
    },
    "analytics_gold.dim_servico_seduc": {
        "descricao": (
            "Catalogo dos 10 servicos principais da SEDUC-MT (SED01 a SED10), "
            "com codigo, nome, descricao e publico_alvo."
        ),
        "quando_usar": "Listar servicos oficiais atendidos (matricula, transferencia, historico, etc.).",
        "chave": "codigo",
    },
    "analytics_gold.dim_projeto_seduc": {
        "descricao": (
            "Projetos e programas estrategicos da SEDUC-MT (17 projetos). "
            "Contem codigo_projeto, nome, eixo_tematico, resumo, publico_alvo, "
            "modalidade_atendimento, abrangencia_territorial, como_acessar, "
            "canais_contato, servicos_relacionados (JSON), url_oficial e status_vigencia."
        ),
        "quando_usar": "Responder sobre programas/projetos especificos da SEDUC, como acessar e canais.",
        "chave": "codigo_projeto",
    },
    "analytics_gold.fato_agenda_secretario": {
        "descricao": (
            "Agenda oficial do secretario (519 compromissos), com titulo, "
            "inicio_utc, fim_utc, local e descricao."
        ),
        "quando_usar": "Consultar eventos, datas e locais da agenda institucional.",
        "chave": "uid",
    },
    "analytics_gold.fato_contratacoes_pncp": {
        "descricao": (
            "Contratacoes publicas da SEDUC-MT registradas no PNCP (273 registros), "
            "com numero_controle_pncp, ano_compra, modalidade, objeto, valor_estimado, "
            "situacao e data_publicacao."
        ),
        "quando_usar": "Consultar licitacoes, compras, modalidades e valores estimados.",
        "chave": "numero_controle_pncp",
    },
    "analytics_gold.fato_fnde_repasses_seduc": {
        "descricao": (
            "Repasses financeiros do FNDE para escolas/SEDUC-MT (6.056 registros), "
            "com programa, exercicio, mes, municipio, co_entidade, no_entidade, "
            "valor_previsto, valor_pago, valor_saldo, qtd_alunos e qtd_escolas."
        ),
        "quando_usar": "Consultar valores repassados pelo FNDE por programa, municipio, escola ou exercicio.",
        "chave": "id",
    },
    "analytics_gold.fato_orcamento_seduc": {
        "descricao": (
            "Dados orcamentarios e convenios da SEDUC-MT (3 registros), "
            "com exercicio, uo, tipo_movimento, programa, acao, valor_planejado, "
            "valor_empenhado e valor_pago."
        ),
        "quando_usar": "Consultar valores planejados, empenhados e pagos de orcamento/convenios.",
        "chave": "id",
    },
}

RELACIONAMENTOS: list[str] = [
    (
        "analytics_gold.fato_censo_escolar_mt.co_entidade = "
        "analytics_gold.dim_escola_mt.co_entidade (e ano_censo)"
    ),
    (
        "analytics_gold.fato_ideb_escola_mt.co_entidade = "
        "analytics_gold.dim_escola_mt.co_entidade"
    ),
    (
        "analytics_gold.fato_fnde_repasses_seduc.co_entidade = "
        "analytics_gold.dim_escola_mt.co_entidade"
    ),
]

SCHEMAS_PERMITIDOS: frozenset[str] = frozenset(
    {"analytics_gold", "catalogo_local", "public"}
)

TABELAS_SENSIVEIS_BLOQUEADAS: frozenset[str] = frozenset(
    {
        "usuarios",
        "sessoes_usuarios",
        "auditoria_eventos",
        "registros_auditoria",
        "execucoes_agente",
        "mensagens_chat",
        "conversas",
    }
)
