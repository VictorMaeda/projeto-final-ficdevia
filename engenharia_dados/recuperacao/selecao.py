"""Seleção determinística de evidências já adaptadas, sem acesso externo."""

from __future__ import annotations

from collections.abc import Sequence

from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

from .contratos_recuperacao import (
    EntradaRecuperacao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    ResultadoRecuperacao,
)


def selecionar_evidencias(
    entrada: EntradaRecuperacao,
    candidatos: Sequence[EvidenciaRecuperada],
) -> ResultadoRecuperacao:
    """Aplica filtros declarados e compõe um resultado sem recalcular relevância."""
    if not isinstance(entrada, EntradaRecuperacao):
        raise TypeError("entrada deve ser EntradaRecuperacao")
    if not entrada.exigir_vigente or not entrada.excluir_nao_confiavel:
        raise ValueError("as politicas de vigencia e confiabilidade sao obrigatorias neste contrato")
    if not isinstance(candidatos, Sequence) or isinstance(candidatos, (str, bytes)):
        raise TypeError("candidatos deve ser uma sequencia de EvidenciaRecuperada")
    if any(not isinstance(item, EvidenciaRecuperada) for item in candidatos):
        raise TypeError("candidatos deve conter somente EvidenciaRecuperada")

    filtrados = [
        item
        for item in candidatos
        if (not entrada.versoes_documento or item.versao_documento_id in entrada.versoes_documento)
        and (not entrada.fontes or item.codigo_documento in entrada.fontes)
    ]

    por_chunk: dict[str, tuple[object, EvidenciaRecuperada]] = {}
    unicos: list[EvidenciaRecuperada] = []
    for candidato in filtrados:
        if not candidato.fonte_autorizada or not candidato.fonte_vigente or not candidato.fonte_confiavel:
            raise ValueError("candidato inelegivel nao pode ser selecionado")
        if entrada.servico is not None and entrada.servico not in candidato.servicos_relacionados:
            continue
        chave_documental = (
            candidato.versao_documento_id,
            candidato.chunk_id,
            candidato.chunk_fingerprint,
            candidato.generation_id,
            candidato.conteudo,
            candidato.ordem,
            candidato.citacoes,
            candidato.codigo_documento,
            candidato.titulo_fonte,
            candidato.sha256_documento,
            candidato.secao,
            canonical_json_bytes(candidato.metadados),
            candidato.servicos_relacionados,
            candidato.fonte_autorizada,
            candidato.fonte_vigente,
            candidato.fonte_confiavel,
        )
        anterior = por_chunk.get(candidato.chunk_id)
        if anterior is None:
            por_chunk[candidato.chunk_id] = (chave_documental, candidato)
            unicos.append(candidato)
        elif anterior[0] == chave_documental:
            continue
        else:
            return ResultadoRecuperacao(
                EstadoRecuperacao.CONFLITO,
                revisao_necessaria=True,
                motivo=f"registros divergentes para chunk {candidato.chunk_id}",
            )

    selecionados = tuple(unicos[: entrada.limite])
    if not selecionados:
        return ResultadoRecuperacao(
            EstadoRecuperacao.AUSENCIA,
            revisao_necessaria=True,
            motivo="nenhuma evidencia elegivel encontrada",
        )
    citacoes = tuple(citacao for evidencia in selecionados for citacao in evidencia.citacoes)
    return ResultadoRecuperacao(EstadoRecuperacao.EVIDENCIA, selecionados, citacoes)
