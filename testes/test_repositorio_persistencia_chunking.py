from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from sqlalchemy import event, select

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


def test_persistir_e_concluir_ainda_nao_escreve(contexto):
    session, entrada, geracao = contexto
    repo = RepositorioPersistenciaChunkingSQLAlchemy(session)

    with pytest.raises(NotImplementedError):
        repo.persistir_e_concluir(entrada)

    assert geracao.estado == "processando"
    assert session.scalar(select(DocumentoGeracaoChunking.quantidade_chunks)) == 0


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
