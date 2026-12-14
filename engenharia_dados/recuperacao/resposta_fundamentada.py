"""Contrato puro para respostas textuais apoiadas por recuperação RF05."""

from __future__ import annotations

from dataclasses import dataclass

from .contratos_recuperacao import EstadoRecuperacao, ResultadoRecuperacao


@dataclass(frozen=True)
class RespostaFundamentada:
    """Texto vinculado a um resultado de recuperação imutável."""

    texto: str
    resultado: ResultadoRecuperacao
    revisao_necessaria: bool
    limitacoes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.texto, str) or not self.texto.strip():
            raise ValueError("texto deve ser nao vazio")
        if not isinstance(self.resultado, ResultadoRecuperacao):
            raise TypeError("resultado deve ser ResultadoRecuperacao")
        esperado = self.resultado.estado is not EstadoRecuperacao.EVIDENCIA
        if self.revisao_necessaria is not esperado:
            raise ValueError("revisao_necessaria deve refletir o estado da recuperacao")
        if not isinstance(self.limitacoes, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.limitacoes
        ):
            raise TypeError("limitacoes deve ser tupla de textos nao vazios")
        if len(set(self.limitacoes)) != len(self.limitacoes):
            raise ValueError("limitacoes nao pode conter duplicidades")


def construir_resposta_fundamentada(
    texto: str,
    resultado: ResultadoRecuperacao,
    *,
    limitacoes: tuple[str, ...] = (),
) -> RespostaFundamentada:
    """Constrói resposta somente quando o estado de recuperação é explícito."""
    if not isinstance(resultado, ResultadoRecuperacao):
        raise TypeError("resultado deve ser ResultadoRecuperacao")
    if resultado.candidatas_revisao and not resultado.evidencias:
        raise ValueError("candidatas sem evidencias aceitas nao podem fundamentar resposta")
    return RespostaFundamentada(
        texto=texto,
        resultado=resultado,
        revisao_necessaria=resultado.estado is not EstadoRecuperacao.EVIDENCIA,
        limitacoes=limitacoes,
    )
