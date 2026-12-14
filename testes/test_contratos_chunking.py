import pytest

from engenharia_dados.identidade.contratos_chunking import (
    ChunkDraft,
    ChunkingConfig,
    ChunkingInput,
    ChunkingResult,
    ChunkSourceSpan,
    ElementoChunkInput,
    EstadoChunking,
    PapelSpan,
    UnidadeOffset,
)
from engenharia_dados.identidade.elementos import DescritorElemento, identificar_elemento


def _config(**alteracoes) -> ChunkingConfig:
    return ChunkingConfig(**alteracoes)


def _entrada(config: ChunkingConfig | None = None) -> ChunkingInput:
    identidade = identificar_elemento(
        DescritorElemento(tipo_elemento="paragrafo", secao_hierarquia="Seção I", pagina=1),
        "Texto normalizado",
    )
    return ChunkingInput(
        versao_documento_id=4,
        documento_sha256="a" * 64,
        config=config or _config(),
        elementos=(ElementoChunkInput(7, identidade, "Texto normalizado"),),
    )


def _span(papel: PapelSpan = PapelSpan.CONTEUDO) -> ChunkSourceSpan:
    return ChunkSourceSpan(
        elemento_id=7,
        element_anchor="b" * 64,
        papel=papel,
        localizacao=(("pagina", 1), ("paragrafo", 1)),
        offset_original_inicio=0,
        offset_original_fim=10,
        unidade_offset=UnidadeOffset.CARACTERES,
        hash_segmento_origem="c" * 64,
        hash_conteudo_normalizado="d" * 64,
        parcial=True,
    )


def _draft(config: ChunkingConfig | None = None) -> ChunkDraft:
    configuracao = config or _config()
    return ChunkDraft(
        generation_id="geracao-1",
        estrategia_versao=configuracao.estrategia_versao,
        versao_algoritmo=configuracao.versao_algoritmo,
        config_hash=configuracao.config_hash,
        chunk_id="e" * 64,
        chunk_fingerprint="f" * 64,
        conteudo_indexavel="Texto",
        spans=(_span(),),
        tipo_semantico="paragrafo",
        indicadores_qualidade=("normalizado",),
    )


def test_configuracao_e_hash_sao_imutaveis_e_deterministicos() -> None:
    primeira = _config()
    segunda = _config()
    assert primeira.representacao_canonica() == segunda.representacao_canonica()
    assert primeira.config_hash == segunda.config_hash
    with pytest.raises((AttributeError, TypeError)):
        primeira.tamanho_alvo = 500


def test_configuracao_rejeita_limites_inconsistentes() -> None:
    with pytest.raises(ValueError):
        ChunkingConfig(tamanho_minimo=100, tamanho_alvo=50)
    with pytest.raises(ValueError):
        ChunkingConfig(tamanho_maximo=100, sobreposicao=100)
    with pytest.raises(TypeError):
        ChunkingConfig(unidade="palavras")


def test_configuracao_rejeita_regras_ainda_nao_suportadas() -> None:
    with pytest.raises(ValueError, match="não são suportadas"):
        ChunkingConfig(regras_semanticas=(("lista", "preservar_item"),))
    with pytest.raises(ValueError, match="não são suportadas"):
        ChunkingConfig(regras_sobreposicao=(("paragrafo", 1),))


def test_span_distingue_conteudo_de_contexto_e_valida_offsets() -> None:
    assert _span().papel is PapelSpan.CONTEUDO
    assert _span(PapelSpan.CONTEXTO).papel is PapelSpan.CONTEXTO
    with pytest.raises(ValueError):
        ChunkSourceSpan(7, "b" * 64, PapelSpan.CONTEUDO, offset_original_inicio=2)
    with pytest.raises(ValueError):
        ChunkSourceSpan(7, "b" * 64, PapelSpan.CONTEUDO, offset_original_inicio=4, offset_original_fim=2, unidade_offset=UnidadeOffset.CARACTERES)
    with pytest.raises(ValueError):
        ChunkSourceSpan(7, "b" * 64, PapelSpan.CONTEUDO, offset_normalizado_inicio=0, offset_normalizado_fim=1, unidade_offset=UnidadeOffset.CARACTERES, offsets_mapeados=True)


def test_input_hash_inclui_configuracao_e_elementos() -> None:
    entrada = _entrada()
    assert entrada.input_hash == _entrada().input_hash
    assert entrada.input_hash != _entrada(_config(tamanho_alvo=451)).input_hash


def test_draft_nao_tem_elegibilidade_permanente_e_resultado_valida_consistencia() -> None:
    config = _config()
    draft = _draft(config)
    assert not hasattr(draft, "elegivel_para_recuperacao")
    resultado = ChunkingResult("geracao-1", config, EstadoChunking.CONCLUIDA, (draft,))
    assert resultado.contrato_chunk_id is None
    assert resultado.drafts == (draft,)
    with pytest.raises(ValueError):
        ChunkingResult("outra", config, EstadoChunking.PENDENTE, (draft,))


def test_resultado_concluido_nao_aceita_erros() -> None:
    with pytest.raises(ValueError):
        ChunkingResult("geracao-1", _config(), EstadoChunking.CONCLUIDA, erros=("falha",))


def test_draft_exige_span_de_conteudo() -> None:
    config = _config()
    with pytest.raises(ValueError):
        ChunkDraft(
            generation_id="geracao-1",
            estrategia_versao=config.estrategia_versao,
            versao_algoritmo=config.versao_algoritmo,
            config_hash=config.config_hash,
            chunk_id="e" * 64,
            chunk_fingerprint="f" * 64,
            conteudo_indexavel="Texto",
            spans=(_span(PapelSpan.CONTEXTO),),
            tipo_semantico="paragrafo",
        )
