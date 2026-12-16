from __future__ import annotations

import unicodedata

import pytest

from backend.banco.conexao import Base
from engenharia_dados.banco.adaptador_elementos import (
    ElementosEstruturalmenteAmbiguos,
    VersaoDocumentoInexistente,
    construir_descritor_elemento,
    construir_elemento_chunk_input,
    construir_elementos_chunking,
)
from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_fabrica_sessao_dados
from engenharia_dados.banco.modelos_dados import DocumentoElemento, DocumentoVersao, FonteAcervo
from engenharia_dados.identidade.contratos_chunking import ChunkingConfig, ChunkingInput
from engenharia_dados.identidade.normalizacao import (
    NORMALIZACAO_ELEMENTO_VERSION,
    normalizar_conteudo_elemento,
)


@pytest.fixture
def sessao():
    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica() as session:
        fonte = FonteAcervo(
            codigo_documento="DOC-ADAPTADOR",
            titulo="Documento",
            orgao="SEDUC",
            tipo="norma",
            formato="txt",
        )
        versao = DocumentoVersao(
            fonte=fonte,
            sha256="a" * 64,
            caminho_silo="documento.txt",
            tamanho_bytes=10,
        )
        session.add(versao)
        session.flush()
        yield session, versao
    engine.dispose()


def _adicionar(
    session,
    versao,
    *,
    ordem=1,
    texto="Olá\r\nMundo",
    tipo="paragrafo",
    dados_tabela=None,
    metadados=None,
):
    item = DocumentoElemento(
        versao_documento_id=versao.id,
        ordem=ordem,
        tipo_elemento=tipo,
        secao_hierarquia="Seção I",
        pagina=2,
        linha_inicio=3,
        linha_fim=4,
        conteudo_texto=texto,
        dados_tabela_json=dados_tabela,
        elemento_hash="b" * 64,
        metadados_origem=metadados or {},
    )
    session.add(item)
    session.flush()
    return item


def test_normalizador_preserva_unicode_espacos_pontuacao_e_apenas_uniformiza_finais():
    texto = "  Ação\t— tabela;\r\nLinha  2\rFim  "
    assert normalizar_conteudo_elemento(texto) == "  Ação\t— tabela;\nLinha  2\nFim  "
    assert NORMALIZACAO_ELEMENTO_VERSION == "normalization-v1"


def test_normalizador_remove_nul_sem_strip_ou_colapso():
    assert normalizar_conteudo_elemento("  a\x00  b  ") == "  a  b  "


def test_normalizador_rejeita_versao_desconhecida_e_tipo_invalido():
    with pytest.raises(ValueError):
        normalizar_conteudo_elemento("texto", versao="normalization-v2")
    with pytest.raises(TypeError):
        normalizar_conteudo_elemento(1)  # type: ignore[arg-type]


def test_adaptador_preserva_ordem_e_produz_entrada_compatível(sessao):
    session, versao = sessao
    segundo = _adicionar(session, versao, ordem=2, texto="Segundo")
    primeiro = _adicionar(session, versao, ordem=1, texto="Primeiro")
    segundo.secao_hierarquia = "Seção II"
    session.flush()
    elementos = construir_elementos_chunking(session, versao.id, config=ChunkingConfig())
    assert [item.elemento_id for item in elementos] == [primeiro.id, segundo.id]
    entrada = ChunkingInput(versao.id, "a" * 64, ChunkingConfig(), tuple(elementos))
    assert entrada.elementos == elementos


def test_adaptador_constroi_descritor_com_metadados_autorizados_sem_ordem_global(sessao):
    session, versao = sessao
    elemento = _adicionar(
        session,
        versao,
        metadados={"artigo": 3, "arquivo": "origem.pdf", "elemento_hash": "nao-identidade"},
    )
    descritor = construir_descritor_elemento(elemento)
    assert dict(descritor.metadados_estruturais) == {"artigo": 3}
    assert descritor.ocorrencia_local is None


def test_conteudo_de_tabela_e_preservado_sem_politica_especial(sessao):
    session, versao = sessao
    tabela = _adicionar(
        session,
        versao,
        tipo="tabela",
        texto="Coluna A | Coluna B\n1 | 2",
        dados_tabela=[["Coluna A", "Coluna B"], ["1", "2"]],
    )
    entrada = construir_elemento_chunk_input(tabela, config=ChunkingConfig())
    assert entrada.conteudo_normalizado == "Coluna A | Coluna B\n1 | 2"
    assert entrada.descritor is not None
    assert entrada.descritor.tipo_elemento == "tabela"


def test_elemento_hash_legado_nao_participa_da_identidade(sessao):
    session, versao = sessao
    primeiro = _adicionar(session, versao, texto="Mesmo")
    segundo = _adicionar(session, versao, ordem=2, texto="Mesmo")
    primeiro.elemento_hash = "c" * 64
    segundo.elemento_hash = "d" * 64
    session.flush()
    a = construir_elemento_chunk_input(primeiro, config=ChunkingConfig())
    b = construir_elemento_chunk_input(segundo, config=ChunkingConfig())
    assert a.identidade.element_content_hash == b.identidade.element_content_hash
    assert a.identidade.element_anchor == b.identidade.element_anchor
    assert a.identidade.element_fingerprint == b.identidade.element_fingerprint


def test_identidade_e_conteudo_sao_deterministicos_em_execucoes_separadas(sessao):
    session, versao = sessao
    elemento = _adicionar(session, versao, texto="Unicode: ação — ção")
    primeira = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
    segunda = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
    assert primeira == segunda
    assert primeira.conteudo_normalizado == "Unicode: ação — ção"


def test_conteudo_vazio_rejeitado(sessao):
    session, versao = sessao
    vazio = _adicionar(session, versao, texto="   ")
    with pytest.raises(ValueError, match="sem conteúdo"):
        construir_elemento_chunk_input(vazio, config=ChunkingConfig())


def test_elemento_so_com_nul_e_rejeitado(sessao):
    session, versao = sessao
    vazio = _adicionar(session, versao, texto="\x00")
    with pytest.raises(ValueError, match="sem conteúdo"):
        construir_elemento_chunk_input(vazio, config=ChunkingConfig())


def test_elementos_de_outra_versao_nao_sao_carregados(sessao):
    session, versao = sessao
    outra_fonte = FonteAcervo(
        codigo_documento="DOC-ADAPTADOR-2",
        titulo="Outro documento",
        orgao="SEDUC",
        tipo="norma",
        formato="txt",
    )
    outra_versao = DocumentoVersao(
        fonte=outra_fonte,
        sha256="c" * 64,
        caminho_silo="outro.txt",
        tamanho_bytes=5,
    )
    session.add(outra_versao)
    session.flush()
    esperado = _adicionar(session, versao, texto="versão um")
    _adicionar(session, outra_versao, texto="versão dois")
    entradas = construir_elementos_chunking(session, versao.id, config=ChunkingConfig())
    assert [item.elemento_id for item in entradas] == [esperado.id]


def test_metadado_estrutural_invalido_e_rejeitado(sessao):
    _session, versao = sessao
    elemento = DocumentoElemento(
        id=1,
        versao_documento_id=versao.id,
        ordem=1,
        tipo_elemento="paragrafo",
        conteudo_texto="texto",
        elemento_hash="b" * 64,
        metadados_origem={"artigo": object()},
    )
    with pytest.raises(TypeError):
        construir_elemento_chunk_input(elemento, config=ChunkingConfig())


def test_metadados_ocr_ficam_na_proveniencia_sem_alterar_a_identidade(sessao):
    session, versao = sessao
    primeiro = _adicionar(
        session,
        versao,
        ordem=1,
        texto="OCR",
        metadados={"ocr": "tesseract", "qualidade_ocr": 0.8},
    )
    segundo = _adicionar(
        session,
        versao,
        ordem=2,
        texto="OCR",
        metadados={"ocr": "easyocr", "qualidade_ocr": 0.4},
    )
    primeiro.secao_hierarquia = "Seção I"
    segundo.secao_hierarquia = "Seção I"
    primeiro.pagina = 2
    segundo.pagina = 2
    primeiro.linha_inicio = 3
    segundo.linha_inicio = 4
    session.flush()
    a = construir_elemento_chunk_input(primeiro, config=ChunkingConfig())
    b = construir_elemento_chunk_input(segundo, config=ChunkingConfig())
    assert a.identidade.element_anchor != b.identidade.element_anchor
    # A diferença acima vem da localização de linha, não do OCR.
    segundo.linha_inicio = 3
    session.flush()
    b = construir_elemento_chunk_input(segundo, config=ChunkingConfig())
    assert a.identidade.element_anchor == b.identidade.element_anchor
    assert dict(a.descritor.metadados_operacionais) != dict(b.descritor.metadados_operacionais)


def test_metadados_operacionais_nao_alteram_input_hash(sessao):
    session, versao = sessao
    elemento = _adicionar(session, versao, texto="Texto", metadados={"metodo_ocr": "a"})
    config = ChunkingConfig()
    a = construir_elemento_chunk_input(elemento, config=config)
    elemento.metadados_origem = {"metodo_ocr": "b"}
    session.flush()
    b = construir_elemento_chunk_input(elemento, config=config)
    entrada_a = ChunkingInput(versao.id, "a" * 64, config, (a,))
    entrada_b = ChunkingInput(versao.id, "a" * 64, config, (b,))
    assert entrada_a.input_hash == entrada_b.input_hash


def test_versao_inexistente_e_diferenciada_de_versao_sem_elementos(sessao):
    session, versao = sessao
    assert construir_elementos_chunking(session, versao.id, config=ChunkingConfig()) == ()
    with pytest.raises(VersaoDocumentoInexistente):
        construir_elementos_chunking(session, versao.id + 100, config=ChunkingConfig())


def test_configuracao_define_exatamente_a_versao_de_normalizacao(sessao):
    session, versao = sessao
    elemento = _adicionar(session, versao, texto="A\r\nB")
    config = ChunkingConfig(versao_normalizacao=NORMALIZACAO_ELEMENTO_VERSION)
    entrada = construir_elemento_chunk_input(elemento, config=config)
    assert entrada.conteudo_normalizado == "A\nB"
    assert config.versao_normalizacao == NORMALIZACAO_ELEMENTO_VERSION


def test_configuracao_com_versao_de_normalizacao_nao_suportada_e_rejeitada(sessao):
    session, versao = sessao
    elemento = _adicionar(session, versao, texto="texto")
    config = ChunkingConfig(versao_normalizacao="normalization-v2")
    with pytest.raises(ValueError, match="versão de normalização não suportada"):
        construir_elemento_chunk_input(elemento, config=config)


def test_elementos_com_ancora_estrutural_duplicada_sao_rejeitados(sessao):
    session, versao = sessao
    _adicionar(session, versao, ordem=1, texto="Repetido")
    _adicionar(session, versao, ordem=2, texto="Repetido")
    with pytest.raises(ElementosEstruturalmenteAmbiguos):
        construir_elementos_chunking(session, versao.id, config=ChunkingConfig())


def test_metadados_estruturais_aninhados_tem_representacao_deterministica(sessao):
    session, versao = sessao
    elemento = _adicionar(
        session,
        versao,
        metadados={"artigo": {"inciso": ["I", "II"]}, "arquivo": "local.pdf"},
    )
    descritor = construir_descritor_elemento(elemento)
    assert dict(descritor.metadados_estruturais) == {
        "artigo": {"inciso": ["I", "II"]}
    }
    assert construir_descritor_elemento(elemento) == descritor


def test_formas_unicode_nfc_e_nfd_sao_processadas_sem_normalizacao_implicita(sessao):
    session, versao = sessao
    nfc = unicodedata.normalize("NFC", "ação")
    nfd = unicodedata.normalize("NFD", "ação")
    primeiro = _adicionar(session, versao, ordem=1, texto=nfc)
    segundo = _adicionar(session, versao, ordem=2, texto=nfd)
    a = construir_elemento_chunk_input(primeiro, config=ChunkingConfig())
    b = construir_elemento_chunk_input(segundo, config=ChunkingConfig())
    assert a.conteudo_normalizado == nfc
    assert b.conteudo_normalizado == nfd
    assert a.identidade.element_content_hash != b.identidade.element_content_hash


def test_sessoes_independentes_preservam_a_transformacao(tmp_path):
    engine = criar_engine_dados(f"sqlite:///{tmp_path / 'adaptador.db'}")
    Base.metadata.create_all(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica() as primeira:
        fonte = FonteAcervo(
            codigo_documento="DOC-SESSOES",
            titulo="Documento",
            orgao="SEDUC",
            tipo="norma",
            formato="txt",
        )
        versao = DocumentoVersao(
            fonte=fonte,
            sha256="e" * 64,
            caminho_silo="documento.txt",
            tamanho_bytes=5,
        )
        primeira.add(versao)
        primeira.flush()
        _adicionar(primeira, versao, texto="Persistido")
        versao_id = versao.id
        primeira.commit()
    with fabrica() as segunda:
        resultado = construir_elementos_chunking(
            segunda, versao_id, config=ChunkingConfig()
        )
        assert resultado[0].conteudo_normalizado == "Persistido"
    engine.dispose()


def test_metadados_estruturais_ausentes_rebaixam_confianca_sem_inventar_estrutura(sessao):
    session, versao = sessao
    elemento = _adicionar(session, versao, metadados={})
    entrada = construir_elemento_chunk_input(elemento, config=ChunkingConfig())
    assert entrada.descritor is not None
    assert entrada.descritor.ocorrencia_local is None
    assert entrada.identidade.nivel_confianca.value == "media"


def test_adaptador_desambigua_ancoras_colidentes_quando_solicitado(sessao):
    session, versao = sessao
    _adicionar(session, versao, ordem=1, texto="Primeiro bloco", metadados={})
    _adicionar(session, versao, ordem=2, texto="Segundo bloco", metadados={})

    with pytest.raises(ElementosEstruturalmenteAmbiguos):
        construir_elementos_chunking(session, versao.id, config=ChunkingConfig())

    desambiguados = construir_elementos_chunking(
        session, versao.id, config=ChunkingConfig(), desambiguar_ocorrencias=True
    )
    assert len(desambiguados) == 2
    assert [item.descritor.ocorrencia_local for item in desambiguados] == [1, 2]
    assert desambiguados[0].identidade.element_anchor != desambiguados[1].identidade.element_anchor

