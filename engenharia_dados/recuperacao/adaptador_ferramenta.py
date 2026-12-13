"""Ponte pura entre resultados de ferramentas RF11 e recuperacao RF05."""

from __future__ import annotations

from engenharia_dados.agentes import ErroFerramenta, ResultadoFerramenta, StatusFerramenta

from .contratos_recuperacao import (
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    ResultadoRecuperacao,
)


def _copiar_json(valor):
    if isinstance(valor, dict):
        return {chave: _copiar_json(item) for chave, item in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_copiar_json(item) for item in valor]
    return valor


def _detalhes(resultado: ResultadoFerramenta, erro: ErroFerramenta | None = None) -> dict:
    detalhes = _copiar_json(resultado.metadados)
    if erro is not None:
        chaves_reservadas = {"erro_codigo", "erro_recuperavel", "erro_detalhes"}
        if chaves_reservadas.intersection(detalhes):
            raise ValueError("metadados colidem com campos reservados de erro")
        detalhes["erro_codigo"] = erro.codigo
        detalhes["erro_recuperavel"] = erro.recuperavel
        detalhes["erro_detalhes"] = _copiar_json(erro.detalhes)
    return detalhes


def adaptar_resultado_ferramenta_recuperacao(
    resultado: ResultadoFerramenta,
) -> ResultadoRecuperacao:
    """Converte um resultado tipado de ferramenta sem consultar estado externo."""
    if not isinstance(resultado, ResultadoFerramenta):
        raise TypeError("resultado deve ser ResultadoFerramenta")
    if any(not isinstance(item, EvidenciaRecuperada) for item in resultado.evidencias):
        raise TypeError("evidencias devem ser EvidenciaRecuperada")
    if any(not isinstance(item, CitacaoRecuperada) for item in resultado.citacoes):
        raise TypeError("citacoes devem ser CitacaoRecuperada")

    if resultado.status is StatusFerramenta.SUCESSO:
        if not resultado.evidencias:
            if resultado.citacoes:
                raise ValueError("sucesso sem evidencias nao pode conter citacoes")
            return ResultadoRecuperacao(
                EstadoRecuperacao.AUSENCIA,
                revisao_necessaria=True,
                motivo="ferramenta_sem_evidencia",
                detalhes=_detalhes(resultado),
            )
        return ResultadoRecuperacao(
            EstadoRecuperacao.EVIDENCIA,
            evidencias=tuple(resultado.evidencias),
            citacoes=tuple(resultado.citacoes),
            detalhes=_detalhes(resultado),
        )

    if resultado.evidencias or resultado.citacoes:
        raise ValueError("falha ou revisao nao podem expor evidencias aceitas")
    if resultado.erro is None:
        raise ValueError("resultado nao utilizavel exige erro estruturado")
    estado = (
        EstadoRecuperacao.NAO_CONFIAVEL
        if resultado.status is StatusFerramenta.FALHA
        else EstadoRecuperacao.CONFLITO
    )
    return ResultadoRecuperacao(
        estado,
        revisao_necessaria=True,
        motivo=resultado.erro.mensagem,
        detalhes=_detalhes(resultado, resultado.erro),
    )
