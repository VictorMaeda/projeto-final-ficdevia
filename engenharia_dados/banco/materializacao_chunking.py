"""Materialização pura dos dados mapeados de chunking em modelos ORM.

Este módulo apenas cria objetos transitórios. Ele não recebe uma sessão e não
executa qualquer operação de banco. Os identificadores técnicos dos registros
permanecem ausentes até a persistência; a associação dos spans ao chunk é feita
somente pela relação em memória.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from .modelos_chunking import DocumentoChunk, DocumentoChunkSpan


@dataclass(frozen=True)
class MaterializacaoChunking:
    """Objetos ORM transitórios produzidos a partir de um resultado mapeado."""

    chunks: tuple[DocumentoChunk, ...]
    spans: tuple[DocumentoChunkSpan, ...]


def _campo(objeto: Mapping[str, Any], nome: str) -> Any:
    """Obtém um campo obrigatório sem converter ausência em ``None``."""
    try:
        return objeto[nome]
    except KeyError as exc:
        raise ValueError(f"campo obrigatório ausente: {nome}") from exc


def materializar_resultado_mapeado(
    resultado: Mapping[str, Any],
) -> MaterializacaoChunking:
    """Cria ``DocumentoChunk`` e ``DocumentoChunkSpan`` sem efeitos de banco.

    Os valores são copiados para que alterações posteriores nos modelos
    transitórios não mutem o dicionário de entrada. A ordem e os identificadores
    fornecidos pelo mapeador são preservados literalmente.
    """
    if not isinstance(resultado, Mapping):
        raise TypeError("resultado deve ser um mapeamento")
    chunks_brutos = _campo(resultado, "chunks")
    if not isinstance(chunks_brutos, list):
        raise TypeError("chunks deve ser uma lista")

    chunks: list[DocumentoChunk] = []
    spans: list[DocumentoChunkSpan] = []
    for chunk_bruto in chunks_brutos:
        if not isinstance(chunk_bruto, Mapping):
            raise TypeError("cada chunk deve ser um mapeamento")
        chunk = DocumentoChunk(
            geracao_id=_campo(chunk_bruto, "geracao_id"),
            versao_documento_id=_campo(chunk_bruto, "versao_documento_id"),
            chunk_id=_campo(chunk_bruto, "chunk_id"),
            chunk_fingerprint=_campo(chunk_bruto, "chunk_fingerprint"),
            conteudo_indexavel=_campo(chunk_bruto, "conteudo_indexavel"),
            conteudo_hash=_campo(chunk_bruto, "conteudo_hash"),
            config_hash=_campo(chunk_bruto, "config_hash"),
            ordem_apresentacao=_campo(chunk_bruto, "ordem_apresentacao"),
            tipo_semantico=_campo(chunk_bruto, "tipo_semantico"),
            secao=_campo(chunk_bruto, "secao"),
            metadados=deepcopy(_campo(chunk_bruto, "metadados")),
            contrato_identidade=_campo(chunk_bruto, "contrato_identidade"),
        )
        spans_brutos = _campo(chunk_bruto, "spans")
        if not isinstance(spans_brutos, list):
            raise TypeError("spans deve ser uma lista")
        spans_do_chunk: list[DocumentoChunkSpan] = []
        for span_bruto in spans_brutos:
            if not isinstance(span_bruto, Mapping):
                raise TypeError("cada span deve ser um mapeamento")
            span = DocumentoChunkSpan(
                versao_documento_id=_campo(span_bruto, "versao_documento_id"),
                ordem_span=_campo(span_bruto, "ordem_span"),
                papel=_campo(span_bruto, "papel"),
                elemento_id=_campo(span_bruto, "elemento_id"),
                element_anchor=_campo(span_bruto, "element_anchor"),
                localizacao=deepcopy(_campo(span_bruto, "localizacao")),
                offset_original_inicio=_campo(span_bruto, "offset_original_inicio"),
                offset_original_fim=_campo(span_bruto, "offset_original_fim"),
                offset_normalizado_inicio=_campo(span_bruto, "offset_normalizado_inicio"),
                offset_normalizado_fim=_campo(span_bruto, "offset_normalizado_fim"),
                unidade_offset=_campo(span_bruto, "unidade_offset"),
                hash_segmento_origem=_campo(span_bruto, "hash_segmento_origem"),
                hash_conteudo_normalizado=_campo(span_bruto, "hash_conteudo_normalizado"),
                parcial=_campo(span_bruto, "parcial"),
                offsets_mapeados=_campo(span_bruto, "offsets_mapeados"),
                metadados_mapeamento=deepcopy(_campo(span_bruto, "metadados_mapeamento")),
            )
            span.chunk = chunk
            spans_do_chunk.append(span)
            spans.append(span)
        chunk.spans = spans_do_chunk
        chunks.append(chunk)

    return MaterializacaoChunking(tuple(chunks), tuple(spans))
