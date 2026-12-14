from __future__ import annotations

from dataclasses import replace

import pytest
from sqlalchemy import event, select, text, update
from sqlalchemy.exc import IntegrityError

from backend.banco.conexao import Base
from engenharia_dados.banco.adaptador_elementos import (
    ElementosEstruturalmenteAmbiguos,
    VersaoDocumentoInexistente,
    construir_e_persistir_identidades_chunking,
    construir_elemento_chunk_input,
    construir_elementos_chunking,
)
from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_fabrica_sessao_dados
from engenharia_dados.banco.modelos_dados import DocumentoElemento, DocumentoVersao, FonteAcervo
from engenharia_dados.banco.modelos_identidade_elementos import DocumentoElementoIdentidade
from engenharia_dados.banco.repositorio_identidade_elementos import (
    ConflitoIdentidadeElemento,
    ElementoIdentidadeInvalido,
    RepositorioIdentidadeElementosSQLAlchemy,
)
from engenharia_dados.identidade.contratos_chunking import ChunkingConfig
from engenharia_dados.identidade.elementos import (
    ELEMENT_ANCHOR_VERSION,
    ELEMENT_FINGERPRINT_VERSION,
    IdentidadeElemento,
    calcular_element_anchor_v1,
    calcular_element_content_hash,
    calcular_element_fingerprint,
)


@pytest.fixture
def contexto():
    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica() as sessao:
        fonte = FonteAcervo(
            codigo_documento="DOC-ID", titulo="Documento", orgao="SEDUC", tipo="norma", formato="txt"
        )
        versao = DocumentoVersao(
            fonte=fonte, sha256="a" * 64, caminho_silo="doc.txt", tamanho_bytes=10
        )
        sessao.add(versao)
        sessao.flush()
        elemento = DocumentoElemento(
            versao_documento_id=versao.id,
            ordem=1,
            tipo_elemento="paragrafo",
            secao_hierarquia="Seção I",
            pagina=1,
            linha_inicio=1,
            linha_fim=2,
            conteudo_texto="Conteúdo legítimo",
            elemento_hash="b" * 64,
            metadados_origem={"artigo": 1, "metodo_ocr": "tesseract", "qualidade_ocr": 0.9},
        )
        sessao.add(elemento)
        sessao.flush()
        entrada = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
        yield sessao, versao, elemento, entrada
    engine.dispose()


def _repo(sessao):
    return RepositorioIdentidadeElementosSQLAlchemy(sessao)


def test_cria_identidade_e_reutiliza(contexto):
    sessao, versao, elemento, entrada = contexto
    primeira = _repo(sessao).criar_ou_obter(
        entrada, versao_documento_id=versao.id, documento_sha256="a" * 64,
        config=ChunkingConfig()
    )
    segunda = _repo(sessao).criar_ou_obter(
        entrada, versao_documento_id=versao.id, documento_sha256="a" * 64,
        config=ChunkingConfig()
    )
    assert primeira is segunda
    assert primeira.id is None and primeira in sessao.new
    assert primeira.elemento_id == elemento.id
    assert primeira.versao_ancora == ELEMENT_ANCHOR_VERSION
    assert primeira.versao_fingerprint == ELEMENT_FINGERPRINT_VERSION


def test_identidade_persistida_reutilizada_em_nova_sessao(contexto_arquivo):
    engine, fabrica, (versao_existente_id, _elemento_id), _entrada = contexto_arquivo
    comandos = []

    def capturar(_conn, _cursor, statement, _params, _context, _many):
        comandos.append(statement)

    event.listen(engine, "before_cursor_execute", capturar)
    try:
        with fabrica() as primeira_sessao:
            fonte_id = primeira_sessao.get(DocumentoVersao, versao_existente_id).fonte_id
            versao = DocumentoVersao(
                fonte_id=fonte_id, numero_versao=2, sha256="d" * 64,
                caminho_silo="nova.txt", tamanho_bytes=10,
            )
            primeira_sessao.add(versao)
            primeira_sessao.flush()
            elemento = DocumentoElemento(
                versao_documento_id=versao.id, ordem=1, tipo_elemento="paragrafo",
                conteudo_texto="Texto original", elemento_hash="e" * 64,
                metadados_origem={"artigo": 1},
            )
            primeira_sessao.add(elemento)
            primeira_sessao.flush()
            entrada = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
            versao_id, elemento_id = versao.id, elemento.id
            comandos.clear()
            identidade = _repo(primeira_sessao).criar_ou_obter(
                entrada, versao_documento_id=versao_id,
                documento_sha256="d" * 64, config=ChunkingConfig(),
            )
            assert identidade in primeira_sessao.new and identidade.id is None
            assert not any(s.lstrip().upper().startswith("INSERT") for s in comandos)
            primeira_sessao.flush()
            identidade_id = identidade.id
            assert identidade_id is not None
            primeira_sessao.commit()

        with fabrica() as segunda_sessao:
            versao = segunda_sessao.get(DocumentoVersao, versao_id)
            elemento = segunda_sessao.get(DocumentoElemento, elemento_id)
            entrada = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
            recuperada = _repo(segunda_sessao).criar_ou_obter(
                entrada, versao_documento_id=versao.id,
                documento_sha256=versao.sha256, config=ChunkingConfig(),
            )
            assert recuperada.id == identidade_id
            assert recuperada not in segunda_sessao.new
            registros = segunda_sessao.scalars(select(DocumentoElementoIdentidade).where(
                DocumentoElementoIdentidade.elemento_id == elemento_id,
                DocumentoElementoIdentidade.versao_documento_id == versao_id,
                DocumentoElementoIdentidade.versao_ancora == ELEMENT_ANCHOR_VERSION,
                DocumentoElementoIdentidade.versao_fingerprint == ELEMENT_FINGERPRINT_VERSION,
                DocumentoElementoIdentidade.versao_normalizacao == ChunkingConfig().versao_normalizacao,
            )).all()
            assert len(registros) == 1 and registros[0].id == identidade_id
    finally:
        event.remove(engine, "before_cursor_execute", capturar)


def test_nova_sessao_rejeita_alteracao_documental_sem_sobrescrever_snapshot(contexto_arquivo):
    _engine, fabrica, (versao_id, elemento_id), _entrada = contexto_arquivo
    with fabrica() as leitura:
        original = leitura.scalar(select(DocumentoElementoIdentidade).where(
            DocumentoElementoIdentidade.elemento_id == elemento_id,
        ))
        identidade_id = original.id
        snapshot = original.conteudo_normalizado

    with fabrica.begin() as alteracao:
        alteracao.get(DocumentoElemento, elemento_id).conteudo_texto = "Texto modificado"

    with fabrica() as nova_sessao:
        versao = nova_sessao.get(DocumentoVersao, versao_id)
        elemento = nova_sessao.get(DocumentoElemento, elemento_id)
        entrada = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
        with pytest.raises(ConflitoIdentidadeElemento):
            _repo(nova_sessao).criar_ou_obter(
                entrada, versao_documento_id=versao.id,
                documento_sha256=versao.sha256, config=ChunkingConfig(),
            )
        registros = nova_sessao.scalars(select(DocumentoElementoIdentidade).where(
            DocumentoElementoIdentidade.elemento_id == elemento_id,
        )).all()
        assert len(registros) == 1
        assert registros[0].id == identidade_id
        assert registros[0].conteudo_normalizado == snapshot
        assert not any(isinstance(obj, DocumentoElementoIdentidade) for obj in nova_sessao.new)


def test_rejeita_documento_versao_elemento_ou_hash_invalido(contexto):
    sessao, versao, _elemento, entrada = contexto
    repo = _repo(sessao)
    with pytest.raises(ElementoIdentidadeInvalido):
        repo.criar_ou_obter(entrada, versao_documento_id=999, documento_sha256="a" * 64, config=ChunkingConfig())
    with pytest.raises(ElementoIdentidadeInvalido):
        repo.criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="c" * 64, config=ChunkingConfig())
    ausente = replace(entrada, elemento_id=999)
    with pytest.raises(ElementoIdentidadeInvalido):
        repo.criar_ou_obter(ausente, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())


def test_rejeita_identidade_divergente_sem_escrita(contexto):
    sessao, versao, _elemento, entrada = contexto
    entrada = replace(entrada, identidade=IdentidadeElemento(
        element_anchor="c" * 64,
        element_content_hash=entrada.identidade.element_content_hash,
        element_fingerprint=entrada.identidade.element_fingerprint,
        nivel_confianca=entrada.identidade.nivel_confianca,
        justificativa_confianca=entrada.identidade.justificativa_confianca,
    ))
    with pytest.raises(ElementoIdentidadeInvalido):
        _repo(sessao).criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
    assert sessao.query(DocumentoElementoIdentidade).count() == 0


def test_versoes_de_ancora_coexistem(contexto):
    sessao, versao, _elemento, entrada = contexto
    repo = _repo(sessao)
    anchor_v1 = calcular_element_anchor_v1(entrada.descritor)
    content_hash = calcular_element_content_hash(entrada.conteudo_normalizado)
    entrada_v1 = replace(entrada, identidade=IdentidadeElemento(
        element_anchor=anchor_v1,
        element_content_hash=content_hash,
        element_fingerprint=calcular_element_fingerprint(anchor_v1, content_hash),
        nivel_confianca=entrada.identidade.nivel_confianca,
        justificativa_confianca=entrada.identidade.justificativa_confianca,
    ))
    v1 = repo.criar_ou_obter(
        entrada_v1, versao_documento_id=versao.id, documento_sha256="a" * 64,
        config=ChunkingConfig(), versao_ancora="element-anchor-v1"
    )
    assert v1.element_anchor == anchor_v1
    v2 = repo.criar_ou_obter(
        entrada, versao_documento_id=versao.id, documento_sha256="a" * 64,
        config=ChunkingConfig(), versao_ancora=ELEMENT_ANCHOR_VERSION
    )
    sessao.flush()
    assert v1.id != v2.id


def test_modelo_e_immutavel(contexto):
    sessao, versao, _elemento, entrada = contexto
    identidade = _repo(sessao).criar_ou_obter(
        entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig()
    )
    sessao.flush()
    identidade.element_anchor = "c" * 64
    with pytest.raises(ValueError, match="imut"):
        sessao.flush()


def test_modelo_nao_pode_ser_excluido(contexto):
    sessao, versao, _elemento, entrada = contexto
    identidade = _repo(sessao).criar_ou_obter(
        entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig()
    )
    sessao.flush()
    with pytest.raises(ValueError, match="não podem ser excluídas"):
        sessao.delete(identidade); sessao.flush()


def test_modelo_rejeita_hash_invalido(contexto):
    sessao, versao, elemento, _entrada = contexto
    identidade = DocumentoElementoIdentidade(
        elemento_id=elemento.id, versao_documento_id=versao.id,
        versao_ancora=ELEMENT_ANCHOR_VERSION, versao_fingerprint=ELEMENT_FINGERPRINT_VERSION,
        versao_normalizacao="normalization-v1", element_anchor="A" * 64,
        element_content_hash="b" * 64, element_fingerprint="c" * 64,
        descritor_canonico={}, conteudo_normalizado="x", nivel_confianca="alta",
        justificativa_confianca="x", metadados_operacionais={}, proveniencia={}, documento_sha256_snapshot="a" * 64,
    )
    sessao.add(identidade)
    with pytest.raises(ValueError, match="SHA"):
        sessao.flush()


def test_alteracao_do_elemento_original_nao_reutiliza_snapshot(contexto):
    sessao, versao, elemento, entrada = contexto
    repo = _repo(sessao)
    repo.criar_ou_obter(
        entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig()
    )
    elemento.conteudo_texto = "Conteúdo alterado"
    sessao.flush()
    atual = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
    with pytest.raises((ElementoIdentidadeInvalido, ConflitoIdentidadeElemento)):
        repo.criar_ou_obter(
            atual,
            versao_documento_id=versao.id,
            documento_sha256="a" * 64,
            config=ChunkingConfig(),
        )


def test_metadados_operacionais_explicitos_vazios_sao_preservados(contexto):
    sessao, versao, _elemento, entrada = contexto
    identidade = _repo(sessao).criar_ou_obter(
        entrada,
        versao_documento_id=versao.id,
        documento_sha256="a" * 64,
        config=ChunkingConfig(),
        metadados_operacionais={},
    )
    assert identidade.metadados_operacionais == {}


@pytest.fixture
def contexto_arquivo(tmp_path):
    engine = criar_engine_dados(f"sqlite:///{(tmp_path / 'identidades.sqlite').as_posix()}")
    Base.metadata.create_all(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica.begin() as sessao:
        fonte = FonteAcervo(codigo_documento="F", titulo="D", orgao="S", tipo="norma", formato="txt")
        versao = DocumentoVersao(fonte=fonte, sha256="a" * 64, caminho_silo="x", tamanho_bytes=1)
        sessao.add(versao)
        sessao.flush()
        elemento = DocumentoElemento(versao_documento_id=versao.id, ordem=1, tipo_elemento="texto", conteudo_texto="Original", elemento_hash="b" * 64, metadados_origem={"artigo": 1})
        sessao.add(elemento)
        sessao.flush()
        entrada = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
        _repo(sessao).criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
        ids = versao.id, elemento.id
    yield engine, fabrica, ids, entrada
    engine.dispose()


@pytest.mark.parametrize("campo,valor", [
    ("conteudo_texto", "Alterado"), ("secao_hierarquia", "Outra"),
    ("pagina", 2), ("linha_inicio", 2), ("linha_fim", 3),
    ("metadados_origem", {"artigo": 2}),
])
def test_outra_sessao_altera_elemento(contexto_arquivo, campo, valor):
    _engine, fabrica, (versao_id, elemento_id), entrada = contexto_arquivo
    with fabrica() as a, fabrica() as b:
        antigo = a.get(DocumentoElemento, elemento_id)
        versao = a.get(DocumentoVersao, versao_id)
        assert antigo is not None and versao is not None
        atual = b.get(DocumentoElemento, elemento_id)
        setattr(atual, campo, valor)
        b.commit()
        with pytest.raises((ElementoIdentidadeInvalido, ConflitoIdentidadeElemento)):
            _repo(a).criar_ou_obter(entrada, versao_documento_id=versao_id, documento_sha256="a" * 64, config=ChunkingConfig())
        if campo == "metadados_origem":
            assert getattr(antigo, campo) != valor
        else:
            assert getattr(antigo, campo) == valor


def test_outra_sessao_altera_sha(contexto_arquivo):
    _engine, fabrica, (versao_id, elemento_id), entrada = contexto_arquivo
    with fabrica() as a, fabrica() as b:
        versao = a.get(DocumentoVersao, versao_id)
        a.get(DocumentoElemento, elemento_id)
        b.get(DocumentoVersao, versao_id).sha256 = "c" * 64
        b.commit()
        with pytest.raises(ElementoIdentidadeInvalido, match="sha256"):
            _repo(a).criar_ou_obter(entrada, versao_documento_id=versao_id, documento_sha256="a" * 64, config=ChunkingConfig())
        assert versao.sha256 == "c" * 64


@pytest.mark.parametrize("classe,campo,valor", [
    (DocumentoElemento, "conteudo_texto", "Pendente"),
    (DocumentoVersao, "sha256", "c" * 64),
])
def test_alteracao_local_rejeitada_sem_flush(contexto_arquivo, classe, campo, valor):
    engine, fabrica, (versao_id, elemento_id), entrada = contexto_arquivo
    comandos = []
    def capturar(_conn, _cursor, statement, _params, _context, _many):
        comandos.append(statement)
    event.listen(engine, "before_cursor_execute", capturar)
    try:
        with fabrica() as sessao:
            obj = sessao.get(classe, elemento_id if classe is DocumentoElemento else versao_id)
            setattr(obj, campo, valor)
            comandos.clear()
            with pytest.raises(ElementoIdentidadeInvalido, match="pendentes"):
                _repo(sessao).criar_ou_obter(entrada, versao_documento_id=versao_id, documento_sha256="a" * 64, config=ChunkingConfig())
            assert getattr(obj, campo) == valor
            assert not any(s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE")) for s in comandos)
    finally:
        event.remove(engine, "before_cursor_execute", capturar)


@pytest.mark.parametrize("campo,aninhado", [
    ("metadados_origem", False), ("metadados_origem", True),
    ("dados_tabela_json", False), ("dados_tabela_json", True),
])
def test_json_mutado_em_memoria_nao_e_descartado(contexto_arquivo, campo, aninhado):
    engine, fabrica, (versao_id, elemento_id), entrada = contexto_arquivo
    original = {"origem": {"bloco": 1}, "lista": [1, {"valor": 2}]}
    with fabrica.begin() as preparo:
        setattr(preparo.get(DocumentoElemento, elemento_id), campo, original)
    comandos = []

    def capturar(_conn, _cursor, statement, _params, _context, _many):
        comandos.append(statement)

    event.listen(engine, "before_cursor_execute", capturar)
    try:
        with fabrica() as sessao:
            elemento = sessao.get(DocumentoElemento, elemento_id)
            json_local = getattr(elemento, campo)
            if aninhado:
                json_local["origem"]["bloco"] = 3
            else:
                json_local["nova"] = 3
            assert elemento not in sessao.dirty
            comandos.clear()
            with pytest.raises(ElementoIdentidadeInvalido, match="JSON carregado divergente"):
                _repo(sessao).criar_ou_obter(
                    entrada, versao_documento_id=versao_id,
                    documento_sha256="a" * 64, config=ChunkingConfig(),
                )
            assert getattr(elemento, campo) is json_local
            assert (json_local["origem"]["bloco"] if aninhado else json_local["nova"]) == 3
            assert not any(s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE")) for s in comandos)
            with fabrica() as verificacao:
                assert getattr(verificacao.get(DocumentoElemento, elemento_id), campo) == original
            assert sessao.is_active
            assert sessao.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        event.remove(engine, "before_cursor_execute", capturar)


@pytest.mark.parametrize("campo,valor", [
    ("element_anchor", "c" * 64), ("element_content_hash", "c" * 64),
    ("element_fingerprint", "c" * 64), ("descritor_canonico", {"alterado": True}),
    ("conteudo_normalizado", "Alterado"), ("documento_sha256_snapshot", "c" * 64),
])
def test_snapshot_divergente_nao_e_sobrescrito(contexto, campo, valor):
    sessao, versao, _elemento, entrada = contexto
    repo = _repo(sessao)
    identidade = repo.criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
    sessao.flush()
    sessao.execute(update(DocumentoElementoIdentidade).where(DocumentoElementoIdentidade.id == identidade.id).values({campo: valor}))
    sessao.expire(identidade)
    with pytest.raises(ConflitoIdentidadeElemento):
        repo.criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
    assert getattr(identidade, campo) == valor


@pytest.mark.parametrize("campo", ["element_anchor", "element_content_hash", "element_fingerprint"])
def test_hash_recebido_adulterado_e_rejeitado(contexto, campo):
    sessao, versao, _elemento, entrada = contexto
    with pytest.raises((ElementoIdentidadeInvalido, ValueError)):
        adulterada = replace(entrada, identidade=replace(entrada.identidade, **{campo: "c" * 64}))
        _repo(sessao).criar_ou_obter(adulterada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
    assert sessao.scalar(select(DocumentoElementoIdentidade)) is None


def test_metadados_operacionais_novos_nao_sobrescrevem_historico(contexto):
    sessao, versao, elemento, entrada = contexto
    repo = _repo(sessao)
    primeiro = repo.criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig(), proveniencia={"origem": "primeira"})
    antigo = dict(primeiro.metadados_operacionais)
    elemento.metadados_origem = {"artigo": 1, "metodo_ocr": "outro", "qualidade_ocr": 0.1}
    sessao.flush()
    atual = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
    segundo = repo.criar_ou_obter(atual, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig(), proveniencia={"origem": "segunda"})
    assert segundo.id == primeiro.id
    assert segundo.metadados_operacionais == antigo
    assert segundo.proveniencia == {"origem": "primeira"}


def test_fk_composta_e_unicidade_no_sqlite(contexto):
    sessao, versao, _elemento, entrada = contexto
    assert sessao.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    identidade = _repo(sessao).criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
    sessao.flush()
    valores = {c.name: getattr(identidade, c.name) for c in identidade.__table__.columns if c.name != "id"}
    with pytest.raises(IntegrityError), sessao.begin_nested():
        sessao.execute(DocumentoElementoIdentidade.__table__.insert().values(**valores))
    outra = DocumentoVersao(fonte_id=versao.fonte_id, numero_versao=2, sha256="d" * 64, caminho_silo="outro", tamanho_bytes=1)
    sessao.add(outra)
    sessao.flush()
    valores["versao_documento_id"] = outra.id
    with pytest.raises(IntegrityError), sessao.begin_nested():
        sessao.execute(DocumentoElementoIdentidade.__table__.insert().values(**valores))


def test_modelo_permite_outra_versao_de_normalizacao(contexto):
    sessao, versao, _elemento, entrada = contexto
    identidade = _repo(sessao).criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
    sessao.flush()
    valores = {c.name: getattr(identidade, c.name) for c in identidade.__table__.columns if c.name != "id"}
    valores["versao_normalizacao"] = "normalization-futura"
    sessao.execute(DocumentoElementoIdentidade.__table__.insert().values(**valores))
    assert len(sessao.scalars(select(DocumentoElementoIdentidade)).all()) == 2


def test_vetor_historico_persistido(contexto):
    sessao, versao, elemento, _entrada = contexto
    elemento.secao_hierarquia = "Capítulo I"
    elemento.pagina = 2
    elemento.linha_inicio = 10
    elemento.linha_fim = 12
    elemento.metadados_origem = {"artigo": 1, "metodo_ocr": "tesseract"}
    sessao.flush()
    entrada = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
    anchor = calcular_element_anchor_v1(entrada.descritor)
    assert anchor == "c5fd0e3ece83311a737cf78acfb55ef6a645efe74634cad5fb83e373187562ef"
    entrada_v1 = replace(entrada, identidade=replace(
        entrada.identidade, element_anchor=anchor,
        element_fingerprint=calcular_element_fingerprint(anchor, entrada.identidade.element_content_hash),
    ))
    identidade = _repo(sessao).criar_ou_obter(
        entrada_v1, versao_documento_id=versao.id, documento_sha256="a" * 64,
        config=ChunkingConfig(), versao_ancora="element-anchor-v1",
    )
    assert identidade.element_anchor == anchor
    assert identidade.descritor_canonico["metadados_estruturais"]["metodo_ocr"] == "tesseract"


def test_interface_explicita_cria_snapshots_idempotentes_sem_commit(contexto_arquivo):
    _engine, fabrica, (versao_id, _elemento_id), _entrada = contexto_arquivo
    with fabrica() as sessao:
        # Usa uma nova versao para exercitar criacao sem remover identidade historica.
        outra = DocumentoVersao(fonte_id=sessao.get(DocumentoVersao, versao_id).fonte_id, numero_versao=2, sha256="d" * 64, caminho_silo="d", tamanho_bytes=3)
        sessao.add(outra)
        sessao.flush()
        item = DocumentoElemento(versao_documento_id=outra.id, ordem=1, tipo_elemento="texto", conteudo_texto="a\r\nb", elemento_hash="b" * 64, metadados_origem={"artigo": 2})
        sessao.add(item)
        sessao.flush()
        primeiro = construir_e_persistir_identidades_chunking(sessao, outra.id, config=ChunkingConfig(), documento_sha256="d" * 64)
        segundo = construir_e_persistir_identidades_chunking(sessao, outra.id, config=ChunkingConfig(), documento_sha256="d" * 64)
        assert len(primeiro) == 1 and primeiro[0].id == segundo[0].id
        assert primeiro[0].elemento_id == item.id
        assert primeiro[0].conteudo_normalizado == "a\nb"
        assert primeiro[0].descritor_canonico["metadados_estruturais"] == {"artigo": 2}
        assert primeiro[0].element_anchor and primeiro[0].element_fingerprint
        sessao.rollback()
        with fabrica() as verificacao:
            assert verificacao.scalar(select(DocumentoVersao).where(DocumentoVersao.sha256 == "d" * 64)) is None


def test_interface_explicita_rejeita_ambiguidade_e_versao_ausente(contexto):
    sessao, versao, elemento, _entrada = contexto
    with pytest.raises(VersaoDocumentoInexistente):
        construir_e_persistir_identidades_chunking(sessao, 999, config=ChunkingConfig(), documento_sha256="a" * 64)
    duplicado = DocumentoElemento(versao_documento_id=versao.id, ordem=2, tipo_elemento=elemento.tipo_elemento, secao_hierarquia=elemento.secao_hierarquia, pagina=elemento.pagina, linha_inicio=elemento.linha_inicio, linha_fim=elemento.linha_fim, conteudo_texto=elemento.conteudo_texto, elemento_hash="c" * 64, metadados_origem=elemento.metadados_origem)
    sessao.add(duplicado)
    sessao.flush()
    with pytest.raises(ElementosEstruturalmenteAmbiguos):
        construir_e_persistir_identidades_chunking(sessao, versao.id, config=ChunkingConfig(), documento_sha256="a" * 64)


def test_outro_elemento_mutado_nao_bloqueia_nem_sofre_flush(contexto):
    sessao, versao, _elemento, entrada = contexto
    outro = DocumentoElemento(versao_documento_id=versao.id, ordem=2, tipo_elemento="outro", conteudo_texto="original", elemento_hash="c" * 64, metadados_origem={"origem": {"x": 1}})
    sessao.add(outro)
    sessao.flush()
    outro.metadados_origem["origem"]["x"] = 3
    outro.conteudo_texto = "pendente"
    novo = FonteAcervo(codigo_documento="NAO-RELACIONADO", titulo="Pendente", orgao="S", tipo="norma", formato="txt")
    sessao.add(novo)
    identidade = _repo(sessao).criar_ou_obter(entrada, versao_documento_id=versao.id, documento_sha256="a" * 64, config=ChunkingConfig())
    assert identidade.id is None and identidade in sessao.new
    assert novo in sessao.new and outro in sessao.dirty
    assert outro.metadados_origem["origem"]["x"] == 3
    with sessao.no_autoflush:
        assert sessao.execute(select(DocumentoElemento.__table__.c.conteudo_texto).where(DocumentoElemento.id == outro.id)).scalar_one() == "original"


def test_adaptador_leitura_nao_emite_dml(contexto):
    sessao, versao, _elemento, _entrada = contexto
    comandos = []
    def capturar(_conn, _cursor, statement, _params, _context, _many):
        comandos.append(statement)
    engine = sessao.get_bind()
    event.listen(engine, "before_cursor_execute", capturar)
    try:
        assert len(construir_elementos_chunking(sessao, versao.id, config=ChunkingConfig())) == 1
        assert comandos
        assert not any(s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE")) for s in comandos)
    finally:
        event.remove(engine, "before_cursor_execute", capturar)


def test_identidade_pendente_reutilizada_sem_insert_ate_flush(contexto):
    sessao, versao, _elemento, entrada = contexto
    comandos = []
    engine = sessao.get_bind()
    def capturar(_conn, _cursor, statement, _params, _context, _many):
        comandos.append(statement)
    event.listen(engine, "before_cursor_execute", capturar)
    try:
        repo = _repo(sessao)
        kwargs = {"versao_documento_id": versao.id, "documento_sha256": "a" * 64, "config": ChunkingConfig()}
        primeira = repo.criar_ou_obter(entrada, **kwargs)
        segunda = repo.criar_ou_obter(entrada, **kwargs)
        assert primeira is segunda and primeira.id is None and primeira in sessao.new
        assert not any(s.lstrip().upper().startswith("INSERT") for s in comandos)
        sessao.flush()
        assert primeira.id is not None
        assert len(sessao.scalars(select(DocumentoElementoIdentidade)).all()) == 1
    finally:
        event.remove(engine, "before_cursor_execute", capturar)


def test_snapshot_pendente_divergente_rejeitado(contexto):
    sessao, versao, _elemento, entrada = contexto
    repo = _repo(sessao)
    kwargs = {"versao_documento_id": versao.id, "documento_sha256": "a" * 64, "config": ChunkingConfig()}
    primeira = repo.criar_ou_obter(entrada, **kwargs)
    primeira.descritor_canonico = {"divergente": True}
    with pytest.raises(ConflitoIdentidadeElemento):
        repo.criar_ou_obter(entrada, **kwargs)
    assert primeira in sessao.new


def test_commit_e_rollback_sao_do_chamador(contexto_arquivo):
    _engine, fabrica, (versao_id, elemento_id), _entrada = contexto_arquivo
    with fabrica() as sessao:
        origem = sessao.get(DocumentoElemento, elemento_id)
        origem.secao_hierarquia = "nova secao"
        sessao.flush()
        atual = construir_elemento_chunk_input(origem, config=ChunkingConfig())
        # Outra versao contratual permite coexistir com o snapshot da fixture.
        anchor = calcular_element_anchor_v1(atual.descritor)
        v1 = replace(atual, identidade=replace(atual.identidade, element_anchor=anchor, element_fingerprint=calcular_element_fingerprint(anchor, atual.identidade.element_content_hash)))
        item = _repo(sessao).criar_ou_obter(v1, versao_documento_id=versao_id, documento_sha256="a" * 64, config=ChunkingConfig(), versao_ancora="element-anchor-v1")
        assert item.id is None
        sessao.rollback()
    with fabrica() as sessao:
        assert len(sessao.scalars(select(DocumentoElementoIdentidade)).all()) == 1
        origem = sessao.get(DocumentoElemento, elemento_id)
        atual = construir_elemento_chunk_input(origem, config=ChunkingConfig())
        anchor = calcular_element_anchor_v1(atual.descritor)
        v1 = replace(atual, identidade=replace(atual.identidade, element_anchor=anchor, element_fingerprint=calcular_element_fingerprint(anchor, atual.identidade.element_content_hash)))
        item = _repo(sessao).criar_ou_obter(v1, versao_documento_id=versao_id, documento_sha256="a" * 64, config=ChunkingConfig(), versao_ancora="element-anchor-v1")
        sessao.commit()
        item_id = item.id
    with fabrica() as sessao:
        assert sessao.get(DocumentoElementoIdentidade, item_id) is not None
        assert len(sessao.scalars(select(DocumentoElementoIdentidade)).all()) == 2
