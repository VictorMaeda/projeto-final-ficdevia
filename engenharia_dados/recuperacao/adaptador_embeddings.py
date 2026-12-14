"""Validação da resposta de um provedor externo de embeddings."""

from __future__ import annotations

from collections.abc import Sequence

from .contratos_embeddings import (
    ErroContratoEmbedding,
    RespostaEmbeddings,
    SolicitacaoEmbedding,
)


class AdaptadorEmbeddings:
    """Converte e valida vetores calculados por um provedor externo.

    O adaptador não chama SDK, não persiste vetores e não infere a dimensão.
    """

    @staticmethod
    def validar(
        solicitacao: SolicitacaoEmbedding,
        vetores: Sequence[Sequence[float]],
        *,
        modelo_codigo: str,
        dimensoes: int,
    ) -> RespostaEmbeddings:
        if not isinstance(solicitacao, SolicitacaoEmbedding):
            raise TypeError("solicitacao deve ser SolicitacaoEmbedding")
        if modelo_codigo != solicitacao.modelo_codigo:
            raise ErroContratoEmbedding("modelo retornado difere do solicitado")
        if dimensoes != solicitacao.dimensoes:
            raise ErroContratoEmbedding("dimensão retornada difere da solicitada")
        if not isinstance(vetores, Sequence) or isinstance(vetores, (str, bytes)):
            raise ErroContratoEmbedding("vetores deve ser uma sequência")
        if len(vetores) != len(solicitacao.textos):
            raise ErroContratoEmbedding("quantidade de vetores difere da quantidade de textos")
        resposta = RespostaEmbeddings(
            modelo_codigo=modelo_codigo,
            dimensoes=dimensoes,
            vetores=tuple(tuple(vetor) for vetor in vetores),
        )
        return resposta
