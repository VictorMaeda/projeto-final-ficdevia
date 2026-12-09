"""Adapta o contrato HTTP da prévia aos esquemas compartilhados do grupo.

Este módulo não abre conexão, cria tabelas nem seleciona um banco de dados.
"""

from copy import deepcopy

from engenharia_dados.dominio.seduc import CodigoServico
from engenharia_dados.esquemas.dicionario_resposta import (
    DadosRevisao,
    DecisaoRevisao,
    DicionarioResposta,
    RespostaPublica,
)
from engenharia_dados.esquemas.solicitacao import SituacaoSolicitacao


def dicionario_da_solicitacao(record):
    """Valida dados atuais, inclusive registros da demonstração anterior."""
    analysis = deepcopy(record.get("analysis") or {})
    checks = [
        item if isinstance(item, dict) else {"descricao": item, "origem": "demonstracao"}
        for item in analysis.get("verificacoes", [])
    ]
    status = SituacaoSolicitacao(record["status"])
    review = None
    draft = analysis.get("minuta_resposta")
    sources = analysis.get("fontes", [])
    if status in {SituacaoSolicitacao.APROVADA, SituacaoSolicitacao.RESPONDIDA}:
        response = record.get("response")
        if not response:
            raise ValueError("Falta a versão individual aprovada.")
        approved = next(
            (
                item for item in reversed(record.get("reviews", []))
                if item.get("decision") == "aprovar"
                and item.get("version") == response.get("version")
                and item.get("by") == response.get("approved_by")
            ),
            None,
        )
        if approved is None:
            raise ValueError("Falta o registro de revisão da resposta individual.")
        approved_text = approved.get("text", analysis.get("minuta_resposta"))
        if approved_text != response.get("text"):
            raise ValueError("O texto disponibilizado difere da versão revisada.")
        review = DadosRevisao(
            decisao=DecisaoRevisao.APROVADA,
            revisor_id=approved.get("reviewer_id", "revisor-demonstracao"),
            revisor_nome=approved["by"],
            data_revisao=approved["at"],
            justificativa=approved.get("reason"),
            versao_revisada=approved["version"],
        )
        draft = response["text"]
        sources = response.get("sources", sources)
    return DicionarioResposta(
        protocolo=record["protocol"],
        categoria=CodigoServico(record["service_id"]),
        dados_extraidos=analysis.get("dados_extraidos", record.get("fields", {})),
        verificacoes=checks,
        fontes=sources,
        pendencias=list(record.get("pending", [])),
        resultado_proposto=analysis.get("resultado_proposto"),
        minuta_resposta=draft,
        versao=record["version"],
        situacao=status,
        revisao=review,
        observacoes_internas=analysis.get("observacoes_internas", []),
    )


def sincronizar_dicionario(record):
    """Mantém a análise no esquema de Leonardo sem alterar o formato das telas."""
    record["analysis"] = {
        **dicionario_da_solicitacao(record).model_dump(mode="json"),
        "mode": "demonstracao",
    }


def resposta_publica_da_solicitacao(record):
    """Aplica a mesma barreira de publicação definida no pacote de dados."""
    public = RespostaPublica.montar_do_dicionario(dicionario_da_solicitacao(record))
    return {
        "text": public.resposta_final,
        "approved_by": record["response"]["approved_by"],
        "approved_at": public.aprovada_em.isoformat(),
        "version": public.versao_aprovada,
        "sources": public.fontes,
    }
