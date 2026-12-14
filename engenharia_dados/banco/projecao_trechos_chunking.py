"""Projeção transacional de spans canônicos para trechos físicos do RF05."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from engenharia_dados.identidade.contratos_chunking import UnidadeOffset
from engenharia_dados.identidade.elementos import calcular_element_content_hash

from .modelos_chunking import (
    DocumentoChunk,
    DocumentoChunkSpan,
    DocumentoChunkSpanTrecho,
)
from .modelos_dados import AcervoTrecho


@dataclass(frozen=True)
class ResultadoProjecaoTrechos:
    trechos: tuple[AcervoTrecho, ...]
    associacoes: tuple[DocumentoChunkSpanTrecho, ...]


def _texto_span(texto: str, span: DocumentoChunkSpan) -> str:
    offsets = (
        span.offset_normalizado_inicio,
        span.offset_normalizado_fim,
    )
    if all(valor is None for valor in offsets):
        resultado = texto
    elif span.unidade_offset == UnidadeOffset.CARACTERES.value:
        inicio, fim = offsets
        if inicio is None or fim is None:
            raise ValueError("span exige intervalo normalizado completo")
        resultado = texto[inicio:fim]
    elif span.unidade_offset == UnidadeOffset.PALAVRAS.value:
        inicio, fim = offsets
        if inicio is None or fim is None:
            raise ValueError("span exige intervalo normalizado completo")
        palavras = list(re.finditer(r"\S+", texto))
        if inicio < 0 or fim > len(palavras) or inicio >= fim:
            raise ValueError("intervalo de palavras fora do conteúdo normalizado")
        resultado = texto[palavras[inicio].start() : palavras[fim - 1].end()]
    else:
        raise ValueError("unidade de offset não suportada para projeção")
    if not resultado or not resultado.strip():
        raise ValueError("span não produziu texto físico não vazio")
    esperado = span.hash_conteudo_normalizado
    if esperado is None or calcular_element_content_hash(resultado) != esperado:
        raise ValueError("texto projetado não corresponde ao hash do span")
    return resultado


def projetar_spans_em_trechos(
    sessao: Session,
    chunks: Sequence[DocumentoChunk],
    elementos_normalizados: Mapping[int, str],
    *,
    versoes_elementos: Mapping[int, int],
    versao_segmentacao: str,
    referencias_origem: Mapping[int, str],
    paginas: Mapping[int, int | None] | None = None,
) -> ResultadoProjecaoTrechos:
    """Materializa trechos e associações sem flush, commit ou rollback.

    O conteúdo e os offsets são validados enquanto o texto normalizado ainda
    está disponível. Todos os objetos só entram na unidade de trabalho depois
    que a projeção completa termina sem erros. Na versão 1, cada span só pode
    possuir uma projeção física; outra versão de segmentação é rejeitada.
    """
    if not isinstance(sessao, Session):
        raise TypeError("sessao deve ser Session")
    if not isinstance(chunks, (tuple, list)):
        raise TypeError("chunks deve ser uma sequência")
    if not isinstance(versao_segmentacao, str) or not versao_segmentacao.strip():
        raise ValueError("versao_segmentacao deve ser texto não vazio")
    if not isinstance(elementos_normalizados, Mapping) or not isinstance(versoes_elementos, Mapping):
        raise TypeError("elementos_normalizados e versoes_elementos devem ser mapeamentos")
    if not isinstance(referencias_origem, Mapping):
        raise TypeError("referencias_origem deve ser um mapeamento")

    trechos: list[AcervoTrecho] = []
    associacoes: list[DocumentoChunkSpanTrecho] = []
    chunks_a_adicionar: list[DocumentoChunk] = []
    spans_a_adicionar: list[DocumentoChunkSpan] = []
    associacoes_a_adicionar: list[DocumentoChunkSpanTrecho] = []
    trechos_a_adicionar: list[AcervoTrecho] = []
    chunks_por_identidade: dict[tuple[int, str], DocumentoChunk] = {}
    spans_por_identidade: dict[tuple[int, int], DocumentoChunkSpan] = {}
    trechos_novos: set[int] = set()
    ordens: dict[int, int] = {}
    with sessao.no_autoflush:
        for chunk in chunks:
            if not isinstance(chunk, DocumentoChunk):
                raise TypeError("chunks deve conter DocumentoChunk")
            chave_chunk = (chunk.geracao_id, chunk.chunk_id)
            chunk_existente = chunks_por_identidade.get(chave_chunk)
            if chunk_existente is None:
                chunk_existente = sessao.scalar(
                    select(DocumentoChunk).where(
                        DocumentoChunk.geracao_id == chunk.geracao_id,
                        DocumentoChunk.chunk_id == chunk.chunk_id,
                    )
                )
                if chunk_existente is not None:
                    for campo in (
                        "versao_documento_id",
                        "chunk_fingerprint",
                        "conteudo_indexavel",
                        "conteudo_hash",
                        "config_hash",
                        "ordem_apresentacao",
                        "tipo_semantico",
                        "secao",
                        "metadados",
                        "contrato_identidade",
                    ):
                        if getattr(chunk_existente, campo) != getattr(chunk, campo):
                            raise ValueError("chunk existente diverge da projeção")
                else:
                    chunk_existente = chunk
                    chunks_a_adicionar.append(chunk)
            chunks_por_identidade[chave_chunk] = chunk_existente

            for span in sorted(chunk.spans, key=lambda item: item.ordem_span):
                if not isinstance(span, DocumentoChunkSpan):
                    raise TypeError("chunk contém span inválido")
                chave_span = (chunk_existente.id or id(chunk_existente), span.ordem_span)
                span_existente = spans_por_identidade.get(chave_span)
                if span_existente is None and chunk_existente.id is not None:
                    span_existente = sessao.scalar(
                        select(DocumentoChunkSpan).where(
                            DocumentoChunkSpan.documento_chunk_id == chunk_existente.id,
                            DocumentoChunkSpan.ordem_span == span.ordem_span,
                        )
                    )
                if span_existente is not None:
                    for campo in (
                        "ordem_span",
                        "versao_documento_id",
                        "papel",
                        "elemento_id",
                        "element_anchor",
                        "localizacao",
                        "offset_normalizado_inicio",
                        "offset_normalizado_fim",
                        "unidade_offset",
                        "offset_original_inicio",
                        "offset_original_fim",
                        "hash_segmento_origem",
                        "hash_conteudo_normalizado",
                        "parcial",
                        "offsets_mapeados",
                        "metadados_mapeamento",
                    ):
                        if getattr(span_existente, campo) != getattr(span, campo):
                            raise ValueError("span existente diverge da projeção")
                else:
                    span_existente = span
                    spans_a_adicionar.append(span)
                spans_por_identidade[chave_span] = span_existente
                texto_elemento = elementos_normalizados.get(span.elemento_id)
                versao_elemento = versoes_elementos.get(span.elemento_id)
                referencia = referencias_origem.get(span.elemento_id)
                if not isinstance(texto_elemento, str) or not texto_elemento:
                    raise ValueError(f"texto normalizado ausente para elemento {span.elemento_id}")
                if not isinstance(referencia, str) or not referencia.strip():
                    raise ValueError(f"referência de origem ausente para elemento {span.elemento_id}")
                if versao_elemento != span.versao_documento_id:
                    raise ValueError("versão documental do span diverge da versão do elemento")
                texto = _texto_span(texto_elemento, span)
                ordem = ordens.get(span.elemento_id, 0)
                ordens[span.elemento_id] = ordem + 1
                pagina = None if paginas is None else paginas.get(span.elemento_id)
                if pagina is not None and (isinstance(pagina, bool) or pagina < 1):
                    raise ValueError("página deve ser positiva ou None")
                sha256 = calcular_element_content_hash(texto)
                existente = sessao.scalar(
                    select(AcervoTrecho).where(
                        AcervoTrecho.elemento_id == span.elemento_id,
                        AcervoTrecho.ordem == ordem,
                        AcervoTrecho.versao_segmentacao == versao_segmentacao,
                    )
                )
                if existente is not None:
                    if existente.conteudo != texto or existente.sha256 != sha256:
                        raise ValueError("trecho existente diverge da projeção")
                    trecho = existente
                else:
                    trecho = AcervoTrecho(
                        elemento_id=span.elemento_id,
                        ordem=ordem,
                        conteudo=texto,
                        pagina=pagina,
                        referencia_origem=referencia,
                        sha256=sha256,
                        versao_segmentacao=versao_segmentacao,
                    )
                trechos.append(trecho)
                associacao = None
                if span_existente.id is not None:
                    associacao = sessao.scalar(
                        select(DocumentoChunkSpanTrecho).where(
                            DocumentoChunkSpanTrecho.documento_chunk_span_id
                            == span_existente.id
                        )
                    )
                    if associacao is not None:
                        trecho_existente = sessao.scalar(
                            select(AcervoTrecho)
                            .join(
                                DocumentoChunkSpanTrecho,
                                DocumentoChunkSpanTrecho.trecho_id == AcervoTrecho.id,
                            )
                            .where(
                                DocumentoChunkSpanTrecho.id == associacao.id,
                            )
                        )
                        if (
                            trecho_existente is not None
                            and trecho_existente.versao_segmentacao
                            != versao_segmentacao
                        ):
                            raise ValueError(
                                "span já possui projeção em outra versão de segmentação"
                            )
                        if associacao.trecho_id != trecho.id:
                            raise ValueError("associação existente diverge da projeção")
                if associacao is None:
                    associacao = DocumentoChunkSpanTrecho(
                        span=span_existente,
                        trecho=trecho,
                    )
                    associacoes_a_adicionar.append(associacao)
                associacoes.append(associacao)

                if trecho.id is None and id(trecho) not in trechos_novos:
                    trechos_novos.add(id(trecho))
                    trechos_a_adicionar.append(trecho)

    sessao.add_all(
        [
            *trechos_a_adicionar,
            *chunks_a_adicionar,
            *spans_a_adicionar,
            *associacoes_a_adicionar,
        ]
    )
    return ResultadoProjecaoTrechos(tuple(trechos), tuple(associacoes))
