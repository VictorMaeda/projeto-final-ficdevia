"""Contratos imutáveis para a futura geração de chunks do RF05.

Este módulo define dados e validações, mas não implementa chunking, persistência
ou elegibilidade documental para recuperação.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .elementos import DescritorElemento, IdentidadeElemento, calcular_element_content_hash
from .serializacao_canonica import canonical_json_bytes, sha256_canonical

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


class UnidadeChunk(StrEnum):
    PALAVRAS = "palavras"
    CARACTERES = "caracteres"


class PapelSpan(StrEnum):
    CONTEUDO = "conteudo"
    CONTEXTO = "contexto"


class UnidadeOffset(StrEnum):
    CARACTERES = "caracteres"
    PALAVRAS = "palavras"
    LINHAS = "linhas"
    CELULAS = "celulas"


class EstadoChunking(StrEnum):
    PENDENTE = "pendente"
    PROCESSANDO = "processando"
    CONCLUIDA = "concluida"
    FALHA = "falha"
    CANCELADA = "cancelada"


def _exigir_texto(valor: str, nome: str) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{nome} deve ser texto não vazio")


def _exigir_hash(valor: str, nome: str) -> None:
    if not isinstance(valor, str) or _HASH_RE.fullmatch(valor) is None:
        raise ValueError(f"{nome} deve ser SHA-256 hexadecimal minúsculo")


def _exigir_id(valor: int, nome: str) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValueError(f"{nome} deve ser inteiro positivo")


def _normalizar_pares(pares: tuple[tuple[str, Any], ...], nome: str) -> tuple[tuple[str, Any], ...]:
    if not isinstance(pares, tuple):
        raise TypeError(f"{nome} deve ser tupla imutável")
    chaves: set[str] = set()
    resultado: list[tuple[str, Any]] = []
    for par in pares:
        if not isinstance(par, tuple) or len(par) != 2 or not isinstance(par[0], str):
            raise TypeError(f"{nome} deve conter pares (chave, valor)")
        chave, valor = par
        if chave in chaves:
            raise ValueError(f"{nome} contém chave duplicada: {chave}")
        chaves.add(chave)
        canonical_json_bytes(valor)
        resultado.append((chave, valor))
    return tuple(sorted(resultado))


@dataclass(frozen=True)
class ChunkingConfig:
    """Configuração versionada e imutável; os valores padrão são provisórios."""

    estrategia_versao: str = "chunking-v1"
    versao_algoritmo: str = "chunking-algorithm-v1"
    unidade: UnidadeChunk = UnidadeChunk.PALAVRAS
    tamanho_alvo: int = 450
    tamanho_maximo: int = 700
    tamanho_minimo: int = 40
    sobreposicao: int = 80
    regras_sobreposicao: tuple[tuple[str, Any], ...] = ()
    regras_semanticas: tuple[tuple[str, Any], ...] = ()
    versao_normalizacao: str = "normalization-v1"
    politica_pii: str = "masking-policy-v1"
    allow_hard_split: bool = False

    def __post_init__(self) -> None:
        for nome in (
            "estrategia_versao",
            "versao_algoritmo",
            "versao_normalizacao",
            "politica_pii",
        ):
            _exigir_texto(getattr(self, nome), nome)
        if not isinstance(self.unidade, UnidadeChunk):
            raise TypeError("unidade deve ser UnidadeChunk")
        for nome in ("tamanho_alvo", "tamanho_maximo", "tamanho_minimo", "sobreposicao"):
            valor = getattr(self, nome)
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                raise ValueError(f"{nome} deve ser inteiro não negativo")
        if self.tamanho_minimo > self.tamanho_alvo or self.tamanho_alvo > self.tamanho_maximo:
            raise ValueError("limites devem obedecer minimo <= alvo <= maximo")
        if self.sobreposicao >= self.tamanho_maximo:
            raise ValueError("sobreposicao deve ser menor que tamanho_maximo")
        if not isinstance(self.allow_hard_split, bool):
            raise TypeError("allow_hard_split deve ser booleano")
        if self.regras_sobreposicao or self.regras_semanticas:
            raise ValueError(
                "regras_semanticas e regras_sobreposicao ainda não são suportadas; mantenha-as vazias"
            )
        object.__setattr__(self, "regras_sobreposicao", _normalizar_pares(self.regras_sobreposicao, "regras_sobreposicao"))
        object.__setattr__(self, "regras_semanticas", _normalizar_pares(self.regras_semanticas, "regras_semanticas"))

    def representacao_canonica(self) -> dict[str, Any]:
        """Retorna a estrutura versionada usada no hash da configuração."""
        return {
            "contrato": "chunking-config-v1",
            "estrategia_versao": self.estrategia_versao,
            "versao_algoritmo": self.versao_algoritmo,
            "unidade": self.unidade.value,
            "tamanho_alvo": self.tamanho_alvo,
            "tamanho_maximo": self.tamanho_maximo,
            "tamanho_minimo": self.tamanho_minimo,
            "sobreposicao": self.sobreposicao,
            "regras_sobreposicao": dict(self.regras_sobreposicao),
            "regras_semanticas": dict(self.regras_semanticas),
            "versao_normalizacao": self.versao_normalizacao,
            "politica_pii": self.politica_pii,
            "allow_hard_split": self.allow_hard_split,
        }

    @property
    def config_hash(self) -> str:
        return sha256_canonical(self.representacao_canonica())


@dataclass(frozen=True)
class ChunkSourceSpan:
    """Origem de conteúdo ou contexto, sem presumir mapeamento de offsets."""

    elemento_id: int
    element_anchor: str
    papel: PapelSpan
    localizacao: tuple[tuple[str, Any], ...] = ()
    offset_original_inicio: int | None = None
    offset_original_fim: int | None = None
    offset_normalizado_inicio: int | None = None
    offset_normalizado_fim: int | None = None
    unidade_offset: UnidadeOffset | None = None
    hash_segmento_origem: str | None = None
    hash_conteudo_normalizado: str | None = None
    parcial: bool = False
    offsets_mapeados: bool = False

    def __post_init__(self) -> None:
        _exigir_id(self.elemento_id, "elemento_id")
        _exigir_hash(self.element_anchor, "element_anchor")
        if not isinstance(self.papel, PapelSpan):
            raise TypeError("papel deve ser PapelSpan")
        if self.unidade_offset is not None and not isinstance(self.unidade_offset, UnidadeOffset):
            raise TypeError("unidade_offset deve ser UnidadeOffset ou None")
        object.__setattr__(self, "localizacao", _normalizar_pares(self.localizacao, "localizacao"))
        limites = (
            ("offset_original_inicio", self.offset_original_inicio, "offset_original_fim", self.offset_original_fim),
            ("offset_normalizado_inicio", self.offset_normalizado_inicio, "offset_normalizado_fim", self.offset_normalizado_fim),
        )
        for inicio_nome, inicio, fim_nome, fim in limites:
            for nome, valor in ((inicio_nome, inicio), (fim_nome, fim)):
                if valor is not None and (isinstance(valor, bool) or not isinstance(valor, int) or valor < 0):
                    raise ValueError(f"{nome} deve ser inteiro não negativo ou None")
            if inicio is not None and fim is not None and fim < inicio:
                raise ValueError(f"{fim_nome} não pode anteceder {inicio_nome}")
        tem_offset = any(
            valor is not None
            for valor in (
                self.offset_original_inicio,
                self.offset_original_fim,
                self.offset_normalizado_inicio,
                self.offset_normalizado_fim,
            )
        )
        if tem_offset and self.unidade_offset is None:
            raise ValueError("unidade_offset é obrigatória quando há offsets")
        if self.offsets_mapeados and not (
            self.offset_original_inicio is not None
            and self.offset_original_fim is not None
            and self.offset_normalizado_inicio is not None
            and self.offset_normalizado_fim is not None
        ):
            raise ValueError("offsets_mapeados exige os dois intervalos completos")
        for nome, valor in (
            ("hash_segmento_origem", self.hash_segmento_origem),
            ("hash_conteudo_normalizado", self.hash_conteudo_normalizado),
        ):
            if valor is not None:
                _exigir_hash(valor, nome)
        if not isinstance(self.parcial, bool) or not isinstance(self.offsets_mapeados, bool):
            raise TypeError("parcial e offsets_mapeados devem ser booleanos")


@dataclass(frozen=True)
class ElementoChunkInput:
    """Elemento identificado que será fornecido ao futuro algoritmo."""

    elemento_id: int
    identidade: IdentidadeElemento
    conteudo_normalizado: str
    descritor: DescritorElemento | None = None

    def __post_init__(self) -> None:
        _exigir_id(self.elemento_id, "elemento_id")
        if not isinstance(self.identidade, IdentidadeElemento):
            raise TypeError("identidade deve ser IdentidadeElemento")
        if not isinstance(self.conteudo_normalizado, str):
            raise TypeError("conteudo_normalizado deve ser string")
        if self.descritor is not None and not isinstance(self.descritor, DescritorElemento):
            raise TypeError("descritor deve ser DescritorElemento ou None")
        if calcular_element_content_hash(self.conteudo_normalizado) != self.identidade.element_content_hash:
            raise ValueError("conteudo_normalizado não corresponde ao element_content_hash da identidade")


@dataclass(frozen=True)
class ChunkingInput:
    """Entrada vinculada a uma versão documental e a uma configuração."""

    versao_documento_id: int
    documento_sha256: str
    config: ChunkingConfig
    elementos: tuple[ElementoChunkInput, ...] = ()

    def __post_init__(self) -> None:
        _exigir_id(self.versao_documento_id, "versao_documento_id")
        _exigir_hash(self.documento_sha256, "documento_sha256")
        if not isinstance(self.config, ChunkingConfig):
            raise TypeError("config deve ser ChunkingConfig")
        if not isinstance(self.elementos, tuple):
            raise TypeError("elementos deve ser tupla imutável")
        ids: set[int] = set()
        for elemento in self.elementos:
            if not isinstance(elemento, ElementoChunkInput):
                raise TypeError("elementos deve conter ElementoChunkInput")
            if elemento.elemento_id in ids:
                raise ValueError("elementos contém elemento_id duplicado")
            ids.add(elemento.elemento_id)

    @property
    def input_hash(self) -> str:
        return sha256_canonical(
            {
                "contrato": "chunking-input-v1",
                "versao_documento_id": self.versao_documento_id,
                "documento_sha256": self.documento_sha256,
                "config_hash": self.config.config_hash,
                "elementos": [
                    {
                        "elemento_id": elemento.elemento_id,
                        "element_anchor": elemento.identidade.element_anchor,
                        "element_content_hash": elemento.identidade.element_content_hash,
                        "element_fingerprint": elemento.identidade.element_fingerprint,
                        "conteudo_processado_hash": calcular_element_content_hash(elemento.conteudo_normalizado),
                        "descritor": None if elemento.descritor is None else {
                            "tipo_elemento": elemento.descritor.tipo_elemento,
                            "secao_hierarquia": elemento.descritor.secao_hierarquia,
                            "pagina": elemento.descritor.pagina,
                            "linha_inicio": elemento.descritor.linha_inicio,
                            "linha_fim": elemento.descritor.linha_fim,
                            "metadados_estruturais": dict(elemento.descritor.metadados_estruturais),
                        },
                    }
                    for elemento in self.elementos
                ],
            }
        )


@dataclass(frozen=True)
class ChunkDraft:
    """Chunk provisório; não contém autorização permanente de recuperação."""

    generation_id: str
    estrategia_versao: str
    versao_algoritmo: str
    config_hash: str
    chunk_id: str
    chunk_fingerprint: str
    conteudo_indexavel: str
    spans: tuple[ChunkSourceSpan, ...]
    tipo_semantico: str
    titulo: str | None = None
    secao: str | None = None
    indicadores_qualidade: tuple[str, ...] = ()
    restricoes: tuple[str, ...] = ()
    tecnicamente_chunkavel: bool = True
    tecnicamente_indexavel: bool = True
    avisos: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for nome in ("generation_id", "estrategia_versao", "versao_algoritmo", "tipo_semantico"):
            _exigir_texto(getattr(self, nome), nome)
        _exigir_hash(self.config_hash, "config_hash")
        _exigir_hash(self.chunk_id, "chunk_id")
        _exigir_hash(self.chunk_fingerprint, "chunk_fingerprint")
        if not isinstance(self.conteudo_indexavel, str):
            raise TypeError("conteudo_indexavel deve ser string")
        if not isinstance(self.spans, tuple):
            raise TypeError("spans deve ser tupla imutável")
        for nome, valor in (
            ("indicadores_qualidade", self.indicadores_qualidade),
            ("restricoes", self.restricoes),
            ("avisos", self.avisos),
        ):
            if not isinstance(valor, tuple) or any(not isinstance(item, str) for item in valor):
                raise TypeError(f"{nome} deve ser tupla de strings")
        if not self.spans or not any(span.papel is PapelSpan.CONTEUDO for span in self.spans):
            raise ValueError("draft deve conter ao menos um span de conteúdo")
        if any(not isinstance(span, ChunkSourceSpan) for span in self.spans):
            raise TypeError("spans deve conter ChunkSourceSpan")
        for nome, valor in (
            ("tecnicamente_chunkavel", self.tecnicamente_chunkavel),
            ("tecnicamente_indexavel", self.tecnicamente_indexavel),
        ):
            if not isinstance(valor, bool):
                raise TypeError(f"{nome} deve ser booleano")


@dataclass(frozen=True)
class ChunkingResult:
    """Resultado estruturado, sem publicar drafts para recuperação.

    ``contrato_chunk_id`` identifica a fórmula declarada pelo produtor; None
    indica proveniência ausente. A declaração não autentica o produtor.
    """

    generation_id: str
    config: ChunkingConfig
    estado: EstadoChunking
    drafts: tuple[ChunkDraft, ...] = ()
    avisos: tuple[str, ...] = ()
    erros: tuple[str, ...] = ()
    input_hash: str | None = None
    contrato_chunk_id: str | None = None

    def __post_init__(self) -> None:
        _exigir_texto(self.generation_id, "generation_id")
        if not isinstance(self.config, ChunkingConfig):
            raise TypeError("config deve ser ChunkingConfig")
        if not isinstance(self.estado, EstadoChunking):
            raise TypeError("estado deve ser EstadoChunking")
        if not isinstance(self.drafts, tuple):
            raise TypeError("drafts deve ser tupla imutável")
        for nome, valor in (("avisos", self.avisos), ("erros", self.erros)):
            if not isinstance(valor, tuple) or any(not isinstance(item, str) for item in valor):
                raise TypeError(f"{nome} deve ser tupla de strings")
        if self.input_hash is not None:
            _exigir_hash(self.input_hash, "input_hash")
        if self.contrato_chunk_id is not None:
            _exigir_texto(self.contrato_chunk_id, "contrato_chunk_id")
        for draft in self.drafts:
            if not isinstance(draft, ChunkDraft):
                raise TypeError("drafts deve conter ChunkDraft")
            if draft.generation_id != self.generation_id:
                raise ValueError("draft pertence a outra geração")
            if draft.estrategia_versao != self.config.estrategia_versao:
                raise ValueError("draft usa estratégia incompatível com config")
            if draft.versao_algoritmo != self.config.versao_algoritmo:
                raise ValueError("draft usa algoritmo incompatível com config")
            if draft.config_hash != self.config.config_hash:
                raise ValueError("draft usa config_hash incompatível com config")
        if self.estado is EstadoChunking.CONCLUIDA and self.erros:
            raise ValueError("resultado concluído não pode conter erros")
