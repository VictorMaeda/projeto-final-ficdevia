from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from backend.banco.conexao import Base
from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_fabrica_sessao_dados
from engenharia_dados.banco.contratos_repositorio_chunking import (
    EstadoGeracaoChunkingInvalido,
    GeracaoChunkingNaoEncontrada,
    PosseChunking,
    PosseChunkingInvalida,
)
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


def test_validar_posse_atualiza_identity_map_e_retorna_geracao(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=5))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    posse = PosseChunking(
        geracao_id=geracao_id,
        generation_id=HASH_C,
        worker_id="worker-a",
        fencing_token=1,
        numero_tentativa=1,
    )

    geracao = repo.validar_posse(posse)

    assert geracao.id == geracao_id
    assert geracao.worker_id == "worker-a"
    tentativa = repo._tentativa_atual(geracao)
    assert tentativa.numero == 1
    assert tentativa.worker_id == "worker-a"


def test_validar_posse_recarrega_geracao_e_tentativa_previamente_carregadas(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=5))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    geracao_carregada = session.get(DocumentoGeracaoChunking, geracao_id)
    tentativa_carregada = session.scalar(select(DocumentoGeracaoChunkingTentativa))
    assert geracao_carregada is not None
    assert tentativa_carregada is not None

    session.execute(
        update(DocumentoGeracaoChunking)
        .where(DocumentoGeracaoChunking.id == geracao_id)
        .values(worker_id="worker-b"),
        execution_options={"synchronize_session": False},
    )
    session.execute(
        update(DocumentoGeracaoChunkingTentativa)
        .where(DocumentoGeracaoChunkingTentativa.geracao_id == geracao_id)
        .values(worker_id="worker-b"),
        execution_options={"synchronize_session": False},
    )
    session.commit()

    posse = PosseChunking(
        geracao_id=geracao_id,
        generation_id=HASH_C,
        worker_id="worker-b",
        fencing_token=1,
        numero_tentativa=1,
    )
    assert repo.validar_posse(posse) is geracao_carregada
    assert geracao_carregada.worker_id == "worker-b"
    assert tentativa_carregada.worker_id == "worker-b"


def test_validar_posse_nao_faz_autoflush_de_alteracoes_locais(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=5))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    geracao = session.get(DocumentoGeracaoChunking, geracao_id)
    tentativa = session.scalar(select(DocumentoGeracaoChunkingTentativa))
    assert geracao is not None
    assert tentativa is not None
    geracao.worker_id = "worker-stale"
    tentativa.worker_id = "worker-stale"

    posse = PosseChunking(
        geracao_id=geracao_id,
        generation_id=HASH_C,
        worker_id="worker-a",
        fencing_token=1,
        numero_tentativa=1,
    )
    assert repo.validar_posse(posse) is geracao
    assert geracao.worker_id == "worker-a"
    assert tentativa.worker_id == "worker-a"


@pytest.mark.parametrize("operacao", ["adquirir", "renovar", "liberar", "cancelar"])
def test_operacoes_bloqueiam_geracao_antes_da_tentativa_e_leem_relogio_depois(
    ambiente, monkeypatch, operacao
):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=1))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    if operacao == "adquirir":
        clock.avancar(minutes=1)

    eventos: list[str] = []
    original_geracao = repo._geracao_bloqueada
    original_tentativa = repo._tentativa_atual
    original_agora = repo._agora

    def geracao_bloqueada(*args, **kwargs):
        eventos.append("geracao")
        return original_geracao(*args, **kwargs)

    def tentativa_atual(*args, **kwargs):
        eventos.append("tentativa")
        return original_tentativa(*args, **kwargs)

    def agora(*args, **kwargs):
        eventos.append("relogio")
        return original_agora(*args, **kwargs)

    monkeypatch.setattr(repo, "_geracao_bloqueada", geracao_bloqueada)
    monkeypatch.setattr(repo, "_tentativa_atual", tentativa_atual)
    monkeypatch.setattr(repo, "_agora", agora)

    if operacao == "adquirir":
        repo.adquirir(geracao_id, worker_id="worker-b")
    elif operacao == "renovar":
        repo.renovar(geracao_id, worker_id="worker-a", fencing_token=1)
    elif operacao == "liberar":
        repo.liberar(geracao_id, worker_id="worker-a", fencing_token=1)
    else:
        repo.cancelar(
            geracao_id,
            worker_id="worker-a",
            fencing_token=1,
            motivo="teste de ordem",
        )

    assert eventos[:3] == ["geracao", "tentativa", "relogio"]


@pytest.mark.parametrize(
    ("alteracao", "esperado"),
    [
        ({"worker_id": "worker-b"}, PosseChunkingInvalida),
        ({"fencing_token": 99}, PosseChunkingInvalida),
        ({"numero_tentativa": 99}, PosseChunkingInvalida),
        ({"generation_id": HASH_A}, PosseChunkingInvalida),
    ],
)
def test_validar_posse_rejeita_identidade_operacional_incorreta(
    ambiente, alteracao, esperado
):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock)
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    valores = {
        "geracao_id": geracao_id,
        "generation_id": HASH_C,
        "worker_id": "worker-a",
        "fencing_token": 1,
        "numero_tentativa": 1,
    }
    valores.update(alteracao)

    with pytest.raises(esperado):
        repo.validar_posse(PosseChunking(**valores))


def test_validar_posse_rejeita_geracao_inexistente(ambiente):
    session, _, clock = ambiente
    repo = LeaseRepository(session, clock=clock)
    posse = PosseChunking(
        geracao_id=999,
        generation_id=HASH_C,
        worker_id="worker-a",
        fencing_token=1,
        numero_tentativa=1,
    )

    with pytest.raises(GeracaoChunkingNaoEncontrada):
        repo.validar_posse(posse)


def test_validar_posse_rejeita_estado_e_lease_expirado(ambiente):
    session, geracao_id, clock = ambiente
    repo = LeaseRepository(session, clock=clock, lease_duration=timedelta(minutes=1))
    repo.adquirir(geracao_id, worker_id="worker-a")
    session.commit()
    posse = PosseChunking(
        geracao_id=geracao_id,
        generation_id=HASH_C,
        worker_id="worker-a",
        fencing_token=1,
        numero_tentativa=1,
    )
    clock.avancar(minutes=1)

    with pytest.raises(PosseChunkingInvalida, match="expirado"):
        repo.validar_posse(posse)

    session.rollback()
    geracao = session.get(DocumentoGeracaoChunking, geracao_id)
    assert geracao is not None
    geracao.estado = "pendente"
    session.commit()
    with pytest.raises(EstadoGeracaoChunkingInvalido):
        repo.validar_posse(posse)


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
