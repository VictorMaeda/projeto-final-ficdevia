from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from sqlalchemy import event, inspect, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.attributes import NO_VALUE

from backend.banco.conexao import Base
from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_fabrica_sessao_dados
from engenharia_dados.banco.contratos_repositorio_chunking import (
    ConflitoIdempotenciaChunking,
    EntradaPersistenciaChunking,
    EstadoGeracaoChunkingInvalido,
    GeracaoChunkingNaoEncontrada,
    IntegridadeChunkingInvalida,
    PosseChunking,
    PosseChunkingInvalida,
    VersaoDocumentoIncompativel,
)
from engenharia_dados.banco.modelos_chunking import (
    DocumentoChunk,
    DocumentoChunkSpan,
    DocumentoGeracaoChunking,
    DocumentoGeracaoChunkingTentativa,
)
from engenharia_dados.banco.modelos_dados import DocumentoElemento, DocumentoVersao, FonteAcervo
from engenharia_dados.banco.repositorio_chunking import LeaseError, LeaseRepository
from engenharia_dados.banco.repositorio_persistencia_chunking import (
    RepositorioPersistenciaChunkingSQLAlchemy,
)
from engenharia_dados.identidade.chunking import calcular_generation_id, chunk_documento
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
from engenharia_dados.identidade.mapeamento_persistencia_chunking import mapear_resultado_chunking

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
            elemento_hash=sha256(f"1:1:None::{texto}".encode()).hexdigest(),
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


def _entrada_chunking(session, entrada_persistencia, *, config=None):
    elemento_id = entrada_persistencia.resultado.drafts[0].spans[0].elemento_id
    elemento = session.get(DocumentoElemento, elemento_id)
    assert elemento is not None
    descritor = DescritorElemento(
        tipo_elemento=elemento.tipo_elemento,
        secao_hierarquia=elemento.secao_hierarquia,
        pagina=elemento.pagina,
    )
    return ChunkingInput(
        versao_documento_id=entrada_persistencia.versao_documento_id,
        documento_sha256=HASH_A,
        config=config or entrada_persistencia.resultado.config,
        elementos=(
            ElementoChunkInput(
                elemento_id=elemento_id,
                identidade=identificar_elemento(descritor, elemento.conteudo_texto),
                conteudo_normalizado=elemento.conteudo_texto,
                descritor=descritor,
            ),
        ),
    )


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


def test_persistir_e_concluir_publico_conclui_sem_controlar_commit(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    eventos = []
    event.listen(session, "after_commit", lambda _session: eventos.append("commit"))
    event.listen(session, "after_rollback", lambda _session: eventos.append("rollback"))
    resultado = repo.persistir_e_concluir(entrada)
    assert resultado.resultado_idempotente is False
    assert resultado.estado_final == "concluida"
    assert geracao.estado == "concluida"
    assert eventos == []
    session.commit()
    assert session.scalar(select(DocumentoChunk.id)) is not None
    assert session.scalar(select(DocumentoChunkSpan.id)) is not None


def test_persistir_e_concluir_publico_rollback_externo_desfaz_tudo(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    resultado = RepositorioPersistenciaChunkingSQLAlchemy(session).persistir_e_concluir(
        entrada
    )
    assert resultado.estado_final == "concluida"
    session.rollback()
    assert session.scalar(select(DocumentoChunk.id)) is None
    assert session.scalar(select(DocumentoChunkSpan.id)) is None
    geracao_atualizada = session.get(DocumentoGeracaoChunking, geracao.id)
    assert geracao_atualizada is not None
    assert geracao_atualizada.estado == "processando"


def test_persistir_materializa_varios_chunks_e_spans(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    primeiro = entrada.resultado.drafts[0]
    segundo = replace(
        primeiro,
        chunk_id="b" * 64,
        chunk_fingerprint="c" * 64,
        spans=(primeiro.spans[0], primeiro.spans[0]),
    )
    resultado = replace(entrada.resultado, drafts=(primeiro, segundo))
    entrada = replace(entrada, resultado=resultado)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    mapeamento = mapear_resultado_chunking(
        resultado,
        geracao_id=geracao.id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    repo._adicionar_mapeamento_materializado(geracao, mapeamento)

    chunks = [objeto for objeto in session.new if isinstance(objeto, DocumentoChunk)]
    spans = [objeto for objeto in session.new if isinstance(objeto, DocumentoChunkSpan)]
    assert [chunk.ordem_apresentacao for chunk in chunks] == [0, 1]
    assert [len(chunk.spans) for chunk in chunks] == [1, 2]
    assert len(spans) == 3
    assert all(chunk.geracao_id == geracao.id for chunk in chunks)
    assert all(span.chunk in chunks for span in spans)


def test_adicionar_mapeamento_nao_emite_dml_antes_do_flush_do_chamador(contexto_com_posse):
    session, entrada, _ = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    try:
        mapeamento = mapear_resultado_chunking(
            entrada.resultado,
            geracao_id=entrada.posse.geracao_id,
            generation_id=entrada.posse.generation_id,
            versao_documento_id=entrada.versao_documento_id,
        )
        repo._adicionar_mapeamento_materializado(
            session.get(DocumentoGeracaoChunking, entrada.posse.geracao_id),
            mapeamento,
        )
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)

    assert comandos == []
    assert any(isinstance(objeto, DocumentoChunk) for objeto in session.new)


def test_persistir_resultado_vazio_nao_adiciona_objetos(contexto_com_posse):
    session, entrada, _ = contexto_com_posse
    entrada = replace(entrada, resultado=replace(entrada.resultado, drafts=()))
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    resultado = repo.persistir_e_concluir(entrada)
    assert resultado.estado_final == "concluida"
    assert resultado.chunks_persistidos == 0
    assert resultado.spans_persistidos == 0
    assert not any(isinstance(objeto, (DocumentoChunk, DocumentoChunkSpan)) for objeto in session.new)


def test_falha_de_materializacao_nao_adiciona_parcialmente(contexto_com_posse, monkeypatch):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    def falhar(_mapeamento):
        raise ValueError("materialização inválida")

    monkeypatch.setattr(
        "engenharia_dados.banco.repositorio_persistencia_chunking.materializar_resultado_mapeado",
        falhar,
    )
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    with pytest.raises(ValueError, match="materialização"):
        repo._adicionar_mapeamento_materializado(geracao, mapeamento)
    assert not any(isinstance(objeto, (DocumentoChunk, DocumentoChunkSpan)) for objeto in session.new)


def test_adicionar_mapeamento_rollback_externo_remove_chunks_e_spans(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    repo._adicionar_mapeamento_materializado(
        geracao,
        mapeamento,
    )
    session.flush()
    assert session.scalar(select(DocumentoChunk.id)) is not None
    assert session.scalar(select(DocumentoChunkSpan.id)) is not None
    session.rollback()

    fabrica = criar_fabrica_sessao_dados(session.get_bind())
    with fabrica() as outra_sessao:
        assert outra_sessao.scalar(select(DocumentoChunk.id)) is None
        assert outra_sessao.scalar(select(DocumentoChunkSpan.id)) is None


def test_obter_geracao_concluida_para_reconhecimento(contexto):
    session, entrada, geracao = contexto
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    session.flush()
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    obtida = repo._obter_geracao_concluida_para_reconhecimento(
        entrada.posse.generation_id
    )

    assert obtida is geracao
    assert obtida.estado == "concluida"


def test_obter_geracao_para_reconhecimento_rejeita_inexistente(contexto):
    session, _, _ = contexto
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(GeracaoChunkingNaoEncontrada):
        repo._obter_geracao_concluida_para_reconhecimento("f" * 64)


@pytest.mark.parametrize("estado", ["pendente", "processando", "falha", "cancelada"])
def test_obter_geracao_para_reconhecimento_rejeita_estado_nao_concluido(contexto, estado):
    session, entrada, geracao = contexto
    geracao.estado = estado
    if estado == "cancelada":
        geracao.cancelado_em = datetime.now(UTC)
        geracao.motivo_cancelamento = "teste"
    session.flush()
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(EstadoGeracaoChunkingInvalido):
        repo._obter_geracao_concluida_para_reconhecimento(
            entrada.posse.generation_id
        )


def test_obter_geracao_preserva_alteracao_local_e_nao_emite_dml(contexto):
    session, entrada, geracao = contexto
    geracao.metadados_auditoria["local"] = {"valor": 1}
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    try:
        with pytest.raises(IntegridadeChunkingInvalida):
            repo._obter_geracao_concluida_para_reconhecimento(
                entrada.posse.generation_id
            )
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)

    assert geracao.metadados_auditoria == {"local": {"valor": 1}}
    assert comandos == []


def test_obter_geracao_nao_adquire_lease_nem_controla_transacao(contexto, monkeypatch):
    session, entrada, geracao = contexto
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    session.flush()
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    for nome in ("commit", "rollback", "flush"):
        monkeypatch.setattr(
            session,
            nome,
            lambda *args, **kwargs: pytest.fail(
                "operação transacional interna inesperada"
            ),
        )

    obtida = repo._obter_geracao_concluida_para_reconhecimento(
        entrada.posse.generation_id
    )
    assert obtida is geracao
    assert not any(
        isinstance(objeto, (DocumentoChunk, DocumentoChunkSpan))
        for objeto in session.new
    )


def test_obter_geracao_rejeita_instancia_pendente_em_session_new(contexto):
    session, entrada, geracao = contexto
    pendente = DocumentoGeracaoChunking(
        generation_id=geracao.generation_id,
        versao_documento_id=geracao.versao_documento_id,
        estrategia_versao=geracao.estrategia_versao,
        versao_algoritmo=geracao.versao_algoritmo,
        config_canonica=deepcopy(geracao.config_canonica),
        config_hash=geracao.config_hash,
        input_hash=geracao.input_hash,
        versao_serializacao=geracao.versao_serializacao,
        contrato_identidade=geracao.contrato_identidade,
        estado="concluida",
    )
    session.add(pendente)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida):
        repo._obter_geracao_concluida_para_reconhecimento(
            entrada.posse.generation_id
        )

    assert pendente in session.new


def test_obter_geracao_rejeita_instancia_marcada_para_exclusao(contexto):
    session, entrada, geracao = contexto
    session.delete(geracao)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(IntegridadeChunkingInvalida):
        repo._obter_geracao_concluida_para_reconhecimento(
            entrada.posse.generation_id
        )

    assert geracao in session.deleted


def test_obter_geracao_rejeita_generation_id_expirado_sem_select(contexto):
    session, entrada, geracao = contexto
    session.expire(geracao, ["generation_id"])
    assert inspect(geracao).attrs.generation_id.loaded_value is NO_VALUE
    session.delete(geracao)
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            comandos.append(statement)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    try:
        with pytest.raises(IntegridadeChunkingInvalida) as erro:
            RepositorioPersistenciaChunkingSQLAlchemy(
                session
            )._obter_geracao_concluida_para_reconhecimento(
                entrada.posse.generation_id
            )
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)

    assert comandos == []
    assert geracao in session.deleted
    assert "generation_id carregado" in str(erro.value)
    assert inspect(geracao).attrs.generation_id.loaded_value is NO_VALUE


def test_obter_geracao_permite_outra_geracao_pendente(contexto):
    session, entrada, geracao = contexto
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    session.flush()
    outra = DocumentoGeracaoChunking(
        generation_id=sha256(f"outra:{geracao.generation_id}".encode()).hexdigest(),
        versao_documento_id=geracao.versao_documento_id,
        estrategia_versao=geracao.estrategia_versao,
        versao_algoritmo=geracao.versao_algoritmo,
        config_canonica=deepcopy(geracao.config_canonica),
        config_hash=geracao.config_hash,
        input_hash=geracao.input_hash,
        versao_serializacao=geracao.versao_serializacao,
        contrato_identidade=geracao.contrato_identidade,
        estado="pendente",
    )
    session.add(outra)
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    try:
        obtida = RepositorioPersistenciaChunkingSQLAlchemy(
            session
        )._obter_geracao_concluida_para_reconhecimento(
            entrada.posse.generation_id
        )
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)

    assert obtida is geracao
    assert outra in session.new
    assert outra.estado == "pendente"
    assert comandos == []


def test_obter_geracao_nao_dispara_autoflush_de_objetos_nao_relacionados(contexto):
    session, entrada, geracao = contexto
    fabrica = sessionmaker(bind=session.get_bind(), autoflush=True, expire_on_commit=False)

    with fabrica() as sessao_autoflush:
        geracao = sessao_autoflush.get(DocumentoGeracaoChunking, geracao.id)
        geracao.estado = "concluida"
        geracao.concluido_em = datetime.now(UTC)
        sessao_autoflush.flush()

        fonte_existente = sessao_autoflush.scalar(select(FonteAcervo))
        fonte_excluida = FonteAcervo(
            codigo_documento="DOC-PENDENTE-DELETE",
            titulo="excluir",
            orgao="SEDUC",
            tipo="norma",
            formato="txt",
        )
        sessao_autoflush.add(fonte_excluida)
        sessao_autoflush.flush()
        sessao_autoflush.delete(fonte_excluida)
        fonte_nova = FonteAcervo(
            codigo_documento="DOC-PENDENTE-INSERT",
            titulo="inserir",
            orgao="SEDUC",
            tipo="norma",
            formato="txt",
        )
        sessao_autoflush.add(fonte_nova)
        fonte_existente.titulo = "alteração pendente"

        comandos = []

        def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
            comando = statement.lstrip().split(None, 1)[0].upper()
            if comando in {"INSERT", "UPDATE", "DELETE"}:
                comandos.append(comando)

        event.listen(sessao_autoflush.get_bind(), "before_cursor_execute", observar)
        try:
            obtida = RepositorioPersistenciaChunkingSQLAlchemy(
                sessao_autoflush
            )._obter_geracao_concluida_para_reconhecimento(
                entrada.posse.generation_id
            )
        finally:
            event.remove(sessao_autoflush.get_bind(), "before_cursor_execute", observar)

        assert obtida is geracao
        assert comandos == []
        assert fonte_nova in sessao_autoflush.new
        assert fonte_excluida in sessao_autoflush.deleted
        assert sessao_autoflush.is_modified(fonte_existente)


def _mapeamento_persistido(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    RepositorioPersistenciaChunkingSQLAlchemy(session)._adicionar_mapeamento_materializado(
        geracao, mapeamento
    )
    session.flush()
    return session, entrada, geracao, mapeamento


def test_persistir_chunks_adiciona_chunks_e_spans_sem_concluir(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    antes = (geracao.estado, geracao.quantidade_chunks, geracao.quantidade_spans)
    RepositorioPersistenciaChunkingSQLAlchemy(session).persistir_chunks(entrada)
    novos_chunks = [obj for obj in session.new if isinstance(obj, DocumentoChunk)]
    novos_spans = [obj for obj in session.new if isinstance(obj, DocumentoChunkSpan)]
    assert len(novos_chunks) == 1
    assert len(novos_spans) == 1
    assert novos_chunks[0].spans == novos_spans
    assert novos_chunks[0].geracao_id == geracao.id
    assert (geracao.estado, geracao.quantidade_chunks, geracao.quantidade_spans) == antes


def test_persistir_chunks_geracao_vazia_e_noop(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    entrada = replace(entrada, resultado=replace(entrada.resultado, drafts=()))
    RepositorioPersistenciaChunkingSQLAlchemy(session).persistir_chunks(entrada)
    assert not any(isinstance(obj, (DocumentoChunk, DocumentoChunkSpan)) for obj in session.new)
    assert geracao.estado == "processando"


def test_persistir_chunks_preserva_ordem_e_vinculos(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    RepositorioPersistenciaChunkingSQLAlchemy(session).persistir_chunks(entrada)
    chunks = sorted(
        (obj for obj in session.new if isinstance(obj, DocumentoChunk)),
        key=lambda obj: obj.ordem_apresentacao,
    )
    assert [chunk.ordem_apresentacao for chunk in chunks] == [0]
    assert all(span.chunk is chunks[0] for span in chunks[0].spans)
    assert chunks[0].spans[0].ordem_span == 0
    assert chunks[0].spans[0].documento_chunk_id is None
    assert all(chunk.geracao_id == geracao.id for chunk in chunks)


def test_persistir_chunks_nao_emite_dml_nem_controla_transacao(contexto_com_posse):
    session, entrada, _geracao = contexto_com_posse
    comandos = []
    transacoes = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    event.listen(session, "after_commit", lambda _session: transacoes.append("commit"))
    event.listen(session, "after_rollback", lambda _session: transacoes.append("rollback"))
    try:
        RepositorioPersistenciaChunkingSQLAlchemy(session).persistir_chunks(entrada)
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)
    assert comandos == []
    assert transacoes == []


def test_persistir_chunks_falha_de_materializacao_antes_de_add(contexto_com_posse, monkeypatch):
    session, entrada, _geracao = contexto_com_posse
    import engenharia_dados.banco.repositorio_persistencia_chunking as modulo

    def falhar(_mapeamento):
        raise IntegridadeChunkingInvalida("materializacao invalida")

    monkeypatch.setattr(modulo, "materializar_resultado_mapeado", falhar)
    with pytest.raises(IntegridadeChunkingInvalida, match="materializacao"):
        RepositorioPersistenciaChunkingSQLAlchemy(session).persistir_chunks(entrada)
    assert not any(isinstance(obj, (DocumentoChunk, DocumentoChunkSpan)) for obj in session.new)


def test_persistir_chunks_rejeita_geracao_com_filhos(contexto_com_posse):
    session, entrada, _geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    repo.persistir_chunks(entrada)
    session.flush()
    with pytest.raises(ConflitoIdempotenciaChunking, match="já possui chunks"):
        repo.persistir_chunks(entrada)


def test_concluir_persistencia_materializada_atualiza_contagens_e_estados(
    contexto_com_posse,
):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    quantidade_elementos = geracao.quantidade_elementos
    repo.persistir_chunks(entrada)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    resultado = repo._concluir_persistencia_materializada(geracao, entrada, mapeamento)
    tentativa = session.scalar(
        select(DocumentoGeracaoChunkingTentativa).where(
            DocumentoGeracaoChunkingTentativa.geracao_id == geracao.id
        )
    )
    assert resultado.estado_final == "concluida"
    assert geracao.estado == "concluida"
    assert geracao.quantidade_chunks == 1
    assert geracao.quantidade_spans == 1
    assert geracao.quantidade_elementos == quantidade_elementos
    assert tentativa is not None and tentativa.estado == "concluida"
    assert tentativa.numero == entrada.posse.numero_tentativa


def test_concluir_persistencia_geracao_vazia_preserva_elementos(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    entrada = replace(entrada, resultado=replace(entrada.resultado, drafts=()))
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    repo.persistir_chunks(entrada)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    quantidade_elementos = geracao.quantidade_elementos
    repo._concluir_persistencia_materializada(geracao, entrada, mapeamento)
    assert geracao.estado == "concluida"
    assert geracao.quantidade_chunks == 0
    assert geracao.quantidade_spans == 0
    assert geracao.quantidade_elementos == quantidade_elementos


def test_concluir_persistencia_rollback_externo_desfaz_tudo(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    repo.persistir_chunks(entrada)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    repo._concluir_persistencia_materializada(geracao, entrada, mapeamento)
    session.rollback()
    assert session.scalar(select(DocumentoChunk).where(DocumentoChunk.geracao_id == geracao.id)) is None
    assert session.get(DocumentoGeracaoChunking, geracao.id).estado == "processando"


def test_concluir_persistencia_nao_faz_commit_ou_rollback(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    repo.persistir_chunks(entrada)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    eventos = []
    event.listen(session, "after_commit", lambda _session: eventos.append("commit"))
    event.listen(session, "after_rollback", lambda _session: eventos.append("rollback"))
    repo._concluir_persistencia_materializada(geracao, entrada, mapeamento)
    assert eventos == []


def test_concluir_persistencia_rejeita_adulteracao_antes_do_flush(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    repo.persistir_chunks(entrada)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    chunk = next(obj for obj in session.new if isinstance(obj, DocumentoChunk))
    chunk.conteudo_indexavel = "conteudo adulterado antes do flush"
    with pytest.raises(IntegridadeChunkingInvalida, match="conteudo_indexavel"):
        repo._concluir_persistencia_materializada(geracao, entrada, mapeamento)
    assert geracao.estado == "processando"
    assert any(obj is chunk for obj in session.new)


def test_concluir_persistencia_valida_posse_final_antes_de_qualquer_flush(
    contexto_com_posse, monkeypatch
):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    repo.persistir_chunks(entrada)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    def falhar(_self, _geracao, _posse):
        raise PosseChunkingInvalida("lease perdida antes do flush")

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    monkeypatch.setattr(LeaseRepository, "validar_posse_final", falhar)
    try:
        with pytest.raises(PosseChunkingInvalida, match="lease perdida"):
            repo._concluir_persistencia_materializada(geracao, entrada, mapeamento)
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)
    assert comandos == []
    assert geracao.estado == "processando"


def test_concluir_persistencia_nao_flusha_objetos_nao_relacionados(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    fonte = session.scalar(select(FonteAcervo).where(FonteAcervo.codigo_documento == "DOC-PERSISTENCIA"))
    assert fonte is not None
    fonte.titulo = "título alterado pelo chamador"
    novo = FonteAcervo(
        codigo_documento="DOC-NAO-RELACIONADO",
        titulo="pendente",
        orgao="SEDUC",
        tipo="norma",
        formato="txt",
    )
    session.add(novo)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    repo.persistir_chunks(entrada)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    repo._concluir_persistencia_materializada(geracao, entrada, mapeamento)
    assert novo in session.new
    assert fonte in session.dirty


def test_validar_posse_final_rejeita_tentativa_nao_registrada(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    session.info.pop("_rf05_posses_validadas", None)
    with pytest.raises(PosseChunkingInvalida, match="nao foi registrada"):
        LeaseRepository(session).validar_posse_final(geracao, entrada.posse)


def test_compara_chunks_e_spans_persistidos_integralmente(contexto_com_posse):
    session, _entrada, geracao, mapeamento = _mapeamento_persistido(contexto_com_posse)

    RepositorioPersistenciaChunkingSQLAlchemy(
        session
    )._comparar_registros_persistidos_com_resultado(geracao, _entrada, mapeamento)


def test_comparador_rejeita_conteudo_divergente_mesmo_chunk_id(contexto_com_posse):
    session, _entrada, geracao, mapeamento = _mapeamento_persistido(contexto_com_posse)
    chunk = session.scalar(select(DocumentoChunk).where(DocumentoChunk.geracao_id == geracao.id))
    assert chunk is not None
    chunk.conteudo_indexavel = "conteúdo adulterado"
    session.flush()
    with pytest.raises(IntegridadeChunkingInvalida, match="conteudo_indexavel"):
        RepositorioPersistenciaChunkingSQLAlchemy(
            session
        )._comparar_registros_persistidos_com_resultado(geracao, _entrada, mapeamento)


def test_comparador_rejeita_span_divergente(contexto_com_posse):
    session, _entrada, geracao, mapeamento = _mapeamento_persistido(contexto_com_posse)
    span = session.scalar(select(DocumentoChunkSpan))
    assert span is not None
    span.hash_segmento_origem = HASH_A
    session.flush()
    with pytest.raises(IntegridadeChunkingInvalida, match="hash_segmento_origem"):
        RepositorioPersistenciaChunkingSQLAlchemy(
            session
        )._comparar_registros_persistidos_com_resultado(geracao, _entrada, mapeamento)


def test_comparador_aceita_geracao_vazia(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    session.flush()
    resultado_vazio = replace(entrada.resultado, drafts=())
    entrada = replace(entrada, resultado=resultado_vazio)
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    RepositorioPersistenciaChunkingSQLAlchemy(
        session
    )._comparar_registros_persistidos_com_resultado(geracao, entrada, mapeamento)


def test_comparador_rejeita_raiz_divergente_em_geracao_vazia(contexto_com_posse):
    session, entrada, geracao = contexto_com_posse
    geracao.estado = "concluida"
    geracao.concluido_em = datetime.now(UTC)
    session.flush()
    entrada = replace(entrada, resultado=replace(entrada.resultado, drafts=()))
    mapeamento = mapear_resultado_chunking(
        entrada.resultado,
        geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id,
        versao_documento_id=entrada.versao_documento_id,
    )
    mapeamento["generation_id"] = "f" * 64
    with pytest.raises(IntegridadeChunkingInvalida, match="generation_id"):
        RepositorioPersistenciaChunkingSQLAlchemy(
            session
        )._comparar_registros_persistidos_com_resultado(geracao, entrada, mapeamento)


def test_comparador_rejeita_tipo_json_divergente(contexto_com_posse):
    session, entrada, geracao, mapeamento = _mapeamento_persistido(contexto_com_posse)
    mapeamento["config_canonica"] = deepcopy(mapeamento["config_canonica"])
    chave = next(iter(mapeamento["config_canonica"]))
    mapeamento["config_canonica"][chave] = 1
    with pytest.raises(IntegridadeChunkingInvalida, match="config_canonica"):
        RepositorioPersistenciaChunkingSQLAlchemy(
            session
        )._comparar_registros_persistidos_com_resultado(geracao, entrada, mapeamento)


def test_comparador_rejeita_chunk_relacionado_pendente(contexto_com_posse):
    session, entrada, geracao, mapeamento = _mapeamento_persistido(contexto_com_posse)
    chunk = session.scalar(select(DocumentoChunk).where(DocumentoChunk.geracao_id == geracao.id))
    assert chunk is not None
    chunk.secao = "alteração local"
    with pytest.raises(IntegridadeChunkingInvalida, match="chunk relacionado"):
        RepositorioPersistenciaChunkingSQLAlchemy(
            session
        )._comparar_registros_persistidos_com_resultado(geracao, entrada, mapeamento)


def test_comparador_nao_emite_dml(contexto_com_posse):
    session, _entrada, geracao, mapeamento = _mapeamento_persistido(contexto_com_posse)
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    try:
        RepositorioPersistenciaChunkingSQLAlchemy(
            session
        )._comparar_registros_persistidos_com_resultado(geracao, _entrada, mapeamento)
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)
    assert comandos == []


def test_validar_reconhecimento_idempotente_executa_consulta_mapeamento_comparacao(
    contexto_com_posse, monkeypatch
):
    session, entrada, _geracao, _mapeamento = _mapeamento_persistido(contexto_com_posse)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    eventos = []
    consulta_original = repo._obter_geracao_concluida_para_reconhecimento
    comparacao_original = repo._comparar_registros_persistidos_com_resultado

    def consulta(generation_id):
        eventos.append("consulta")
        resultado = consulta_original(generation_id)
        eventos.append(id(resultado))
        return resultado

    def comparacao(geracao_bloqueada, entrada_recebida, mapeamento):
        eventos.append(("comparacao", id(geracao_bloqueada), entrada_recebida is entrada))
        return comparacao_original(geracao_bloqueada, entrada_recebida, mapeamento)

    monkeypatch.setattr(repo, "_obter_geracao_concluida_para_reconhecimento", consulta)
    monkeypatch.setattr(repo, "_comparar_registros_persistidos_com_resultado", comparacao)
    monkeypatch.setattr(
        LeaseRepository,
        "validar_posse",
        lambda *_args, **_kwargs: pytest.fail("reconhecimento não adquire lease"),
    )

    repo._validar_reconhecimento_idempotente(entrada)

    assert eventos[0] == "consulta"
    assert eventos[2] == ("comparacao", eventos[1], True)


def test_validar_reconhecimento_idempotente_preserva_ausencia_de_dml(contexto_com_posse):
    session, entrada, _geracao, _mapeamento = _mapeamento_persistido(contexto_com_posse)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    try:
        repo._validar_reconhecimento_idempotente(entrada)
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)
    assert comandos == []


def _preparar_reconhecimento(contexto_com_posse):
    session, entrada, geracao, mapeamento = _mapeamento_persistido(contexto_com_posse)
    tentativa = session.scalar(
        select(DocumentoGeracaoChunkingTentativa).where(
            DocumentoGeracaoChunkingTentativa.geracao_id == geracao.id
        )
    )
    assert tentativa is not None
    tentativa.estado = "concluida"
    tentativa.finalizada_em = datetime.now(UTC)
    session.flush()
    return session, entrada, geracao, mapeamento, tentativa


def test_reconhecer_idempotente_retorna_dto_historico(contexto_com_posse, monkeypatch):
    session, entrada, geracao, _mapeamento, tentativa = _preparar_reconhecimento(
        contexto_com_posse
    )
    monkeypatch.setattr(
        LeaseRepository,
        "validar_posse",
        lambda *_args, **_kwargs: pytest.fail("reconhecimento não adquire lease"),
    )
    resultado = RepositorioPersistenciaChunkingSQLAlchemy(session)._reconhecer_idempotente(
        entrada
    )
    assert resultado.resultado_idempotente is True
    assert resultado.geracao_id == geracao.id
    assert resultado.chunks_persistidos == 1
    assert resultado.spans_persistidos == 1
    assert resultado.worker_id == tentativa.worker_id
    assert resultado.fencing_token == tentativa.fencing_token
    assert resultado.numero_tentativa == tentativa.numero


def test_reconhecer_idempotente_rejeita_tentativa_ausente(contexto_com_posse):
    session, entrada, geracao, _mapeamento = _mapeamento_persistido(contexto_com_posse)
    session.query(DocumentoGeracaoChunkingTentativa).filter_by(geracao_id=geracao.id).delete(
        synchronize_session=False
    )
    session.flush()
    with pytest.raises(IntegridadeChunkingInvalida, match="tentativa histórica"):
        RepositorioPersistenciaChunkingSQLAlchemy(session)._reconhecer_idempotente(entrada)


def test_reconhecer_idempotente_rejeita_tentativa_historica_divergente(
    contexto_com_posse, monkeypatch
):
    session, entrada, _geracao, _mapeamento, _tentativa = _preparar_reconhecimento(
        contexto_com_posse
    )
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    comparar_original = repo._comparar_registros_persistidos_com_resultado

    def comparar_e_adulterar(geracao_recebida, entrada_recebida, mapeamento):
        comparar_original(geracao_recebida, entrada_recebida, mapeamento)
        geracao_recebida.worker_id = "worker-historico-divergente"

    monkeypatch.setattr(repo, "_comparar_registros_persistidos_com_resultado", comparar_e_adulterar)
    with pytest.raises(IntegridadeChunkingInvalida, match="tentativa conclu"):
        repo._reconhecer_idempotente(entrada)


def test_reconhecer_idempotente_rejeita_tentativa_relacionada_pendente(contexto_com_posse):
    session, entrada, _geracao, _mapeamento, tentativa = _preparar_reconhecimento(
        contexto_com_posse
    )
    tentativa.worker_id = "worker-pendente"
    with pytest.raises(IntegridadeChunkingInvalida, match="tentativa relacionada"):
        RepositorioPersistenciaChunkingSQLAlchemy(session)._reconhecer_idempotente(entrada)


def test_reconhecer_idempotente_nao_emite_dml(contexto_com_posse):
    session, entrada, _geracao, _mapeamento, _tentativa = _preparar_reconhecimento(
        contexto_com_posse
    )
    comandos = []

    def observar(_conn, _cursor, statement, _parameters, _context, _executemany):
        comando = statement.lstrip().split(None, 1)[0].upper()
        if comando in {"INSERT", "UPDATE", "DELETE"}:
            comandos.append(comando)

    event.listen(session.get_bind(), "before_cursor_execute", observar)
    try:
        resultado = RepositorioPersistenciaChunkingSQLAlchemy(session)._reconhecer_idempotente(
            entrada
        )
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", observar)
    assert resultado.resultado_idempotente is True
    assert comandos == []


def test_reconhecer_idempotente_publico_delega_sem_adquirir_lease(
    contexto_com_posse, monkeypatch
):
    session, entrada, _geracao, _mapeamento, _tentativa = _preparar_reconhecimento(
        contexto_com_posse
    )
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    esperado = repo._reconhecer_idempotente(entrada)
    monkeypatch.setattr(
        LeaseRepository,
        "validar_posse",
        lambda *_args, **_kwargs: pytest.fail("reconhecimento publico nao adquire lease"),
    )
    monkeypatch.setattr(repo, "_reconhecer_idempotente", lambda recebido: esperado)
    assert repo.reconhecer_idempotente(entrada) is esperado


def test_persistir_valida_posse_consistencia_e_fidelidade_em_ordem(
    contexto_com_posse, monkeypatch
):
    session, entrada, geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    eventos = []
    original_posse = repo.validar_posse

    def posse(posse_recebida):
        eventos.append("posse")
        retorno = original_posse(posse_recebida)
        assert retorno is geracao
        return retorno

    def consistencia(geracao_recebida, entrada_recebida, mapeamento):
        eventos.append("consistencia")
        assert geracao_recebida is geracao
        assert entrada_recebida is entrada
        assert mapeamento["generation_id"] == entrada.resultado.generation_id

    def fidelidade(entrada_recebida, mapeamento):
        eventos.append("fidelidade")
        assert entrada_recebida is entrada
        assert mapeamento["chunks"]

    monkeypatch.setattr(repo, "validar_posse", posse)
    monkeypatch.setattr(repo, "_validar_consistencia_geracao", consistencia)
    monkeypatch.setattr(repo, "_validar_fidelidade_mapeamento", fidelidade)
    def concluir(*args):
        eventos.append("conclusao")

    monkeypatch.setattr(repo, "_concluir_persistencia_materializada", concluir)
    repo.persistir_e_concluir(entrada)
    assert eventos == ["posse", "consistencia", "fidelidade", "conclusao"]

def test_persistir_nao_consulta_geracao_novamente(contexto_com_posse, monkeypatch):
    session, entrada, _geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    gets = []
    original_get = session.get

    def get(entidade, identidade, **kwargs):
        gets.append(entidade)
        return original_get(entidade, identidade, **kwargs)

    monkeypatch.setattr(session, "get", get)
    repo.persistir_e_concluir(entrada)
    assert DocumentoGeracaoChunking not in gets
    assert DocumentoVersao in gets


def test_falha_de_posse_interrompe_comparadores(contexto, monkeypatch):
    session, entrada, _ = contexto
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    eventos = []

    def falhar(_posse):
        eventos.append("posse")
        raise PosseChunkingInvalida("posse inválida")

    monkeypatch.setattr(repo, "validar_posse", falhar)
    monkeypatch.setattr(repo, "_validar_consistencia_geracao", lambda *args: eventos.append("consistencia"))
    monkeypatch.setattr(repo, "_validar_fidelidade_mapeamento", lambda *args: eventos.append("fidelidade"))
    with pytest.raises(PosseChunkingInvalida):
        repo.persistir_e_concluir(entrada)
    assert eventos == ["posse"]
    assert not any(isinstance(objeto, (DocumentoChunk, DocumentoChunkSpan)) for objeto in session.new)


@pytest.mark.parametrize("falha", ["consistencia", "fidelidade"])
def test_falha_de_comparacao_interrompe_etapa_seguinte(contexto_com_posse, monkeypatch, falha):
    session, entrada, _geracao = contexto_com_posse
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    eventos = []
    original_posse = repo.validar_posse

    def posse(posse_recebida):
        eventos.append("posse")
        return original_posse(posse_recebida)

    def consistencia(*args):
        eventos.append("consistencia")
        if falha == "consistencia":
            raise IntegridadeChunkingInvalida("consistência inválida")

    def fidelidade(*args):
        eventos.append("fidelidade")
        raise IntegridadeChunkingInvalida("fidelidade inválida")

    monkeypatch.setattr(repo, "validar_posse", posse)
    monkeypatch.setattr(repo, "_validar_consistencia_geracao", consistencia)
    monkeypatch.setattr(repo, "_validar_fidelidade_mapeamento", fidelidade)
    with pytest.raises(IntegridadeChunkingInvalida):
        repo.persistir_e_concluir(entrada)
    assert eventos == (["posse", "consistencia"] if falha == "consistencia"
                       else ["posse", "consistencia", "fidelidade"])
    assert not any(isinstance(objeto, (DocumentoChunk, DocumentoChunkSpan)) for objeto in session.new)


def test_criar_ou_obter_geracao_reutiliza_identidade(contexto):
    session, entrada_persistencia, existente = contexto
    entrada = _entrada_chunking(session, entrada_persistencia)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    obtida = repo.criar_ou_obter_geracao(
        entrada,
        estrategia_versao=entrada.config.estrategia_versao,
        versao_algoritmo=entrada.config.versao_algoritmo,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
    )
    assert obtida.id == existente.id
    assert obtida.generation_id == entrada_persistencia.posse.generation_id


def test_criar_ou_obter_geracao_cria_pendente_e_reutiliza(contexto):
    session, entrada_persistencia, existente = contexto
    session.delete(existente)
    session.flush()
    entrada = _entrada_chunking(session, entrada_persistencia)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    criada = repo.criar_ou_obter_geracao(
        entrada,
        estrategia_versao=entrada.config.estrategia_versao,
        versao_algoritmo=entrada.config.versao_algoritmo,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
    )
    assert criada.estado == "pendente"
    assert criada.versao_documento_id == entrada.versao_documento_id
    assert criada.input_hash == entrada.input_hash
    assert criada.config_hash == entrada.config.config_hash
    assert criada.versao_serializacao == "canonical-json-v1"
    assert criada.contrato_identidade == "chunk-id-v3"
    session.flush()
    segunda = repo.criar_ou_obter_geracao(
        entrada,
        estrategia_versao=entrada.config.estrategia_versao,
        versao_algoritmo=entrada.config.versao_algoritmo,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
    )
    assert segunda.id == criada.id
    assert session.scalars(select(DocumentoGeracaoChunking)).all() == [criada]


def test_nova_configuracao_preserva_geracao_anterior(contexto):
    session, entrada_persistencia, anterior = contexto
    config = replace(entrada_persistencia.resultado.config, tamanho_alvo=90)
    entrada = _entrada_chunking(session, entrada_persistencia, config=config)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    nova = repo.criar_ou_obter_geracao(
        entrada,
        estrategia_versao=entrada.config.estrategia_versao,
        versao_algoritmo=entrada.config.versao_algoritmo,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
    )
    assert nova.id != anterior.id
    assert nova.estado == "pendente"
    assert session.get(DocumentoGeracaoChunking, anterior.id) is anterior


def test_criar_ou_obter_geracao_rejeita_sha_antes_da_escrita(contexto):
    session, entrada_persistencia, _ = contexto
    entrada = ChunkingInput(
        versao_documento_id=entrada_persistencia.versao_documento_id,
        documento_sha256="b" * 64,
        config=entrada_persistencia.resultado.config,
        elementos=(),
    )
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    with pytest.raises(VersaoDocumentoIncompativel, match="SHA-256"):
        repo.criar_ou_obter_geracao(
            entrada,
            estrategia_versao=entrada.config.estrategia_versao,
            versao_algoritmo=entrada.config.versao_algoritmo,
            versao_serializacao="canonical-json-v1",
            contrato_identidade="chunk-id-v3",
        )


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("input_hash", "b" * 64),
        ("config_hash", "b" * 64),
        ("versao_algoritmo", "algoritmo-diferente"),
        ("versao_serializacao", "canonical-json-v2"),
        ("contrato_identidade", "chunk-id-v4"),
        ("estrategia_versao", "estrategia-diferente"),
    ],
)
def test_criar_ou_obter_geracao_rejeita_conflito_de_identidade(contexto, campo, valor):
    session, entrada_persistencia, geracao = contexto
    entrada = _entrada_chunking(session, entrada_persistencia)
    original = getattr(geracao, campo)
    setattr(geracao, campo, valor)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    with pytest.raises(ConflitoIdempotenciaChunking):
        repo.criar_ou_obter_geracao(
            entrada,
            estrategia_versao=entrada.config.estrategia_versao,
            versao_algoritmo=entrada.config.versao_algoritmo,
            versao_serializacao="canonical-json-v1",
            contrato_identidade="chunk-id-v3",
        )
    assert getattr(geracao, campo) == valor
    setattr(geracao, campo, original)


@pytest.mark.parametrize("estado", ["pendente", "processando", "concluida", "falha", "cancelada"])
def test_criar_ou_obter_geracao_preserva_estado_historico(contexto, estado):
    session, entrada_persistencia, geracao = contexto
    geracao.estado = estado
    if estado == "concluida":
        geracao.concluido_em = datetime.now(UTC)
    if estado == "cancelada":
        geracao.cancelado_em = datetime.now(UTC)
        geracao.motivo_cancelamento = "teste"
    session.flush()
    entrada = _entrada_chunking(session, entrada_persistencia)
    tentativa = geracao.tentativa_atual
    token = geracao.fencing_token
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    obtida = repo.criar_ou_obter_geracao(
        entrada,
        estrategia_versao=entrada.config.estrategia_versao,
        versao_algoritmo=entrada.config.versao_algoritmo,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
    )
    assert obtida is geracao
    assert obtida.estado == estado
    assert obtida.tentativa_atual == tentativa
    assert obtida.fencing_token == token


def test_formula_de_generation_id_continua_canonica(contexto):
    _, entrada, _ = contexto
    assert calcular_generation_id(
        entrada.resultado.input_hash,
        entrada.resultado.config.config_hash,
    ) == entrada.resultado.generation_id


@pytest.fixture
def posse_ativa(contexto):
    session, entrada, geracao = contexto
    agora = datetime.now(UTC)
    geracao.worker_id = entrada.posse.worker_id
    geracao.fencing_token = entrada.posse.fencing_token
    geracao.tentativa_atual = entrada.posse.numero_tentativa
    geracao.lease_expires_at = agora + timedelta(minutes=5)
    tentativa = DocumentoGeracaoChunkingTentativa(
        geracao_id=geracao.id, numero=entrada.posse.numero_tentativa,
        worker_id=entrada.posse.worker_id, fencing_token=entrada.posse.fencing_token,
        estado="processando", iniciada_em=agora, heartbeat_em=agora,
        lease_expires_at=agora + timedelta(minutes=5),
    )
    session.add(tentativa)
    session.commit()
    return session, entrada.posse, geracao, tentativa


@pytest.fixture
def contexto_com_posse(contexto):
    session, entrada, geracao = contexto
    agora = datetime.now(UTC)
    geracao.worker_id = entrada.posse.worker_id
    geracao.fencing_token = entrada.posse.fencing_token
    geracao.tentativa_atual = entrada.posse.numero_tentativa
    geracao.lease_expires_at = agora + timedelta(minutes=5)
    tentativa = DocumentoGeracaoChunkingTentativa(
        geracao_id=geracao.id,
        numero=entrada.posse.numero_tentativa,
        worker_id=entrada.posse.worker_id,
        fencing_token=entrada.posse.fencing_token,
        estado="processando",
        iniciada_em=agora,
        heartbeat_em=agora,
        lease_expires_at=agora + timedelta(minutes=5),
    )
    session.add(tentativa)
    session.commit()
    return session, entrada, geracao


def test_delegacao_preserva_sessao_argumento_retorno_e_excecao(posse_ativa, monkeypatch):
    session, posse, geracao, _ = posse_ativa
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    original = LeaseRepository.validar_posse
    chamadas = []

    def verificar(lease, recebido):
        chamadas.append((lease.session, recebido, lease.session.autoflush))
        return original(lease, recebido)

    monkeypatch.setattr(LeaseRepository, "validar_posse", verificar)
    assert repo.validar_posse(posse) is geracao
    assert chamadas == [(session, posse, False)]
    assert chamadas[0][1] is posse
    erro = LeaseError("erro original")

    def falhar(lease, recebido):
        raise erro

    monkeypatch.setattr(LeaseRepository, "validar_posse", falhar)
    with pytest.raises(LeaseError) as capturado:
        repo.validar_posse(posse)
    assert capturado.value is erro


@pytest.mark.parametrize("campo,valor", [
    ("worker_id", "outro"), ("fencing_token", 2), ("numero_tentativa", 2),
    ("generation_id", "b" * 64),
])
def test_delegacao_rejeita_posse_incorreta(posse_ativa, campo, valor):
    session, posse, _, _ = posse_ativa
    with pytest.raises(PosseChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy(session).validar_posse(replace(posse, **{campo: valor}))


def test_delegacao_rejeita_geracao_inexistente(posse_ativa):
    session, posse, _, _ = posse_ativa
    with pytest.raises(GeracaoChunkingNaoEncontrada):
        RepositorioPersistenciaChunkingSQLAlchemy(session).validar_posse(replace(posse, geracao_id=999999))


@pytest.mark.parametrize("cenario", ["expirada", "estado_geracao", "estado_tentativa"])
def test_delegacao_rejeita_estados_ou_lease(posse_ativa, cenario):
    session, posse, geracao, tentativa = posse_ativa
    if cenario == "expirada":
        geracao.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    elif cenario == "estado_geracao":
        geracao.estado = "pendente"
    else:
        tentativa.estado = "liberada"
    session.commit()
    esperado = EstadoGeracaoChunkingInvalido if cenario == "estado_geracao" else PosseChunkingInvalida
    with pytest.raises(esperado):
        RepositorioPersistenciaChunkingSQLAlchemy(session).validar_posse(posse)


def test_delegacao_preserva_transacao_e_impede_autoflush_no_relogio(posse_ativa, monkeypatch):
    session, posse, geracao, _ = posse_ativa
    session.autoflush = True
    pendente = FonteAcervo(codigo_documento="PENDENTE", titulo="Teste", orgao="SEDUC", tipo="norma", formato="txt")
    session.add(pendente)
    eventos = []
    original_geracao = LeaseRepository._geracao_bloqueada
    original_tentativa = LeaseRepository._tentativa_atual

    def bloqueia_geracao(lease, *args):
        eventos.append("geracao")
        return original_geracao(lease, *args)

    def bloqueia_tentativa(lease, *args):
        eventos.append("tentativa")
        return original_tentativa(lease, *args)

    def relogio(lease):
        eventos.append("relogio")
        lease.session.scalar(select(FonteAcervo.id).limit(1))
        return datetime.now(UTC)

    consultas = []
    transacoes = []

    event.listen(session, "after_commit", lambda sessao: transacoes.append("commit"))
    event.listen(session, "after_rollback", lambda sessao: transacoes.append("rollback"))

    def capturar(execute_state):
        if execute_state.is_select and execute_state.statement._for_update_arg is not None:
            consultas.append(execute_state.execution_options.get("populate_existing"))

    event.listen(session, "do_orm_execute", capturar)
    monkeypatch.setattr(LeaseRepository, "_geracao_bloqueada", bloqueia_geracao)
    monkeypatch.setattr(LeaseRepository, "_tentativa_atual", bloqueia_tentativa)
    monkeypatch.setattr(LeaseRepository, "_agora", relogio)
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)
    assert repo.validar_posse(posse) is geracao
    assert eventos == ["geracao", "tentativa", "relogio"]
    assert consultas == [True, True]
    assert session.autoflush is True and pendente in session.new and pendente.id is None
    with pytest.raises(PosseChunkingInvalida):
        repo.validar_posse(replace(posse, worker_id="outro"))
    assert transacoes == [] and pendente in session.new
    with session.no_autoflush:
        assert session.scalar(select(FonteAcervo.id).where(FonteAcervo.codigo_documento == "PENDENTE")) is None
    assert session.in_transaction()
    session.rollback()
    assert transacoes == ["rollback"]
    assert pendente not in session
    assert session.scalar(select(FonteAcervo.id).where(FonteAcervo.codigo_documento == "PENDENTE")) is None


@pytest.fixture
def dados_consistencia(contexto):
    session, entrada, geracao = contexto
    mapeado = mapear_resultado_chunking(
        entrada.resultado, geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id, versao_documento_id=entrada.versao_documento_id,
    )
    return session, entrada, geracao, mapeado


def test_consistencia_valida_e_pura(dados_consistencia, monkeypatch):
    session, entrada, geracao, mapeado = dados_consistencia
    antes = deepcopy(mapeado)
    monkeypatch.setattr(session, "get", lambda *a, **k: pytest.fail("consulta inesperada"))
    monkeypatch.setattr(session, "execute", lambda *a, **k: pytest.fail("consulta inesperada"))
    monkeypatch.setattr(session, "flush", lambda *a, **k: pytest.fail("flush inesperado"))
    RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao(geracao, entrada, mapeado)
    assert mapeado == antes and not session.dirty


def test_consistencia_rejeita_atributo_expirado_sem_consulta(dados_consistencia, monkeypatch):
    session, entrada, geracao, mapeado = dados_consistencia
    session.expire(geracao, ["config_canonica"])
    monkeypatch.setattr(session, "execute", lambda *a, **k: pytest.fail("consulta inesperada"))
    with pytest.raises(IntegridadeChunkingInvalida, match="não carregados"):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao(geracao, entrada, mapeado)


def test_consistencia_vazia_valida_contexto_documental(dados_consistencia):
    _, entrada, geracao, mapeado = dados_consistencia
    vazio = replace(entrada.resultado, drafts=())
    entrada = replace(entrada, resultado=vazio)
    mapeado["chunks"] = []
    mapeado["quantidade_chunks"] = mapeado["quantidade_spans"] = 0
    validar = RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao
    validar(geracao, entrada, mapeado)
    with pytest.raises(VersaoDocumentoIncompativel):
        validar(geracao, replace(entrada, versao_documento_id=entrada.versao_documento_id + 1), mapeado)


def test_consistencia_rejeita_id_tecnico_e_metadados_divergentes(dados_consistencia):
    _, entrada, geracao, mapeado = dados_consistencia
    validar = RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao
    with pytest.raises(IntegridadeChunkingInvalida, match="geracao_id"):
        validar(geracao, replace(entrada, posse=replace(entrada.posse, geracao_id=999)), mapeado)
    mapeado["chunks"][0]["metadados"]["versao_algoritmo"] = "incompatível"
    with pytest.raises(IntegridadeChunkingInvalida, match="metadados"):
        validar(geracao, entrada, mapeado)


@pytest.mark.parametrize("campo", ["generation_id", "input_hash", "config_hash", "estrategia_versao",
                                    "versao_algoritmo", "contrato_chunk_id", "quantidade_chunks", "quantidade_spans"])
def test_consistencia_rejeita_raiz_divergente(dados_consistencia, campo):
    _, entrada, geracao, mapeado = dados_consistencia
    mapeado[campo] = 42 if campo.startswith("quantidade_") else "divergente"
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao(geracao, entrada, mapeado)


@pytest.mark.parametrize("campo", ["geracao_id", "versao_documento_id", "config_hash", "contrato_identidade"])
def test_consistencia_rejeita_chunk_divergente(dados_consistencia, campo):
    _, entrada, geracao, mapeado = dados_consistencia
    mapeado["chunks"][0][campo] = 999 if campo.endswith("_id") else "divergente"
    with pytest.raises((IntegridadeChunkingInvalida, VersaoDocumentoIncompativel)):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao(geracao, entrada, mapeado)


@pytest.mark.parametrize("campo", ["versao_documento_id", "elemento_id", "element_anchor"])
def test_consistencia_rejeita_span_divergente(dados_consistencia, campo):
    _, entrada, geracao, mapeado = dados_consistencia
    mapeado["chunks"][0]["spans"][0][campo] = 999 if campo.endswith("_id") else "b" * 64
    with pytest.raises((IntegridadeChunkingInvalida, VersaoDocumentoIncompativel)):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao(geracao, entrada, mapeado)


def test_consistencia_json_canonico_distingue_tipos_e_ausencia(dados_consistencia):
    _, entrada, geracao, mapeado = dados_consistencia
    validar = RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao
    mapeado["config_canonica"] = dict(reversed(list(mapeado["config_canonica"].items())))
    validar(geracao, entrada, mapeado)
    mapeado["config_canonica"]["allow_hard_split"] = 0
    with pytest.raises(IntegridadeChunkingInvalida, match="config_canonica"):
        validar(geracao, entrada, mapeado)
    mapeado["config_canonica"] = entrada.resultado.config.representacao_canonica()
    mapeado["config_canonica"].pop("politica_pii")
    with pytest.raises(IntegridadeChunkingInvalida, match="config_canonica"):
        validar(geracao, entrada, mapeado)


def test_consistencia_json_rejeita_null_e_chave_ausente(dados_consistencia):
    from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

    _, entrada, geracao, mapeado = dados_consistencia
    validar = RepositorioPersistenciaChunkingSQLAlchemy._validar_consistencia_geracao
    config = mapeado["config_canonica"]
    config["politica_pii"] = None
    com_null = canonical_json_bytes(config)
    with pytest.raises(IntegridadeChunkingInvalida, match="config_canonica"):
        validar(geracao, entrada, mapeado)

    del config["politica_pii"]
    assert canonical_json_bytes(config) != com_null
    with pytest.raises(IntegridadeChunkingInvalida, match="config_canonica"):
        validar(geracao, entrada, mapeado)


@pytest.mark.parametrize("campo", [
    "geracao_id", "versao_documento_id", "chunk_id", "chunk_fingerprint", "conteudo_indexavel",
    "conteudo_hash", "config_hash", "ordem_apresentacao", "tipo_semantico", "secao",
    "contrato_identidade", "metadados",
])
def test_fidelidade_rejeita_cada_campo_chunk(dados_consistencia, campo):
    _, entrada, _, mapeado = dados_consistencia
    chunk = mapeado["chunks"][0]
    chunk[campo] = "adulterado"
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)


@pytest.mark.parametrize("campo", [
    "versao_documento_id", "ordem_span", "papel", "elemento_id", "element_anchor", "localizacao",
    "offset_original_inicio", "offset_original_fim", "offset_normalizado_inicio", "offset_normalizado_fim",
    "unidade_offset", "hash_segmento_origem", "hash_conteudo_normalizado", "parcial", "offsets_mapeados",
    "metadados_mapeamento",
])
def test_fidelidade_rejeita_cada_campo_span(dados_consistencia, campo):
    _, entrada, _, mapeado = dados_consistencia
    mapeado["chunks"][0]["spans"][0][campo] = "adulterado"
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)


@pytest.mark.parametrize("campo", [
    "estrategia_versao", "versao_algoritmo", "titulo", "indicadores_qualidade", "restricoes",
    "tecnicamente_chunkavel", "tecnicamente_indexavel", "avisos",
])
def test_fidelidade_rejeita_cada_metadado_chunk(dados_consistencia, campo):
    _, entrada, _, mapeado = dados_consistencia
    mapeado["chunks"][0]["metadados"][campo] = "adulterado"
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)


@pytest.mark.parametrize("alteracao", ["ausente", "extra", "null", "tipo", "aninhado", "quantidade", "tupla"])
def test_fidelidade_rejeita_estruturas_adulteradas(dados_consistencia, alteracao):
    _, entrada, _, mapeado = dados_consistencia
    span = mapeado["chunks"][0]["spans"][0]
    if alteracao == "ausente":
        del span["hash_segmento_origem"]
    elif alteracao == "extra":
        span["extra"] = None
    elif alteracao == "null":
        span["localizacao"] = None
    elif alteracao == "tipo":
        span["parcial"] = int(span["parcial"])
    elif alteracao == "aninhado":
        span["localizacao"]["origem"] = {"bloco": [1, {"valor": 2}]}
    elif alteracao == "quantidade":
        mapeado["quantidade_spans"] += 1
    else:
        mapeado["avisos"] = ()
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)


def test_fidelidade_pura_e_localizacao_canonica(dados_consistencia, monkeypatch):
    session, entrada, _, _ = dados_consistencia
    draft = entrada.resultado.drafts[0]
    span = replace(draft.spans[0], localizacao=(("a", {"x": [1, 2]}), ("b", 2)))
    resultado = replace(entrada.resultado, drafts=(replace(draft, spans=(span,)),))
    entrada = replace(entrada, resultado=resultado)
    mapeado = mapear_resultado_chunking(resultado, geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id, versao_documento_id=entrada.versao_documento_id)
    localizacao = mapeado["chunks"][0]["spans"][0]["localizacao"]
    mapeado["chunks"][0]["spans"][0]["localizacao"] = dict(reversed(list(localizacao.items())))
    antes = deepcopy((entrada, mapeado))
    for nome in ("get", "execute", "flush", "commit", "rollback"):
        monkeypatch.setattr(session, nome, lambda *a, **k: pytest.fail("acesso inesperado à sessão"))
    RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)
    assert (entrada, mapeado) == antes
    mapeado["chunks"][0]["spans"][0]["localizacao"]["a"]["x"][1] = 3
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)


def test_fidelidade_resultado_vazio(dados_consistencia):
    _, entrada, _, _ = dados_consistencia
    resultado = replace(entrada.resultado, drafts=())
    entrada = replace(entrada, resultado=resultado)
    mapeado = mapear_resultado_chunking(resultado, geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id, versao_documento_id=entrada.versao_documento_id)
    RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)


@pytest.mark.parametrize("campo", ["generation_id", "input_hash", "config_hash", "config_canonica",
    "estrategia_versao", "versao_algoritmo", "contrato_chunk_id", "quantidade_chunks", "quantidade_spans",
    "avisos", "erros"])
def test_fidelidade_rejeita_cada_campo_raiz(dados_consistencia, campo):
    _, entrada, _, mapeado = dados_consistencia
    mapeado[campo] = "adulterado"
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)


def test_fidelidade_rejeita_troca_de_ordem_dos_spans(dados_consistencia):
    _, entrada, _, _ = dados_consistencia
    draft = entrada.resultado.drafts[0]
    outro = replace(draft.spans[0], papel=PapelSpan.CONTEXTO)
    resultado = replace(entrada.resultado, drafts=(replace(draft, spans=(draft.spans[0], outro)),))
    entrada = replace(entrada, resultado=resultado)
    mapeado = mapear_resultado_chunking(resultado, geracao_id=entrada.posse.geracao_id,
        generation_id=entrada.posse.generation_id, versao_documento_id=entrada.versao_documento_id)
    mapeado["chunks"][0]["spans"].reverse()
    with pytest.raises(IntegridadeChunkingInvalida):
        RepositorioPersistenciaChunkingSQLAlchemy._validar_fidelidade_mapeamento(entrada, mapeado)
