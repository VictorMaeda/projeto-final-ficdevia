"""Promoção de trechos vetoriais somente com proveniência explícita."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .consulta_vetorial import TrechoVetorial
from .contratos_recuperacao import (
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    ResultadoRecuperacao,
)


def promover_trechos_com_proveniencia(
    trechos: Sequence[TrechoVetorial],
    evidencias_por_trecho: Mapping[int, EvidenciaRecuperada],
) -> ResultadoRecuperacao:
    """Promove trechos apenas quando o vínculo externo é completo e literal."""
    if not isinstance(trechos, (tuple, list)):
        raise TypeError("trechos deve ser uma sequência de TrechoVetorial")
    if any(not isinstance(trecho, TrechoVetorial) for trecho in trechos):
        raise TypeError("trechos deve conter apenas TrechoVetorial")
    if not isinstance(evidencias_por_trecho, Mapping):
        raise TypeError("evidencias_por_trecho deve ser um mapeamento")
    if not trechos:
        return ResultadoRecuperacao(
            estado=EstadoRecuperacao.AUSENCIA,
            revisao_necessaria=True,
            motivo="consulta vetorial sem trechos retornados",
        )

    ids_vistos: set[int] = set()
    evidencias: list[EvidenciaRecuperada] = []
    for trecho in trechos:
        if trecho.trecho_id in ids_vistos:
            return _conflito(f"trecho_id duplicado: {trecho.trecho_id}")
        ids_vistos.add(trecho.trecho_id)
        evidencia = evidencias_por_trecho.get(trecho.trecho_id)
        if evidencia is None:
            return _conflito(f"proveniência ausente para trecho_id {trecho.trecho_id}")
        if not isinstance(evidencia, EvidenciaRecuperada):
            raise TypeError("evidencias_por_trecho deve conter EvidenciaRecuperada")
        if evidencia.conteudo != trecho.conteudo:
            return _conflito(f"conteúdo divergente para trecho_id {trecho.trecho_id}")
        evidencias.append(evidencia)

    citacoes: tuple[CitacaoRecuperada, ...] = tuple(
        citacao for evidencia in evidencias for citacao in evidencia.citacoes
    )
    return ResultadoRecuperacao(
        estado=EstadoRecuperacao.EVIDENCIA,
        evidencias=tuple(evidencias),
        citacoes=citacoes,
    )


def _conflito(motivo: str) -> ResultadoRecuperacao:
    return ResultadoRecuperacao(
        estado=EstadoRecuperacao.CONFLITO,
        revisao_necessaria=True,
        motivo=motivo,
    )
