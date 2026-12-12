"""Operações transacionais de posse das gerações de chunking."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .contratos_repositorio_chunking import (
    EstadoGeracaoChunkingInvalido,
    GeracaoChunkingNaoEncontrada,
    PosseChunking,
    PosseChunkingInvalida,
)
from .modelos_chunking import (
    DocumentoGeracaoChunking,
    DocumentoGeracaoChunkingTentativa,
)


class LeaseError(RuntimeError):
    """Erro de estado, posse ou autorização de uma operação de lease."""


def _utc_para_comparacao(valor: datetime) -> datetime:
    """Normaliza timestamps retornados por dialetos com ou sem timezone."""
    if valor.tzinfo is None:
        return valor.replace(tzinfo=UTC)
    return valor.astimezone(UTC)


class LeaseRepository:
    """Controla a posse operacional sem persistir chunks ou spans.

    Cada método altera a sessão atual e executa ``flush``. O commit ou rollback
    deve ser decidido pelo contexto transacional chamador, permitindo que a
    aquisição e a tentativa sejam confirmadas atomicamente.
    """

    def __init__(
        self,
        session: Session,
        *,
        clock: Callable[[], datetime] | None = None,
        lease_duration: timedelta = timedelta(minutes=10),
    ) -> None:
        if lease_duration <= timedelta(0):
            raise ValueError("lease_duration deve ser positiva")
        self.session = session
        self.clock = clock
        self.lease_duration = lease_duration

    def _agora(self) -> datetime:
        if self.clock is not None:
            return self.clock()
        bind = self.session.get_bind()
        if bind.dialect.name == "postgresql":
            # Avaliado depois do SELECT FOR UPDATE, sem usar o início da transação.
            return self.session.scalar(select(func.clock_timestamp()))
        return datetime.now(UTC)

    def _geracao_bloqueada(self, geracao_id: int) -> DocumentoGeracaoChunking:
        with self.session.no_autoflush:
            geracao = self.session.scalar(
                select(DocumentoGeracaoChunking)
                .where(DocumentoGeracaoChunking.id == geracao_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        if geracao is None:
            raise LeaseError("geração não encontrada")
        return geracao

    def validar_posse(self, posse: PosseChunking) -> DocumentoGeracaoChunking:
        """Valida posse sob lock e sem confirmar a transação.

        ``populate_existing`` pode substituir alterações ORM locais ainda não
        persistidas; o consumidor deve fornecer uma sessão sem alterações
        pendentes nesses objetos. O chamador controla commit e rollback.
        """
        try:
            geracao = self._geracao_bloqueada(posse.geracao_id)
        except LeaseError as exc:
            raise GeracaoChunkingNaoEncontrada(str(exc)) from exc

        if geracao.generation_id != posse.generation_id:
            raise PosseChunkingInvalida("generation_id nao corresponde a geracao")
        if geracao.estado != "processando":
            raise EstadoGeracaoChunkingInvalido("geracao nao esta processando")
        if geracao.worker_id != posse.worker_id:
            raise PosseChunkingInvalida("worker sem posse atual")
        if geracao.fencing_token != posse.fencing_token:
            raise PosseChunkingInvalida("fencing token sem posse atual")
        if geracao.tentativa_atual != posse.numero_tentativa:
            raise PosseChunkingInvalida("numero da tentativa sem posse atual")
        tentativa = self._tentativa_atual(geracao)
        agora = self._agora()
        if geracao.lease_expires_at is None or _utc_para_comparacao(
            geracao.lease_expires_at
        ) <= _utc_para_comparacao(agora):
            raise PosseChunkingInvalida("lease expirado")

        if tentativa.worker_id != posse.worker_id:
            raise PosseChunkingInvalida("tentativa sem posse atual")
        if tentativa.estado != "processando":
            raise PosseChunkingInvalida("tentativa nao esta processando")
        if tentativa.numero != posse.numero_tentativa:
            raise PosseChunkingInvalida("numero da tentativa sem posse atual")
        if tentativa.lease_expires_at is None or _utc_para_comparacao(
            tentativa.lease_expires_at
        ) <= _utc_para_comparacao(agora):
            raise PosseChunkingInvalida("lease da tentativa expirado")
        return geracao

    @staticmethod
    def _posse_valida(
        geracao: DocumentoGeracaoChunking,
        *,
        worker_id: str,
        fencing_token: int,
        agora: datetime,
    ) -> None:
        if geracao.estado != "processando":
            raise LeaseError("geração não está processando")
        if geracao.worker_id != worker_id or geracao.fencing_token != fencing_token:
            raise LeaseError("worker ou fencing token sem posse atual")
        if geracao.lease_expires_at is None or _utc_para_comparacao(
            geracao.lease_expires_at
        ) <= _utc_para_comparacao(agora):
            raise LeaseError("lease expirado")

    def adquirir(
        self,
        geracao_id: int,
        *,
        worker_id: str,
        fencing_token_observado: int | None = None,
        justificativa_retomada: str | None = None,
    ) -> DocumentoGeracaoChunkingTentativa:
        geracao = self._geracao_bloqueada(geracao_id)

        if geracao.estado == "falha":
            if fencing_token_observado is None or fencing_token_observado != geracao.fencing_token:
                raise LeaseError("retomada exige o fencing token atual")
            if not justificativa_retomada or not justificativa_retomada.strip():
                raise LeaseError("retomada exige justificativa explícita")
        elif geracao.estado == "processando":
            tentativa_anterior = self._tentativa_atual(geracao)
            agora = self._agora()
            if geracao.lease_expires_at is None or _utc_para_comparacao(
                geracao.lease_expires_at
            ) > _utc_para_comparacao(agora):
                raise LeaseError("geração já possui lease válido")
            tentativa_anterior.estado = "expirada"
            tentativa_anterior.finalizada_em = agora
            tentativa_anterior.heartbeat_em = agora
        elif geracao.estado != "pendente":
            raise LeaseError("estado não permite aquisição")

        if geracao.estado in {"falha", "pendente"}:
            agora = self._agora()
        lease_expira = agora + self.lease_duration

        tentativa = DocumentoGeracaoChunkingTentativa(
            geracao=geracao,
            numero=geracao.tentativa_atual + 1,
            worker_id=worker_id,
            fencing_token=geracao.fencing_token + 1,
            estado="processando",
            iniciada_em=agora,
            heartbeat_em=agora,
            lease_expires_at=lease_expira,
            metadados_diagnostico=(
                {"justificativa_retomada": justificativa_retomada.strip()}
                if geracao.estado == "falha"
                else {}
            ),
        )
        geracao.estado = "processando"
        geracao.tentativa_atual = tentativa.numero
        geracao.fencing_token = tentativa.fencing_token
        geracao.worker_id = worker_id
        geracao.lease_expires_at = lease_expira
        geracao.iniciado_em = agora
        geracao.atualizado_em = agora
        self.session.add(tentativa)
        self.session.flush()
        return tentativa

    def _tentativa_atual(
        self, geracao: DocumentoGeracaoChunking
    ) -> DocumentoGeracaoChunkingTentativa:
        with self.session.no_autoflush:
            tentativa = self.session.scalar(
                select(DocumentoGeracaoChunkingTentativa)
                .where(
                    DocumentoGeracaoChunkingTentativa.geracao_id == geracao.id,
                    DocumentoGeracaoChunkingTentativa.fencing_token
                    == geracao.fencing_token,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        if tentativa is None:
            raise LeaseError("tentativa atual não encontrada")
        return tentativa

    def renovar(
        self,
        geracao_id: int,
        *,
        worker_id: str,
        fencing_token: int,
    ) -> DocumentoGeracaoChunkingTentativa:
        geracao = self._geracao_bloqueada(geracao_id)
        tentativa = self._tentativa_atual(geracao)
        agora = self._agora()
        self._posse_valida(
            geracao, worker_id=worker_id, fencing_token=fencing_token, agora=agora
        )
        lease_expira = agora + self.lease_duration
        geracao.lease_expires_at = lease_expira
        geracao.atualizado_em = agora
        tentativa.heartbeat_em = agora
        tentativa.lease_expires_at = lease_expira
        self.session.flush()
        return tentativa

    def liberar(
        self,
        geracao_id: int,
        *,
        worker_id: str,
        fencing_token: int,
    ) -> DocumentoGeracaoChunkingTentativa:
        geracao = self._geracao_bloqueada(geracao_id)
        tentativa = self._tentativa_atual(geracao)
        agora = self._agora()
        self._posse_valida(
            geracao, worker_id=worker_id, fencing_token=fencing_token, agora=agora
        )
        tentativa.estado = "liberada"
        tentativa.finalizada_em = agora
        tentativa.heartbeat_em = agora
        geracao.estado = "pendente"
        geracao.worker_id = None
        geracao.lease_expires_at = None
        geracao.atualizado_em = agora
        self.session.flush()
        return tentativa

    def cancelar(
        self,
        geracao_id: int,
        *,
        worker_id: str,
        fencing_token: int,
        motivo: str,
    ) -> DocumentoGeracaoChunking:
        if not motivo or not motivo.strip():
            raise LeaseError("cancelamento exige motivo")
        geracao = self._geracao_bloqueada(geracao_id)
        tentativa = self._tentativa_atual(geracao)
        agora = self._agora()
        self._posse_valida(
            geracao, worker_id=worker_id, fencing_token=fencing_token, agora=agora
        )
        tentativa.estado = "cancelada"
        tentativa.finalizada_em = agora
        tentativa.heartbeat_em = agora
        tentativa.metadados_diagnostico = {
            **(tentativa.metadados_diagnostico or {}),
            "motivo_cancelamento": motivo.strip(),
        }
        geracao.estado = "cancelada"
        geracao.motivo_cancelamento = motivo.strip()
        geracao.cancelado_em = agora
        geracao.worker_id = None
        geracao.lease_expires_at = None
        geracao.atualizado_em = agora
        self.session.flush()
        return geracao
