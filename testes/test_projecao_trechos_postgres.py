from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from engenharia_dados.banco.modelos_chunking import DocumentoChunk, DocumentoChunkSpan
from engenharia_dados.banco.projecao_trechos_chunking import projetar_spans_em_trechos
from engenharia_dados.identidade.contratos_chunking import UnidadeOffset
from engenharia_dados.identidade.elementos import calcular_element_content_hash


@pytest.fixture(scope="module")
def postgres_engine():
    url = os.environ.get("RF05_PG_PROJECTION_URL")
    if not url:
        pytest.skip("RF05_PG_PROJECTION_URL não configurada")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as conn:
            banco, versao = conn.execute(
                text("SELECT current_database(), version()")
            ).one()
            tabela = conn.scalar(
                text(
                    "SELECT to_regclass("
                    "'acervo_estruturado.documentos_chunks_spans_trechos')"
                )
            )
            if banco != "rf05_test" or "PostgreSQL 16" not in versao or tabela is None:
                pytest.fail("ambiente RF05 de projeção não está preparado")
    except SQLAlchemyError as exc:
        engine.dispose()
        pytest.fail(f"PostgreSQL RF05 indisponível: {exc}")
    yield engine
    engine.dispose()


def _dados(engine):
    sufixo = uuid4().hex
    versao_id = int(sufixo[:7], 16)
    elemento_id = int(sufixo[7:14], 16)
    generation_id = "a" * 63 + sufixo[-1]
    chunk_id = "b" * 63 + sufixo[-1]
    texto = "Ação  válida\ncom Unicode"
    hash_texto = calcular_element_content_hash(texto)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO acervo_estruturado.documentos_versoes "
                "(id, sha256) VALUES (:id, :hash)"
            ),
            {"id": versao_id, "hash": "c" * 64},
        )
        conn.execute(
            text(
                "INSERT INTO acervo_estruturado.documentos_elementos "
                "(id, versao_documento_id, ordem, conteudo_texto, elemento_hash) "
                "VALUES (:id, :versao, 1, :texto, :hash)"
            ),
            {"id": elemento_id, "versao": versao_id, "texto": texto, "hash": hash_texto},
        )
        geracao = conn.scalar(
            text(
                "INSERT INTO acervo_estruturado.documentos_geracoes_chunking "
                "(generation_id, versao_documento_id, estrategia_versao, "
                "versao_algoritmo, config_canonica, config_hash, input_hash, "
                "versao_serializacao, contrato_identidade) "
                "VALUES (:generation, :versao, 'teste', '1', '{}', :hash, :hash, "
                "'1', 'chunk-id-v3') RETURNING id"
            ),
                {"generation": generation_id, "versao": versao_id, "hash": "2" * 64},
        )
    return versao_id, elemento_id, int(geracao), texto, hash_texto, chunk_id


def _chunk(dados, *, conteudo=None):
    versao_id, elemento_id, geracao_id, texto, hash_texto, chunk_id = dados
    span = DocumentoChunkSpan(
        versao_documento_id=versao_id,
        ordem_span=0,
        papel="conteudo",
        elemento_id=elemento_id,
        element_anchor="e" * 64,
        offset_normalizado_inicio=0,
        offset_normalizado_fim=len(texto),
        unidade_offset=UnidadeOffset.CARACTERES.value,
        hash_conteudo_normalizado=hash_texto,
        parcial=False,
        offsets_mapeados=False,
    )
    chunk = DocumentoChunk(
        geracao_id=geracao_id,
        versao_documento_id=versao_id,
        chunk_id=chunk_id,
        chunk_fingerprint="f" * 64,
        conteudo_indexavel=conteudo or texto,
        conteudo_hash="1" * 64,
        config_hash="2" * 64,
        ordem_apresentacao=0,
        tipo_semantico="paragrafo",
        metadados={},
        contrato_identidade="chunk-id-v3",
    )
    chunk.spans = [span]
    return chunk


def _limpar(engine, dados):
    versao_id, elemento_id, geracao_id, *_ = dados
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM acervo_estruturado.documentos_chunks_spans_trechos "
                "WHERE trecho_id IN (SELECT id FROM public.acervo_trechos "
                "WHERE elemento_id = :id)"
            ),
            {"id": elemento_id},
        )
        conn.execute(
            text("DELETE FROM public.acervo_trechos WHERE elemento_id = :id"),
            {"id": elemento_id},
        )
        conn.execute(
            text(
                "DELETE FROM acervo_estruturado.documentos_geracoes_chunking "
                "WHERE id = :id"
            ),
            {"id": geracao_id},
        )
        conn.execute(
            text("DELETE FROM acervo_estruturado.documentos_elementos WHERE id = :id"),
            {"id": elemento_id},
        )
        conn.execute(
            text("DELETE FROM acervo_estruturado.documentos_versoes WHERE id = :id"),
            {"id": versao_id},
        )


def test_projecao_postgres_primeira_execucao(postgres_engine):
    dados = _dados(postgres_engine)
    try:
        with Session(postgres_engine) as sessao:
            resultado = projetar_spans_em_trechos(
                sessao,
                (_chunk(dados),),
                {dados[1]: dados[3]},
                versoes_elementos={dados[1]: dados[0]},
                versao_segmentacao="rf05-v1",
                referencias_origem={dados[1]: "origem"},
            )
            sessao.flush()
            assert len(resultado.trechos) == 1
            assert len(resultado.associacoes) == 1
            assert sessao.scalar(
                text("SELECT count(*) FROM public.acervo_trechos WHERE elemento_id = :id"),
                {"id": dados[1]},
            ) == 1
            assert sessao.scalar(
                text(
                    "SELECT count(*) FROM acervo_estruturado.documentos_chunks "
                    "WHERE geracao_id = :id"
                ),
                {"id": dados[2]},
            ) == 1
            assert sessao.scalar(
                text(
                    "SELECT count(*) FROM acervo_estruturado.documentos_chunks_spans "
                    "WHERE documento_chunk_id IN (SELECT id FROM "
                    "acervo_estruturado.documentos_chunks WHERE geracao_id = :id)"
                ),
                {"id": dados[2]},
            ) == 1
            assert sessao.scalar(
                text(
                    "SELECT count(*) FROM "
                    "acervo_estruturado.documentos_chunks_spans_trechos "
                    "WHERE trecho_id IN (SELECT id FROM public.acervo_trechos "
                    "WHERE elemento_id = :elemento)"
                ),
                {"elemento": dados[1]},
            ) == 1
            sessao.commit()
    finally:
        _limpar(postgres_engine, dados)


def test_projecao_postgres_repeticao_apos_commit_e_idempotente(postgres_engine):
    dados = _dados(postgres_engine)
    try:
        with Session(postgres_engine) as sessao:
            projetar_spans_em_trechos(
                sessao, (_chunk(dados),), {dados[1]: dados[3]},
                versoes_elementos={dados[1]: dados[0]},
                versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
            )
            sessao.commit()
        with Session(postgres_engine) as sessao:
            resultado = projetar_spans_em_trechos(
                sessao, (_chunk(dados),), {dados[1]: dados[3]},
                versoes_elementos={dados[1]: dados[0]},
                versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
            )
            sessao.flush()
            assert resultado.trechos[0].id is not None
            assert sessao.scalar(text("SELECT count(*) FROM public.acervo_trechos WHERE elemento_id = :id"), {"id": dados[1]}) == 1
            assert sessao.scalar(text("SELECT count(*) FROM acervo_estruturado.documentos_chunks WHERE geracao_id = :id"), {"id": dados[2]}) == 1
            assert sessao.scalar(text("SELECT count(*) FROM acervo_estruturado.documentos_chunks_spans WHERE documento_chunk_id IN (SELECT id FROM acervo_estruturado.documentos_chunks WHERE geracao_id = :id)"), {"id": dados[2]}) == 1
            assert sessao.scalar(text("SELECT count(*) FROM acervo_estruturado.documentos_chunks_spans_trechos WHERE trecho_id IN (SELECT id FROM public.acervo_trechos WHERE elemento_id = :id)"), {"id": dados[1]}) == 1
            sessao.rollback()
    finally:
        _limpar(postgres_engine, dados)


def test_projecao_postgres_rollback_externo_remove_efeitos(postgres_engine):
    dados = _dados(postgres_engine)
    try:
        with Session(postgres_engine) as sessao:
            projetar_spans_em_trechos(
                sessao, (_chunk(dados),), {dados[1]: dados[3]},
                versoes_elementos={dados[1]: dados[0]},
                versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
            )
            sessao.flush()
            sessao.rollback()
        with Session(postgres_engine) as sessao:
            assert sessao.scalar(text("SELECT count(*) FROM public.acervo_trechos WHERE elemento_id = :id"), {"id": dados[1]}) == 0
            assert sessao.scalar(text("SELECT count(*) FROM acervo_estruturado.documentos_chunks WHERE geracao_id = :id"), {"id": dados[2]}) == 0
    finally:
        _limpar(postgres_engine, dados)


def test_projecao_postgres_rejeita_dados_incompativeis(postgres_engine):
    dados = _dados(postgres_engine)
    try:
        with Session(postgres_engine) as sessao:
            projetar_spans_em_trechos(
                sessao, (_chunk(dados),), {dados[1]: dados[3]},
                versoes_elementos={dados[1]: dados[0]},
                versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
            )
            sessao.commit()
        conflito = _chunk(dados, conteudo="conteúdo divergente")
        conflito.spans[0].hash_conteudo_normalizado = calcular_element_content_hash("conteúdo divergente")
        with Session(postgres_engine) as sessao:
            with pytest.raises(ValueError, match="chunk existente diverge"):
                projetar_spans_em_trechos(
                    sessao, (conflito,), {dados[1]: dados[3]},
                    versoes_elementos={dados[1]: dados[0]},
                    versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
                )
            sessao.rollback()
        with Session(postgres_engine) as sessao:
            assert sessao.scalar(text("SELECT count(*) FROM public.acervo_trechos WHERE elemento_id = :id"), {"id": dados[1]}) == 1
            assert sessao.scalar(text("SELECT count(*) FROM acervo_estruturado.documentos_chunks WHERE geracao_id = :id"), {"id": dados[2]}) == 1
    finally:
        _limpar(postgres_engine, dados)


def test_projecao_postgres_rejeita_outra_versao_de_segmentacao(postgres_engine):
    dados = _dados(postgres_engine)
    try:
        with Session(postgres_engine) as sessao:
            projetar_spans_em_trechos(
                sessao, (_chunk(dados),), {dados[1]: dados[3]},
                versoes_elementos={dados[1]: dados[0]},
                versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
            )
            sessao.commit()
        with Session(postgres_engine) as sessao:
            with pytest.raises(ValueError, match="outra versão de segmentação"):
                projetar_spans_em_trechos(
                    sessao, (_chunk(dados),), {dados[1]: dados[3]},
                    versoes_elementos={dados[1]: dados[0]},
                    versao_segmentacao="rf05-v2", referencias_origem={dados[1]: "origem"},
                )
            sessao.rollback()
        with Session(postgres_engine) as sessao:
            assert sessao.scalar(text("SELECT count(*) FROM public.acervo_trechos WHERE elemento_id = :id"), {"id": dados[1]}) == 1
            assert sessao.scalar(text("SELECT count(*) FROM acervo_estruturado.documentos_chunks_spans_trechos WHERE trecho_id IN (SELECT id FROM public.acervo_trechos WHERE elemento_id = :id)"), {"id": dados[1]}) == 1
    finally:
        _limpar(postgres_engine, dados)


def test_projecao_postgres_rejeita_divergencias_de_todos_os_campos_do_span(postgres_engine):
    campos = (
        ("papel", "contexto"),
        ("element_anchor", "x" * 64),
        ("localizacao", {"pagina": 99}),
        ("offset_normalizado_inicio", 1),
        ("offset_normalizado_fim", 2),
        ("unidade_offset", UnidadeOffset.PALAVRAS.value),
        ("offset_original_inicio", 1),
        ("offset_original_fim", 2),
        ("hash_segmento_origem", "y" * 64),
        ("parcial", True),
        ("offsets_mapeados", True),
        ("metadados_mapeamento", {"alterado": True}),
    )
    dados = _dados(postgres_engine)
    try:
        with Session(postgres_engine) as sessao:
            projetar_spans_em_trechos(
                sessao, (_chunk(dados),), {dados[1]: dados[3]},
                versoes_elementos={dados[1]: dados[0]},
                versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
            )
            sessao.commit()
        for campo, valor in campos:
            conflito = _chunk(dados)
            setattr(conflito.spans[0], campo, valor)
            with Session(postgres_engine) as sessao:
                with pytest.raises(ValueError, match="span existente diverge"):
                    projetar_spans_em_trechos(
                        sessao, (conflito,), {dados[1]: dados[3]},
                        versoes_elementos={dados[1]: dados[0]},
                        versao_segmentacao="rf05-v1", referencias_origem={dados[1]: "origem"},
                    )
                sessao.rollback()
    finally:
        _limpar(postgres_engine, dados)
