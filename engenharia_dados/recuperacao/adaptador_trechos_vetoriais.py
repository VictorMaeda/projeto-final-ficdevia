"""Ponte conservadora entre trechos vetoriais e o contrato de recuperação."""

from __future__ import annotations

from collections.abc import Sequence

from .consulta_vetorial import TrechoVetorial
from .contratos_recuperacao import EstadoRecuperacao, ResultadoRecuperacao


def adaptar_trechos_vetoriais(trechos: Sequence[TrechoVetorial]) -> ResultadoRecuperacao:
    """Converte trechos físicos sem promovê-los a evidências aceitas.

    A consulta vetorial atual não fornece geração, chunk, versão documental ou
    políticas de autorização. Por isso, qualquer retorno não vazio exige revisão
    humana e mantém os dados apenas em ``detalhes``.
    """
    if not isinstance(trechos, (tuple, list)):
        raise TypeError("trechos deve ser uma sequência de TrechoVetorial")
    if any(not isinstance(trecho, TrechoVetorial) for trecho in trechos):
        raise TypeError("trechos deve conter apenas TrechoVetorial")
    detalhes = {
        "trechos": [
            {
                "trecho_id": trecho.trecho_id,
                "conteudo": trecho.conteudo,
                "identificador": trecho.identificador,
                "titulo": trecho.titulo,
                "url_origem": trecho.url_origem,
                "distancia": trecho.distancia,
            }
            for trecho in trechos
        ]
    }
    if not trechos:
        return ResultadoRecuperacao(
            estado=EstadoRecuperacao.AUSENCIA,
            revisao_necessaria=True,
            motivo="consulta vetorial sem trechos retornados",
            detalhes=detalhes,
        )
    return ResultadoRecuperacao(
        estado=EstadoRecuperacao.NAO_CONFIAVEL,
        revisao_necessaria=True,
        motivo="trechos vetoriais sem proveniencia suficiente para evidencia",
        detalhes=detalhes,
    )
