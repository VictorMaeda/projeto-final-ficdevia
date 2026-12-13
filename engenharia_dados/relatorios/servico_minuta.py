"""Serviço puro para gerar texto de minuta a partir de indicadores calculados."""

from __future__ import annotations

from typing import Protocol

from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

from .contratos_indicadores import EstadoIndicadores, MinutaGerencial, SnapshotIndicadores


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
