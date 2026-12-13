"""Identidade estrutural determinística de elementos documentais.

Este módulo não acessa banco, extratores ou serviços externos. O descritor
aceita somente localização e contexto estrutural; o texto é usado apenas para
calcular o hash de conteúdo e o fingerprint.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .serializacao_canonica import canonical_json_bytes, sha256_bytes, sha256_canonical

LEGACY_ELEMENT_ANCHOR_VERSION = "element-anchor-v1"
ELEMENT_ANCHOR_VERSION = "element-anchor-v2"
ELEMENT_FINGERPRINT_VERSION = "element-fingerprint-v1"

_CHAVES_NAO_ESTRUTURAIS = frozenset(
    {"ordem", "elemento_hash", "conteudo_texto", "conteudo", "hash", "timestamp"}
)
_CHAVES_IDENTIFICADORAS = frozenset(
    {"id_estrutural", "artigo", "tabela_idx", "aba", "bloco", "tag", "paragrafo"}
)
_CHAVES_OCR = frozenset({"ocr", "metodo_ocr", "qualidade_ocr"})


class NivelConfianca(StrEnum):
    """Nível de confiança da âncora, sem prometer estabilidade entre versões."""

    ALTA = "alta"
    MEDIA = "media"
    BAIXA = "baixa"
    INDETERMINADA = "indeterminada"


@dataclass(frozen=True)
class DescritorElemento:
    """Dados estruturais disponíveis para construir uma âncora.

    ``metadados_estruturais`` é uma tupla para manter o contrato imutável e
    deve conter somente pares ``(chave, valor)`` de origem estrutural. A ordem
    global do documento e o ``elemento_hash`` legado são rejeitados.
    """

    tipo_elemento: str
    secao_hierarquia: str | None = None
    pagina: int | None = None
    linha_inicio: int | None = None
    linha_fim: int | None = None
    metadados_estruturais: tuple[tuple[str, Any], ...] = ()
    ocorrencia_local: int | None = None
    metadados_operacionais: tuple[tuple[str, Any], ...] = ()

    def __post_init__(self) -> None:
        if not self.tipo_elemento.strip():
            raise ValueError("tipo_elemento não pode ser vazio")
        if self.secao_hierarquia is not None and not isinstance(self.secao_hierarquia, str):
            raise TypeError("secao_hierarquia deve ser string ou None")
        for nome, valor in (
            ("pagina", self.pagina),
            ("linha_inicio", self.linha_inicio),
            ("linha_fim", self.linha_fim),
            ("ocorrencia_local", self.ocorrencia_local),
        ):
            if valor is not None and (isinstance(valor, bool) or not isinstance(valor, int)):
                raise TypeError(f"{nome} deve ser inteiro ou None")
            if valor is not None and valor < 1:
                raise ValueError(f"{nome} deve ser positivo")
        if (
            self.linha_inicio is not None
            and self.linha_fim is not None
            and self.linha_fim < self.linha_inicio
        ):
            raise ValueError("linha_fim não pode anteceder linha_inicio")

        pares: list[tuple[str, Any]] = []
        chaves: set[str] = set()
        for par in self.metadados_estruturais:
            if not isinstance(par, tuple) or len(par) != 2:
                raise TypeError("metadados_estruturais deve conter pares (chave, valor)")
            chave, valor = par
            if not isinstance(chave, str):
                raise TypeError("chaves de metadados devem ser strings")
            if chave in _CHAVES_NAO_ESTRUTURAIS:
                raise ValueError(f"metadado não estrutural não permitido: {chave}")
            if chave in _CHAVES_OCR:
                raise ValueError(
                    f"metadado operacional de OCR deve ser informado em metadados_operacionais: {chave}"
                )
            if chave in chaves:
                raise ValueError(f"metadado estrutural duplicado: {chave}")
            chaves.add(chave)
            canonical_json_bytes(valor)
            pares.append((chave, valor))
        object.__setattr__(self, "metadados_estruturais", tuple(sorted(pares)))
        operacionais: list[tuple[str, Any]] = []
        chaves_operacionais: set[str] = set()
        for par in self.metadados_operacionais:
            if not isinstance(par, tuple) or len(par) != 2:
                raise TypeError("metadados_operacionais deve conter pares (chave, valor)")
            chave, valor = par
            if not isinstance(chave, str):
                raise TypeError("chaves de metadados operacionais devem ser strings")
            if chave in chaves_operacionais:
                raise ValueError(f"metadado operacional duplicado: {chave}")
            chaves_operacionais.add(chave)
            canonical_json_bytes(valor)
            operacionais.append((chave, valor))
        object.__setattr__(self, "metadados_operacionais", tuple(sorted(operacionais)))


@dataclass(frozen=True)
class IdentidadeElemento:
    """Resultado completo da identidade estrutural e do conteúdo."""

    element_anchor: str
    element_content_hash: str
    element_fingerprint: str
    nivel_confianca: NivelConfianca
    justificativa_confianca: str


def representar_descritor_canonico(
    descritor: DescritorElemento, *, versao: str = ELEMENT_ANCHOR_VERSION
) -> dict[str, Any]:
    """Retorna o descritor exato usado pelo contrato de âncora solicitado."""
    if not isinstance(descritor, DescritorElemento):
        raise TypeError("descritor deve ser DescritorElemento")
    if versao == LEGACY_ELEMENT_ANCHOR_VERSION:
        metadados = dict(descritor.metadados_estruturais)
        for chave, valor in descritor.metadados_operacionais:
            if chave not in _CHAVES_OCR:
                raise ValueError(f"metadado operacional sem contrato histórico: {chave}")
            if chave in metadados:
                raise ValueError(f"metadado duplicado na representação v1: {chave}")
            metadados[chave] = valor
    elif versao == ELEMENT_ANCHOR_VERSION:
        metadados = dict(descritor.metadados_estruturais)
    else:
        raise ValueError(f"versão de âncora não suportada: {versao}")
    return {
        "versao": versao,
        "tipo_elemento": descritor.tipo_elemento,
        "secao_hierarquia": descritor.secao_hierarquia,
        "pagina": descritor.pagina,
        "linha_inicio": descritor.linha_inicio,
        "linha_fim": descritor.linha_fim,
        "metadados_estruturais": metadados,
        "ocorrencia_local": descritor.ocorrencia_local,
    }


def _descritor_canonico(descritor: DescritorElemento) -> dict[str, Any]:
    return representar_descritor_canonico(descritor)


def _classificar_confianca(descritor: DescritorElemento) -> tuple[NivelConfianca, str]:
    metadados = dict(descritor.metadados_estruturais)
    metadados_operacionais = dict(descritor.metadados_operacionais)
    if _CHAVES_OCR.intersection(metadados_operacionais):
        return NivelConfianca.INDETERMINADA, "localização de OCR requer validação de estabilidade"

    tem_localizacao = any(
        valor is not None
        for valor in (
            descritor.pagina,
            descritor.linha_inicio,
            descritor.linha_fim,
        )
    )
    tem_secao = bool(descritor.secao_hierarquia)
    tem_identificador = bool(_CHAVES_IDENTIFICADORAS.intersection(metadados))
    if metadados.get("id_estrutural") is not None:
        return NivelConfianca.ALTA, "identificador estrutural explícito fornecido pela origem"
    if tem_identificador and tem_secao and tem_localizacao:
        return NivelConfianca.MEDIA, "identificador de formato combinado com seção e localização"
    if tem_secao and tem_localizacao:
        return NivelConfianca.MEDIA, "seção e localização original disponíveis"
    if tem_secao or tem_localizacao or tem_identificador:
        return NivelConfianca.BAIXA, "contexto estrutural parcial, sem correlação completa"
    return NivelConfianca.INDETERMINADA, "não há localização ou contexto estrutural suficiente"


def calcular_element_anchor(descritor: DescritorElemento) -> str:
    """Calcula a âncora sem incluir o conteúdo mutável do elemento."""
    if not isinstance(descritor, DescritorElemento):
        raise TypeError("descritor deve ser DescritorElemento")
    return sha256_canonical(_descritor_canonico(descritor))


def calcular_element_anchor_v1(descritor: DescritorElemento) -> str:
    """Reproduz a representação histórica ``element-anchor-v1``.

    A versão histórica não separava metadados estruturais e operacionais, mas
    somente os campos OCR conhecidos naquele contrato podem ser reintegrados.
    Campos operacionais introduzidos posteriormente são rejeitados para evitar
    uma reconstrução histórica silenciosamente incorreta.
    """
    if not isinstance(descritor, DescritorElemento):
        raise TypeError("descritor deve ser DescritorElemento")
    return sha256_canonical(
        representar_descritor_canonico(
            descritor, versao=LEGACY_ELEMENT_ANCHOR_VERSION
        )
    )


def calcular_element_content_hash(conteudo_normalizado: str) -> str:
    """Calcula SHA-256 do conteúdo normalizado recebido, sem transformá-lo."""
    if not isinstance(conteudo_normalizado, str):
        raise TypeError("conteudo_normalizado deve ser string")
    return sha256_bytes(conteudo_normalizado.encode("utf-8"))


def calcular_element_fingerprint(element_anchor: str, element_content_hash: str) -> str:
    """Combina âncora e hash de conteúdo usando serialização canônica."""
    if not isinstance(element_anchor, str) or not isinstance(element_content_hash, str):
        raise TypeError("âncora e hash de conteúdo devem ser strings")
    return sha256_canonical(
        {
            "versao": ELEMENT_FINGERPRINT_VERSION,
            "element_anchor": element_anchor,
            "element_content_hash": element_content_hash,
        }
    )


def identificar_elemento(
    descritor: DescritorElemento, conteudo_normalizado: str
) -> IdentidadeElemento:
    """Gera âncora, hash de conteúdo, fingerprint e confiança do elemento."""
    anchor = calcular_element_anchor(descritor)
    content_hash = calcular_element_content_hash(conteudo_normalizado)
    fingerprint = calcular_element_fingerprint(anchor, content_hash)
    confianca, justificativa = _classificar_confianca(descritor)
    return IdentidadeElemento(anchor, content_hash, fingerprint, confianca, justificativa)
