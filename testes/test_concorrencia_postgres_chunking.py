from __future__ import annotations

import os
import threading
from datetime import UTC, datetime
from hashlib import sha256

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
from engenharia_dados.identidade.mapeamento_persistencia_chunking import (
    mapear_resultado_chunking,
)

HASH = "a" * 64


@pytest.fixture(scope="module")
def postgres_factory():
    url = os.environ.get("RF05_PG_TEST_URL")
    if not url:
        pytest.skip("RF05_PG_TEST_URL não configurada")
    engine = None
    try:
        engine = create_engine(url, poolclass=NullPool, future=True)
        with engine.connect() as conn:
            database, version = conn.execute(
                text("SELECT current_database(), version()")
            ).one()
            if database != "rf05_test" or "PostgreSQL 16" not in version:
                pytest.fail("RF05_PG_TEST_URL não aponta para PostgreSQL 16/rf05_test")
    except SQLAlchemyError:
        if engine is not None:
            engine.dispose()
        pytest.fail("PostgreSQL RF05 indisponível (falha de conexão)")
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    yield fabrica
    engine.dispose()


@pytest.fixture
def contexto_postgres(postgres_factory):
    codigo = f"RF05-CONCORRENCIA-{os.urandom(8).hex()}"
    session = postgres_factory()
    ids: dict[str, int | None] = {"geracao": None, "elemento": None, "versao": None, "fonte": None}
    try:
        descritor = DescritorElemento(tipo_elemento="paragrafo", pagina=1)
        texto = "Conteúdo sintético de concorrência"
        identidade = identificar_elemento(descritor, texto)
        ids["fonte"] = session.scalar(
            text(
                "INSERT INTO catalogo_local.fontes_acervo "
                "(codigo_documento, titulo, url_origem, autorizado) "
                "VALUES (:codigo, :titulo, :url, true) RETURNING id"
            ),
            {"codigo": codigo, "titulo": "Documento concorrente sintético", "url": None},
        )
        ids["versao"] = session.scalar(
            text(
                "INSERT INTO acervo_estruturado.documentos_versoes "
                "(fonte_id, numero_versao, sha256, caminho_silo, tamanho_bytes, "
                "metodo_extracao, vigente, nao_confiavel, pii_detectado) "
                "VALUES (:fonte, 1, :sha, :caminho, 10, 'texto', true, false, false) "
                "RETURNING id"
            ),
            {"fonte": ids["fonte"], "sha": HASH, "caminho": "/tmp/rf05-concorrencia"},
        )
        ids["elemento"] = session.scalar(
            text(
                "INSERT INTO acervo_estruturado.documentos_elementos "
                "(versao_documento_id, ordem, tipo_elemento, pagina, conteudo_texto, "
                "elemento_hash, metadados_origem) "
                "VALUES (:versao, 1, 'paragrafo', 1, :texto, :hash, '{}') RETURNING id"
            ),
            {
                "versao": ids["versao"],
                "texto": texto,
                "hash": sha256(f"1:1:None::{texto}".encode()).hexdigest(),
            },
        )
        config = ChunkingConfig(tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100)
        entrada_chunking = ChunkingInput(
            versao_documento_id=ids["versao"],
            documento_sha256=HASH,
            config=config,
            elementos=(
                ElementoChunkInput(
                    elemento_id=ids["elemento"],
                    identidade=identidade,
                    conteudo_normalizado=texto,
                    descritor=descritor,
                ),
            ),
        )
        resultado = chunk_documento(entrada_chunking)
        geracao = DocumentoGeracaoChunking(
            generation_id=resultado.generation_id,
            versao_documento_id=ids["versao"],
            estrategia_versao=config.estrategia_versao,
            versao_algoritmo=config.versao_algoritmo,
            config_canonica=config.representacao_canonica(),
            config_hash=config.config_hash,
            input_hash=entrada_chunking.input_hash,
            versao_serializacao="canonical-json-v1",
            contrato_identidade="chunk-id-v3",
            estado="pendente",
            criado_em=datetime.now(UTC),
        )
        session.add(geracao)
        session.commit()
        ids["geracao"] = geracao.id
        contexto = {
            "codigo": codigo,
            "geracao_id": geracao.id,
            "generation_id": resultado.generation_id,
            "versao_id": ids["versao"],
            "fonte_id": ids["fonte"],
            "resultado": resultado,
        }
        session.close()
        session = None
        yield contexto
    finally:
        if session is not None:
            session.rollback()
            session.close()
        if any(valor is not None for valor in ids.values()):
            limpeza = postgres_factory()
            try:
                if ids["geracao"] is not None:
                    limpeza.execute(
                        text(
                            "DELETE FROM acervo_estruturado.documentos_chunks_spans "
                            "WHERE documento_chunk_id IN (SELECT id FROM acervo_estruturado.documentos_chunks "
                            "WHERE geracao_id = :geracao)"
                        ),
                        {"geracao": ids["geracao"]},
                    )
                    limpeza.execute(
                        text("DELETE FROM acervo_estruturado.documentos_chunks WHERE geracao_id = :geracao"),
                        {"geracao": ids["geracao"]},
                    )
                    limpeza.execute(
                        text(
                            "DELETE FROM acervo_estruturado.documentos_geracoes_chunking_tentativas "
                            "WHERE geracao_id = :geracao"
                        ),
                        {"geracao": ids["geracao"]},
                    )
                    limpeza.execute(
                        text("DELETE FROM acervo_estruturado.documentos_geracoes_chunking WHERE id = :geracao"),
                        {"geracao": ids["geracao"]},
                    )
                if ids["elemento"] is not None:
                    limpeza.execute(
                        text("DELETE FROM acervo_estruturado.documentos_elementos WHERE id = :elemento"),
                        {"elemento": ids["elemento"]},
                    )
                if ids["versao"] is not None:
                    limpeza.execute(
                        text("DELETE FROM acervo_estruturado.documentos_versoes WHERE id = :versao"),
                        {"versao": ids["versao"]},
                    )
                if ids["fonte"] is not None:
                    limpeza.execute(
                        text("DELETE FROM catalogo_local.fontes_acervo WHERE id = :fonte"),
                        {"fonte": ids["fonte"]},
                    )
                limpeza.commit()
            finally:
                limpeza.close()


def _posse(geracao_id: int, generation_id: str, worker: str) -> PosseChunking:
    return PosseChunking(
        geracao_id=geracao_id,
        generation_id=generation_id,
        worker_id=worker,
        fencing_token=1,
        numero_tentativa=1,
    )


def test_postgres_disputa_mesma_geracao_serializa_por_lock(
    postgres_factory, contexto_postgres
):
    contexto = contexto_postgres
    sessao_a = postgres_factory()
    sessao_b = postgres_factory()
    iniciado_b = threading.Event()
    terminou_b = threading.Event()
    resultado_b: list[object] = []

    try:
        tentativa = LeaseRepository(sessao_a).adquirir(
            contexto["geracao_id"], worker_id="worker-a"
        )
        sessao_a.flush()
        posse_b = _posse(
            contexto["geracao_id"], contexto["generation_id"], "worker-b"
        )

        def worker_b() -> None:
            def observar(_conn, _cursor, statement, _params, _ctx, _many):
                if "FOR UPDATE" in statement.upper() and "documentos_geracoes_chunking" in statement:
                    iniciado_b.set()

            event.listen(sessao_b.get_bind(), "before_cursor_execute", observar)
            try:
                LeaseRepository(sessao_b).validar_posse(posse_b)
                resultado_b.append("aceita")
            except Exception as exc:  # noqa: BLE001 - evidência do contrato concorrente
                resultado_b.append(exc)
            finally:
                event.remove(sessao_b.get_bind(), "before_cursor_execute", observar)
                terminou_b.set()

        thread = threading.Thread(target=worker_b)
        thread.start()
        assert iniciado_b.wait(timeout=5)
        assert not terminou_b.wait(timeout=0.25)
        sessao_a.commit()
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert len(resultado_b) == 1
        assert isinstance(resultado_b[0], PosseChunkingInvalida)
        assert any(
            termo in str(resultado_b[0]).lower()
            for termo in ("lease", "estado", "posse", "worker")
        )
        assert tentativa.worker_id == "worker-a"
    finally:
        sessao_a.rollback()
        sessao_b.rollback()
        sessao_a.close()
        sessao_b.close()


def test_postgres_rollback_externo_isola_chunks_e_spans(
    postgres_factory, contexto_postgres
):
    contexto = contexto_postgres
    sessao_a = postgres_factory()
    sessao_b = postgres_factory()
    try:
        tentativa = LeaseRepository(sessao_a).adquirir(
            contexto["geracao_id"], worker_id="worker-a"
        )
        sessao_a.commit()
        entrada = EntradaPersistenciaChunking(
            posse=_posse(contexto["geracao_id"], contexto["generation_id"], "worker-a"),
            versao_documento_id=contexto["versao_id"],
            resultado=contexto["resultado"],
        )
        comandos: list[str] = []

        def observar(_conn, _cursor, statement, _params, _ctx, _many):
            comando = statement.lstrip().split(None, 1)[0].upper()
            if comando in {"INSERT", "UPDATE", "DELETE"}:
                comandos.append(comando)

        event.listen(sessao_a.get_bind(), "before_cursor_execute", observar)
        try:
            repositorio = RepositorioPersistenciaChunkingSQLAlchemy(sessao_a)
            geracao_bloqueada = repositorio.validar_posse(entrada.posse)
            mapeamento = mapear_resultado_chunking(
                entrada.resultado,
                geracao_id=entrada.posse.geracao_id,
                generation_id=entrada.posse.generation_id,
                versao_documento_id=entrada.versao_documento_id,
            )
            repositorio._validar_consistencia_geracao(
                geracao_bloqueada, entrada, mapeamento
            )
            repositorio._validar_fidelidade_mapeamento(entrada, mapeamento)
            repositorio._adicionar_mapeamento_materializado(
                geracao_bloqueada, mapeamento
            )
        finally:
            event.remove(sessao_a.get_bind(), "before_cursor_execute", observar)
        assert comandos == []
        sessao_a.flush()
        assert sessao_b.scalar(select(DocumentoChunk.id).where(DocumentoChunk.geracao_id == contexto["geracao_id"])) is None
        assert sessao_b.scalar(select(DocumentoChunkSpan.id)) is None
        sessao_a.rollback()
        sessao_b.expire_all()
        assert sessao_b.scalar(select(DocumentoChunk.id).where(DocumentoChunk.geracao_id == contexto["geracao_id"])) is None
        assert sessao_b.scalar(select(DocumentoChunkSpan.id)) is None
        assert tentativa.worker_id == "worker-a"
    finally:
        sessao_a.rollback()
        sessao_b.rollback()
        sessao_a.close()
        sessao_b.close()
