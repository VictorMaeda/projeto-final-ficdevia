"""Recuperador vetorial em memória, com dependências externas injetadas."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from .adaptador_proveniencia_trechos import promover_trechos_com_proveniencia
from .consulta_vetorial import TrechoVetorial
from .contratos_recuperacao import (
    EntradaRecuperacao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    ResultadoRecuperacao,
)
from .selecao import selecionar_evidencias


class RecuperadorVetorialMemoria:
    """Compõe consulta e proveniência sem acessar banco ou provedor externo."""

    def __init__(
        self,
        executor: Callable[[EntradaRecuperacao], Sequence[TrechoVetorial]],
        evidencias_por_trecho: Mapping[int, EvidenciaRecuperada],
    ) -> None:
        if not callable(executor):
            raise TypeError("executor deve ser chamável")
        if not isinstance(evidencias_por_trecho, Mapping):
            raise TypeError("evidencias_por_trecho deve ser um mapeamento")
        self._executor = executor
        self._evidencias_por_trecho = evidencias_por_trecho

    def recuperar(self, entrada: EntradaRecuperacao) -> ResultadoRecuperacao:
        if not isinstance(entrada, EntradaRecuperacao):
            raise TypeError("entrada deve ser EntradaRecuperacao")
        # Reutiliza a seleção para validar as políticas antes de consultar.
        selecionar_evidencias(entrada, ())
        trechos = self._executor(entrada)
        resultado = promover_trechos_com_proveniencia(trechos, self._evidencias_por_trecho)
        if resultado.estado is not EstadoRecuperacao.EVIDENCIA:
            return resultado
        return selecionar_evidencias(entrada, resultado.evidencias)
