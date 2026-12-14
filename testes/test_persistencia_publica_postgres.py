from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from engenharia_dados.banco.contratos_repositorio_chunking import (
    EntradaPersistenciaChunking,
    PosseChunking,
    PosseChunkingInvalida,
)
from engenharia_dados.banco.modelos_chunking import (
    DocumentoChunk,
    DocumentoChunkSpan,
    DocumentoGeracaoChunking,
)
from engenharia_dados.banco.modelos_dados import (
    DocumentoElemento,
    DocumentoVersao,
    FonteAcervo,
)
from engenharia_dados.banco.repositorio_chunking import LeaseRepository
from engenharia_dados.banco.repositorio_persistencia_chunking import (
    RepositorioPersistenciaChunkingSQLAlchemy,
)
from engenharia_dados.identidade.chunking import chunk_documento
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingConfig,
    ChunkingInput,
    DescritorElemento,
    ElementoChunkInput,
)
from engenharia_dados.identidade.elementos import identificar_elemento

HASH = "b" * 64


@pytest.fixture(scope="module")
def postgres_factory():
    url = os.environ.get("RF05_PG_PUBLIC_FLOW_URL")
    if not url:
        pytest.skip("RF05_PG_PUBLIC_FLOW_URL não configurada")
    engine = create_engine(url, poolclass=NullPool, future=True)
    try:
        with engine.connect() as conn:
            database, version = conn.execute(
                text("SELECT current_database(), version()")
            ).one()
            if database != "rf05_publicflow" or "PostgreSQL 16" not in version:
                pytest.fail(
                    "RF05_PG_PUBLIC_FLOW_URL não aponta para PostgreSQL 16/rf05_publicflow"
                )
    except SQLAlchemyError as exc:
        engine.dispose()
        pytest.fail(f"PostgreSQL RF05 indisponível: {exc}")
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    yield fabrica
    engine.dispose()


@pytest.fixture
def contexto_publicflow(postgres_factory):
    codigo = f"RF05-PUBLIC-{os.urandom(8).hex()}"
    sessao = postgres_factory()
    texto = "Conteúdo sintético do fluxo público RF05"
    descritor = DescritorElemento(tipo_elemento="paragrafo", pagina=1)
    identidade = identificar_elemento(descritor, texto)
    fonte = FonteAcervo(
        codigo_documento=codigo,
        titulo="Documento RF05 sintético",
        orgao="SEDUC-MT",
        tipo="normativo",
        formato="txt",
        url_origem=None,
        autorizado=True,
        servicos_relacionados=[],
    )
    sessao.add(fonte)
    sessao.flush()
    versao = DocumentoVersao(
        fonte_id=fonte.id,
        numero_versao=1,
        sha256=HASH,
        caminho_silo="/tmp/rf05-publicflow",
        tamanho_bytes=len(texto.encode()),
        metodo_extracao="texto",
        vigente=True,
        nao_confiavel=False,
        pii_detectado=False,
    )
    sessao.add(versao)
    sessao.flush()
    elemento = DocumentoElemento(
        versao_documento_id=versao.id,
        ordem=1,
        tipo_elemento="paragrafo",
        pagina=1,
        conteudo_texto=texto,
        elemento_hash=identidade.element_content_hash,
        metadados_origem={},
    )
    sessao.add(elemento)
    sessao.flush()
    config = ChunkingConfig(tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100)
    resultado = chunk_documento(
        ChunkingInput(
            versao_documento_id=versao.id,
            documento_sha256=HASH,
            config=config,
            elementos=(
                ElementoChunkInput(
                    elemento_id=elemento.id,
                    identidade=identidade,
                    conteudo_normalizado=texto,
                    descritor=descritor,
                ),
            ),
        )
    )
    geracao = DocumentoGeracaoChunking(
        generation_id=resultado.generation_id,
        versao_documento_id=versao.id,
        estrategia_versao=config.estrategia_versao,
        versao_algoritmo=config.versao_algoritmo,
        config_canonica=config.representacao_canonica(),
        config_hash=config.config_hash,
        input_hash=resultado.input_hash,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
        estado="pendente",
        criado_em=datetime.now(UTC),
    )
    sessao.add(geracao)
    sessao.commit()
    contexto = {
        "geracao_id": geracao.id,
        "generation_id": resultado.generation_id,
        "versao_id": versao.id,
        "fonte_id": fonte.id,
        "resultado": resultado,
    }
    sessao.close()
    try:
        yield contexto
    finally:
        limpeza = postgres_factory()
        try:
            geracao_db = limpeza.get(
                DocumentoGeracaoChunking, contexto["geracao_id"]
            )
            if geracao_db is not None:
                limpeza.delete(geracao_db)
            fonte_db = limpeza.get(FonteAcervo, contexto["fonte_id"])
            if fonte_db is not None:
                limpeza.delete(fonte_db)
            limpeza.commit()
        finally:
            limpeza.close()


def _posse(contexto: dict[str, object]) -> PosseChunking:
    return PosseChunking(
        geracao_id=contexto["geracao_id"],
        generation_id=contexto["generation_id"],
        worker_id="worker-publicflow",
        fencing_token=1,
        numero_tentativa=1,
    )


def _aguardar_expiracao(sessao, geracao_id: int, timeout: float = 5.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        agora, expira_em = sessao.execute(
            text(
                "SELECT clock_timestamp(), lease_expires_at "
                "FROM acervo_estruturado.documentos_geracoes_chunking "
                "WHERE id = :id"
            ),
            {"id": geracao_id},
        ).one()
        if agora >= expira_em:
            return
        time.sleep(0.01)
    raise AssertionError("lease não expirou dentro do limite usando clock_timestamp()")


def test_persistir_chunks_publico_flush_e_rollback_externo(
    postgres_factory, contexto_publicflow
):
    sessao_a = postgres_factory()
    sessao_b = postgres_factory()
    contexto = contexto_publicflow
    comandos: list[str] = []

    def observar(_conn, _cursor, statement, _params, _ctx, _many):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    try:
        tentativa = LeaseRepository(sessao_a).adquirir(
            contexto["geracao_id"], worker_id="worker-publicflow"
        )
        entrada = EntradaPersistenciaChunking(
            posse=_posse(contexto),
            versao_documento_id=contexto["versao_id"],
            resultado=contexto["resultado"],
        )
        event.listen(sessao_a.get_bind(), "before_cursor_execute", observar)
        try:
            RepositorioPersistenciaChunkingSQLAlchemy(sessao_a).persistir_chunks(entrada)
        finally:
            event.remove(sessao_a.get_bind(), "before_cursor_execute", observar)

        novos = list(sessao_a.new)
        assert any(isinstance(objeto, DocumentoChunk) for objeto in novos)
        assert any(isinstance(objeto, DocumentoChunkSpan) for objeto in novos)
        assert comandos == []

        sessao_a.flush()
        assert sessao_b.scalar(
            select(DocumentoChunk.id).where(
                DocumentoChunk.geracao_id == contexto["geracao_id"]
            )
        ) is None
        assert sessao_b.scalar(select(DocumentoChunkSpan.id)) is None

        sessao_a.rollback()
        sessao_b.expire_all()
        assert sessao_b.scalar(
            select(DocumentoChunk.id).where(
                DocumentoChunk.geracao_id == contexto["geracao_id"]
            )
        ) is None
        assert sessao_b.scalar(select(DocumentoChunkSpan.id)) is None
        assert tentativa.worker_id == "worker-publicflow"
    finally:
        sessao_a.rollback()
        sessao_b.rollback()
        sessao_a.close()
        sessao_b.close()


def test_postgres_expiracao_transfere_posse_e_incrementa_fencing(
    postgres_factory, contexto_publicflow
):
    contexto = contexto_publicflow
    sessao_a = postgres_factory()
    sessao_b = postgres_factory()
    try:
        tentativa_a = LeaseRepository(
            sessao_a, lease_duration=timedelta(milliseconds=100)
        ).adquirir(contexto["geracao_id"], worker_id="worker-a")
        token_a = tentativa_a.fencing_token
        sessao_a.commit()
        _aguardar_expiracao(sessao_a, contexto["geracao_id"])

        tentativa_b = LeaseRepository(sessao_b).adquirir(
            contexto["geracao_id"], worker_id="worker-b"
        )
        sessao_b.commit()

        assert tentativa_b.fencing_token == token_a + 1
        assert tentativa_b.estado == "processando"
        posse_b = PosseChunking(
            geracao_id=contexto["geracao_id"],
            generation_id=contexto["generation_id"],
            worker_id="worker-b",
            fencing_token=tentativa_b.fencing_token,
            numero_tentativa=tentativa_b.numero,
        )
        geracao_b = LeaseRepository(sessao_b).validar_posse(posse_b)
        assert geracao_b.worker_id == "worker-b"
        assert geracao_b.fencing_token == token_a + 1
    finally:
        sessao_a.rollback()
        sessao_b.rollback()
        sessao_a.close()
        sessao_b.close()


def test_postgres_worker_antigo_e_rejeitado_antes_de_persistir(
    postgres_factory, contexto_publicflow
):
    contexto = contexto_publicflow
    sessao_a = postgres_factory()
    sessao_b = postgres_factory()
    comandos_a: list[str] = []

    def observar(_conn, _cursor, statement, _params, _ctx, _many):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos_a.append(comando)

    try:
        tentativa_a = LeaseRepository(
            sessao_a, lease_duration=timedelta(milliseconds=100)
        ).adquirir(contexto["geracao_id"], worker_id="worker-a")
        sessao_a.commit()
        posse_a = PosseChunking(
            geracao_id=contexto["geracao_id"],
            generation_id=contexto["generation_id"],
            worker_id="worker-a",
            fencing_token=tentativa_a.fencing_token,
            numero_tentativa=tentativa_a.numero,
        )
        _aguardar_expiracao(sessao_a, contexto["geracao_id"])
        tentativa_b = LeaseRepository(sessao_b).adquirir(
            contexto["geracao_id"], worker_id="worker-b"
        )
        sessao_b.commit()
        posse_b = PosseChunking(
            geracao_id=contexto["geracao_id"],
            generation_id=contexto["generation_id"],
            worker_id="worker-b",
            fencing_token=tentativa_b.fencing_token,
            numero_tentativa=tentativa_b.numero,
        )
        LeaseRepository(sessao_b).validar_posse(posse_b)
        sessao_b.commit()

        entrada_a = EntradaPersistenciaChunking(
            posse=posse_a,
            versao_documento_id=contexto["versao_id"],
            resultado=contexto["resultado"],
        )
        event.listen(sessao_a.get_bind(), "before_cursor_execute", observar)
        try:
            with pytest.raises(PosseChunkingInvalida):
                RepositorioPersistenciaChunkingSQLAlchemy(sessao_a).persistir_chunks(
                    entrada_a
                )
        finally:
            event.remove(sessao_a.get_bind(), "before_cursor_execute", observar)

        assert comandos_a == []
        sessao_a.rollback()
        geracao_b = LeaseRepository(sessao_b).validar_posse(posse_b)
        assert geracao_b.worker_id == "worker-b"
        assert geracao_b.fencing_token == posse_b.fencing_token
        assert not sessao_a.new
    finally:
        sessao_a.rollback()
        sessao_b.rollback()
        sessao_a.close()
        sessao_b.close()
