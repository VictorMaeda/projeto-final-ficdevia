from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.banco.conexao import Base
from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_fabrica_sessao_dados
from engenharia_dados.banco.modelos_chunking import (
    DocumentoChunk,
    DocumentoChunkSpan,
    DocumentoGeracaoChunking,
    DocumentoGeracaoChunkingTentativa,
)
from engenharia_dados.banco.modelos_dados import DocumentoElemento, DocumentoVersao, FonteAcervo

HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64


@pytest.fixture
def sessao():
    import engenharia_dados.banco.modelos_dados  # noqa: F401

    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica() as session:
        fonte = FonteAcervo(
            codigo_documento="DOC-TESTE",
            titulo="Documento de teste",
            orgao="SEDUC",
            tipo="norma",
            formato="txt",
        )
        versao = DocumentoVersao(
            fonte=fonte,
            numero_versao=1,
            sha256=HASH_A,
            caminho_silo="/tmp/doc.txt",
            tamanho_bytes=10,
        )
        elemento = DocumentoElemento(
            versao_documento=versao,
            ordem=0,
            tipo_elemento="paragrafo",
            conteudo_texto="Conteúdo",
            elemento_hash=HASH_B,
        )
        session.add_all([fonte, versao, elemento])
        session.commit()
        yield session, versao, elemento
    engine.dispose()


def _geracao(versao_id: int, *, estado: str = "pendente") -> DocumentoGeracaoChunking:
    return DocumentoGeracaoChunking(
        generation_id=HASH_C,
        versao_documento_id=versao_id,
        estrategia_versao="chunking-v1",
        versao_algoritmo="chunking-algorithm-v1",
        config_canonica={"contrato": "chunking-config-v1"},
        config_hash=HASH_A,
        input_hash=HASH_B,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
        estado=estado,
        concluido_em=datetime.now(UTC) if estado == "concluida" else None,
        cancelado_em=datetime.now(UTC) if estado == "cancelada" else None,
        erros=[],
        motivo_cancelamento="cancelamento de teste" if estado == "cancelada" else None,
    )


def test_cria_tabelas_e_relacionamentos(sessao):
    session, versao, elemento = sessao
    geracao = _geracao(versao.id)
    chunk = DocumentoChunk(
        geracao=geracao,
        versao_documento_id=versao.id,
        chunk_id=HASH_A,
        chunk_fingerprint=HASH_B,
        conteudo_indexavel="Conteúdo",
        conteudo_hash=HASH_C,
        config_hash=HASH_A,
        ordem_apresentacao=0,
    )
    span = DocumentoChunkSpan(
        chunk=chunk,
        versao_documento_id=versao.id,
        ordem_span=0,
        papel="conteudo",
        elemento_id=elemento.id,
        element_anchor=HASH_A,
        hash_conteudo_normalizado=HASH_C,
    )
    session.add(geracao)
    chunk.spans.append(span)
    session.commit()
    assert session.scalar(select(DocumentoChunk).where(DocumentoChunk.id == chunk.id)) is not None
    assert span.elemento.id == elemento.id


def test_estado_pendente_e_json_defaults_sao_aplicados_antes_da_validacao(sessao):
    session, versao, _ = sessao
    geracao = DocumentoGeracaoChunking(
        generation_id=HASH_C,
        versao_documento_id=versao.id,
        estrategia_versao="chunking-v1",
        versao_algoritmo="chunking-algorithm-v1",
        config_canonica={},
        config_hash=HASH_A,
        input_hash=HASH_B,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
    )
    session.add(geracao)
    session.commit()
    assert geracao.estado == "pendente"
    assert geracao.avisos == []
    assert geracao.erros == []
    assert geracao.metadados_auditoria == {}


@pytest.mark.parametrize("campo", ["estado", "avisos", "erros", "metadados_auditoria"])
def test_none_explicito_nos_campos_com_default_e_rejeitado(sessao, campo):
    session, versao, _ = sessao
    valores = {
        "generation_id": HASH_C,
        "versao_documento_id": versao.id,
        "estrategia_versao": "chunking-v1",
        "versao_algoritmo": "chunking-algorithm-v1",
        "config_canonica": {},
        "config_hash": HASH_A,
        "input_hash": HASH_B,
        "versao_serializacao": "canonical-json-v1",
        "contrato_identidade": "chunk-id-v3",
        campo: None,
    }
    geracao = DocumentoGeracaoChunking(**valores)
    session.add(geracao)
    with pytest.raises((ValueError, TypeError)):
        session.flush()


def test_none_explicito_de_metadados_do_chunk_e_rejeitado(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.flush()
    session.add(
        DocumentoChunk(
            geracao_id=geracao.id,
            versao_documento_id=versao.id,
            chunk_id=HASH_A,
            chunk_fingerprint=HASH_B,
            conteudo_indexavel="x",
            conteudo_hash=HASH_C,
            config_hash=HASH_A,
            ordem_apresentacao=0,
            metadados=None,
        )
    )
    with pytest.raises(TypeError, match="metadados"):
        session.flush()


def test_estado_invalido_nao_e_substituido_por_pendente(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    geracao.estado = "desconhecido"
    session.add(geracao)
    with pytest.raises(ValueError, match="estado de geração inválido"):
        session.flush()


def test_fks_compostas_rejeitam_versao_incompatível(sessao):
    session, versao, elemento = sessao
    outra = DocumentoVersao(
        fonte=versao.fonte,
        numero_versao=2,
        sha256=HASH_C,
        caminho_silo="/tmp/doc2.txt",
        tamanho_bytes=10,
    )
    session.add(outra)
    session.flush()
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.flush()
    session.add(
        DocumentoChunk(
            geracao_id=geracao.id,
            versao_documento_id=outra.id,
            chunk_id=HASH_A,
            chunk_fingerprint=HASH_B,
            conteudo_indexavel="x",
            conteudo_hash=HASH_C,
            config_hash=HASH_A,
            ordem_apresentacao=0,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()
    assert elemento.versao_documento_id == versao.id


def test_span_rejeita_elemento_de_outra_versao(sessao):
    session, versao, elemento = sessao
    outra = DocumentoVersao(
        fonte=versao.fonte,
        numero_versao=2,
        sha256=HASH_C,
        caminho_silo="/tmp/doc2.txt",
        tamanho_bytes=10,
    )
    session.add(outra)
    session.flush()
    geracao = _geracao(versao.id)
    chunk = DocumentoChunk(
        geracao=geracao,
        versao_documento_id=versao.id,
        chunk_id=HASH_A,
        chunk_fingerprint=HASH_B,
        conteudo_indexavel="x",
        conteudo_hash=HASH_C,
        config_hash=HASH_A,
        ordem_apresentacao=0,
    )
    session.add_all([geracao, chunk])
    session.flush()
    session.add(
        DocumentoChunkSpan(
            documento_chunk_id=chunk.id,
            versao_documento_id=outra.id,
            ordem_span=0,
            papel="conteudo",
            elemento_id=elemento.id,
            element_anchor=HASH_A,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


def test_unicidade_de_ordem_e_chunk_por_geracao(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.flush()
    base = {
        "geracao_id": geracao.id,
        "versao_documento_id": versao.id,
        "chunk_fingerprint": HASH_B,
        "conteudo_indexavel": "x",
        "conteudo_hash": HASH_C,
        "config_hash": HASH_A,
    }
    session.add_all(
        [DocumentoChunk(chunk_id=HASH_A, ordem_apresentacao=0, **base),
         DocumentoChunk(chunk_id=HASH_A, ordem_apresentacao=1, **base)]
    )
    with pytest.raises(IntegrityError):
        session.flush()


def test_configuracao_do_chunk_deve_coincidir_com_a_geracao(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.flush()
    chunk = DocumentoChunk(
        geracao_id=geracao.id,
        versao_documento_id=versao.id,
        chunk_id=HASH_A,
        chunk_fingerprint=HASH_B,
        conteudo_indexavel="x",
        conteudo_hash=HASH_C,
        config_hash=HASH_C,
        ordem_apresentacao=0,
    )
    session.add(chunk)
    with pytest.raises(ValueError, match="config_hash do chunk"):
        session.flush()
    session.rollback()


def test_config_hash_da_geracao_pode_mudar_antes_de_existirem_chunks(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.commit()
    geracao.config_hash = HASH_B
    session.commit()
    assert geracao.config_hash == HASH_B


def test_config_hash_da_geracao_nao_muda_depois_de_chunk(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.flush()
    session.add(
        DocumentoChunk(
            geracao_id=geracao.id,
            versao_documento_id=versao.id,
            chunk_id=HASH_A,
            chunk_fingerprint=HASH_B,
            conteudo_indexavel="x",
            conteudo_hash=HASH_C,
            config_hash=HASH_A,
            ordem_apresentacao=0,
        )
    )
    session.commit()
    geracao.config_hash = HASH_B
    with pytest.raises(ValueError, match="config_hash"):
        session.flush()
    session.rollback()


def test_json_rejeita_formatos_incompativeis_e_preserva_nulls(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    geracao.config_canonica = []
    session.add(geracao)
    with pytest.raises(TypeError, match="config_canonica"):
        session.flush()
    session.rollback()
    geracao = _geracao(versao.id)
    geracao.avisos = {}
    session.add(geracao)
    with pytest.raises(TypeError, match="avisos"):
        session.flush()
    session.rollback()
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.flush()
    chunk = DocumentoChunk(
        geracao_id=geracao.id,
        versao_documento_id=versao.id,
        chunk_id=HASH_A,
        chunk_fingerprint=HASH_B,
        conteudo_indexavel="x",
        conteudo_hash=HASH_C,
        config_hash=HASH_A,
        ordem_apresentacao=0,
    )
    session.add(chunk)
    session.commit()
    assert chunk.metadados == {}


def test_ordens_negativas_hash_invalido_e_offsets_invalidos(sessao):
    session, versao, elemento = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.flush()
    with pytest.raises(ValueError):
        session.add(
            DocumentoChunk(
                geracao_id=geracao.id,
                versao_documento_id=versao.id,
                chunk_id="x",
                chunk_fingerprint=HASH_B,
                conteudo_indexavel="x",
                conteudo_hash=HASH_C,
                config_hash=HASH_A,
                ordem_apresentacao=-1,
            )
        )
        session.flush()
    session.rollback()
    with pytest.raises(ValueError):
        session.add(
            DocumentoChunkSpan(
                documento_chunk_id=999,
                versao_documento_id=versao.id,
                ordem_span=0,
                papel="conteudo",
                elemento_id=elemento.id,
                element_anchor=HASH_A,
                offset_normalizado_inicio=1,
                offset_normalizado_fim=2,
                offsets_mapeados=True,
            )
        )
        session.flush()


def test_transicoes_e_immutabilidade_da_geracao(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.commit()
    geracao.estado = "processando"
    geracao.iniciado_em = datetime.now(UTC)
    session.commit()
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    session.commit()
    geracao.quantidade_chunks = 1
    with pytest.raises(ValueError):
        session.commit()
    session.rollback()
    outra_geracao = _geracao(versao.id)
    outra_geracao.generation_id = "d" * 64
    session.add(outra_geracao)
    session.flush()
    outra_geracao.estado = "falha"
    with pytest.raises(ValueError):
        session.commit()
    session.rollback()


def test_transicao_nao_prevista_e_conclusao_com_erro_sao_rejeitadas(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.commit()
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    geracao.erros = ["falha"]
    with pytest.raises(ValueError):
        session.commit()
    session.rollback()


def test_cancelamento_exige_timestamp_alem_do_motivo(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id, estado="cancelada")
    geracao.cancelado_em = None
    session.add(geracao)
    with pytest.raises(ValueError, match="cancelado_em"):
        session.flush()


def test_spans_de_conteudo_e_contexto_preservam_nulos_e_ordem(sessao):
    session, versao, elemento = sessao
    geracao = _geracao(versao.id)
    chunk = DocumentoChunk(
        geracao=geracao,
        versao_documento_id=versao.id,
        chunk_id=HASH_A,
        chunk_fingerprint=HASH_B,
        conteudo_indexavel="x",
        conteudo_hash=HASH_C,
        config_hash=HASH_A,
        ordem_apresentacao=0,
    )
    session.add_all([geracao, chunk])
    session.flush()
    session.add_all(
        [
            DocumentoChunkSpan(
                chunk=chunk,
                versao_documento_id=versao.id,
                ordem_span=0,
                papel="conteudo",
                elemento_id=elemento.id,
                element_anchor=HASH_A,
            ),
            DocumentoChunkSpan(
                chunk=chunk,
                versao_documento_id=versao.id,
                ordem_span=1,
                papel="contexto",
                elemento_id=elemento.id,
                element_anchor=HASH_B,
                offset_original_inicio=0,
                offset_original_fim=8,
                offset_normalizado_inicio=0,
                offset_normalizado_fim=8,
                unidade_offset="caracteres",
                offsets_mapeados=True,
            ),
        ]
    )
    session.commit()
    spans = session.scalars(select(DocumentoChunkSpan).order_by(DocumentoChunkSpan.ordem_span)).all()
    assert [span.papel for span in spans] == ["conteudo", "contexto"]
    assert spans[0].offset_original_inicio is None
    assert spans[1].offsets_mapeados is True


def test_json_de_span_exige_objetos_ou_null(sessao):
    session, versao, elemento = sessao
    geracao = _geracao(versao.id)
    chunk = DocumentoChunk(
        geracao=geracao,
        versao_documento_id=versao.id,
        chunk_id=HASH_A,
        chunk_fingerprint=HASH_B,
        conteudo_indexavel="x",
        conteudo_hash=HASH_C,
        config_hash=HASH_A,
        ordem_apresentacao=0,
    )
    session.add_all([geracao, chunk])
    session.flush()
    span = DocumentoChunkSpan(
        chunk=chunk,
        versao_documento_id=versao.id,
        ordem_span=0,
        papel="conteudo",
        elemento_id=elemento.id,
        element_anchor=HASH_A,
        localizacao=[],
    )
    session.add(span)
    with pytest.raises(TypeError, match="localizacao"):
        session.flush()
    session.rollback()


def test_ordem_de_span_duplicada_e_contexto_sem_origem_sao_rejeitados(sessao):
    session, versao, elemento = sessao
    geracao = _geracao(versao.id)
    chunk = DocumentoChunk(
        geracao=geracao,
        versao_documento_id=versao.id,
        chunk_id=HASH_A,
        chunk_fingerprint=HASH_B,
        conteudo_indexavel="x",
        conteudo_hash=HASH_C,
        config_hash=HASH_A,
        ordem_apresentacao=0,
    )
    session.add_all([geracao, chunk])
    session.flush()
    session.add_all(
        [
            DocumentoChunkSpan(
                chunk=chunk,
                versao_documento_id=versao.id,
                ordem_span=0,
                papel="conteudo",
                elemento_id=elemento.id,
                element_anchor=HASH_A,
            ),
            DocumentoChunkSpan(
                chunk=chunk,
                versao_documento_id=versao.id,
                ordem_span=0,
                papel="contexto",
                elemento_id=elemento.id,
                element_anchor=HASH_B,
            ),
        ]
    )
    with pytest.raises(IntegrityError):
        session.flush()


def test_cancelamento_exige_motivo_e_nulls_sao_preservados(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id, estado="cancelada")
    session.add(geracao)
    session.commit()
    assert geracao.cancelado_em is not None
    assert geracao.avisos == []


def test_campos_operacionais_da_geracao_têm_defaults_e_nulabilidade(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    session.add(geracao)
    session.commit()
    assert geracao.tentativa_atual == 0
    assert geracao.fencing_token == 0
    assert geracao.worker_id is None
    assert geracao.lease_expires_at is None
    assert geracao.atualizado_em is not None


def test_tentativa_persiste_e_se_relaciona_com_a_geracao(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    tentativa = DocumentoGeracaoChunkingTentativa(
        numero=1,
        worker_id="worker-1",
        fencing_token=1,
        erro={"codigo": "temporario"},
        metadados_diagnostico={"origem": "teste"},
    )
    geracao.tentativas.append(tentativa)
    session.add(geracao)
    session.commit()
    carregada = session.get(DocumentoGeracaoChunkingTentativa, tentativa.id)
    assert carregada is not None
    assert carregada.geracao_id == geracao.id
    assert carregada.estado == "reservada"
    assert carregada.heartbeat_em == carregada.iniciada_em
    assert carregada.erro == {"codigo": "temporario"}


@pytest.mark.parametrize("campo, valor", [("numero", 0), ("numero", -1), ("fencing_token", 0), ("fencing_token", -1)])
def test_tentativa_rejeita_numero_e_token_invalidos(sessao, campo, valor):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    tentativa = DocumentoGeracaoChunkingTentativa(
        numero=1,
        worker_id="worker-1",
        fencing_token=1,
    )
    setattr(tentativa, campo, valor)
    geracao.tentativas.append(tentativa)
    session.add(geracao)
    with pytest.raises(ValueError):
        session.flush()


def test_tentativa_rejeita_finalizacao_antes_do_inicio(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    inicio = datetime.now(UTC)
    tentativa = DocumentoGeracaoChunkingTentativa(
        numero=1,
        worker_id="worker-1",
        fencing_token=1,
        iniciada_em=inicio,
        heartbeat_em=inicio,
        finalizada_em=inicio.replace(year=inicio.year - 1),
    )
    geracao.tentativas.append(tentativa)
    session.add(geracao)
    with pytest.raises(ValueError, match="finalizada_em"):
        session.flush()


def test_tentativa_exige_numero_e_token_unicos_por_geracao(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    geracao.tentativas.extend(
        [
            DocumentoGeracaoChunkingTentativa(numero=1, worker_id="w1", fencing_token=1),
            DocumentoGeracaoChunkingTentativa(numero=1, worker_id="w2", fencing_token=2),
        ]
    )
    session.add(geracao)
    with pytest.raises(IntegrityError):
        session.flush()


def test_tentativa_exige_fencing_token_unico_por_geracao(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    geracao.tentativas.extend(
        [
            DocumentoGeracaoChunkingTentativa(numero=1, worker_id="w1", fencing_token=1),
            DocumentoGeracaoChunkingTentativa(numero=2, worker_id="w2", fencing_token=1),
        ]
    )
    session.add(geracao)
    with pytest.raises(IntegrityError):
        session.flush()


def test_tentativa_rejeita_geracao_inexistente(sessao):
    session, _versao, _ = sessao
    session.add(
        DocumentoGeracaoChunkingTentativa(
            geracao_id=999,
            numero=1,
            worker_id="worker-1",
            fencing_token=1,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


def test_tentativa_rejeita_worker_ou_estado_invalidos(sessao):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    geracao.tentativas.append(
        DocumentoGeracaoChunkingTentativa(
            numero=1,
            worker_id="worker-1",
            fencing_token=1,
            estado="inexistente",
        )
    )
    session.add(geracao)
    with pytest.raises(ValueError, match="estado de tentativa"):
        session.flush()


@pytest.mark.parametrize("campo", ["motivo_cancelamento", "cancelado_em"])
def test_estado_nao_cancelado_rejeita_dados_de_cancelamento(sessao, campo):
    session, versao, _ = sessao
    geracao = _geracao(versao.id)
    setattr(geracao, campo, "motivo" if campo == "motivo_cancelamento" else datetime.now(UTC))
    session.add(geracao)
    with pytest.raises(ValueError, match="cancelamento"):
        session.flush()
