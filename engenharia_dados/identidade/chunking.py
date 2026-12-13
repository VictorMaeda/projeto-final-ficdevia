"""Algoritmo determinístico de chunking sem persistência ou rede."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .contratos_chunking import (
    ChunkDraft,
    ChunkingInput,
    ChunkingResult,
    ChunkSourceSpan,
    ElementoChunkInput,
    EstadoChunking,
    PapelSpan,
    UnidadeChunk,
    UnidadeOffset,
)
from .elementos import DescritorElemento, calcular_element_content_hash
from .serializacao_canonica import sha256_canonical

LEGACY_CHUNK_FINGERPRINT_CONTRACT_VERSION = "chunk-fingerprint-v1"
"""Versão histórica preservada para referência documental.

Esta constante não garante leitura, migração ou compatibilidade com registros
persistidos nessa versão.
"""

CHUNK_FINGERPRINT_CONTRACT_VERSION = "chunk-fingerprint-v2"
"""Versão do fingerprint lógico, sem referências de persistência redundantes."""

LEGACY_CHUNK_ID_CONTRACT_VERSION = "chunk-id-v2"
"""Versão histórica preservada para referência documental.

Esta constante não garante leitura, migração ou compatibilidade com registros
persistidos nessa versão.
"""

CHUNK_ID_CONTRACT_VERSION = "chunk-id-v3"
"""Versão da identidade: versão documental e fingerprint lógico do chunk.

``generation_id``, hash global do documento e ordinal global não participam
desta identidade. A geração continua registrada no draft para rastreabilidade.
"""


def calcular_generation_id(input_hash: str, config_hash: str) -> str:
    """Calcula o identificador canônico de uma geração de chunking."""
    return sha256_canonical(
        {
            "contrato": "chunk-generation-v1",
            "input_hash": input_hash,
            "config_hash": config_hash,
        }
    )


@dataclass(frozen=True)
class _Segmento:
    elemento: ElementoChunkInput
    texto: str
    inicio_normalizado: int | None = None
    fim_normalizado: int | None = None
    parcial: bool = False


def representar_span_para_fingerprint(span: ChunkSourceSpan) -> dict[str, Any]:
    """Retorna apenas os campos lógicos que definem a composição do span.

    IDs internos, localização redundante e metadados de qualidade da origem
    ficam fora desta representação. ``parcial`` participa porque descreve a
    composição efetiva produzida pelos limites do chunk.
    """
    if not isinstance(span, ChunkSourceSpan):
        raise TypeError("span deve ser uma instância de ChunkSourceSpan")
    return {
        "element_anchor": span.element_anchor,
        "papel": span.papel.value,
        "offset_normalizado_inicio": span.offset_normalizado_inicio,
        "offset_normalizado_fim": span.offset_normalizado_fim,
        "unidade_offset": None if span.unidade_offset is None else span.unidade_offset.value,
        "hash_conteudo_normalizado": span.hash_conteudo_normalizado,
        "parcial": span.parcial,
    }


def representar_span_para_proveniencia(span: ChunkSourceSpan) -> dict[str, Any]:
    """Retorna a representação canônica completa da proveniência de um span.

    Todos os campos do contrato são representados, inclusive ``None``. Os
    campos identificadores e de proveniência são mantidos juntos para que a
    identidade reflita exatamente os spans que compõem o chunk; ``offsets_mapeados``
    e ``parcial`` registram restrições auxiliares sem inventar localizações.
    """
    if not isinstance(span, ChunkSourceSpan):
        raise TypeError("span deve ser uma instância de ChunkSourceSpan")
    return {
        "elemento_id": span.elemento_id,
        "element_anchor": span.element_anchor,
        "papel": span.papel.value,
        "localizacao": [[chave, valor] for chave, valor in span.localizacao],
        "offset_original_inicio": span.offset_original_inicio,
        "offset_original_fim": span.offset_original_fim,
        "offset_normalizado_inicio": span.offset_normalizado_inicio,
        "offset_normalizado_fim": span.offset_normalizado_fim,
        "unidade_offset": None if span.unidade_offset is None else span.unidade_offset.value,
        "hash_segmento_origem": span.hash_segmento_origem,
        "hash_conteudo_normalizado": span.hash_conteudo_normalizado,
        "parcial": span.parcial,
        "offsets_mapeados": span.offsets_mapeados,
    }


def representar_span_para_identidade(span: ChunkSourceSpan) -> dict[str, Any]:
    """Função legada de compatibilidade que retorna proveniência completa.

    A função é mantida para consumidores existentes e não calcula a identidade
    lógica. Novos consumidores devem usar
    :func:`representar_span_para_fingerprint` para identidade lógica ou
    :func:`representar_span_para_proveniencia` para auditoria e rastreabilidade.
    """
    return representar_span_para_proveniencia(span)


def _descritor(elemento: ElementoChunkInput) -> DescritorElemento:
    if elemento.descritor is not None:
        return elemento.descritor
    return DescritorElemento(tipo_elemento="desconhecido")


def _tipo(elemento: ElementoChunkInput) -> str:
    return _descritor(elemento).tipo_elemento.lower()


def _metadados(elemento: ElementoChunkInput) -> dict[str, Any]:
    return dict(_descritor(elemento).metadados_estruturais)


def _secao(elemento: ElementoChunkInput) -> str | None:
    return _descritor(elemento).secao_hierarquia


def _eh_tabela(elemento: ElementoChunkInput) -> bool:
    tipo = _tipo(elemento)
    return "tabela" in tipo or tipo in {"table", "table_row", "linha_tabela"}


def _eh_artigo(elemento: ElementoChunkInput) -> bool:
    tipo = _tipo(elemento)
    return tipo == "artigo" or "artigo" in _metadados(elemento)


def _eh_lista(elemento: ElementoChunkInput) -> bool:
    tipo = _tipo(elemento)
    return "lista" in tipo or tipo in {"item", "item_lista", "list_item"}


def _chave_tabela(elemento: ElementoChunkInput) -> tuple[Any, ...]:
    metadados = _metadados(elemento)
    return (
        metadados.get("arquivo"),
        metadados.get("aba"),
        metadados.get("tabela_idx"),
        metadados.get("id_estrutural"),
    )


def _chave_artigo(elemento: ElementoChunkInput) -> Any:
    metadados = _metadados(elemento)
    return metadados.get("artigo") if metadados.get("artigo") is not None else metadados.get("id_estrutural")


def _chave_lista(elemento: ElementoChunkInput) -> Any:
    metadados = _metadados(elemento)
    identificador = metadados.get("lista")
    if identificador is None:
        identificador = metadados.get("lista_id")
    return identificador if identificador is not None else metadados.get("id_estrutural")


def _tem_id_estrutural(elemento: ElementoChunkInput, *nomes: str) -> bool:
    metadados = _metadados(elemento)
    return any(metadados.get(nome) is not None for nome in nomes) or metadados.get("id_estrutural") is not None


def _pode_agrupar(anterior: ElementoChunkInput, atual: ElementoChunkInput) -> bool:
    """Permite agrupamento somente dentro da mesma fronteira semântica."""
    if anterior.descritor is None or atual.descritor is None:
        return False
    if _secao(anterior) != _secao(atual):
        return False
    if _eh_tabela(anterior) or _eh_tabela(atual):
        return (_eh_tabela(anterior) and _eh_tabela(atual)
                and _tem_id_estrutural(anterior, "tabela_idx")
                and _tem_id_estrutural(atual, "tabela_idx")
                and _chave_tabela(anterior) == _chave_tabela(atual))
    if _eh_artigo(anterior) or _eh_artigo(atual):
        return (_eh_artigo(anterior) and _eh_artigo(atual)
                and _tem_id_estrutural(anterior, "artigo")
                and _tem_id_estrutural(atual, "artigo")
                and _chave_artigo(anterior) == _chave_artigo(atual))
    if _eh_lista(anterior) or _eh_lista(atual):
        return (_eh_lista(anterior) and _eh_lista(atual)
                and _tem_id_estrutural(anterior, "lista", "lista_id")
                and _tem_id_estrutural(atual, "lista", "lista_id")
                and _chave_lista(anterior) == _chave_lista(atual))
    if _tipo(anterior).startswith("secao") or _tipo(atual).startswith("secao"):
        return False
    return _tipo(anterior) == _tipo(atual) or {_tipo(anterior), _tipo(atual)} <= {"paragrafo", "bloco", "desconhecido"}


def _unidades(texto: str, config: ChunkingInput) -> tuple[list[tuple[str, int, int, int, int]], UnidadeOffset]:
    if config.config.unidade is UnidadeChunk.CARACTERES:
        return ([(caractere, indice, indice + 1, indice, indice + 1) for indice, caractere in enumerate(texto)], UnidadeOffset.CARACTERES)
    palavras = list(re.finditer(r"\S+", texto))
    unidades: list[tuple[str, int, int, int, int]] = []
    for indice, palavra in enumerate(palavras):
        inicio = palavra.start()
        fim = len(texto) if indice + 1 == len(palavras) else palavras[indice + 1].start()
        unidades.append((texto[inicio:fim], indice, indice + 1, inicio, fim))
    return unidades, UnidadeOffset.PALAVRAS


def _segmentos_elemento(
    elemento: ElementoChunkInput, entrada: ChunkingInput, avisos: list[str]
) -> list[_Segmento]:
    texto = elemento.conteudo_normalizado
    quantidade = len(texto) if entrada.config.unidade is UnidadeChunk.CARACTERES else len(re.findall(r"\S+", texto))
    if quantidade <= entrada.config.tamanho_maximo:
        return [_Segmento(elemento, texto)]
    if not entrada.config.allow_hard_split:
        avisos.append(
            f"elemento {elemento.elemento_id} excede o limite máximo e foi preservado sem divisão segura"
        )
        return [_Segmento(elemento, texto)]

    unidades, unidade_offset = _unidades(texto, entrada)
    if not unidades:
        return [_Segmento(elemento, texto)]
    segmentos: list[_Segmento] = []
    overlap = entrada.config.sobreposicao
    limite = entrada.config.tamanho_maximo
    passo = max(1, limite - overlap)
    indice = 0
    while indice < len(unidades):
        fim_indice = min(indice + limite, len(unidades))
        inicio_char = _offset_caracteres(unidades, indice, texto)
        fim_char = len(texto) if fim_indice == len(unidades) else _offset_fim(unidades, fim_indice - 1)
        segmentos.append(
            _Segmento(
                elemento,
                texto[inicio_char:fim_char],
                indice,
                fim_indice,
                True,
            )
        )
        if fim_indice == len(unidades):
            break
        indice += passo
    avisos.append(
        f"elemento {elemento.elemento_id} dividido com hard split autorizado em unidade {unidade_offset.value}"
    )
    return segmentos


def _offset_caracteres(unidades: list[tuple[str, int, int, int, int]], indice: int, texto: str) -> int:
    del texto
    return 0 if indice == 0 else unidades[indice][3]


def _offset_fim(unidades: list[tuple[str, int, int, int, int]], indice: int) -> int:
    return unidades[indice][4]


def _aviso_fronteira(anterior: ElementoChunkInput, atual: ElementoChunkInput) -> str | None:
    if anterior.descritor is None or atual.descritor is None:
        return f"elementos {anterior.elemento_id}/{atual.elemento_id} sem descritor estrutural; preservados em chunks separados"
    if ((_eh_tabela(anterior) or _eh_tabela(atual))
            and (not _tem_id_estrutural(anterior, "tabela_idx")
                 or not _tem_id_estrutural(atual, "tabela_idx"))):
        return "elementos de tabela sem identificador suficiente; preservados em chunks separados"
    if ((_eh_artigo(anterior) or _eh_artigo(atual))
            and (not _tem_id_estrutural(anterior, "artigo")
                 or not _tem_id_estrutural(atual, "artigo"))):
        return "artigos sem identificador suficiente; preservados em chunks separados"
    if ((_eh_lista(anterior) or _eh_lista(atual))
            and (not _tem_id_estrutural(anterior, "lista", "lista_id")
                 or not _tem_id_estrutural(atual, "lista", "lista_id"))):
        return "itens de lista sem identificador suficiente; preservados em chunks separados"
    return None


def _localizacao(elemento: ElementoChunkInput) -> tuple[tuple[str, Any], ...]:
    descritor = _descritor(elemento)
    valores: list[tuple[str, Any]] = []
    if descritor.secao_hierarquia is not None:
        valores.append(("secao", descritor.secao_hierarquia))
    for nome in ("pagina", "linha_inicio", "linha_fim"):
        valor = getattr(descritor, nome)
        if valor is not None:
            valores.append((nome, valor))
    valores.extend(descritor.metadados_estruturais)
    return tuple(sorted(valores))


def _span(segmento: _Segmento, unidade: UnidadeOffset | None) -> ChunkSourceSpan:
    inicio = segmento.inicio_normalizado
    fim = segmento.fim_normalizado
    hash_conteudo = calcular_element_content_hash(segmento.texto)
    return ChunkSourceSpan(
        elemento_id=segmento.elemento.elemento_id,
        element_anchor=segmento.elemento.identidade.element_anchor,
        papel=PapelSpan.CONTEUDO,
        localizacao=_localizacao(segmento.elemento),
        offset_normalizado_inicio=inicio,
        offset_normalizado_fim=fim,
        unidade_offset=unidade,
        hash_conteudo_normalizado=hash_conteudo,
        parcial=segmento.parcial,
        offsets_mapeados=False,
    )


def _criar_draft(
    segmentos: list[_Segmento], entrada: ChunkingInput, generation_id: str
) -> ChunkDraft:
    # Não inserir separadores sintéticos sem proveniência documental.
    conteudo = "".join(segmento.texto for segmento in segmentos)
    unidade = UnidadeOffset.CARACTERES if entrada.config.unidade is UnidadeChunk.CARACTERES else UnidadeOffset.PALAVRAS
    spans = tuple(_span(segmento, unidade if segmento.parcial else None) for segmento in segmentos)
    conteudo_hash = calcular_element_content_hash(conteudo)
    span_identidades = [representar_span_para_fingerprint(span) for span in spans]
    chunk_fingerprint = sha256_canonical(
        {
            "contrato": CHUNK_FINGERPRINT_CONTRACT_VERSION,
            "config_hash": entrada.config.config_hash,
            "conteudo_hash": conteudo_hash,
            "spans": span_identidades,
        }
    )
    chunk_id = sha256_canonical(
        {
            "contrato": CHUNK_ID_CONTRACT_VERSION,
            "versao_documento_id": entrada.versao_documento_id,
            "chunk_fingerprint": chunk_fingerprint,
        }
    )
    primeiro = segmentos[0].elemento
    descritor = _descritor(primeiro)
    return ChunkDraft(
        generation_id=generation_id,
        estrategia_versao=entrada.config.estrategia_versao,
        versao_algoritmo=entrada.config.versao_algoritmo,
        config_hash=entrada.config.config_hash,
        chunk_id=chunk_id,
        chunk_fingerprint=chunk_fingerprint,
        conteudo_indexavel=conteudo,
        spans=spans,
        tipo_semantico=_tipo(primeiro),
        secao=descritor.secao_hierarquia,
        avisos=(),
    )


def chunk_documento(entrada: ChunkingInput) -> ChunkingResult:
    """Agrupa elementos em drafts determinísticos respeitando fronteiras semânticas."""
    avisos: list[str] = []
    generation_id = calcular_generation_id(entrada.input_hash, entrada.config.config_hash)
    if not entrada.elementos:
        return ChunkingResult(
            generation_id,
            entrada.config,
            EstadoChunking.CONCLUIDA,
            avisos=("entrada sem elementos; nenhum chunk criado",),
            input_hash=entrada.input_hash,
            contrato_chunk_id=CHUNK_ID_CONTRACT_VERSION,
        )

    segmentos: list[_Segmento] = []
    for elemento in entrada.elementos:
        partes = _segmentos_elemento(elemento, entrada, avisos)
        for parte in partes:
            if segmentos and not _pode_agrupar(segmentos[-1].elemento, parte.elemento):
                aviso = _aviso_fronteira(segmentos[-1].elemento, parte.elemento)
                if aviso is not None:
                    avisos.append(aviso)
                segmentos.append(_Segmento(parte.elemento, "", None, None, False))
            segmentos.append(parte)

    drafts: list[ChunkDraft] = []
    atual: list[_Segmento] = []
    tamanho_atual = 0

    def fechar_atual() -> None:
        nonlocal atual, tamanho_atual
        if atual:
            drafts.append(_criar_draft(atual, entrada, generation_id))
            atual = []
            tamanho_atual = 0

    for segmento in segmentos:
        if not segmento.texto and not segmento.parcial:
            fechar_atual()
            continue
        tamanho = len(segmento.texto) if entrada.config.unidade is UnidadeChunk.CARACTERES else len(re.findall(r"\S+", segmento.texto))
        deve_fechar = atual and (
            segmento.parcial
            or atual[-1].parcial
            or tamanho_atual + tamanho > entrada.config.tamanho_maximo
            or (
                tamanho_atual >= entrada.config.tamanho_minimo
                and (
                    tamanho_atual >= entrada.config.tamanho_alvo
                    or tamanho_atual + tamanho > entrada.config.tamanho_alvo
                )
            )
        )
        if deve_fechar:
            fechar_atual()
        atual.append(segmento)
        tamanho_atual += tamanho
    fechar_atual()

    for draft in drafts:
        tamanho = len(draft.conteudo_indexavel) if entrada.config.unidade is UnidadeChunk.CARACTERES else len(re.findall(r"\S+", draft.conteudo_indexavel))
        if tamanho < entrada.config.tamanho_minimo:
            avisos.append(f"chunk {draft.chunk_id} abaixo do mínimo por fronteira semântica")
    if entrada.config.sobreposicao and not entrada.config.allow_hard_split:
        avisos.append("sobreposição mantida em zero entre unidades semânticas independentes")

    return ChunkingResult(
        generation_id,
        entrada.config,
        EstadoChunking.CONCLUIDA,
        tuple(drafts),
        tuple(avisos),
        input_hash=entrada.input_hash,
        contrato_chunk_id=CHUNK_ID_CONTRACT_VERSION,
    )


gerar_chunks = chunk_documento
