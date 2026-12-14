"""Provider OpenAI de embeddings com cliente injetável."""

from __future__ import annotations

from typing import Any

from .adaptador_embeddings import AdaptadorEmbeddings
from .contratos_embeddings import RespostaEmbeddings, SolicitacaoEmbedding


class ProvedorOpenAIEmbeddings:
    """Gera embeddings sem criar cliente ou ler credenciais implicitamente."""

    def __init__(self, *, cliente: Any) -> None:
        if cliente is None:
            raise ValueError("cliente OpenAI deve ser fornecido")
        self.cliente = cliente

    def gerar(self, solicitacao: SolicitacaoEmbedding) -> RespostaEmbeddings:
        if not isinstance(solicitacao, SolicitacaoEmbedding):
            raise TypeError("solicitacao deve ser SolicitacaoEmbedding")
        resposta = self.cliente.embeddings.create(
            model=solicitacao.modelo_codigo,
            input=list(solicitacao.textos),
            dimensions=solicitacao.dimensoes,
        )
        dados = getattr(resposta, "data", None)
        if not isinstance(dados, (list, tuple)):
            raise TypeError("resposta OpenAI sem dados de embeddings")
        indices = [getattr(item, "index", None) for item in dados]
        if sorted(indices) != list(range(len(dados))):
            raise ValueError("resposta OpenAI com índices de embeddings inválidos")
        ordenados = sorted(dados, key=lambda item: item.index)
        vetores = tuple(getattr(item, "embedding", None) for item in ordenados)
        return AdaptadorEmbeddings.validar(
            solicitacao,
            vetores,
            modelo_codigo=solicitacao.modelo_codigo,
            dimensoes=solicitacao.dimensoes,
        )
