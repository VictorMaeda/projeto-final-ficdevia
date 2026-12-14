"""Composicao textual entre RF05 e o contrato de ferramenta RF11."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .contratos_coordenacao import ResultadoFerramenta

if TYPE_CHECKING:
    from engenharia_dados.recuperacao.ponte_consulta_textual import PonteConsultaTextual


class ComposicaoRecuperacaoTextual:
    """Adapta uma consulta textual ao resultado contratual da ferramenta."""

    def __init__(self, ponte: PonteConsultaTextual) -> None:
        from engenharia_dados.recuperacao.ponte_consulta_textual import PonteConsultaTextual

        if not isinstance(ponte, PonteConsultaTextual):
            raise TypeError("ponte deve ser PonteConsultaTextual")
        self.ponte = ponte

    def executar(self, consulta: str, *, limite: int = 5) -> ResultadoFerramenta:
        from .ferramenta_recuperacao_vetorial import adaptar_resultado_recuperacao

        resultado = self.ponte.executar(consulta, limite=limite)
        return adaptar_resultado_recuperacao(resultado)
