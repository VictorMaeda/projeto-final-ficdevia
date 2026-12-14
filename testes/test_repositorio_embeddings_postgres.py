"""Integração PostgreSQL do repositório de embeddings RF05.

Os testes só são executados quando RF05_PG_EMBEDDINGS_URL aponta para o banco
descartável de validação. Todos os registros criados são sintéticos e removidos
em ordem de dependência ao final de cada teste.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
import uuid

import pytest
from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from engenharia_dados.recuperacao import (
    EmbeddingConflitante,
    EmbeddingLegadoNaoVerificado,
    EmbeddingTrecho,
    ErroContratoEmbedding,
    HashEmbeddingIncompativel,
    ModeloEmbeddingNaoEncontrado,
    RepositorioEmbeddings,
    RespostaEmbeddings,
    SolicitacaoEmbeddingTrecho,
    gerar_embeddings_trechos,
)

URL_ENV = "RF05_PG_EMBEDDINGS_URL"
BANCO_ESPERADO = "rf05_embeddings_validation_005_20261213"


@pytest.fixture(scope="session")
def postgres_engine():
    url = os.getenv(URL_ENV)
    if not url:
        pytest.skip(f"{URL_ENV} não definida")
    if BANCO_ESPERADO not in url:
        pytest.fail(f"{URL_ENV} não aponta para o banco descartável esperado")
    engine = create_engine(url, future=True)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == BANCO_ESPERADO
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def dados_sinteticos(postgres_engine):
    sufixo = uuid.uuid4().hex
    base_id = 100_000_000 + (uuid.uuid4().int % 800_000_000)
    ids = {
        "fonte": base_id,
        "versao": base_id + 1,
        "elemento": base_id + 2,
        "trecho": base_id + 3,
        "geracao": base_id + 4,
        "chunk": base_id + 5,
        "span_a": base_id + 6,
        "span_b": base_id + 7,
    }
    modelo = f"rf05-test-{sufixo}"
    conteudo = f"trecho sintético {sufixo}"
    sha256 = hashlib.sha256(conteudo.encode("utf-8")).hexdigest()
    generation_id = hashlib.sha256(f"generation-{sufixo}".encode()).hexdigest()
    chunk_id = hashlib.sha256(f"chunk-{sufixo}".encode()).hexdigest()
    hash_chunk = hashlib.sha256(f"chunk-content-{sufixo}".encode()).hexdigest()
    try:
        with postgres_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO catalogo_local.fontes_acervo
                        (id, codigo_documento, titulo, autorizado)
                    VALUES (:id, :codigo, :titulo, true)
                    """
                ),
                {"id": ids["fonte"], "codigo": f"RF05-{sufixo}", "titulo": "Fonte sintética"},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO acervo_estruturado.documentos_versoes
                        (id, fonte_id, numero_versao, sha256, caminho_silo,
                         tamanho_bytes, metodo_extracao, vigente, nao_confiavel)
                    VALUES (:id, :fonte, 1, :sha, :caminho, :tamanho, 'teste', true, false)
                    """
                ),
                {
                    "id": ids["versao"],
                    "fonte": ids["fonte"],
                    "sha": "b" * 64,
                    "caminho": f"rf05/{sufixo}.txt",
                    "tamanho": len(conteudo.encode()),
                },
            )
            connection.execute(
                text(
                    """
                    INSERT INTO acervo_estruturado.documentos_elementos
                        (id, versao_documento_id, ordem, tipo_elemento, conteudo_texto)
                    VALUES (:id, :versao, 0, 'paragrafo', :conteudo)
                    """
                ),
                {"id": ids["elemento"], "versao": ids["versao"], "conteudo": conteudo},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO public.acervo_trechos
                        (id, elemento_id, ordem, conteudo, referencia_origem,
                         sha256, versao_segmentacao)
                    OVERRIDING SYSTEM VALUE
                    VALUES (:id, :elemento, 0, :conteudo, :origem, :sha, 'rf05-test-v1')
                    """
                ),
                {
                    "id": ids["trecho"],
                    "elemento": ids["elemento"],
                    "conteudo": conteudo,
                    "origem": f"teste/{sufixo}",
                    "sha": sha256,
                },
            )
            connection.execute(
                text(
                    "INSERT INTO public.modelos_embedding (codigo, dimensoes, descricao) VALUES (:codigo, 2, 'modelo sintético')"
                ),
                {"codigo": modelo},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO acervo_estruturado.documentos_geracoes_chunking
                        (id, generation_id, versao_documento_id, estrategia_versao,
                         versao_algoritmo, config_canonica, config_hash, input_hash,
                         versao_serializacao, contrato_identidade)
                    VALUES (:id, :generation_id, :versao, 'teste', 'teste', '{}',
                            :config_hash, :input_hash, '1', 'rf05-test')
                    """
                ),
                {
                    "id": ids["geracao"],
                    "generation_id": generation_id,
                    "versao": ids["versao"],
                    "config_hash": "c" * 64,
                    "input_hash": "d" * 64,
                },
            )
            connection.execute(
                text(
                    """
                    INSERT INTO acervo_estruturado.documentos_chunks
                        (id, geracao_id, versao_documento_id, chunk_id,
                         chunk_fingerprint, conteudo_indexavel, conteudo_hash,
                         config_hash, ordem_apresentacao)
                    VALUES (:id, :geracao, :versao, :chunk_id, :fingerprint,
                            :conteudo, :conteudo_hash, :config_hash, 0)
                    """
                ),
                {
                    "id": ids["chunk"],
                    "geracao": ids["geracao"],
                    "versao": ids["versao"],
                    "chunk_id": chunk_id,
                    "fingerprint": "e" * 64,
                    "conteudo": conteudo,
                    "conteudo_hash": hash_chunk,
                    "config_hash": "c" * 64,
                },
            )
            for span_id, ordem in ((ids["span_a"], 0), (ids["span_b"], 1)):
                connection.execute(
                    text(
                        """
                        INSERT INTO acervo_estruturado.documentos_chunks_spans
                            (id, documento_chunk_id, versao_documento_id, ordem_span,
                             papel, elemento_id, element_anchor)
                        VALUES (:id, :chunk, :versao, :ordem, 'conteudo', :elemento, :anchor)
                        """
                    ),
                    {
                        "id": span_id,
                        "chunk": ids["chunk"],
                        "versao": ids["versao"],
                        "ordem": ordem,
                        "elemento": ids["elemento"],
                        "anchor": f"anchor-{sufixo}-{ordem}",
                    },
                )
                connection.execute(
                    text(
                        """
                        INSERT INTO acervo_estruturado.documentos_chunks_spans_trechos
                            (documento_chunk_span_id, trecho_id, ordem_projecao)
                        VALUES (:span, :trecho, :ordem)
                        """
                    ),
                    {"span": span_id, "trecho": ids["trecho"], "ordem": ordem},
                )
        yield {
            "ids": ids,
            "modelo": modelo,
            "conteudo": conteudo,
            "sha256": sha256,
            "generation_id": generation_id,
            "chunk_id": chunk_id,
        }
    finally:
        # A limpeza usa somente os identificadores desta fixture e funciona
        # também se a preparação falhar antes do yield.
        with postgres_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM public.acervo_embeddings WHERE trecho_id = :id"),
                {"id": ids["trecho"]},
            )
            connection.execute(
                text(
                    "DELETE FROM acervo_estruturado.documentos_chunks_spans_trechos WHERE trecho_id = :id"
                ),
                {"id": ids["trecho"]},
            )
            connection.execute(
                text(
                    "DELETE FROM acervo_estruturado.documentos_chunks_spans WHERE id IN (:a, :b)"
                ),
                {"a": ids["span_a"], "b": ids["span_b"]},
            )
            connection.execute(
                text("DELETE FROM acervo_estruturado.documentos_chunks WHERE id = :id"),
                {"id": ids["chunk"]},
            )
            connection.execute(
                text("DELETE FROM acervo_estruturado.documentos_geracoes_chunking WHERE id = :id"),
                {"id": ids["geracao"]},
            )
            connection.execute(
                text("DELETE FROM public.acervo_trechos WHERE id = :id"),
                {"id": ids["trecho"]},
            )
            connection.execute(
                text("DELETE FROM acervo_estruturado.documentos_elementos WHERE id = :id"),
                {"id": ids["elemento"]},
            )
            connection.execute(
                text("DELETE FROM acervo_estruturado.documentos_versoes WHERE id = :id"),
                {"id": ids["versao"]},
            )
            connection.execute(
                text("DELETE FROM catalogo_local.fontes_acervo WHERE id = :id"),
                {"id": ids["fonte"]},
            )
            connection.execute(
                text("DELETE FROM public.modelos_embedding WHERE codigo = :codigo"),
                {"codigo": modelo},
            )


def _embedding(dados, *, sha256=None, dimensoes=2, vetor=(1.0, 2.0)):
    return EmbeddingTrecho(
        dados["ids"]["trecho"],
        dados["sha256"] if sha256 is None else sha256,
        dados["modelo"],
        dimensoes,
        vetor,
    )


class _ProvedorIntegracao:
    def __init__(self, vetores=((1.0, 2.0),)):
        self.vetores = vetores
        self.chamadas = 0
        self.solicitacoes = []

    def gerar(self, solicitacao):
        self.chamadas += 1
        self.solicitacoes.append(solicitacao)
        return RespostaEmbeddings(solicitacao.modelo_codigo, solicitacao.dimensoes, self.vetores)


def _solicitacao_trecho(dados):
    return SolicitacaoEmbeddingTrecho(
        dados["ids"]["trecho"], dados["conteudo"], "rf05-test-v1", dados["sha256"]
    )


def _session(engine):
    return Session(engine)


def test_persistencia_basica_preserva_vetor_modelo_dimensao_e_hash(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        resultado = RepositorioEmbeddings(sessao).persistir((_embedding(dados_sinteticos),))
        sessao.commit()
        assert resultado.inseridos == (dados_sinteticos["ids"]["trecho"],)
        row = sessao.execute(
            text(
                "SELECT modelo_codigo, dimensoes, embedding::text, conteudo_sha256 "
                "FROM public.acervo_embeddings WHERE trecho_id = :id"
            ),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).one()
        assert row.modelo_codigo == dados_sinteticos["modelo"]
        assert row.dimensoes == 2
        assert row.embedding.replace(" ", "") in {"[1,2]", "[1.0,2.0]"}
        assert row.conteudo_sha256 == dados_sinteticos["sha256"]
    finally:
        sessao.close()


def test_integracao_geracao_real_e_persistencia_preserva_ordem(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    ids_extras = [100_000_000 + (uuid.uuid4().int % 800_000_000) for _ in range(2)]
    registros = []
    try:
        for indice, trecho_id in enumerate(ids_extras, start=1):
            conteudo = f"trecho adicional {indice}-{uuid.uuid4().hex}"
            sha256 = hashlib.sha256(conteudo.encode("utf-8")).hexdigest()
            registros.append((trecho_id, conteudo, sha256))
            with postgres_engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO public.acervo_trechos "
                        "(id, elemento_id, ordem, conteudo, referencia_origem, sha256, versao_segmentacao) "
                        "OVERRIDING SYSTEM VALUE VALUES (:id, :elemento, :ordem, :conteudo, :origem, :sha, 'rf05-test-v1')"
                    ),
                    {
                        "id": trecho_id,
                        "elemento": dados_sinteticos["ids"]["elemento"],
                        "ordem": indice,
                        "conteudo": conteudo,
                        "origem": f"teste/lote-{trecho_id}",
                        "sha": sha256,
                    },
                )
        entradas = [
            _solicitacao_trecho(dados_sinteticos),
            *(
                SolicitacaoEmbeddingTrecho(trecho_id, conteudo, "rf05-test-v1", sha256)
                for trecho_id, conteudo, sha256 in registros
            ),
        ]
        vetores = ((1.0, 2.0), (3.0, 4.0), (5.0, 6.0))
        provedor = _ProvedorIntegracao(vetores)
        gerados = gerar_embeddings_trechos(
            tuple(entradas), provedor,
            modelo_codigo=dados_sinteticos["modelo"], dimensoes=2,
        )
        resultado = RepositorioEmbeddings(sessao).persistir(gerados)
        sessao.commit()
        assert provedor.chamadas == 1
        assert provedor.solicitacoes[0].textos == tuple(entrada.conteudo for entrada in entradas)
        assert [item.trecho_id for item in gerados] == [entrada.trecho_id for entrada in entradas]
        assert [item.vetor for item in gerados] == list(vetores)
        assert resultado.inseridos == tuple(entrada.trecho_id for entrada in entradas)
        row = sessao.execute(
            text(
                "SELECT trecho_id, modelo_codigo, dimensoes, conteudo_sha256 "
                "FROM public.acervo_embeddings WHERE trecho_id = :id"
            ),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).one()
        assert (row.trecho_id, row.modelo_codigo, row.dimensoes, row.conteudo_sha256) == (
            dados_sinteticos["ids"]["trecho"], dados_sinteticos["modelo"], 2, dados_sinteticos["sha256"]
        )
        rows = sessao.execute(
            text(
                "SELECT trecho_id, modelo_codigo, dimensoes, conteudo_sha256 "
                "FROM public.acervo_embeddings WHERE trecho_id IN :ids"
            ).bindparams(bindparam("ids", expanding=True)),
            {"ids": [entrada.trecho_id for entrada in entradas]},
        ).all()
        por_id = {row.trecho_id: row for row in rows}
        assert set(por_id) == {entrada.trecho_id for entrada in entradas}
        assert [por_id[entrada.trecho_id].conteudo_sha256 for entrada in entradas] == [
            entrada.sha256 for entrada in entradas
        ]
        assert all(
            por_id[entrada.trecho_id].modelo_codigo == dados_sinteticos["modelo"]
            and por_id[entrada.trecho_id].dimensoes == 2
            for entrada in entradas
        )
    finally:
        with postgres_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM public.acervo_embeddings WHERE trecho_id IN :ids")
                .bindparams(bindparam("ids", expanding=True)),
                {"ids": ids_extras},
            )
            connection.execute(
                text("DELETE FROM public.acervo_trechos WHERE id IN :ids")
                .bindparams(bindparam("ids", expanding=True)),
                {"ids": ids_extras},
            )
        sessao.rollback()
        sessao.close()


def test_integracao_geracao_e_persistencia_e_idempotente(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        solicitacao = (_solicitacao_trecho(dados_sinteticos),)
        provedor = _ProvedorIntegracao()
        repo = RepositorioEmbeddings(sessao)
        primeiro = repo.persistir(
            gerar_embeddings_trechos(solicitacao, provedor, modelo_codigo=dados_sinteticos["modelo"], dimensoes=2)
        )
        sessao.commit()
        segundo = repo.persistir(
            gerar_embeddings_trechos(solicitacao, provedor, modelo_codigo=dados_sinteticos["modelo"], dimensoes=2)
        )
        sessao.commit()
        assert primeiro.inseridos == (dados_sinteticos["ids"]["trecho"],)
        assert segundo.ja_persistidos == (dados_sinteticos["ids"]["trecho"],)
        assert provedor.chamadas == 2
        assert sessao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 1
    finally:
        sessao.rollback()
        sessao.close()


def test_integracao_falha_do_provider_nao_chama_persistencia(postgres_engine, dados_sinteticos):
    class ProvedorFalho:
        def gerar(self, solicitacao):
            raise RuntimeError("provider indisponivel")

    sessao = _session(postgres_engine)
    persistencia_chamada = False
    try:
        with pytest.raises(RuntimeError, match="provider"):
            gerados = gerar_embeddings_trechos(
                (_solicitacao_trecho(dados_sinteticos),), ProvedorFalho(),
                modelo_codigo=dados_sinteticos["modelo"], dimensoes=2,
            )
            persistencia_chamada = True
            RepositorioEmbeddings(sessao).persistir(gerados)
        assert persistencia_chamada is False
        assert sessao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 0
    finally:
        sessao.rollback()
        sessao.close()


def test_integracao_rollback_externo_remove_embedding_gerado(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    verificacao = _session(postgres_engine)
    try:
        gerados = gerar_embeddings_trechos(
            (_solicitacao_trecho(dados_sinteticos),), _ProvedorIntegracao(),
            modelo_codigo=dados_sinteticos["modelo"], dimensoes=2,
        )
        RepositorioEmbeddings(sessao).persistir(gerados)
        assert verificacao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 0
        sessao.rollback()
        assert verificacao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 0
    finally:
        sessao.rollback()
        verificacao.rollback()
        sessao.close()
        verificacao.close()


def test_integracao_hash_do_trecho_alterado_e_rejeitado(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        sessao.execute(
            text("UPDATE public.acervo_trechos SET conteudo = :conteudo, sha256 = :sha WHERE id = :id"),
            {"conteudo": "conteudo alterado", "sha": "f" * 64, "id": dados_sinteticos["ids"]["trecho"]},
        )
        sessao.commit()
        gerados = gerar_embeddings_trechos(
            (_solicitacao_trecho(dados_sinteticos),), _ProvedorIntegracao(),
            modelo_codigo=dados_sinteticos["modelo"], dimensoes=2,
        )
        with pytest.raises(HashEmbeddingIncompativel):
            RepositorioEmbeddings(sessao).persistir(gerados)
        sessao.rollback()
        assert sessao.execute(
            text(
                "SELECT count(*) FROM public.acervo_embeddings "
                "WHERE trecho_id = :id AND modelo_codigo = :modelo"
            ),
            {"id": dados_sinteticos["ids"]["trecho"], "modelo": dados_sinteticos["modelo"]},
        ).scalar_one() == 0
    finally:
        sessao.rollback()
        sessao.close()


def test_reexecucao_e_idempotente_sem_alterar_vetor(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        repo = RepositorioEmbeddings(sessao)
        repo.persistir((_embedding(dados_sinteticos),))
        sessao.commit()
        original = sessao.execute(
            text("SELECT embedding::text FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one()
        resultado = repo.persistir((_embedding(dados_sinteticos, vetor=(9.0, 9.0)),))
        sessao.commit()
        assert resultado.ja_persistidos == (dados_sinteticos["ids"]["trecho"],)
        assert sessao.execute(
            text("SELECT embedding::text FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == original
    finally:
        sessao.close()


def test_hash_existente_incompativel_rejeita_sem_alterar_registro(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        repo = RepositorioEmbeddings(sessao)
        repo.persistir((_embedding(dados_sinteticos),))
        sessao.commit()
        sessao.execute(
            text("UPDATE public.acervo_embeddings SET conteudo_sha256 = :hash WHERE trecho_id = :id"),
            {"hash": "b" * 64, "id": dados_sinteticos["ids"]["trecho"]},
        )
        sessao.commit()
        with pytest.raises(EmbeddingConflitante):
            repo.persistir((_embedding(dados_sinteticos),))
        sessao.rollback()
        assert sessao.execute(
            text("SELECT conteudo_sha256 FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == "b" * 64
    finally:
        sessao.close()


def test_embedding_legado_sem_hash_e_rejeitado(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        repo = RepositorioEmbeddings(sessao)
        repo.persistir((_embedding(dados_sinteticos),))
        sessao.commit()
        sessao.execute(
            text("UPDATE public.acervo_embeddings SET conteudo_sha256 = NULL WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        )
        sessao.commit()
        with pytest.raises(EmbeddingLegadoNaoVerificado):
            repo.persistir((_embedding(dados_sinteticos),))
        sessao.rollback()
    finally:
        sessao.close()


def test_modelo_inexistente_e_dimensao_incompativel_nao_persistem(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        item = EmbeddingTrecho(
            dados_sinteticos["ids"]["trecho"],
            dados_sinteticos["sha256"],
            "modelo-inexistente",
            2,
            (1.0, 2.0),
        )
        with pytest.raises(ModeloEmbeddingNaoEncontrado):
            RepositorioEmbeddings(sessao).persistir((item,))
        assert sessao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 0
        item_dimensao_incompativel = EmbeddingTrecho(
            dados_sinteticos["ids"]["trecho"],
            dados_sinteticos["sha256"],
            dados_sinteticos["modelo"],
            3,
            (1.0, 2.0, 3.0),
        )
        with pytest.raises(ModeloEmbeddingNaoEncontrado):
            RepositorioEmbeddings(sessao).persistir((item_dimensao_incompativel,))
        with pytest.raises(ErroContratoEmbedding):
            _embedding(dados_sinteticos, dimensoes=3, vetor=(1.0, 2.0))
    finally:
        sessao.rollback()
        sessao.close()


def test_constraint_aceita_null_e_rejeita_hash_invalido(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        with pytest.raises(IntegrityError):
            sessao.execute(
                text(
                    "INSERT INTO public.acervo_embeddings "
                    "(trecho_id, modelo_codigo, dimensoes, embedding, conteudo_sha256) "
                    "VALUES (:trecho, :modelo, 2, CAST('[1,2]' AS public.vector), :hash)"
                ),
                {"trecho": dados_sinteticos["ids"]["trecho"], "modelo": dados_sinteticos["modelo"], "hash": "x" * 64},
            )
        sessao.rollback()
        sessao.execute(
            text(
                "INSERT INTO public.acervo_embeddings "
                "(trecho_id, modelo_codigo, dimensoes, embedding, conteudo_sha256) "
                "VALUES (:trecho, :modelo, 2, CAST('[1,2]' AS public.vector), NULL)"
            ),
            {"trecho": dados_sinteticos["ids"]["trecho"], "modelo": dados_sinteticos["modelo"]},
        )
        sessao.commit()
        assert sessao.execute(
            text("SELECT conteudo_sha256 FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() is None
    finally:
        sessao.rollback()
        sessao.close()


def test_consultar_proveniencia_retorna_todas_as_associacoes(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    try:
        associacoes = RepositorioEmbeddings(sessao).consultar_proveniencia(
            dados_sinteticos["ids"]["trecho"]
        )
        assert [item.span_id for item in associacoes] == [
            dados_sinteticos["ids"]["span_a"],
            dados_sinteticos["ids"]["span_b"],
        ]
        assert all(item.trecho_id == dados_sinteticos["ids"]["trecho"] for item in associacoes)
        assert all(item.chunk_id == dados_sinteticos["chunk_id"] for item in associacoes)
    finally:
        sessao.close()


def test_concorrencia_mesma_chave_exige_rollback_do_segundo_worker(postgres_engine, dados_sinteticos):
    sessao_a = _session(postgres_engine)
    sessao_b = _session(postgres_engine)
    resultado_b = {}
    iniciou_b = threading.Event()

    def worker_b():
        try:
            iniciou_b.set()
            RepositorioEmbeddings(sessao_b).persistir((_embedding(dados_sinteticos),))
            sessao_b.commit()
            resultado_b["status"] = "sucesso"
        except EmbeddingConflitante as exc:
            resultado_b["erro"] = exc
            sessao_b.rollback()

    try:
        RepositorioEmbeddings(sessao_a).persistir((_embedding(dados_sinteticos),))
        thread = threading.Thread(target=worker_b)
        thread.start()
        iniciou_b.wait(timeout=2)
        time.sleep(0.25)
        sessao_a.commit()
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert isinstance(resultado_b.get("erro"), EmbeddingConflitante)
        assert sessao_b.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 1
    finally:
        sessao_a.rollback()
        sessao_b.rollback()
        sessao_a.close()
        sessao_b.close()


def test_rollback_externo_remove_persistencia_sem_commit(postgres_engine, dados_sinteticos):
    sessao = _session(postgres_engine)
    verificacao = _session(postgres_engine)
    try:
        RepositorioEmbeddings(sessao).persistir((_embedding(dados_sinteticos),))
        assert sessao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 1
        assert verificacao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 0
        sessao.rollback()
        assert verificacao.execute(
            text("SELECT count(*) FROM public.acervo_embeddings WHERE trecho_id = :id"),
            {"id": dados_sinteticos["ids"]["trecho"]},
        ).scalar_one() == 0
    finally:
        sessao.rollback()
        verificacao.rollback()
        sessao.close()
        verificacao.close()
