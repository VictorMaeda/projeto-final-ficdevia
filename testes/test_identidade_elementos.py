import pytest

from engenharia_dados.identidade.elementos import (
    ELEMENT_ANCHOR_VERSION,
    ELEMENT_FINGERPRINT_VERSION,
    LEGACY_ELEMENT_ANCHOR_VERSION,
    DescritorElemento,
    NivelConfianca,
    calcular_element_anchor,
    calcular_element_anchor_v1,
    calcular_element_content_hash,
    identificar_elemento,
)


def _descritor(**alteracoes) -> DescritorElemento:
    base = {
        "tipo_elemento": "paragrafo",
        "secao_hierarquia": "Capítulo I / Disposições gerais",
        "pagina": 2,
        "linha_inicio": 10,
        "linha_fim": 12,
        "metadados_estruturais": (("arquivo", "norma.pdf"), ("paragrafo", 1)),
    }
    base.update(alteracoes)
    return DescritorElemento(**base)


def test_identidade_e_deterministica_e_versionada() -> None:
    descritor = _descritor()
    primeira = identificar_elemento(descritor, "Texto normalizado.")
    segunda = identificar_elemento(descritor, "Texto normalizado.")
    assert primeira == segunda
    assert len(primeira.element_anchor) == 64
    assert len(primeira.element_content_hash) == 64
    assert len(primeira.element_fingerprint) == 64
    assert ELEMENT_ANCHOR_VERSION == "element-anchor-v2"
    assert LEGACY_ELEMENT_ANCHOR_VERSION == "element-anchor-v1"
    assert ELEMENT_FINGERPRINT_VERSION == "element-fingerprint-v1"


def test_vetor_historico_element_anchor_v1() -> None:
    descritor = _descritor(
        secao_hierarquia="Capítulo I",
        pagina=2,
        linha_inicio=10,
        linha_fim=12,
        metadados_estruturais=(("artigo", 1),),
        metadados_operacionais=(("metodo_ocr", "tesseract"),),
    )
    assert calcular_element_anchor_v1(descritor) == (
        "c5fd0e3ece83311a737cf78acfb55ef6a645efe74634cad5fb83e373187562ef"
    )


def test_v1_e_independente_da_implementacao_atual_v2() -> None:
    descritor = _descritor(metadados_operacionais=(("ocr", "local"),))
    assert calcular_element_anchor_v1(descritor) != calcular_element_anchor(descritor)


def test_v1_rejeita_metadado_operacional_sem_contrato_historico() -> None:
    descritor = _descritor(metadados_operacionais=(("novo_campo", "valor"),))
    with pytest.raises(ValueError, match="sem contrato histórico"):
        calcular_element_anchor_v1(descritor)


def test_alteracao_textual_preserva_anchor_mas_muda_hash_e_fingerprint() -> None:
    descritor = _descritor()
    primeiro = identificar_elemento(descritor, "Texto A")
    segundo = identificar_elemento(descritor, "Texto B")
    assert primeiro.element_anchor == segundo.element_anchor
    assert primeiro.element_content_hash != segundo.element_content_hash
    assert primeiro.element_fingerprint != segundo.element_fingerprint


def test_alteracao_estrutural_muda_anchor_e_fingerprint() -> None:
    primeiro = identificar_elemento(_descritor(), "Texto")
    segundo = identificar_elemento(_descritor(secao_hierarquia="Capítulo II"), "Texto")
    assert primeiro.element_anchor != segundo.element_anchor
    assert primeiro.element_fingerprint != segundo.element_fingerprint
    assert primeiro.element_content_hash == segundo.element_content_hash


def test_insercao_em_outra_secao_nao_altera_descritor_existente() -> None:
    existente = _descritor()
    inserido = _descritor(secao_hierarquia="Capítulo preliminar", pagina=1, linha_inicio=1, linha_fim=2)
    assert calcular_element_anchor(existente) == calcular_element_anchor(_descritor())
    assert calcular_element_anchor(existente) != calcular_element_anchor(inserido)


@pytest.mark.parametrize(
    ("descritor", "nivel"),
    [
        (_descritor(metadados_estruturais=(("id_estrutural", "art-1"), ("artigo", 1))), NivelConfianca.ALTA),
        (_descritor(), NivelConfianca.MEDIA),
        (_descritor(secao_hierarquia="Capítulo I", pagina=None, linha_inicio=None, linha_fim=None), NivelConfianca.BAIXA),
        (DescritorElemento(tipo_elemento="bloco"), NivelConfianca.INDETERMINADA),
        (_descritor(metadados_operacionais=(("ocr", "local"),)), NivelConfianca.INDETERMINADA),
    ],
)
def test_classifica_confianca_e_justificativa(descritor, nivel) -> None:
    identidade = identificar_elemento(descritor, "Texto")
    assert identidade.nivel_confianca == nivel
    assert identidade.justificativa_confianca


def test_metadados_operacionais_de_ocr_nao_alteram_a_ancora() -> None:
    primeiro = _descritor(
        metadados_operacionais=(("metodo_ocr", "tesseract"), ("qualidade_ocr", 0.8))
    )
    segundo = _descritor(
        metadados_operacionais=(("metodo_ocr", "easyocr"), ("qualidade_ocr", 0.4))
    )
    identidade_a = identificar_elemento(primeiro, "Texto")
    identidade_b = identificar_elemento(segundo, "Texto")
    assert identidade_a.element_anchor == identidade_b.element_anchor
    assert identidade_a.element_fingerprint == identidade_b.element_fingerprint
    assert identidade_a.nivel_confianca == NivelConfianca.INDETERMINADA
    assert identidade_b.nivel_confianca == NivelConfianca.INDETERMINADA


def test_metadado_estrutural_autorizado_altera_a_ancora() -> None:
    primeiro = _descritor(metadados_estruturais=(("artigo", 1),))
    segundo = _descritor(metadados_estruturais=(("artigo", 2),))
    assert calcular_element_anchor(primeiro) != calcular_element_anchor(segundo)


def test_ocorrencias_locais_distinguem_duplicatas_sem_ordem_global() -> None:
    primeiro = _descritor(ocorrencia_local=1)
    segundo = _descritor(ocorrencia_local=2)
    assert calcular_element_anchor(primeiro) != calcular_element_anchor(segundo)
    assert "ordem" not in dict(primeiro.metadados_estruturais)


def test_localizacao_parcial_e_ausencia_de_localizacao_reduzem_confianca() -> None:
    parcial = identificar_elemento(_descritor(pagina=3, linha_inicio=None, linha_fim=None), "Texto")
    ausente = identificar_elemento(DescritorElemento(tipo_elemento="bloco"), "Texto")
    assert parcial.nivel_confianca == NivelConfianca.MEDIA
    assert ausente.nivel_confianca == NivelConfianca.INDETERMINADA


def test_descritor_rejeita_ordem_global_e_estruturas_invalidas() -> None:
    with pytest.raises(ValueError):
        _descritor(metadados_estruturais=(("ordem", 1),))
    with pytest.raises(TypeError):
        _descritor(metadados_estruturais=(("arquivo", {"objeto": object()}),))
    with pytest.raises(ValueError):
        _descritor(linha_inicio=4, linha_fim=3)


def test_hash_do_conteudo_nao_e_hash_do_arquivo() -> None:
    assert calcular_element_content_hash("abc") != calcular_element_content_hash("abd")
    assert calcular_element_content_hash("abc") == calcular_element_content_hash("abc")
