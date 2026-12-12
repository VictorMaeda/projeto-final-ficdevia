from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from backend.banco.conexao import Base
from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_fabrica_sessao_dados
from engenharia_dados.banco.modelos_chunking import (
    DocumentoGeracaoChunking,
    DocumentoGeracaoChunkingTentativa,
)
from engenharia_dados.banco.modelos_dados import DocumentoVersao, FonteAcervo
from engenharia_dados.banco.repositorio_chunking import LeaseError, LeaseRepository

HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64


class Relogio:
    def __init__(self) -> None:
        self.valor = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.valor

    def avancar(self, **kwargs: int) -> None:
        self.valor += timedelta(**kwargs)


@pytest.fixture
def ambiente():
    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica() as session:
        fonte = FonteAcervo(
            codigo_documento="DOC-LEASE",
            titulo="Documento lease",
            orgao="SEDUC",
            tipo="norma",
            formato="txt",
        )
        versao = DocumentoVersao(
            fonte=fonte,
            numero_versao=1,
            sha256=HASH_A,
            caminho_silo="/tmp/lease.txt",
            tamanho_bytes=1,
        )
        geracao = DocumentoGeracaoChunking(
            generation_id=HASH_C,
            versao_documento_id=1,
            estrategia_versao="chunking-v1",
            versao_algoritmo="chunking-v1",
            config_canonica={"contrato": "chunking-config-v1"},
            config_hash=HASH_A,
            input_hash=HASH_B,
            versao_serializacao="canonical-json-v1",
            contrato_identidade="chunk-id-v3",
        )
        session.add_all([fonte, versao])
        session.flush()
        geracao.versao_documento_id = versao.id
        session.add(geracao)
        session.commit()
        yield session, geracao.id, Relogio()
    engine.dispose()


def test_aquisicao_incrementa_tentativa_token_e_registra_posse(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=5))

    tentativa = repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()

    geracao = session.get(DocumentoGeracaoChunking, geracao_id)
    assert geracao is not None
    assert geracao.estado == "processando"
    assert geracao.tentativa_atual == 1
    assert geracao.fencing_token == 1
    assert geracao.worker_id == "worker-a"
    assert geracao.lease_expires_at == clock.valor + timedelta(minutes=5)
    assert tentativa.estado == "processando"
    assert tentativa.numero == 1


def test_renovacao_mantem_token_e_atualiza_heartbeat(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=5))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    clock.avancar(minutes=1)

    tentativa = repo.renovar(geracao_id, worker_id="worker-a", fencing_token=1)
    session.commit()

    assert tentativa.fencing_token == 1
    assert tentativa.heartbeat_em == clock.valor
    assert tentativa.lease_expires_at == clock.valor + timedelta(minutes=5)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"worker_id": "worker-b", "fencing_token": 1},
        {"worker_id": "worker-a", "fencing_token": 99},
    ],
)
def test_renovacao_rejeita_posse_incorreta(ambiente, kwargs):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock)
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()

    with pytest.raises(LeaseError, match="posse atual"):
        repo.renovar(geracao_id, **kwargs)


def test_renovacao_rejeita_lease_expirado(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=1))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    clock.avancar(minutes=1)

    with pytest.raises(LeaseError, match="expirado"):
        repo.renovar(geracao_id, worker_id="worker-a", fencing_token=1)


def test_liberacao_retorna_geracao_a_pendente_e_fecha_tentativa(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock)
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()

    tentativa = repo.liberar(geracao_id, worker_id="worker-a", fencing_token=1)
    session.commit()

    geracao = session.get(DocumentoGeracaoChunking, geracao_id)
    assert geracao is not None
    assert geracao.estado == "pendente"
    assert geracao.worker_id is None
    assert geracao.lease_expires_at is None
    assert tentativa.estado == "liberada"
    assert tentativa.finalizada_em == clock.valor


def test_cancelamento_fecha_tentativa_e_impede_nova_aquisicao(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock)
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()

    geracao = repo.cancelar(
        geracao_id,
        worker_id="worker-a",
        fencing_token=1,
        motivo="cancelamento solicitado",
    )
    session.commit()

    assert geracao.estado == "cancelada"
    assert geracao.motivo_cancelamento == "cancelamento solicitado"
    with pytest.raises(LeaseError, match="não permite"):
        repo.adquirir(geracao_id, worker_id="worker-b")


def test_retomada_de_falha_exige_token_e_justificativa(ambiente):
    session, geracao_id, clock = ambiente
    geracao = session.get(DocumentoGeracaoChunking, geracao_id)
    assert geracao is not None
    geracao.estado = "processando"
    session.commit()
    geracao.estado = "falha"
    session.commit()
    repo = LeaseRepository(session, clock=clock)

    with pytest.raises(LeaseError, match="token atual"):
        repo.adquirir(geracao_id, worker_id="worker-b", fencing_token_observado=99, justificativa_retomada="x")
    with pytest.raises(LeaseError, match="justificativa"):
        repo.adquirir(geracao_id, worker_id="worker-b", fencing_token_observado=0)

    tentativa = repo.adquirir(
        geracao_id,
        worker_id="worker-b",
        fencing_token_observado=0,
        justificativa_retomada="reprocessar após falha transitória",
    )
    session.commit()
    assert tentativa.fencing_token == 1
    assert tentativa.metadados_diagnostico == {
        "justificativa_retomada": "reprocessar após falha transitória"
    }


def test_retomada_incrementa_token_e_expira_tentativa_anterior(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=1))
    primeira = repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    clock.avancar(minutes=1)
    segunda = repo.adquirir(geracao_id, worker_id="worker-b")
    session.commit()

    assert primeira.estado == "expirada"
    assert segunda.numero == 2
    assert segunda.fencing_token == 2


def test_worker_antigo_nao_pode_liberar_apos_nova_posse(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=1))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    clock.avancar(minutes=1)
    repo.adquirir(geracao_id, worker_id="worker-b")
    session.commit()

    with pytest.raises(LeaseError):
        repo.liberar(geracao_id, worker_id="worker-a", fencing_token=1)


def test_aquisicao_terminal_e_rejeitada(ambiente):
    session, geracao_id, clock = ambiente
    geracao = session.get(DocumentoGeracaoChunking, geracao_id)
    assert geracao is not None
    geracao.estado = "cancelada"
    geracao.motivo_cancelamento = "teste"
    geracao.cancelado_em = clock.valor
    session.commit()
    repo = LeaseRepository(session, clock=clock)

    with pytest.raises(LeaseError, match="não permite"):
        repo.adquirir(geracao_id, worker_id="worker-a")


def test_operacao_invalida_nao_modifica_geracao(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock)
    with pytest.raises(LeaseError):
        repo.cancelar(geracao_id, worker_id="worker-a", fencing_token=0, motivo="")
    geracao = session.get(DocumentoGeracaoChunking, geracao_id)
    assert geracao is not None
    assert geracao.estado == "pendente"
    assert geracao.tentativa_atual == 0
    assert session.scalars(select(DocumentoGeracaoChunkingTentativa)).all() == []
