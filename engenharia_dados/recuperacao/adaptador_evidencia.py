"""Adaptação pura de snapshots documentais para evidências de recuperação."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from .contratos_recuperacao import CitacaoRecuperada, EvidenciaRecuperada, JSONValue
from .politica_elegibilidade import (
    DecisaoElegibilidade,
    MotivoElegibilidade,
    SnapshotElegibilidade,
    avaliar_elegibilidade,
)


@dataclass(frozen=True)
class SnapshotEvidenciaRecuperacao:
    elegibilidade: SnapshotElegibilidade
    conteudo: str
    ordem: int
    citacoes: tuple[CitacaoRecuperada, ...] = ()
    codigo_documento: str | None = None
    titulo_fonte: str | None = None
    sha256_documento: str | None = None
    secao: str | None = None
    metadados: dict[str, JSONValue] | None = None
    relevancia: float | None = None
    servicos_relacionados: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.servicos_relacionados, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.servicos_relacionados
        ):
            raise TypeError("servicos_relacionados deve ser tupla de textos nao vazios")
        if len(set(self.servicos_relacionados)) != len(self.servicos_relacionados):
            raise ValueError("servicos_relacionados nao pode conter duplicidades")


class CandidatoInelegivel(ValueError):
    """Indica que o snapshot foi rejeitado pela política de elegibilidade."""

    def __init__(self, decisao: DecisaoElegibilidade) -> None:
        self.decisao = decisao
        super().__init__(f"candidato inelegivel: {decisao.motivo.value}")


def adaptar_snapshot_evidencia(
    snapshot: SnapshotEvidenciaRecuperacao,
) -> EvidenciaRecuperada:
    """Converte um único snapshot elegível sem consultar ou ordenar candidatos."""
    if not isinstance(snapshot, SnapshotEvidenciaRecuperacao):
        raise TypeError("snapshot deve ser SnapshotEvidenciaRecuperacao")
    decisao = avaliar_elegibilidade(snapshot.elegibilidade)
    if not decisao.elegivel:
        raise CandidatoInelegivel(decisao)
    dados = snapshot.elegibilidade
    if any(
        citacao.versao_documento_id != dados.versao_documento_id
        or citacao.chunk_id != dados.chunk_id
        for citacao in snapshot.citacoes
    ):
        raise CandidatoInelegivel(
            DecisaoElegibilidade(False, MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE)
        )
    return EvidenciaRecuperada(
        versao_documento_id=dados.versao_documento_id,
        chunk_id=dados.chunk_id,
        chunk_fingerprint=dados.chunk_fingerprint,
        generation_id=dados.generation_id,
        conteudo=snapshot.conteudo,
        ordem=snapshot.ordem,
        citacoes=tuple(snapshot.citacoes),
        codigo_documento=snapshot.codigo_documento,
        titulo_fonte=snapshot.titulo_fonte,
        sha256_documento=snapshot.sha256_documento,
        secao=snapshot.secao,
        metadados=deepcopy(snapshot.metadados or {}),
        relevancia=snapshot.relevancia,
        servicos_relacionados=tuple(snapshot.servicos_relacionados),
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )
