"""Prepara dados de chunks e spans sem sessão ou escrita no banco.

O vínculo do ID técnico da geração e da versão ao resultado precisa ser
conferido pelo futuro repositório sob lock: o resultado não carrega esses IDs.
"""

from __future__ import annotations

import json
import math
from typing import Any, TypedDict

from .chunking import (
    CHUNK_ID_CONTRACT_VERSION,
    calcular_generation_id,
    representar_span_para_proveniencia,
)
from .contratos_chunking import ChunkingResult, EstadoChunking
from .elementos import calcular_element_content_hash
from .serializacao_canonica import canonical_json_bytes


class SpanMapeado(TypedDict):
    versao_documento_id: int
    ordem_span: int
    papel: str
    elemento_id: int
    element_anchor: str
    localizacao: dict[str, Any]
    offset_original_inicio: int | None
    offset_original_fim: int | None
    offset_normalizado_inicio: int | None
    offset_normalizado_fim: int | None
    unidade_offset: str | None
    hash_segmento_origem: str | None
    hash_conteudo_normalizado: str | None
    parcial: bool
    offsets_mapeados: bool
    metadados_mapeamento: None


class ChunkMapeado(TypedDict):
    geracao_id: int
    versao_documento_id: int
    chunk_id: str
    chunk_fingerprint: str
    conteudo_indexavel: str
    conteudo_hash: str
    config_hash: str
    ordem_apresentacao: int
    tipo_semantico: str
    secao: str | None
    contrato_identidade: str
    metadados: dict[str, Any]
    spans: list[SpanMapeado]


class ResultadoMapeado(TypedDict):
    generation_id: str
    input_hash: str
    config_hash: str
    config_canonica: dict[str, Any]
    estrategia_versao: str
    versao_algoritmo: str
    contrato_chunk_id: str
    chunks: list[ChunkMapeado]
    quantidade_chunks: int
    quantidade_spans: int
    avisos: list[str]
    erros: list[str]


def _validar_json(valor: Any, caminho: str = "$", ativos: set[int] | None = None) -> None:
    """Subconjunto conservador JSON/UTF-8: inteiros assinados de 64 bits."""
    if ativos is None:
        ativos = set()
    if valor is None or type(valor) is bool:
        return
    if type(valor) is str:
        if "\x00" in valor:
            raise ValueError(f"NUL em {caminho}")
        try:
            valor.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise ValueError(f"Unicode inválido em {caminho}") from exc
        return
    if type(valor) is int:
        if not -(2**63) <= valor < 2**63:
            raise ValueError(f"inteiro fora do intervalo aceito em {caminho}")
        return
    if type(valor) is float:
        if not math.isfinite(valor):
            raise ValueError(f"número não finito em {caminho}")
        return
    if type(valor) not in (dict, list):
        raise TypeError(f"tipo JSON incompatível em {caminho}: {type(valor).__name__}")
    if id(valor) in ativos:
        raise ValueError(f"estrutura cíclica em {caminho}")
    ativos.add(id(valor))
    try:
        if isinstance(valor, dict):
            for chave, item in valor.items():
                if type(chave) is not str:
                    raise TypeError(f"chave JSON não textual em {caminho}")
                _validar_json(chave, f"{caminho}.<chave>", ativos)
                _validar_json(item, f"{caminho}.{chave}", ativos)
        else:
            for indice, item in enumerate(valor):
                _validar_json(item, f"{caminho}[{indice}]", ativos)
    finally:
        ativos.remove(id(valor))


def _copiar_json(valor: Any) -> Any:
    _validar_json(valor)
    return json.loads(canonical_json_bytes(valor))


def reconstruir_localizacao(localizacao: dict[str, Any]) -> tuple[tuple[str, Any], ...]:
    """Reconstrói pares canônicos sem depender da ordem do objeto JSON."""
    if type(localizacao) is not dict:
        raise TypeError("localização deve ser objeto JSON")
    copia = _copiar_json(localizacao)
    return tuple(sorted(copia.items()))


def mapear_resultado_chunking(
    resultado: ChunkingResult,
    *,
    geracao_id: int,
    generation_id: str,
    versao_documento_id: int,
) -> ResultadoMapeado:
    """Mapeia drafts ordenados; não valida vínculos documentais no banco.

    Spans ficam aninhados no chunk correspondente: seu ID técnico ainda não
    existe. Localização vazia é {}, pois o contrato não permite None. As chaves
    são únicas e ordenadas canonicamente; a ordem original não é semântica.
    Quantidade de elementos não é inferível a partir dos spans. O produtor
    chunk_documento declara o contrato; resultados externos podem omiti-lo ou
    fabricá-lo. A declaração não autentica a origem. A futura persistência deve
    compará-la ao contrato registrado na geração.
    """
    if not isinstance(resultado, ChunkingResult):
        raise TypeError("resultado deve ser ChunkingResult")
    for nome, valor in (("geracao_id", geracao_id), ("versao_documento_id", versao_documento_id)):
        if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
            raise ValueError(f"{nome} deve ser inteiro positivo")
    if resultado.generation_id != generation_id:
        raise ValueError("generation_id incompatível com o resultado")
    if resultado.estado is not EstadoChunking.CONCLUIDA or resultado.erros:
        raise ValueError("resultado deve estar concluído sem erros")
    contrato_chunk_id = resultado.contrato_chunk_id
    if contrato_chunk_id is None:
        raise ValueError("resultado sem proveniência de contrato de chunk_id")
    if contrato_chunk_id != CHUNK_ID_CONTRACT_VERSION:
        raise ValueError("contrato de chunk_id desconhecido")
    if resultado.input_hash is None:
        raise ValueError("input_hash é obrigatório para rastreabilidade")
    config_hash = resultado.config.config_hash
    if calcular_generation_id(resultado.input_hash, config_hash) != generation_id:
        raise ValueError("generation_id incompatível com input_hash e configuração")
    config_canonica = _copiar_json(resultado.config.representacao_canonica())
    avisos = _copiar_json(list(resultado.avisos))
    erros = _copiar_json(list(resultado.erros))

    chunks: list[ChunkMapeado] = []
    ids: set[str] = set()
    for ordem, draft in enumerate(resultado.drafts):
        if (draft.generation_id != generation_id or draft.config_hash != resultado.config.config_hash
                or draft.estrategia_versao != resultado.config.estrategia_versao
                or draft.versao_algoritmo != resultado.config.versao_algoritmo):
            raise ValueError("draft incompatível com a geração ou configuração")
        if draft.chunk_id in ids:
            raise ValueError("chunk_id duplicado")
        ids.add(draft.chunk_id)
        spans: list[SpanMapeado] = []
        for ordem_span, span in enumerate(draft.spans):
            origem = representar_span_para_proveniencia(span)
            for nome in ("offset_original_inicio", "offset_original_fim",
                         "offset_normalizado_inicio", "offset_normalizado_fim"):
                if origem[nome] is not None and origem[nome] > 2**31 - 1:
                    raise ValueError(f"{nome} excede o limite do modelo")
            pares = origem.pop("localizacao")
            if len({par[0] for par in pares}) != len(pares):
                raise ValueError("localização contém chaves duplicadas")
            localizacao = {chave: valor for chave, valor in pares}
            localizacao = _copiar_json(localizacao)
            spans.append(SpanMapeado(
                versao_documento_id=versao_documento_id, ordem_span=ordem_span,
                localizacao=localizacao, metadados_mapeamento=None, **origem,
            ))
        if len(draft.tipo_semantico) > 80 or (draft.secao is not None and len(draft.secao) > 500):
            raise ValueError("tipo_semantico ou secao excede o limite do modelo")
        for campo, valor in (("conteudo_indexavel", draft.conteudo_indexavel),
                             ("tipo_semantico", draft.tipo_semantico), ("secao", draft.secao)):
            _validar_json(valor, campo)
        metadados = _copiar_json({
            "estrategia_versao": draft.estrategia_versao,
            "versao_algoritmo": draft.versao_algoritmo,
            "titulo": draft.titulo,
            "indicadores_qualidade": list(draft.indicadores_qualidade),
            "restricoes": list(draft.restricoes),
            "tecnicamente_chunkavel": draft.tecnicamente_chunkavel,
            "tecnicamente_indexavel": draft.tecnicamente_indexavel,
            "avisos": list(draft.avisos),
        })
        chunks.append(ChunkMapeado(
            geracao_id=geracao_id, versao_documento_id=versao_documento_id,
            chunk_id=draft.chunk_id, chunk_fingerprint=draft.chunk_fingerprint,
            conteudo_indexavel=draft.conteudo_indexavel,
            conteudo_hash=calcular_element_content_hash(draft.conteudo_indexavel),
            config_hash=draft.config_hash, ordem_apresentacao=ordem,
            tipo_semantico=draft.tipo_semantico, secao=draft.secao,
            contrato_identidade=contrato_chunk_id, metadados=metadados,
            spans=spans,
        ))
    return ResultadoMapeado(
        generation_id=generation_id, input_hash=resultado.input_hash, config_hash=config_hash,
        config_canonica=config_canonica, estrategia_versao=resultado.config.estrategia_versao,
        versao_algoritmo=resultado.config.versao_algoritmo, contrato_chunk_id=contrato_chunk_id,
        chunks=chunks, quantidade_chunks=len(chunks),
        quantidade_spans=sum(len(chunk["spans"]) for chunk in chunks),
        avisos=avisos, erros=erros,
    )
