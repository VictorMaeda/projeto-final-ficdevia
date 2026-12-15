"""Ponte entre consulta textual, embeddings e recuperação RF05."""

from __future__ import annotations

from collections.abc import Callable

from engenharia_dados.extracao.pii import mascarar_pii

from .adaptador_embeddings import AdaptadorEmbeddings
from .consulta_vetorial import SolicitacaoConsultaVetorial
from .contratos_embeddings import ProvedorEmbeddings, RespostaEmbeddings, SolicitacaoEmbedding
from .contratos_recuperacao import ResultadoRecuperacao


class PonteConsultaTextual:
    """Transforma uma consulta textual em uma chamada vetorial única.

    O componente não interpreta o resultado da recuperação: estados, evidências,
    candidatas, citações e motivos são retornados exatamente pelo executor.
    """

    def __init__(
        self,
        provedor: ProvedorEmbeddings,
        executor: Callable[[SolicitacaoConsultaVetorial], ResultadoRecuperacao] | object,
        *,
        modelo_codigo: str,
        dimensoes: int,
    ) -> None:
        if not isinstance(provedor, ProvedorEmbeddings):
            raise TypeError("provedor deve implementar ProvedorEmbeddings")
        if not callable(executor) and not callable(getattr(executor, "executar", None)):
            raise TypeError("executor deve ser chamavel ou possuir executar")
        self.provedor = provedor
        self.executor = executor
        self.modelo_codigo = modelo_codigo
        self.dimensoes = dimensoes

    def executar(self, consulta: str, *, limite: int = 5) -> ResultadoRecuperacao:
        if not isinstance(consulta, str) or not consulta.strip():
            raise ValueError("consulta deve ser texto nao vazio")
        solicitacao_embedding = SolicitacaoEmbedding(
            textos=(mascarar_pii(consulta).texto_mascarado,),
            modelo_codigo=self.modelo_codigo,
            dimensoes=self.dimensoes,
        )
        resposta = self.provedor.gerar(solicitacao_embedding)
        if not isinstance(resposta, RespostaEmbeddings):
            raise TypeError("provedor deve retornar RespostaEmbeddings")
        validada = AdaptadorEmbeddings.validar(
            solicitacao_embedding,
            resposta.vetores,
            modelo_codigo=resposta.modelo_codigo,
            dimensoes=resposta.dimensoes,
        )
        solicitacao_vetorial = SolicitacaoConsultaVetorial(
            modelo_codigo=self.modelo_codigo,
            dimensoes=self.dimensoes,
            vetor=validada.vetores[0],
            limite=limite,
        )
        if callable(self.executor):
            return self.executor(solicitacao_vetorial)
        return self.executor.executar(solicitacao_vetorial)
