# Deteccao e mascaramento deterministico de PII (LGPD) e sinalizacao de conteudo externo
from dataclasses import dataclass
import re

_RE_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RE_TELEFONE = re.compile(r"(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)(?:9?\d{4}-?\d{4})(?!\d)")
_RE_RG_ROTULADO = re.compile(r"(?i)\b(RG|R\.G\.|CI)\s*[:\-]?\s*\d[\d.\-]{4,14}\b")


@dataclass(frozen=True)
class ResultadoPII:
    texto_mascarado: str
    pii_detectado: bool
    tipos_detectados: tuple[str, ...]


def mascarar_pii(texto: str) -> ResultadoPII:
    """Detecta e mascara dados pessoais sensiveis (CPF, RG, e-mail, telefone) para conformidade LGPD."""
    if not texto:
        return ResultadoPII(texto_mascarado="", pii_detectado=False, tipos_detectados=())

    tipos: list[str] = []
    resultado = texto

    if _RE_CPF.search(resultado):
        tipos.append("CPF")
        resultado = _RE_CPF.sub("[CPF_MASCARADO]", resultado)

    if _RE_RG_ROTULADO.search(resultado):
        tipos.append("RG")
        resultado = _RE_RG_ROTULADO.sub("[RG_MASCARADO]", resultado)

    if _RE_EMAIL.search(resultado):
        tipos.append("EMAIL")
        resultado = _RE_EMAIL.sub("[EMAIL_MASCARADO]", resultado)

    if _RE_TELEFONE.search(resultado):
        tipos.append("TELEFONE")
        resultado = _RE_TELEFONE.sub("[TELEFONE_MASCARADO]", resultado)

    return ResultadoPII(
        texto_mascarado=resultado,
        pii_detectado=bool(tipos),
        tipos_detectados=tuple(tipos),
    )
