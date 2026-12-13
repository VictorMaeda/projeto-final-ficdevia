from copy import deepcopy
from dataclasses import replace

import pytest

from engenharia_dados.identidade.chunking import CHUNK_ID_CONTRACT_VERSION, chunk_documento
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingConfig,
    ChunkingInput,
    ChunkSourceSpan,
    ElementoChunkInput,
    PapelSpan,
    UnidadeOffset,
)
from engenharia_dados.identidade.elementos import (
    DescritorElemento,
    calcular_element_content_hash,
    identificar_elemento,
)
from engenharia_dados.identidade.mapeamento_persistencia_chunking import (
    mapear_resultado_chunking,
    reconstruir_localizacao,
)


@pytest.fixture
def resultado():
    config = ChunkingConfig(tamanho_minimo=1, tamanho_alvo=10, tamanho_maximo=20, sobreposicao=0)
    elementos = []
    for i, texto in enumerate(("um", "dois"), 1):
        descritor = DescritorElemento(tipo_elemento="paragrafo", secao_hierarquia=str(i))
        elementos.append(ElementoChunkInput(i, identificar_elemento(descritor, texto), texto, descritor))
    return chunk_documento(ChunkingInput(1, "a" * 64, config, tuple(elementos)))


def mapear(resultado):
    return mapear_resultado_chunking(resultado, geracao_id=3, generation_id=resultado.generation_id,
                                     versao_documento_id=1)


def test_ordem_identificadores_hash_conteudo_e_contagens(resultado):
    mapeado = mapear(resultado)
    assert mapeado["quantidade_chunks"] == 2
    assert mapeado["quantidade_spans"] == 2
    for i, (draft, chunk) in enumerate(zip(resultado.drafts, mapeado["chunks"], strict=True)):
        assert chunk["ordem_apresentacao"] == i
        assert chunk["chunk_id"] == draft.chunk_id
        assert chunk["chunk_fingerprint"] == draft.chunk_fingerprint
        assert chunk["config_hash"] == draft.config_hash
        assert chunk["conteudo_indexavel"] == draft.conteudo_indexavel
        assert chunk["conteudo_hash"] == calcular_element_content_hash(draft.conteudo_indexavel)
        assert chunk["geracao_id"] == 3 and chunk["versao_documento_id"] == 1
        assert chunk["spans"][0]["ordem_span"] == 0
        assert chunk["spans"][0]["element_anchor"] == draft.spans[0].element_anchor


def test_metadados_opcionais_e_spans_repetidos(resultado):
    original = resultado.drafts[0]
    span = replace(original.spans[0], localizacao=(("posicao", {"linhas": [1, None]}),),
                   offset_original_inicio=0, offset_original_fim=2,
                   offset_normalizado_inicio=0, offset_normalizado_fim=2,
                   unidade_offset=UnidadeOffset.CARACTERES, parcial=True, offsets_mapeados=True)
    draft = replace(original, spans=(span, span), titulo="Título", avisos=("aviso",),
                    restricoes=("restrição",), indicadores_qualidade=("qualidade",),
                    tecnicamente_indexavel=False, secao=None)
    mapeado = mapear(replace(resultado, drafts=(draft,)))["chunks"][0]
    assert mapeado["secao"] is None
    assert mapeado["metadados"] == {
        "titulo": "Título", "avisos": ["aviso"], "restricoes": ["restrição"],
        "indicadores_qualidade": ["qualidade"], "tecnicamente_chunkavel": True,
        "tecnicamente_indexavel": False, "estrategia_versao": draft.estrategia_versao,
        "versao_algoritmo": draft.versao_algoritmo,
    }
    primeiro, segundo = mapeado["spans"]
    assert [primeiro["ordem_span"], segundo["ordem_span"]] == [0, 1]
    assert primeiro["localizacao"] == {"posicao": {"linhas": [1, None]}}
    assert primeiro["elemento_id"] == span.elemento_id
    assert primeiro["offset_original_inicio"] == 0 and primeiro["offset_normalizado_fim"] == 2
    assert primeiro["hash_segmento_origem"] is None
    assert primeiro["parcial"] and primeiro["offsets_mapeados"]
    assert primeiro["metadados_mapeamento"] is None


def test_transforma_span_completo_e_secao_nao_nula(resultado):
    original = resultado.drafts[0]
    contexto = replace(
        original.spans[0],
        papel=PapelSpan.CONTEXTO,
        localizacao=(("pagina", 3), ("celulas", [1, 2])),
        offset_original_inicio=10,
        offset_original_fim=20,
        offset_normalizado_inicio=4,
        offset_normalizado_fim=14,
        unidade_offset=UnidadeOffset.CELULAS,
        hash_segmento_origem="b" * 64,
        hash_conteudo_normalizado="c" * 64,
        parcial=True,
        offsets_mapeados=True,
    )
    draft = replace(
        original,
        spans=(original.spans[0], contexto),
        tipo_semantico="secao-tabela",
        secao="Capítulo 1",
        titulo="Título da seção",
    )
    chunk = mapear(replace(resultado, drafts=(draft,)))["chunks"][0]
    assert chunk["tipo_semantico"] == "secao-tabela"
    assert chunk["secao"] == "Capítulo 1"
    assert chunk["metadados"]["titulo"] == "Título da seção"
    span = chunk["spans"][1]
    assert span == {
        "versao_documento_id": 1,
        "ordem_span": 1,
        "papel": "contexto",
        "elemento_id": contexto.elemento_id,
        "element_anchor": contexto.element_anchor,
        "localizacao": {"celulas": [1, 2], "pagina": 3},
        "offset_original_inicio": 10,
        "offset_original_fim": 20,
        "offset_normalizado_inicio": 4,
        "offset_normalizado_fim": 14,
        "unidade_offset": "celulas",
        "hash_segmento_origem": "b" * 64,
        "hash_conteudo_normalizado": "c" * 64,
        "parcial": True,
        "offsets_mapeados": True,
        "metadados_mapeamento": None,
    }


def test_localizacao_vazia_e_ausencia_de_offsets(resultado):
    draft = resultado.drafts[0]
    span = replace(draft.spans[0], localizacao=())
    mapeado = mapear(replace(resultado, drafts=(replace(draft, spans=(span,)),)))
    saida = mapeado["chunks"][0]["spans"][0]
    assert saida["localizacao"] == {}
    assert saida["offset_original_inicio"] is None and saida["unidade_offset"] is None


def test_tuplas_aninhadas_sao_rejeitadas_sem_perda_de_tipo(resultado):
    draft = resultado.drafts[0]
    span = replace(draft.spans[0], localizacao=(("dados", {"valor": (1, 2)}),))
    with pytest.raises(TypeError, match="tuple"):
        mapear(replace(resultado, drafts=(replace(draft, spans=(span,)),)))


def test_contrato_rejeita_localizacao_ausente_duplicada_ou_invalida():
    parametros = {"elemento_id": 1, "element_anchor": "a" * 64, "papel": PapelSpan.CONTEUDO}
    with pytest.raises(TypeError):
        ChunkSourceSpan(**parametros, localizacao=None)
    with pytest.raises(ValueError, match="duplicada"):
        ChunkSourceSpan(**parametros, localizacao=(("a", 1), ("a", 2)))
    with pytest.raises(TypeError):
        ChunkSourceSpan(**parametros, localizacao=(("a", object()),))


def test_rejeita_contexto_invalido_e_chunk_duplicado(resultado):
    with pytest.raises(ValueError, match="generation_id"):
        mapear_resultado_chunking(resultado, geracao_id=1, generation_id="incompatível", versao_documento_id=1)
    with pytest.raises(ValueError, match="versao_documento_id"):
        mapear_resultado_chunking(resultado, geracao_id=1, generation_id=resultado.generation_id,
                                  versao_documento_id=0)
    with pytest.raises(ValueError, match="duplicado"):
        mapear(replace(resultado, drafts=(resultado.drafts[0], resultado.drafts[0])))


def test_determinismo_e_independencia_dos_dados(resultado):
    antes = deepcopy(resultado)
    primeiro = mapear(resultado)
    segundo = mapear(resultado)
    assert primeiro == segundo and resultado == antes
    primeiro["chunks"][0]["metadados"]["avisos"].append("alterado")
    assert resultado == antes and mapear(resultado) == segundo


def test_rastreabilidade_e_contrato_explicitamente_declarado(resultado):
    saida = mapear(resultado)
    assert saida["input_hash"] == resultado.input_hash
    assert saida["config_hash"] == resultado.config.config_hash
    assert saida["config_canonica"] == resultado.config.representacao_canonica()
    assert saida["contrato_chunk_id"] == CHUNK_ID_CONTRACT_VERSION
    assert all(chunk["contrato_identidade"] == resultado.contrato_chunk_id for chunk in saida["chunks"])
    with pytest.raises(TypeError):
        mapear_resultado_chunking(resultado, geracao_id=1, generation_id=resultado.generation_id,
                                  versao_documento_id=1, contrato_chunk_id=CHUNK_ID_CONTRACT_VERSION)
    with pytest.raises(ValueError, match="sem proveniência"):
        mapear(replace(resultado, contrato_chunk_id=None))
    with pytest.raises(ValueError, match="desconhecido"):
        mapear(replace(resultado, contrato_chunk_id="chunk-id-v2"))
    with pytest.raises(ValueError, match="input_hash"):
        mapear(replace(resultado, input_hash=None))
    with pytest.raises(ValueError, match="generation_id"):
        mapear(replace(resultado, input_hash="f" * 64))


def test_resultado_vazio_do_produtor_pode_ser_mapeado():
    entrada = ChunkingInput(1, "a" * 64, ChunkingConfig(), ())
    resultado = chunk_documento(entrada)
    saida = mapear(resultado)
    assert saida["chunks"] == []
    assert saida["contrato_chunk_id"] == resultado.contrato_chunk_id
    assert saida["input_hash"] == entrada.input_hash
    assert saida["config_hash"] == entrada.config.config_hash


def test_roundtrip_e_independencia_de_localizacao_aninhada(resultado):
    draft = resultado.drafts[0]
    dados = {"z": [True, 4, 1.5, "á", None, {"x": "antes"}]}
    span = replace(draft.spans[0], localizacao=(("z", dados), ("a", 2)))
    saida = mapear(replace(resultado, drafts=(replace(draft, spans=(span,)),)))
    local = saida["chunks"][0]["spans"][0]["localizacao"]
    assert reconstruir_localizacao(local) == span.localizacao
    assert [par[0] for par in reconstruir_localizacao({"z": 1, "a": 2})] == ["a", "z"]
    dados["z"][-1]["x"] = "depois"
    assert local["z"]["z"][-1]["x"] == "antes"
    local["z"]["z"].append("saída")
    assert "saída" not in dados["z"]


@pytest.mark.parametrize("valor", ["\x00", "\ud800", float("nan"), float("inf"), 2**63, (1,), {1: "x"}])
def test_json_incompativel_rejeitado_na_reconstrucao(valor):
    with pytest.raises((TypeError, ValueError)):
        reconstruir_localizacao({"dado": valor})


def test_ciclo_rejeitado_na_reconstrucao():
    valor = []
    valor.append(valor)
    with pytest.raises(ValueError, match="cíclica"):
        reconstruir_localizacao({"dados": valor})


@pytest.mark.parametrize(("campo", "valor"), [("tipo_semantico", "a" * 81), ("secao", "a" * 501)])
def test_limites_dos_modelos(resultado, campo, valor):
    draft = replace(resultado.drafts[0], **{campo: valor})
    with pytest.raises(ValueError, match="limite"):
        mapear(replace(resultado, drafts=(draft,)))


def test_mutacao_invalida_da_localizacao_e_rejeitada_pelo_mapeador(resultado):
    draft = resultado.drafts[0]
    dados = {"valor": "válido"}
    span = replace(draft.spans[0], localizacao=(("dados", dados),))
    dados["valor"] = "inválido\x00"
    with pytest.raises(ValueError, match="NUL"):
        mapear(replace(resultado, drafts=(replace(draft, spans=(span,)),)))


def test_metadados_do_chunk_sao_independentes_e_rejeitam_nul(resultado):
    saida = mapear(resultado)
    saida["chunks"][0]["metadados"]["restricoes"].append("modificado")
    assert resultado.drafts[0].restricoes == ()
    draft = replace(resultado.drafts[0], avisos=("inválido\x00",))
    with pytest.raises(ValueError, match="NUL"):
        mapear(replace(resultado, drafts=(draft,)))


def test_offset_fora_do_limite_do_modelo_rejeitado(resultado):
    draft = resultado.drafts[0]
    span = replace(draft.spans[0], offset_normalizado_inicio=2**31,
                   unidade_offset=UnidadeOffset.CARACTERES)
    with pytest.raises(ValueError, match="offset_normalizado_inicio"):
        mapear(replace(resultado, drafts=(replace(draft, spans=(span,)),)))
