"""Geração de embeddings para chunks canônicos do RF05."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from engenharia_dados.banco.modelos_chunking import DocumentoChunk

from .adaptador_embeddings import AdaptadorEmbeddings
from .contratos_embeddings import ProvedorEmbeddings, RespostaEmbeddings, SolicitacaoEmbedding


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
