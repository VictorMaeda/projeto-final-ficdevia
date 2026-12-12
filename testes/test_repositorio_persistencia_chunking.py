from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from backend.banco.conexao import Base
from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_fabrica_sessao_dados
from engenharia_dados.banco.contratos_repositorio_chunking import (
    EntradaPersistenciaChunking,
    IntegridadeChunkingInvalida,
    PosseChunking,
    VersaoDocumentoIncompativel,
)
from engenharia_dados.banco.modelos_chunking import DocumentoGeracaoChunking
from engenharia_dados.banco.modelos_dados import DocumentoElemento, DocumentoVersao, FonteAcervo
from engenharia_dados.banco.repositorio_persistencia_chunking import (
    RepositorioPersistenciaChunkingSQLAlchemy,
)
from engenharia_dados.identidade.chunking import chunk_documento
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingConfig,
    ChunkingInput,
    ChunkSourceSpan,
    DescritorElemento,
    ElementoChunkInput,
    PapelSpan,
    UnidadeOffset,
)
from engenharia_dados.identidade.elementos import identificar_elemento

HASH_A = "a" * 64


@pytest.fixture
def contexto():
    import engenharia_dados.banco.modelos_dados  # noqa: F401

    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica() as session:
        fonte = FonteAcervo(
            codigo_documento="DOC-PERSISTENCIA",
            titulo="Documento de teste",
            orgao="SEDUC",
            tipo="norma",
            formato="txt",
        )
        versao = DocumentoVersao(
            fonte=fonte,
            sha256=HASH_A,
            caminho_silo="/tmp/documento.txt",
            tamanho_bytes=10,
        )
        session.add_all([fonte, versao])
        session.flush()
        descritor = DescritorElemento(
            tipo_elemento="paragrafo", secao_hierarquia="secao-1", pagina=1
        )
        texto = "Conteúdo documental"
        identidade = identificar_elemento(descritor, texto)
        elemento = DocumentoElemento(
            versao_documento_id=versao.id,
            ordem=1,
            tipo_elemento="paragrafo",
            secao_hierarquia="secao-1",
            pagina=1,
            conteudo_texto=texto,
            elemento_hash=identidade.element_fingerprint,
        )
        session.add(elemento)
        session.flush()
        config = ChunkingConfig(tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100)
        entrada = ChunkingInput(
            versao_documento_id=versao.id,
            documento_sha256=HASH_A,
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
        resultado = chunk_documento(entrada)
        geracao = DocumentoGeracaoChunking(
            generation_id=resultado.generation_id,
            versao_documento_id=versao.id,
            estrategia_versao=config.estrategia_versao,
            versao_algoritmo=config.versao_algoritmo,
            config_canonica=config.representacao_canonica(),
            config_hash=config.config_hash,
            input_hash=entrada.input_hash,
            versao_serializacao="canonical-json-v1",
            contrato_identidade="chunk-id-v3",
            estado="processando",
            iniciado_em=datetime.now(UTC),
        )
        session.add(geracao)
        session.commit()
        posse = PosseChunking(
            geracao_id=geracao.id,
            generation_id=resultado.generation_id,
            worker_id="worker-a",
            fencing_token=1,
            numero_tentativa=1,
        )
        entrada_persistencia = EntradaPersistenciaChunking(
            posse=posse, versao_documento_id=versao.id, resultado=resultado
        )
        yield session, entrada_persistencia, geracao
    engine.dispose()


def test_validar_entrada_valida_sem_escritas(contexto):
    session, entrada, geracao = contexto
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    repo.validar_entrada(entrada)

    assert session.scalar(select(DocumentoGeracaoChunking.id)) == geracao.id
    assert geracao.estado == "processando"


def test_rejeita_geracao_inconsistente(contexto):
    session, entrada, _ = contexto
    posse = replace(entrada.posse, generation_id="b" * 64)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida):
        repo.validar_entrada(replace(entrada, posse=posse))


def test_rejeita_input_hash_inconsistente(contexto):
    session, entrada, geracao = contexto
    geracao.input_hash = "b" * 64
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida, match="input_hash"):
        repo.validar_entrada(entrada)


def test_rejeita_versao_documental_inexistente(contexto):
    session, entrada, _ = contexto
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(VersaoDocumentoIncompativel, match="versão"):
        repo.validar_entrada(replace(entrada, versao_documento_id=999999))


def test_rejeita_config_hash_inconsistente(contexto):
    session, entrada, geracao = contexto
    geracao.config_hash = "b" * 64
    session.flush()
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida, match="config_hash"):
        repo.validar_entrada(entrada)


def test_rejeita_configuracao_canonica_divergente(contexto):
    session, entrada, geracao = contexto
    geracao.config_canonica = {"configuracao": "diferente"}
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida, match="canônica"):
        repo.validar_entrada(entrada)


def test_rejeita_chunk_duplicado(contexto):
    session, entrada, _ = contexto
    resultado = replace(
        entrada.resultado,
        drafts=entrada.resultado.drafts + (entrada.resultado.drafts[0],),
    )
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida, match="duplicado"):
        repo.validar_entrada(replace(entrada, resultado=resultado))


def test_rejeita_referencia_de_elemento_ausente(contexto):
    session, entrada, _ = contexto
    span = replace(entrada.resultado.drafts[0].spans[0], elemento_id=999999)
    draft = replace(entrada.resultado.drafts[0], spans=(span,))
    resultado = replace(entrada.resultado, drafts=(draft,))
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(VersaoDocumentoIncompativel, match="elementos"):
        repo.validar_entrada(replace(entrada, resultado=resultado))


def test_contrato_rejeita_offsets_invalidos_antes_da_persistencia():
    with pytest.raises(ValueError, match="offset_normalizado_fim"):
        ChunkSourceSpan(
            elemento_id=1,
            element_anchor="a" * 64,
            papel=PapelSpan.CONTEUDO,
            offset_normalizado_inicio=5,
            offset_normalizado_fim=2,
            unidade_offset=UnidadeOffset.CARACTERES,
        )


def test_rejeita_input_hash_ausente(contexto):
    session, entrada, _ = contexto
    resultado = replace(entrada.resultado, input_hash=None)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida, match="input_hash"):
        repo.validar_entrada(replace(entrada, resultado=resultado))


def test_persistir_e_concluir_ainda_nao_escreve(contexto):
    session, entrada, geracao = contexto
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(NotImplementedError):
        repo.persistir_e_concluir(entrada)

    assert geracao.estado == "processando"
    assert session.scalar(select(DocumentoGeracaoChunking.quantidade_chunks)) == 0
