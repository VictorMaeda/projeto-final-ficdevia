from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from engenharia_dados.banco.modelos_chunking import DocumentoChunk, DocumentoChunkSpan
from engenharia_dados.banco.projecao_trechos_chunking import projetar_spans_em_trechos
from engenharia_dados.identidade.contratos_chunking import UnidadeOffset
from engenharia_dados.identidade.elementos import calcular_element_content_hash
from engenharia_dados.recuperacao.consulta_vetorial import SolicitacaoConsultaVetorial
from engenharia_dados.recuperacao.contratos_recuperacao import EntradaRecuperacao, EstadoRecuperacao
from engenharia_dados.recuperacao.executor_postgres import (
    ExecutorRecuperacaoPostgreSQL,
    _combinar_vigencia,
)
from engenharia_dados.recuperacao.selecao import selecionar_evidencias


@pytest.mark.parametrize(
    ("versao", "fonte", "esperado"),
    [(True, True, True), (False, False, False), (None, True, None),
     (True, None, None), (None, None, None), (True, False, None),
     (False, True, None)],
)
def test_combinar_vigencia_preserva_indeterminacao(versao, fonte, esperado):
    assert _combinar_vigencia(versao, fonte) is esperado


@pytest.mark.parametrize(
    "datas",
    [
        "vigencia_inicio = NULL, vigencia_fim = CURRENT_DATE + 1",
        "vigencia_inicio = CURRENT_DATE - 1, vigencia_fim = NULL",
        "vigencia_inicio = NULL, vigencia_fim = NULL",
    ],
)
def test_executor_aceita_limites_temporais_abertos_da_view(postgres_engine, datas):
    dados = _preparar(postgres_engine)
    try:
        with postgres_engine.begin() as conn:
            conn.execute(
                text(f"UPDATE catalogo_local.fontes_acervo SET {datas} WHERE id = :id"),
                {"id": dados[0]},
            )
        with Session(postgres_engine) as sessao:
            resultado = ExecutorRecuperacaoPostgreSQL(sessao).executar(
                SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1)
            )
            assert resultado.estado is EstadoRecuperacao.EVIDENCIA
            assert resultado.evidencias[0].fonte_vigente is True
    finally:
        _limpar(postgres_engine, dados)


@pytest.fixture(scope="module")
def postgres_engine():
    url = os.environ.get("RF05_PG_PROJECTION_URL")
    if not url:
        pytest.skip("RF05_PG_PROJECTION_URL não configurada")
    engine = create_engine(url, poolclass=NullPool)
    yield engine
    engine.dispose()


def _preparar(engine):
    sufixo = uuid4().hex
    fonte_id = int(sufixo[:7], 16)
    versao_id = int(sufixo[7:14], 16)
    elemento_id = int(sufixo[14:21], 16)
    generation = sufixo + uuid4().hex
    chunk_id = uuid4().hex + uuid4().hex
    texto = "Conteúdo recuperável"
    hash_texto = calcular_element_content_hash(texto)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO catalogo_local.fontes_acervo (id, codigo_documento, titulo, autorizado) VALUES (:id, :codigo, 'Fonte teste', true)"), {"id": fonte_id, "codigo": "RF05-" + sufixo[:20]})
        conn.execute(text("INSERT INTO acervo_estruturado.documentos_versoes (id, fonte_id, sha256, vigente, nao_confiavel) VALUES (:id, :fonte, :sha, true, false)"), {"id": versao_id, "fonte": fonte_id, "sha": "c" * 64})
        conn.execute(text("INSERT INTO acervo_estruturado.documentos_elementos (id, versao_documento_id, ordem, conteudo_texto, elemento_hash) VALUES (:id, :versao, 1, :texto, :hash)"), {"id": elemento_id, "versao": versao_id, "texto": texto, "hash": hash_texto})
        geracao_id = conn.scalar(text("INSERT INTO acervo_estruturado.documentos_geracoes_chunking (generation_id, versao_documento_id, estrategia_versao, versao_algoritmo, config_canonica, config_hash, input_hash, versao_serializacao, contrato_identidade, estado) VALUES (:generation, :versao, 'teste', '1', '{}', :config, :input, '1', 'chunk-id-v3', 'concluida') RETURNING id"), {"generation": generation, "versao": versao_id, "config": "2" * 64, "input": "3" * 64})
    chunk = DocumentoChunk(geracao_id=geracao_id, versao_documento_id=versao_id, chunk_id=chunk_id, chunk_fingerprint="d" * 64, conteudo_indexavel=texto, conteudo_hash="e" * 64, config_hash="2" * 64, ordem_apresentacao=0, tipo_semantico="paragrafo", metadados={})
    chunk.spans = [DocumentoChunkSpan(versao_documento_id=versao_id, ordem_span=0, papel="conteudo", elemento_id=elemento_id, element_anchor="f" * 64, offset_normalizado_inicio=0, offset_normalizado_fim=len(texto), unidade_offset=UnidadeOffset.CARACTERES.value, hash_conteudo_normalizado=hash_texto, parcial=False, offsets_mapeados=False)]
    with Session(engine) as sessao:
        resultado = projetar_spans_em_trechos(sessao, (chunk,), {elemento_id: texto}, versoes_elementos={elemento_id: versao_id}, versao_segmentacao="rf05-v1", referencias_origem={elemento_id: "origem"})
        sessao.commit()
        trecho_id = resultado.trechos[0].id
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO public.modelos_embedding (codigo, dimensoes) VALUES ('rf05-test', 2) ON CONFLICT DO NOTHING"))
        conn.execute(text("INSERT INTO public.acervo_embeddings (trecho_id, modelo_codigo, dimensoes, embedding) VALUES (:trecho, 'rf05-test', 2, '[1,0]'::public.vector)"), {"trecho": trecho_id})
    return fonte_id, versao_id, elemento_id, int(geracao_id), trecho_id


def _limpar(engine, dados):
    fonte_id, versao_id, elemento_id, geracao_id, trecho_id = dados
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM public.acervo_embeddings WHERE trecho_id = :id"), {"id": trecho_id})
        conn.execute(text("DELETE FROM public.modelos_embedding WHERE codigo = 'rf05-test' AND NOT EXISTS (SELECT 1 FROM public.acervo_embeddings WHERE modelo_codigo = 'rf05-test')"))
        conn.execute(text("DELETE FROM acervo_estruturado.documentos_chunks_spans_trechos WHERE trecho_id = :id"), {"id": trecho_id})
        conn.execute(text("DELETE FROM public.acervo_trechos WHERE id = :id"), {"id": trecho_id})
        conn.execute(text("DELETE FROM acervo_estruturado.documentos_geracoes_chunking WHERE id = :id"), {"id": geracao_id})
        conn.execute(text("DELETE FROM acervo_estruturado.documentos_elementos WHERE id = :id"), {"id": elemento_id})
        conn.execute(text("DELETE FROM acervo_estruturado.documentos_versoes WHERE id = :id"), {"id": versao_id})
        conn.execute(text("DELETE FROM catalogo_local.fontes_acervo WHERE id = :id"), {"id": fonte_id})


def test_executor_postgres_promove_proveniencia_completa(postgres_engine):
    dados = _preparar(postgres_engine)
    try:
        resultado = ExecutorRecuperacaoPostgreSQL(Session(postgres_engine)).executar(SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1))
        assert resultado.estado is EstadoRecuperacao.EVIDENCIA
        assert len(resultado.evidencias) == 1
        assert len(resultado.evidencias[0].citacoes) == 1
        assert resultado.evidencias[0].citacoes[0].elemento_id == dados[2]
        assert resultado.evidencias[0].metadados["recuperacao"]["trecho_id"] == dados[4]
    finally:
        _limpar(postgres_engine, dados)


def test_executor_postgres_servicos_indisponiveis_geram_candidata_na_selecao(postgres_engine):
    dados = _preparar(postgres_engine)
    try:
        with Session(postgres_engine) as sessao:
            recuperado = ExecutorRecuperacaoPostgreSQL(sessao).executar(
                SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1)
            )
            assert recuperado.evidencias[0].servicos_relacionados is None
            selecionado = selecionar_evidencias(
                EntradaRecuperacao("consulta", servico="SED01"), recuperado.evidencias
            )
            assert selecionado.estado is EstadoRecuperacao.REVISAO_NECESSARIA
            assert not selecionado.evidencias
            assert selecionado.candidatas_revisao[0].citacoes[0].elemento_id == dados[2]
    finally:
        _limpar(postgres_engine, dados)


def test_executor_produz_candidata_apos_vigencia_mudar_entre_leituras(postgres_engine):
    """READ COMMITTED: a view aceita a versão antes de outra transação alterá-la."""
    from engenharia_dados.recuperacao.contratos_recuperacao import MotivoRevisao

    dados = _preparar(postgres_engine)
    alterou = False

    def alterar_antes_da_proveniencia(conn, cursor, statement, parameters, context, executemany):
        nonlocal alterou
        if not alterou and "SELECT a.trecho_id" in statement:
            alterou = True
            with postgres_engine.begin() as outra:
                outra.execute(
                    text("UPDATE acervo_estruturado.documentos_versoes SET vigente = NULL WHERE id = :id"),
                    {"id": dados[1]},
                )

    event.listen(postgres_engine, "before_cursor_execute", alterar_antes_da_proveniencia)
    try:
        with Session(postgres_engine) as sessao:
            resultado = ExecutorRecuperacaoPostgreSQL(sessao).executar(
                SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1)
            )
            assert alterou
            assert resultado.estado is EstadoRecuperacao.REVISAO_NECESSARIA
            assert resultado.revisao_necessaria
            assert not resultado.evidencias
            assert len(resultado.candidatas_revisao) == 1
            candidata = resultado.candidatas_revisao[0]
            assert candidata.motivo is MotivoRevisao.VIGENCIA_INDETERMINADA
            assert candidata.versao_documento_id == dados[1]
            assert candidata.citacoes[0].elemento_id == dados[2]
    finally:
        event.remove(postgres_engine, "before_cursor_execute", alterar_antes_da_proveniencia)
        _limpar(postgres_engine, dados)


def test_executor_postgres_rejeita_trecho_sem_proveniencia(postgres_engine):
    dados = _preparar(postgres_engine)
    try:
        with postgres_engine.begin() as conn:
            conn.execute(text("DELETE FROM acervo_estruturado.documentos_chunks_spans_trechos WHERE trecho_id = :id"), {"id": dados[4]})
        resultado = ExecutorRecuperacaoPostgreSQL(Session(postgres_engine)).executar(SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1))
        assert resultado.estado is EstadoRecuperacao.NAO_CONFIAVEL
    finally:
        _limpar(postgres_engine, dados)


def test_executor_rejeita_associacao_invalida_mesmo_com_associacao_valida(postgres_engine):
    primeiro = _preparar(postgres_engine)
    segundo = None
    try:
        segundo = _preparar(postgres_engine)
        with postgres_engine.begin() as conn:
            conn.execute(
                text("DELETE FROM public.acervo_embeddings WHERE trecho_id = :id"),
                {"id": segundo[4]},
            )
            conn.execute(
                text(
                    "UPDATE acervo_estruturado.documentos_chunks_spans_trechos "
                    "SET trecho_id = :trecho WHERE trecho_id = :outro"
                ),
                {"trecho": primeiro[4], "outro": segundo[4]},
            )
        with Session(postgres_engine) as sessao:
            resultado = ExecutorRecuperacaoPostgreSQL(sessao).executar(
                SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1)
            )
            assert resultado.estado is EstadoRecuperacao.CONFLITO
            assert not resultado.evidencias
            assert "inconsistente" in resultado.motivo
    finally:
        if segundo is not None:
            _limpar(postgres_engine, segundo)
        _limpar(postgres_engine, primeiro)


@pytest.mark.parametrize(
    "alteracao",
    [
        "UPDATE acervo_estruturado.documentos_versoes SET vigente = false WHERE id = :versao",
        "UPDATE acervo_estruturado.documentos_versoes SET vigente = NULL WHERE id = :versao",
        "UPDATE catalogo_local.fontes_acervo SET vigencia_inicio = CURRENT_DATE + 1 WHERE id = :fonte",
        "UPDATE catalogo_local.fontes_acervo SET vigencia_fim = CURRENT_DATE - 1 WHERE id = :fonte",
    ],
)
def test_executor_nao_promove_versao_ou_fonte_fora_da_vigencia(postgres_engine, alteracao):
    dados = _preparar(postgres_engine)
    try:
        with postgres_engine.begin() as conn:
            conn.execute(text(alteracao), {"fonte": dados[0], "versao": dados[1]})
        with Session(postgres_engine) as sessao:
            resultado = ExecutorRecuperacaoPostgreSQL(sessao).executar(
                SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1)
            )
            assert resultado.estado is not EstadoRecuperacao.EVIDENCIA
            assert not resultado.evidencias
    finally:
        _limpar(postgres_engine, dados)


def test_executor_preserva_ordem_vetorial_e_limite(postgres_engine):
    primeiro = _preparar(postgres_engine)
    segundo = None
    try:
        segundo = _preparar(postgres_engine)
        with postgres_engine.begin() as conn:
            conn.execute(
                text("UPDATE public.acervo_embeddings SET embedding = '[0,1]'::public.vector WHERE trecho_id = :id"),
                {"id": segundo[4]},
            )
        with Session(postgres_engine) as sessao:
            executor = ExecutorRecuperacaoPostgreSQL(sessao)
            resultado = executor.executar(SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 2))
            assert resultado.estado is EstadoRecuperacao.EVIDENCIA
            assert [e.metadados["recuperacao"]["trecho_id"] for e in resultado.evidencias] == [primeiro[4], segundo[4]]
            limitado = executor.executar(SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 1))
            assert [e.metadados["recuperacao"]["trecho_id"] for e in limitado.evidencias] == [primeiro[4]]
    finally:
        if segundo is not None:
            _limpar(postgres_engine, segundo)
        _limpar(postgres_engine, primeiro)


def test_executor_deduplica_trechos_do_mesmo_chunk_sem_perder_outro(postgres_engine):
    primeiro = _preparar(postgres_engine)
    segundo = None
    try:
        segundo = _preparar(postgres_engine)
        with Session(postgres_engine) as sessao:
            span = sessao.scalar(text(
                "INSERT INTO acervo_estruturado.documentos_chunks_spans "
                "(documento_chunk_id, versao_documento_id, ordem_span, papel, elemento_id, "
                "element_anchor, parcial, offsets_mapeados) "
                "SELECT documento_chunk_id, versao_documento_id, 1, papel, elemento_id, "
                "element_anchor, false, false FROM acervo_estruturado.documentos_chunks_spans "
                "WHERE documento_chunk_id IN (SELECT id FROM acervo_estruturado.documentos_chunks "
                "WHERE geracao_id = :geracao) RETURNING id"
            ), {"geracao": primeiro[3]})
            trecho = sessao.scalar(text(
                "INSERT INTO public.acervo_trechos (elemento_id, ordem, conteudo, referencia_origem, sha256, versao_segmentacao) "
                "SELECT elemento_id, 1, conteudo, referencia_origem, sha256, versao_segmentacao "
                "FROM public.acervo_trechos WHERE id = :id RETURNING id"
            ), {"id": primeiro[4]})
            sessao.execute(text(
                "INSERT INTO acervo_estruturado.documentos_chunks_spans_trechos "
                "(documento_chunk_span_id, trecho_id) VALUES (:span, :trecho)"
            ), {"span": span, "trecho": trecho})
            sessao.execute(text(
                "INSERT INTO public.acervo_embeddings (trecho_id, modelo_codigo, dimensoes, embedding) "
                "VALUES (:id, 'rf05-test', 2, '[0.9,0.1]'::public.vector)"
            ), {"id": trecho})
            sessao.execute(text("UPDATE public.acervo_embeddings SET embedding = '[0,1]'::public.vector WHERE trecho_id = :id"), {"id": segundo[4]})
            resultado = ExecutorRecuperacaoPostgreSQL(sessao).executar(
                SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 3)
            )
            assert resultado.estado is EstadoRecuperacao.EVIDENCIA
            assert [e.metadados["recuperacao"]["trecho_id"] for e in resultado.evidencias] == [primeiro[4], segundo[4]]
            assert [c.ordem_span for c in resultado.evidencias[0].citacoes] == [0, 1]
            sessao.rollback()
    finally:
        if segundo is not None:
            _limpar(postgres_engine, segundo)
        _limpar(postgres_engine, primeiro)


def test_executor_deduplica_candidatas_do_mesmo_chunk(postgres_engine):
    dados = _preparar(postgres_engine)
    trecho_duplicado = None
    alterou = False

    def tornar_vigencia_indeterminada(conn, cursor, statement, parameters, context, executemany):
        nonlocal alterou
        if not alterou and "SELECT a.trecho_id" in statement:
            alterou = True
            with postgres_engine.begin() as outra:
                outra.execute(
                    text("UPDATE acervo_estruturado.documentos_versoes SET vigente = NULL WHERE id = :id"),
                    {"id": dados[1]},
                )

    try:
        with Session(postgres_engine) as sessao:
            span = sessao.scalar(text(
                "INSERT INTO acervo_estruturado.documentos_chunks_spans "
                "(documento_chunk_id, versao_documento_id, ordem_span, papel, elemento_id, "
                "element_anchor, parcial, offsets_mapeados) "
                "SELECT documento_chunk_id, versao_documento_id, 1, papel, elemento_id, "
                "element_anchor, false, false FROM acervo_estruturado.documentos_chunks_spans "
                "WHERE documento_chunk_id IN (SELECT id FROM acervo_estruturado.documentos_chunks "
                "WHERE geracao_id = :geracao) RETURNING id"
            ), {"geracao": dados[3]})
            trecho_duplicado = sessao.scalar(text(
                "INSERT INTO public.acervo_trechos "
                "(elemento_id, ordem, conteudo, referencia_origem, sha256, versao_segmentacao) "
                "SELECT elemento_id, 1, conteudo, referencia_origem, sha256, versao_segmentacao "
                "FROM public.acervo_trechos WHERE id = :id RETURNING id"
            ), {"id": dados[4]})
            sessao.execute(text(
                "INSERT INTO acervo_estruturado.documentos_chunks_spans_trechos "
                "(documento_chunk_span_id, trecho_id) VALUES (:span, :trecho)"
            ), {"span": span, "trecho": trecho_duplicado})
            sessao.execute(text(
                "INSERT INTO public.acervo_embeddings "
                "(trecho_id, modelo_codigo, dimensoes, embedding) "
                "VALUES (:id, 'rf05-test', 2, '[0.9,0.1]'::public.vector)"
            ), {"id": trecho_duplicado})
            sessao.commit()

        event.listen(postgres_engine, "before_cursor_execute", tornar_vigencia_indeterminada)
        try:
            from engenharia_dados.recuperacao.contratos_recuperacao import MotivoRevisao

            with Session(postgres_engine) as sessao:
                resultado = ExecutorRecuperacaoPostgreSQL(sessao).executar(
                    SolicitacaoConsultaVetorial("rf05-test", 2, (1.0, 0.0), 3)
                )
                assert alterou
                assert resultado.estado is EstadoRecuperacao.REVISAO_NECESSARIA
                assert not resultado.evidencias
                assert len(resultado.candidatas_revisao) == 1
                assert resultado.candidatas_revisao[0].motivo is MotivoRevisao.VIGENCIA_INDETERMINADA
                assert [c.ordem_span for c in resultado.candidatas_revisao[0].citacoes] == [0, 1]
        finally:
            event.remove(postgres_engine, "before_cursor_execute", tornar_vigencia_indeterminada)
    finally:
        if trecho_duplicado is not None:
            with postgres_engine.begin() as conn:
                conn.execute(text("DELETE FROM public.acervo_embeddings WHERE trecho_id = :id"), {"id": trecho_duplicado})
                conn.execute(text("DELETE FROM acervo_estruturado.documentos_chunks_spans_trechos WHERE trecho_id = :id"), {"id": trecho_duplicado})
                conn.execute(text("DELETE FROM public.acervo_trechos WHERE id = :id"), {"id": trecho_duplicado})
        _limpar(postgres_engine, dados)
