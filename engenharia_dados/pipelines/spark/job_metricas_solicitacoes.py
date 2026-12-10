# Agregacao Gold das metricas operacionais de solicitacoes (subsidia RF07 sem duplicar ou mascarar ausencias)
from collections import defaultdict
from datetime import date
import time
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.banco.modelos import DicionarioRespostaTabela, EventoAuditoria, Solicitacao
from engenharia_dados.banco.repositorios_dados import (
    RepositorioGold,
    RepositorioPipelineAuditoria,
)


def consolidar_metricas_solicitacoes(sessao: Session) -> dict[str, Any]:
    """Calcula metricas diarias explicitando denominadores, pendencias e dados ausentes para analytics_gold."""
    batch_id = f"gold-metricas-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)

    solicitacoes = list(sessao.scalars(select(Solicitacao)).all())
    denominador_total = len(solicitacoes)

    dicionarios_por_sol: dict[int, list[DicionarioRespostaTabela]] = defaultdict(list)
    for dic in sessao.scalars(select(DicionarioRespostaTabela)).all():
        dicionarios_por_sol[dic.solicitacao_id].append(dic)

    duracoes_por_protocolo: dict[str, list[int]] = defaultdict(list)
    for ev in sessao.scalars(select(EventoAuditoria)).all():
        if ev.duracao_ms is not None:
            duracoes_por_protocolo[ev.protocolo].append(ev.duracao_ms)

    grupos: dict[tuple[date, str, str, str], dict[str, Any]] = {}
    for sol in solicitacoes:
        data_ref = sol.criado_em.date()
        chave = (data_ref, sol.categoria, sol.situacao, sol.canal_origem)
        bucket = grupos.setdefault(
            chave,
            {
                "data_ref": data_ref,
                "categoria": sol.categoria,
                "situacao": sol.situacao,
                "canal_origem": sol.canal_origem,
                "total_solicitacoes": 0,
                "total_duplicadas_evitadas": 0,
                "total_pendencias": 0,
                "total_dados_ausentes": 0,
                "duracoes": [],
                "denominador_total": denominador_total,
            },
        )
        bucket["total_solicitacoes"] += 1
        if not sol.texto_solicitacao:
            bucket["total_dados_ausentes"] += 1

        versoes_dic = dicionarios_por_sol.get(sol.id, [])
        if versoes_dic:
            mais_recente = max(versoes_dic, key=lambda d: d.versao)
            pend = (mais_recente.dados_json or {}).get("pendencias") or []
            bucket["total_pendencias"] += len(pend)

        bucket["duracoes"].extend(duracoes_por_protocolo.get(sol.protocolo, []))

    linhas_gold: list[dict[str, Any]] = []
    for item in grupos.values():
        durs = item.pop("duracoes")
        item["tempo_medio_processamento_ms"] = (sum(durs) / len(durs)) if durs else None
        linhas_gold.append(item)

    gravados = RepositorioGold(sessao).upsert_metricas_solicitacoes(linhas_gold)
    duracao_ms = int((time.monotonic() - inicio) * 1000)
    repo_aud.registrar_execucao(
        batch_id=batch_id,
        pipeline_nome="consolidar_metricas_solicitacoes",
        ferramenta="python",
        etapa="analytics_gold",
        status="concluida",
        registros_lidos=denominador_total,
        registros_gravados=gravados,
        duracao_ms=duracao_ms,
    )
    return {"batch_id": batch_id, "denominador_total": denominador_total, "grupos_gold": gravados}
