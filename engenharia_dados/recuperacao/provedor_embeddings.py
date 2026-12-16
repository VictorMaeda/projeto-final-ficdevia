"""Provider OpenAI de embeddings com cliente injetável."""

from __future__ import annotations

import time
from typing import Any

from .adaptador_embeddings import AdaptadorEmbeddings
from .contratos_embeddings import RespostaEmbeddings, SolicitacaoEmbedding


class ProvedorOpenAIEmbeddings:
    """Gera embeddings em lotes com retry, sem ler credenciais implicitamente."""

    def __init__(
        self,
        *,
        cliente: Any,
        lote_maximo: int = 64,
        max_chars_lote: int = 200_000,
        max_tentativas: int = 1,
        espera_base_segundos: float = 2.0,
    ) -> None:
        if cliente is None:
            raise ValueError("cliente OpenAI deve ser fornecido")
        if isinstance(lote_maximo, bool) or not isinstance(lote_maximo, int) or lote_maximo <= 0:
            raise ValueError("lote_maximo deve ser inteiro positivo")
        if isinstance(max_chars_lote, bool) or not isinstance(max_chars_lote, int) or max_chars_lote <= 0:
            raise ValueError("max_chars_lote deve ser inteiro positivo")
        if isinstance(max_tentativas, bool) or not isinstance(max_tentativas, int) or max_tentativas <= 0:
            raise ValueError("max_tentativas deve ser inteiro positivo")
        if isinstance(espera_base_segundos, bool) or not isinstance(espera_base_segundos, (int, float)) or espera_base_segundos < 0:
            raise ValueError("espera_base_segundos deve ser numérico não negativo")
        self.cliente = cliente
        self.lote_maximo = lote_maximo
        self.max_chars_lote = max_chars_lote
        self.max_tentativas = max_tentativas
        self.espera_base_segundos = float(espera_base_segundos)

    def _gerar_lote(
        self,
        lote_textos: tuple[str, ...],
        *,
        modelo_codigo: str,
        dimensoes: int,
    ) -> tuple[Any, ...]:
        resposta: Any = None
        ultimo_erro: Exception | None = None
        for tentativa in range(1, self.max_tentativas + 1):
            try:
                resposta = self.cliente.embeddings.create(
                    model=modelo_codigo,
                    input=list(lote_textos),
                    dimensions=dimensoes,
                )
                ultimo_erro = None
                break
            except Exception as exc:
                ultimo_erro = exc
                if tentativa >= self.max_tentativas:
                    break
                if self.espera_base_segundos > 0:
                    time.sleep(self.espera_base_segundos * tentativa)
        if ultimo_erro is not None:
            raise ultimo_erro
        dados = getattr(resposta, "data", None)
        if not isinstance(dados, (list, tuple)):
            raise TypeError("resposta OpenAI sem dados de embeddings")
        indices = [getattr(item, "index", None) for item in dados]
        if sorted(indices) != list(range(len(lote_textos))):
            raise ValueError("resposta OpenAI com índices de embeddings inválidos")
        ordenados = sorted(dados, key=lambda item: item.index)
        return tuple(getattr(item, "embedding", None) for item in ordenados)

    def _fatiar_lotes(self, textos: tuple[str, ...]) -> list[tuple[str, ...]]:
        lotes: list[tuple[str, ...]] = []
        atual: list[str] = []
        chars_atual = 0
        for texto in textos:
            tam = len(texto)
            if atual and (
                len(atual) >= self.lote_maximo
                or chars_atual + tam > self.max_chars_lote
            ):
                lotes.append(tuple(atual))
                atual = []
                chars_atual = 0
            atual.append(texto)
            chars_atual += tam
        if atual:
            lotes.append(tuple(atual))
        return lotes

    def gerar(self, solicitacao: SolicitacaoEmbedding) -> RespostaEmbeddings:
        if not isinstance(solicitacao, SolicitacaoEmbedding):
            raise TypeError("solicitacao deve ser SolicitacaoEmbedding")
        vetores_totais: list[Any] = []
        for lote in self._fatiar_lotes(solicitacao.textos):
            vetores_totais.extend(
                self._gerar_lote(
                    lote,
                    modelo_codigo=solicitacao.modelo_codigo,
                    dimensoes=solicitacao.dimensoes,
                )
            )
        return AdaptadorEmbeddings.validar(
            solicitacao,
            tuple(vetores_totais),
            modelo_codigo=solicitacao.modelo_codigo,
            dimensoes=solicitacao.dimensoes,
        )
