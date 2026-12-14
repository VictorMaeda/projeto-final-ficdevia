"""Geração de embeddings para chunks canônicos do RF05."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256

from engenharia_dados.banco.modelos_chunking import DocumentoChunk

from .adaptador_embeddings import AdaptadorEmbeddings
from .contratos_embeddings import (
    EmbeddingTrecho,
    ErroContratoEmbedding,
    ProvedorEmbeddings,
    RespostaEmbeddings,
    SolicitacaoEmbedding,
    SolicitacaoEmbeddingTrecho,
)


@dataclass(frozen=True)
class EmbeddingChunk:
    chunk: DocumentoChunk
    vetor: tuple[float, ...]


def gerar_embeddings_chunks(
    chunks: Sequence[DocumentoChunk],
    provedor: ProvedorEmbeddings,
    *,
    modelo_codigo: str,
    dimensoes: int,
) -> tuple[EmbeddingChunk, ...]:
    """Gera vetores na ordem dos chunks, sem mutar as entidades."""
    if not isinstance(chunks, Sequence) or isinstance(chunks, (str, bytes)):
        raise TypeError("chunks deve ser uma sequência")
    if not chunks:
        raise ValueError("chunks não pode ser vazio")
    if not isinstance(provedor, ProvedorEmbeddings):
        raise TypeError("provedor deve implementar ProvedorEmbeddings")
    textos: list[str] = []
    for chunk in chunks:
        if not isinstance(chunk, DocumentoChunk):
            raise TypeError("chunks deve conter DocumentoChunk")
        if not isinstance(chunk.conteudo_indexavel, str) or not chunk.conteudo_indexavel.strip():
            raise ValueError("chunk sem conteúdo indexável")
        textos.append(chunk.conteudo_indexavel)
    solicitacao = SolicitacaoEmbedding(tuple(textos), modelo_codigo, dimensoes)
    resposta = provedor.gerar(solicitacao)
    if not isinstance(resposta, RespostaEmbeddings):
        raise TypeError("provedor deve retornar RespostaEmbeddings")
    validada = AdaptadorEmbeddings.validar(
        solicitacao,
        resposta.vetores,
        modelo_codigo=resposta.modelo_codigo,
        dimensoes=resposta.dimensoes,
    )
    return tuple(EmbeddingChunk(chunk, vetor) for chunk, vetor in zip(chunks, validada.vetores, strict=True))


def gerar_embeddings_trechos(
    trechos: Sequence[SolicitacaoEmbeddingTrecho],
    provedor: ProvedorEmbeddings,
    *,
    modelo_codigo: str,
    dimensoes: int,
) -> tuple[EmbeddingTrecho, ...]:
    """Gera vetores do texto físico, preservando cada ``trecho_id``."""
    if not isinstance(trechos, Sequence) or isinstance(trechos, (str, bytes)):
        raise TypeError("trechos deve ser uma sequência")
    if not trechos:
        raise ValueError("trechos não pode ser vazio")
    if not isinstance(provedor, ProvedorEmbeddings):
        raise TypeError("provedor deve implementar ProvedorEmbeddings")

    ids: set[int] = set()
    textos: list[str] = []
    for trecho in trechos:
        if not isinstance(trecho, SolicitacaoEmbeddingTrecho):
            raise TypeError("trechos deve conter SolicitacaoEmbeddingTrecho")
        if trecho.trecho_id in ids:
            raise ErroContratoEmbedding("trecho_id duplicado na solicitação")
        ids.add(trecho.trecho_id)
        if trecho.sha256 is not None:
            calculado = sha256(trecho.conteudo.encode("utf-8")).hexdigest()
            if calculado.lower() != trecho.sha256.lower():
                raise ErroContratoEmbedding("sha256 não corresponde ao conteúdo do trecho")
        textos.append(trecho.conteudo)

    solicitacao = SolicitacaoEmbedding(tuple(textos), modelo_codigo, dimensoes)
    resposta = provedor.gerar(solicitacao)
    if not isinstance(resposta, RespostaEmbeddings):
        raise TypeError("provedor deve retornar RespostaEmbeddings")
    validada = AdaptadorEmbeddings.validar(
        solicitacao,
        resposta.vetores,
        modelo_codigo=resposta.modelo_codigo,
        dimensoes=resposta.dimensoes,
    )
    return tuple(
        EmbeddingTrecho(trecho.trecho_id, trecho.sha256, modelo_codigo, dimensoes, vetor)
        for trecho, vetor in zip(trechos, validada.vetores, strict=True)
    )
