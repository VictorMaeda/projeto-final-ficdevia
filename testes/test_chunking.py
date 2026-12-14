import re

import pytest

from engenharia_dados.identidade.chunking import (
    CHUNK_FINGERPRINT_CONTRACT_VERSION,
    CHUNK_ID_CONTRACT_VERSION,
    LEGACY_CHUNK_FINGERPRINT_CONTRACT_VERSION,
    LEGACY_CHUNK_ID_CONTRACT_VERSION,
    chunk_documento,
    representar_span_para_fingerprint,
    representar_span_para_identidade,
    representar_span_para_proveniencia,
)
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingConfig,
    ChunkingInput,
    ChunkSourceSpan,
    ElementoChunkInput,
    PapelSpan,
    UnidadeChunk,
    UnidadeOffset,
)
from engenharia_dados.identidade.elementos import DescritorElemento, identificar_elemento


def _elemento(elemento_id: int, texto: str, tipo: str = "paragrafo", secao: str = "Seção I", **meta) -> ElementoChunkInput:
    descritor = DescritorElemento(
        tipo_elemento=tipo,
        secao_hierarquia=secao,
        pagina=1,
        metadados_estruturais=tuple(meta.items()),
    )
    return ElementoChunkInput(elemento_id, identificar_elemento(descritor, texto), texto, descritor)


def _entrada(elementos, **configuracao) -> ChunkingInput:
    config = ChunkingConfig(**configuracao)
    return ChunkingInput(1, "a" * 64, config, tuple(elementos))


def test_documento_curto_preserva_texto_e_rastreabilidade() -> None:
    texto = "Texto curto da seção."
    resultado = chunk_documento(_entrada([_elemento(1, texto)]))
    assert resultado.contrato_chunk_id == CHUNK_ID_CONTRACT_VERSION
    assert len(resultado.drafts) == 1
    draft = resultado.drafts[0]
    assert draft.conteudo_indexavel == texto
    assert len(draft.spans) == 1
    assert draft.spans[0].papel is PapelSpan.CONTEUDO
    assert draft.spans[0].elemento_id == 1
    assert draft.spans[0].offset_normalizado_inicio is None


def test_vetor_historico_identificadores_chunk_8d4b067() -> None:
    # Valores obtidos executando os módulos de identidade do commit 8d4b067.
    texto = "Texto curto da secao."
    descritor = DescritorElemento(
        tipo_elemento="paragrafo", secao_hierarquia="Secao I", pagina=1
    )
    elemento = ElementoChunkInput(1, identificar_elemento(descritor, texto), texto, descritor)
    config = ChunkingConfig(tamanho_minimo=1, tamanho_alvo=10, tamanho_maximo=20, sobreposicao=0)
    entrada = ChunkingInput(1, "a" * 64, config, (elemento,))
    resultado = chunk_documento(entrada)
    assert len(resultado.drafts) == 1
    assert entrada.input_hash == "a391d8bcd5d384b0943b5baed7766d109e13aa96524ffe6c68965b933f3fefd8"
    assert config.config_hash == "cf267e860bcc59a9e8b8dd2196b37557d5b81111f1aef82bff67c0cdea757380"
    assert resultado.generation_id == "3491c073b1bdceff8134221971b3d108faa654306a88500c367453ceedece06e"
    assert resultado.drafts[0].chunk_fingerprint == "2539f66a2f06eb5e305becf91672be1d9b8dfa66bcff0ed3cce6ddc5c9cc4fc3"
    assert resultado.drafts[0].chunk_id == "5e412695a31e0a6eae931c53264a622469d4fcb637155ba3520142b6614777d5"
    assert resultado.contrato_chunk_id == "chunk-id-v3"


def test_multiplos_paragrafos_sao_agrupados_na_mesma_secao_ate_o_limite() -> None:
    elementos = [_elemento(i, f"Parágrafo {i} com conteúdo") for i in range(1, 4)]
    resultado = chunk_documento(
        _entrada(elementos, tamanho_minimo=1, tamanho_alvo=20, tamanho_maximo=20, sobreposicao=0)
    )
    assert len(resultado.drafts) == 1
    assert len(resultado.drafts[0].spans) == 3


def test_secoes_artigos_listas_e_tabelas_independentes_nao_se_sobrepoem() -> None:
    elementos = [
        _elemento(1, "Artigo um", "artigo", "Seção I", artigo=1),
        _elemento(2, "Artigo dois", "artigo", "Seção I", artigo=2),
        _elemento(3, "Item um", "item_lista", "Seção I", lista="L1"),
        _elemento(4, "Linha um", "linha_tabela", "Seção I", arquivo="x", aba="A", tabela_idx=1),
    ]
    resultado = chunk_documento(
        _entrada(elementos, tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100, sobreposicao=5)
    )
    assert len(resultado.drafts) == 4
    assert all(len(draft.spans) == 1 for draft in resultado.drafts)
    assert any("sobreposição" in aviso for aviso in resultado.avisos)


def test_elemento_grande_sem_hard_split_e_preservado_com_aviso() -> None:
    texto = " ".join(f"palavra{i}" for i in range(10))
    resultado = chunk_documento(
        _entrada(
            [_elemento(1, texto)],
            tamanho_maximo=3,
            tamanho_alvo=2,
            tamanho_minimo=1,
            sobreposicao=0,
        )
    )
    assert len(resultado.drafts) == 1
    assert resultado.drafts[0].conteudo_indexavel == texto
    assert any("preservado sem divisão" in aviso for aviso in resultado.avisos)


def test_elemento_grande_com_hard_split_preserva_palavras_e_offsets_normalizados() -> None:
    texto = " ".join(f"palavra{i}" for i in range(10))
    resultado = chunk_documento(
        _entrada(
            [_elemento(1, texto)],
            tamanho_maximo=3,
            tamanho_alvo=2,
            tamanho_minimo=1,
            sobreposicao=1,
            allow_hard_split=True,
        )
    )
    assert len(resultado.drafts) > 1
    assert all(draft.spans[0].parcial for draft in resultado.drafts)
    assert all(draft.spans[0].offset_normalizado_inicio is not None for draft in resultado.drafts)
    unicos = set(re.findall(r"palavra\d+", " ".join(d.conteudo_indexavel for d in resultado.drafts)))
    assert unicos == set(re.findall(r"palavra\d+", texto))
    assert any("hard split" in aviso for aviso in resultado.avisos)


def test_entrada_vazia_nao_descarta_silenciosamente() -> None:
    resultado = chunk_documento(_entrada([]))
    assert resultado.contrato_chunk_id == CHUNK_ID_CONTRACT_VERSION
    assert resultado.drafts == ()
    assert resultado.avisos


def test_mesma_entrada_produz_resultado_deterministico() -> None:
    entrada = _entrada([_elemento(1, "Texto")], tamanho_minimo=1)
    primeiro = chunk_documento(entrada)
    segundo = chunk_documento(entrada)
    assert primeiro == segundo
    assert primeiro.generation_id == segundo.generation_id
    assert primeiro.drafts[0].chunk_id == segundo.drafts[0].chunk_id


def test_conteudo_deve_corresponder_a_identidade() -> None:
    identidade = identificar_elemento(DescritorElemento(tipo_elemento="paragrafo"), "original")
    with pytest.raises(ValueError, match="não corresponde"):
        ElementoChunkInput(1, identidade, "alterado", DescritorElemento(tipo_elemento="paragrafo"))


def test_input_hash_considera_conteudo_processado() -> None:
    primeiro = _entrada([_elemento(1, "conteúdo A")])
    segundo = _entrada([_elemento(1, "conteúdo B")])
    assert primeiro.input_hash != segundo.input_hash


@pytest.mark.parametrize(
    ("tipo", "metadados", "mensagem"),
    [
        ("artigo", {}, "artigos sem identificador"),
        ("item_lista", {}, "itens de lista sem identificador"),
        ("linha_tabela", {}, "elementos de tabela sem identificador"),
    ],
)
def test_estruturas_sem_identificador_nao_sao_agrupadas(tipo, metadados, mensagem) -> None:
    elementos = [_elemento(1, "primeiro", tipo, **metadados), _elemento(2, "segundo", tipo, **metadados)]
    resultado = _entrada(elementos, tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100)
    chunks = chunk_documento(resultado)
    assert len(chunks.drafts) == 2
    assert any(mensagem in aviso for aviso in chunks.avisos)


def test_elementos_sem_descritor_nao_sao_agrupados() -> None:
    identidade_1 = identificar_elemento(DescritorElemento(tipo_elemento="desconhecido"), "um")
    identidade_2 = identificar_elemento(DescritorElemento(tipo_elemento="desconhecido"), "dois")
    entrada = _entrada([
        ElementoChunkInput(1, identidade_1, "um"),
        ElementoChunkInput(2, identidade_2, "dois"),
    ], tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100)
    resultado = chunk_documento(entrada)
    assert len(resultado.drafts) == 2
    assert any("sem descritor estrutural" in aviso for aviso in resultado.avisos)


def test_hard_split_preserva_trechos_e_offsets_com_espacos_unicode() -> None:
    texto = "  Árvore,  azul!\nlinha\tfinal.  "
    resultado = chunk_documento(_entrada([
        _elemento(1, texto),
    ], tamanho_minimo=1, tamanho_alvo=2, tamanho_maximo=2, sobreposicao=1, allow_hard_split=True))
    palavras = list(re.finditer(r"\S+", texto))
    for draft in resultado.drafts:
        span = draft.spans[0]
        inicio = 0 if span.offset_normalizado_inicio == 0 else palavras[span.offset_normalizado_inicio].start()
        fim_indice = span.offset_normalizado_fim
        fim = len(texto) if fim_indice == len(palavras) else palavras[fim_indice].start()
        assert draft.conteudo_indexavel == texto[inicio:fim]


def test_agrupamento_nao_insere_separador_sem_proveniencia() -> None:
    resultado = chunk_documento(_entrada([
        _elemento(1, "um"),
        _elemento(2, "dois"),
    ], tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100, sobreposicao=0))
    assert resultado.drafts[0].conteudo_indexavel == "umdois"


@pytest.mark.parametrize(
    "tipo",
    ["artigo", "item_lista", "linha_tabela"],
)
def test_ids_estruturais_diferentes_criam_fronteiras(tipo) -> None:
    primeiro = _elemento(1, "primeiro", tipo, id_estrutural="estrutura-1")
    segundo = _elemento(2, "segundo", tipo, id_estrutural="estrutura-2")
    resultado = chunk_documento(
        _entrada([primeiro, segundo], tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100)
    )
    assert len(resultado.drafts) == 2
    assert [draft.conteudo_indexavel for draft in resultado.drafts] == ["primeiro", "segundo"]


@pytest.mark.parametrize(
    ("tipo", "metadados"),
    [
        ("artigo", {"id_estrutural": "estrutura-1"}),
        ("item_lista", {"id_estrutural": "estrutura-1"}),
        ("linha_tabela", {"id_estrutural": "estrutura-1"}),
    ],
)
def test_ids_estruturais_iguais_permitam_agrupamento(tipo, metadados) -> None:
    elementos = [_elemento(1, "primeiro", tipo, **metadados), _elemento(2, "segundo", tipo, **metadados)]
    resultado = chunk_documento(
        _entrada(elementos, tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100)
    )
    assert len(resultado.drafts) == 1
    assert resultado.drafts[0].conteudo_indexavel == "primeirosegundo"


def test_tamanho_alvo_fecha_preferencialmente() -> None:
    elementos = [_elemento(1, "um dois"), _elemento(2, "três quatro")]
    resultado = chunk_documento(
        _entrada(elementos, tamanho_minimo=1, tamanho_alvo=3, tamanho_maximo=10, sobreposicao=0)
    )
    assert [draft.conteudo_indexavel for draft in resultado.drafts] == ["um dois", "três quatro"]


def test_tamanho_minimo_evita_fechamento_prematuro() -> None:
    elementos = [_elemento(1, "um"), _elemento(2, "dois"), _elemento(3, "três")]
    resultado = chunk_documento(
        _entrada(elementos, tamanho_minimo=3, tamanho_alvo=3, tamanho_maximo=10, sobreposicao=0)
    )
    assert len(resultado.drafts) == 1
    assert resultado.drafts[0].conteudo_indexavel == "umdoistrês"


def test_limite_maximo_fecha_chunk_antes_de_exceder() -> None:
    elementos = [_elemento(1, "um dois"), _elemento(2, "três quatro")]
    resultado = chunk_documento(
        _entrada(elementos, tamanho_minimo=1, tamanho_alvo=3, tamanho_maximo=3, sobreposicao=0)
    )
    assert len(resultado.drafts) == 2
    assert all(len(draft.conteudo_indexavel.split()) <= 3 for draft in resultado.drafts)


def test_unidade_em_caracteres_respeita_alvo_e_maximo() -> None:
    resultado = chunk_documento(
        _entrada(
            [_elemento(1, "abcd"), _elemento(2, "efgh")],
            unidade=UnidadeChunk.CARACTERES,
            tamanho_minimo=1,
            tamanho_alvo=5,
            tamanho_maximo=6,
            sobreposicao=0,
        )
    )
    assert [draft.conteudo_indexavel for draft in resultado.drafts] == ["abcd", "efgh"]


def test_overlap_fica_restrito_a_segmentos_do_mesmo_elemento() -> None:
    texto = " ".join(f"palavra{i}" for i in range(7))
    resultado = chunk_documento(
        _entrada(
            [_elemento(1, texto)],
            tamanho_minimo=1,
            tamanho_alvo=3,
            tamanho_maximo=3,
            sobreposicao=1,
            allow_hard_split=True,
        )
    )
    assert len(resultado.drafts) == 3
    assert all(len(draft.spans) == 1 for draft in resultado.drafts)
    assert all(draft.spans[0].elemento_id == 1 for draft in resultado.drafts)
    assert (
        resultado.drafts[0].spans[0].offset_normalizado_fim
        - resultado.drafts[1].spans[0].offset_normalizado_inicio
        == 1
    )


def test_chunk_independente_mantem_id_quando_outro_elemento_muda() -> None:
    base = _entrada([_elemento(1, "original", secao="A"), _elemento(2, "estável", secao="B")], tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100, sobreposicao=0)
    alterada = _entrada([_elemento(1, "modificado", secao="A"), _elemento(2, "estável", secao="B")], tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100, sobreposicao=0)
    primeiro = chunk_documento(base)
    segundo = chunk_documento(alterada)
    base_b = next(draft for draft in primeiro.drafts if draft.spans[0].elemento_id == 2)
    alterada_b = next(draft for draft in segundo.drafts if draft.spans[0].elemento_id == 2)
    assert primeiro.generation_id != segundo.generation_id
    assert base_b.chunk_id == alterada_b.chunk_id
    assert base_b.generation_id == primeiro.generation_id
    assert alterada_b.generation_id == segundo.generation_id


def test_mudanca_no_proprio_chunk_altera_id() -> None:
    primeiro = chunk_documento(_entrada([_elemento(1, "original")], tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100, sobreposicao=0))
    segundo = chunk_documento(_entrada([_elemento(1, "modificado")], tamanho_minimo=1, tamanho_alvo=100, tamanho_maximo=100, sobreposicao=0))
    assert primeiro.drafts[0].chunk_id != segundo.drafts[0].chunk_id
    assert primeiro.drafts[0].chunk_fingerprint != segundo.drafts[0].chunk_fingerprint


def test_configuracao_e_composicao_participam_da_identidade() -> None:
    entrada = [_elemento(1, "um")]
    primeira = chunk_documento(_entrada(entrada, tamanho_minimo=1, tamanho_alvo=2, tamanho_maximo=10, sobreposicao=0))
    configuracao_diferente = chunk_documento(_entrada(entrada, tamanho_minimo=1, tamanho_alvo=3, tamanho_maximo=10, sobreposicao=0))
    composicao_diferente = chunk_documento(_entrada([_elemento(1, "um"), _elemento(2, "dois")], tamanho_minimo=1, tamanho_alvo=10, tamanho_maximo=10, sobreposicao=0))
    assert primeira.drafts[0].chunk_id != configuracao_diferente.drafts[0].chunk_id
    assert primeira.drafts[0].chunk_id != composicao_diferente.drafts[0].chunk_id


def test_ids_de_chunks_distintos_sao_distintos_e_deterministicos() -> None:
    entrada = _entrada([_elemento(1, "um", secao="A"), _elemento(2, "dois", secao="B")], tamanho_minimo=1, tamanho_alvo=10, tamanho_maximo=10, sobreposicao=0)
    primeiro = chunk_documento(entrada)
    segundo = chunk_documento(entrada)
    ids_primeiro = [draft.chunk_id for draft in primeiro.drafts]
    assert ids_primeiro == [draft.chunk_id for draft in segundo.drafts]
    assert len(ids_primeiro) == len(set(ids_primeiro))
    assert all(draft.generation_id == primeiro.generation_id for draft in primeiro.drafts)


def test_contratos_de_identidade_dos_chunks_sao_versionados() -> None:
    assert CHUNK_ID_CONTRACT_VERSION == "chunk-id-v3"
    assert CHUNK_FINGERPRINT_CONTRACT_VERSION == "chunk-fingerprint-v2"
    assert LEGACY_CHUNK_ID_CONTRACT_VERSION == "chunk-id-v2"
    assert LEGACY_CHUNK_FINGERPRINT_CONTRACT_VERSION == "chunk-fingerprint-v1"


def test_mesma_composicao_em_versoes_documentais_tem_fingerprint_igual_e_id_diferente() -> None:
    elementos = (_elemento(1, "conteúdo estável", secao="A"),)
    config = ChunkingConfig(tamanho_minimo=1, tamanho_alvo=10, tamanho_maximo=10, sobreposicao=0)
    primeira = chunk_documento(ChunkingInput(1, "a" * 64, config, elementos))
    segunda = chunk_documento(ChunkingInput(2, "b" * 64, config, elementos))
    assert primeira.drafts[0].chunk_fingerprint == segunda.drafts[0].chunk_fingerprint
    assert primeira.drafts[0].chunk_id != segunda.drafts[0].chunk_id


def test_representacao_de_span_preserva_proveniencia_e_nulos() -> None:
    span = ChunkSourceSpan(
        elemento_id=7,
        element_anchor="a" * 64,
        papel=PapelSpan.CONTEUDO,
        localizacao=(("pagina", 3), ("secao", "A")),
        offset_normalizado_inicio=2,
        offset_normalizado_fim=8,
        unidade_offset=UnidadeOffset.CARACTERES,
        hash_conteudo_normalizado="b" * 64,
        parcial=True,
    )
    representacao = representar_span_para_identidade(span)
    assert representar_span_para_proveniencia(span) == representacao
    assert representacao == {
        "elemento_id": 7,
        "element_anchor": "a" * 64,
        "papel": "conteudo",
        "localizacao": [["pagina", 3], ["secao", "A"]],
        "offset_original_inicio": None,
        "offset_original_fim": None,
        "offset_normalizado_inicio": 2,
        "offset_normalizado_fim": 8,
        "unidade_offset": "caracteres",
        "hash_segmento_origem": None,
        "hash_conteudo_normalizado": "b" * 64,
        "parcial": True,
        "offsets_mapeados": False,
    }
    assert representar_span_para_identidade(span) == representacao


def test_fingerprint_logico_exclui_persistencia_e_proveniencia_auxiliar() -> None:
    base = ChunkSourceSpan(
        elemento_id=1,
        element_anchor="a" * 64,
        papel=PapelSpan.CONTEUDO,
        localizacao=(("pagina", 1),),
        offset_normalizado_inicio=0,
        offset_normalizado_fim=4,
        unidade_offset=UnidadeOffset.CARACTERES,
        hash_conteudo_normalizado="b" * 64,
    )
    variante = ChunkSourceSpan(
        elemento_id=99,
        element_anchor="a" * 64,
        papel=PapelSpan.CONTEUDO,
        localizacao=(("pagina", 9),),
        offset_original_inicio=10,
        offset_original_fim=14,
        offset_normalizado_inicio=0,
        offset_normalizado_fim=4,
        unidade_offset=UnidadeOffset.CARACTERES,
        hash_segmento_origem="c" * 64,
        hash_conteudo_normalizado="b" * 64,
        offsets_mapeados=True,
    )
    assert representar_span_para_fingerprint(base) == representar_span_para_fingerprint(variante)
    assert representar_span_para_proveniencia(base) != representar_span_para_proveniencia(variante)


def test_mudanca_de_elemento_id_nao_altera_id_logico_do_chunk() -> None:
    descritor = DescritorElemento(tipo_elemento="paragrafo", secao_hierarquia="A", pagina=1)
    texto = "conteúdo estável"
    primeiro = chunk_documento(
        _entrada([ElementoChunkInput(1, identificar_elemento(descritor, texto), texto, descritor)])
    )
    segundo = chunk_documento(
        _entrada([ElementoChunkInput(99, identificar_elemento(descritor, texto), texto, descritor)])
    )
    assert primeiro.drafts[0].chunk_fingerprint == segundo.drafts[0].chunk_fingerprint
    assert primeiro.drafts[0].chunk_id == segundo.drafts[0].chunk_id


def test_offsets_originais_e_mapeamento_nao_definem_fingerprint_logico() -> None:
    span = ChunkSourceSpan(
        elemento_id=1,
        element_anchor="a" * 64,
        papel=PapelSpan.CONTEUDO,
        offset_normalizado_inicio=0,
        offset_normalizado_fim=3,
        unidade_offset=UnidadeOffset.CARACTERES,
        hash_conteudo_normalizado="b" * 64,
    )
    com_origem = ChunkSourceSpan(
        elemento_id=1,
        element_anchor="a" * 64,
        papel=PapelSpan.CONTEUDO,
        offset_original_inicio=4,
        offset_original_fim=7,
        offset_normalizado_inicio=0,
        offset_normalizado_fim=3,
        unidade_offset=UnidadeOffset.CARACTERES,
        hash_segmento_origem="c" * 64,
        hash_conteudo_normalizado="b" * 64,
        offsets_mapeados=True,
    )
    assert representar_span_para_fingerprint(span) == representar_span_para_fingerprint(com_origem)


def test_representacao_distingue_papel_e_localizacao() -> None:
    base = ChunkSourceSpan(elemento_id=1, element_anchor="a" * 64, papel=PapelSpan.CONTEUDO)
    variante = ChunkSourceSpan(
        elemento_id=1,
        element_anchor="a" * 64,
        papel=PapelSpan.CONTEXTO,
        localizacao=(("secao", "B"),),
    )
    assert representar_span_para_identidade(base) != representar_span_para_identidade(variante)


def test_chunks_de_hard_split_e_overlap_tem_ids_distintos() -> None:
    texto = " ".join(f"palavra{i}" for i in range(8))
    resultado = chunk_documento(
        _entrada(
            [_elemento(1, texto)],
            tamanho_minimo=1,
            tamanho_alvo=3,
            tamanho_maximo=3,
            sobreposicao=1,
            allow_hard_split=True,
        )
    )
    assert len({draft.chunk_id for draft in resultado.drafts}) == len(resultado.drafts)
