from copy import deepcopy

from sqlalchemy import inspect

from engenharia_dados.banco.materializacao_chunking import (
    MaterializacaoChunking,
    materializar_resultado_mapeado,
)


def _span(ordem: int, elemento_id: int, *, papel: str = "conteudo") -> dict:
    return {
        "versao_documento_id": 7,
        "ordem_span": ordem,
        "papel": papel,
        "elemento_id": elemento_id,
        "element_anchor": f"{elemento_id:064x}",
        "localizacao": {"pagina": elemento_id, "linhas": [1, None]},
        "offset_original_inicio": 10 + ordem,
        "offset_original_fim": 20 + ordem,
        "offset_normalizado_inicio": 5 + ordem,
        "offset_normalizado_fim": 15 + ordem,
        "unidade_offset": "caracteres",
        "hash_segmento_origem": "a" * 64,
        "hash_conteudo_normalizado": "b" * 64,
        "parcial": ordem == 1,
        "offsets_mapeados": True,
        "metadados_mapeamento": {"fonte": ["x", ordem]},
    }


def _chunk(ordem: int, spans: list[dict]) -> dict:
    return {
        "geracao_id": 11,
        "versao_documento_id": 7,
        "chunk_id": f"{ordem + 1:064x}",
        "chunk_fingerprint": f"{ordem + 2:064x}",
        "conteudo_indexavel": f"conteúdo {ordem}",
        "conteudo_hash": "c" * 64,
        "config_hash": "d" * 64,
        "ordem_apresentacao": ordem,
        "tipo_semantico": "paragrafo",
        "secao": "Seção 1" if ordem == 0 else None,
        "metadados": {"titulo": "Título", "flags": [True, None, ordem]},
        "contrato_identidade": "chunk-id-v3",
        "spans": spans,
    }


def _resultado(*chunks: dict) -> dict:
    return {
        "generation_id": "e" * 64,
        "input_hash": "f" * 64,
        "config_hash": "d" * 64,
        "config_canonica": {"tamanho": 10},
        "estrategia_versao": "estrategia-v1",
        "versao_algoritmo": "algoritmo-v1",
        "contrato_chunk_id": "chunk-id-v3",
        "chunks": list(chunks),
        "quantidade_chunks": len(chunks),
        "quantidade_spans": sum(len(chunk["spans"]) for chunk in chunks),
        "avisos": [],
        "erros": [],
    }


def test_materializa_chunk_completo_e_preserva_campos():
    entrada = _resultado(_chunk(0, [_span(0, 21), _span(1, 22, papel="contexto")]))
    original = deepcopy(entrada)

    materializado = materializar_resultado_mapeado(entrada)

    assert isinstance(materializado, MaterializacaoChunking)
    assert len(materializado.chunks) == 1
    assert len(materializado.spans) == 2
    chunk = materializado.chunks[0]
    assert inspect(chunk).transient
    assert chunk.id is None
    assert chunk.geracao_id == 11
    assert chunk.versao_documento_id == 7
    assert chunk.chunk_id == "1".zfill(64)
    assert chunk.chunk_fingerprint == "2".zfill(64)
    assert chunk.conteudo_indexavel == "conteúdo 0"
    assert chunk.conteudo_hash == "c" * 64
    assert chunk.config_hash == "d" * 64
    assert chunk.ordem_apresentacao == 0
    assert chunk.tipo_semantico == "paragrafo"
    assert chunk.secao == "Seção 1"
    assert chunk.metadados == {"titulo": "Título", "flags": [True, None, 0]}
    assert chunk.contrato_identidade == "chunk-id-v3"
    assert [span.ordem_span for span in chunk.spans] == [0, 1]
    assert [span.elemento_id for span in chunk.spans] == [21, 22]
    assert materializado.spans[0].chunk is chunk
    assert materializado.spans[0].documento_chunk_id is None
    assert materializado.spans[1].papel == "contexto"
    assert materializado.spans[1].localizacao == {"pagina": 22, "linhas": [1, None]}
    assert materializado.spans[1].offset_normalizado_fim == 16
    assert materializado.spans[1].unidade_offset == "caracteres"
    assert materializado.spans[1].hash_segmento_origem == "a" * 64
    assert materializado.spans[1].hash_conteudo_normalizado == "b" * 64
    assert materializado.spans[1].parcial is True
    assert materializado.spans[1].offsets_mapeados is True
    assert materializado.spans[1].metadados_mapeamento == {"fonte": ["x", 1]}
    assert entrada == original

    chunk.metadados["flags"].append("alterado")
    materializado.spans[0].localizacao["pagina"] = 999
    assert entrada == original


def test_materializa_multiplos_chunks_e_preserva_relacoes_e_ordem():
    entrada = _resultado(
        _chunk(0, [_span(0, 31)]),
        _chunk(1, [_span(0, 41), _span(1, 42)]),
    )

    materializado = materializar_resultado_mapeado(entrada)

    assert [chunk.ordem_apresentacao for chunk in materializado.chunks] == [0, 1]
    assert [chunk.chunk_id for chunk in materializado.chunks] == ["1".zfill(64), "2".zfill(64)]
    assert [[span.elemento_id for span in chunk.spans] for chunk in materializado.chunks] == [
        [31], [41, 42]
    ]
    assert [span.chunk for span in materializado.spans] == [
        materializado.chunks[0], materializado.chunks[1], materializado.chunks[1]
    ]


def test_materializa_resultado_vazio_sem_objetos_artificiais():
    materializado = materializar_resultado_mapeado(_resultado())

    assert materializado.chunks == ()
    assert materializado.spans == ()


def test_materializacao_preserva_opcionais_nulos():
    span = _span(0, 55)
    span.update({
        "localizacao": None,
        "offset_original_inicio": None,
        "offset_original_fim": None,
        "offset_normalizado_inicio": None,
        "offset_normalizado_fim": None,
        "unidade_offset": None,
        "hash_segmento_origem": None,
        "hash_conteudo_normalizado": None,
        "parcial": False,
        "offsets_mapeados": False,
        "metadados_mapeamento": None,
    })
    chunk = _chunk(0, [span])
    chunk["tipo_semantico"] = None
    chunk["secao"] = None

    materializado = materializar_resultado_mapeado(_resultado(chunk))

    assert materializado.chunks[0].tipo_semantico is None
    assert materializado.chunks[0].secao is None
    assert materializado.spans[0].localizacao is None
    assert materializado.spans[0].unidade_offset is None
    assert materializado.spans[0].metadados_mapeamento is None


def test_campo_presente_com_none_preserva_none_sem_default_artificial():
    span = _span(0, 61)
    span["localizacao"] = None
    span["metadados_mapeamento"] = None
    chunk = _chunk(0, [span])
    chunk["tipo_semantico"] = None
    chunk["secao"] = None

    materializado = materializar_resultado_mapeado(_resultado(chunk))

    assert materializado.chunks[0].tipo_semantico is None
    assert materializado.chunks[0].secao is None
    assert materializado.spans[0].localizacao is None
    assert materializado.spans[0].metadados_mapeamento is None


def test_campo_obrigatorio_ausente_e_rejeitado():
    entrada = _resultado(_chunk(0, [_span(0, 71)]))
    del entrada["chunks"][0]["chunk_id"]

    try:
        materializar_resultado_mapeado(entrada)
    except ValueError as exc:
        assert "chunk_id" in str(exc)
    else:
        raise AssertionError("campo obrigatório ausente deveria ser rejeitado")


def test_campo_opcional_ausente_do_contrato_e_rejeitado_sem_inventar_valor():
    entrada = _resultado(_chunk(0, [_span(0, 81)]))
    del entrada["chunks"][0]["secao"]

    try:
        materializar_resultado_mapeado(entrada)
    except ValueError as exc:
        assert "secao" in str(exc)
    else:
        raise AssertionError("campo ausente não deveria receber valor inventado")
