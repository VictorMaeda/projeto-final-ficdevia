import re

from engenharia_dados.identidade.chunking import chunk_documento
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingConfig,
    ChunkingInput,
    ElementoChunkInput,
    PapelSpan,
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
    assert len(resultado.drafts) == 1
    draft = resultado.drafts[0]
    assert draft.conteudo_indexavel == texto
    assert len(draft.spans) == 1
    assert draft.spans[0].papel is PapelSpan.CONTEUDO
    assert draft.spans[0].elemento_id == 1
    assert draft.spans[0].offset_normalizado_inicio is None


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
    assert resultado.drafts == ()
    assert resultado.avisos


def test_mesma_entrada_produz_resultado_deterministico() -> None:
    entrada = _entrada([_elemento(1, "Texto")], tamanho_minimo=1)
    primeiro = chunk_documento(entrada)
    segundo = chunk_documento(entrada)
    assert primeiro == segundo
    assert primeiro.generation_id == segundo.generation_id
    assert primeiro.drafts[0].chunk_id == segundo.drafts[0].chunk_id
