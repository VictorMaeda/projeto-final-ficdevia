"""Serviço puro para gerar texto de minuta a partir de indicadores calculados."""

from __future__ import annotations

from typing import Protocol

from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

from .contratos_indicadores import (
    EstadoIndicadores,
    MinutaGerencial,
    ProvedorMinutaEstruturada,
    RespostaMinutaEstruturada,
    SnapshotIndicadores,
)


class ProvedorTexto(Protocol):
    def gerar(self, instrucao: str) -> str:
        """Gera texto sem conhecer os contratos de indicadores."""
        ...


def _json_snapshot(snapshot: SnapshotIndicadores, limitacoes: tuple[str, ...]) -> str:
    dados = {
        "periodo": {"inicio": snapshot.periodo.inicio.isoformat(), "fim": snapshot.periodo.fim.isoformat()},
        "filtros": {
            "categorias": list(snapshot.filtros.categorias),
            "situacoes": list(snapshot.filtros.situacoes),
            "canais_origem": list(snapshot.filtros.canais_origem),
        },
        "versao_dados": snapshot.versao_dados,
        "estado": snapshot.estado.value,
        "motivo": snapshot.motivo,
        "batch_id": snapshot.batch_id,
        "indicadores": snapshot.indicadores,
        "denominadores": snapshot.denominadores,
        "limitacoes": list(limitacoes),
    }
    return canonical_json_bytes(dados).decode("utf-8")


def gerar_minuta_gerencial(
    snapshot: SnapshotIndicadores,
    provedor: ProvedorTexto,
    *,
    limitacoes: tuple[str, ...] = (),
) -> MinutaGerencial:
    """Gera apenas a redação, mantendo cálculo e validação na aplicação."""
    if not isinstance(snapshot, SnapshotIndicadores):
        raise TypeError("snapshot deve ser SnapshotIndicadores")
    if not isinstance(limitacoes, tuple):
        raise TypeError("limitacoes deve ser tupla")
    instrucao = (
        "Redija uma minuta gerencial objetiva usando exclusivamente o snapshot JSON abaixo. "
        "Nao invente numeros, tendencias ou causalidade; preserve limitacoes e indique revisao "
        "quando o estado estiver ausente. Snapshot: "
        + _json_snapshot(snapshot, limitacoes)
    )
    texto = provedor.gerar(instrucao)
    if not isinstance(texto, str) or not texto.strip():
        raise ValueError("provedor deve retornar texto nao vazio")
    return MinutaGerencial(
        snapshot=snapshot,
        texto=texto,
        limitacoes=limitacoes,
        revisao_necessaria=snapshot.revisao_necessaria or snapshot.estado is EstadoIndicadores.AUSENTE,
    )


def gerar_minuta_gerencial_estruturada(
    snapshot: SnapshotIndicadores,
    provedor: ProvedorMinutaEstruturada,
    *,
    limitacoes: tuple[str, ...] = (),
) -> MinutaGerencial:
    """Valida referências estruturadas antes de construir uma minuta textual."""
    if not isinstance(snapshot, SnapshotIndicadores):
        raise TypeError("snapshot deve ser SnapshotIndicadores")
    if not isinstance(limitacoes, tuple):
        raise TypeError("limitacoes deve ser tupla")
    instrucao = (
        "Gere uma minuta e informe indicadores_referenciados usando exclusivamente o snapshot JSON. "
        "Nao invente numeros, tendencias ou causalidade. Snapshot: "
        + _json_snapshot(snapshot, limitacoes)
    )
    resposta = provedor.gerar_minuta(instrucao)
    if not isinstance(resposta, RespostaMinutaEstruturada):
        raise TypeError("provedor deve retornar RespostaMinutaEstruturada")
    esperados = snapshot.indicadores
    referenciados = resposta.indicadores_referenciados
    if snapshot.estado is EstadoIndicadores.AUSENTE:
        if referenciados:
            raise ValueError("snapshot ausente nao pode referenciar indicadores")
    elif set(referenciados) != set(esperados):
        raise ValueError("indicadores referenciados devem corresponder ao snapshot")
    for chave, valor in referenciados.items():
        if canonical_json_bytes(valor) != canonical_json_bytes(esperados[chave]):
            raise ValueError(f"indicador divergente: {chave}")
    return MinutaGerencial(
        snapshot=snapshot,
        texto=resposta.texto,
        limitacoes=limitacoes,
        revisao_necessaria=snapshot.revisao_necessaria or snapshot.estado is EstadoIndicadores.AUSENTE,
    )
