# Deteccao e mascaramento deterministico de PII (LGPD) e sinalizacao de conteudo externo
import re
from dataclasses import dataclass

_RE_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RE_TELEFONE = re.compile(r"(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)(?:9?\d{4}-?\d{4})(?!\d)")
_RE_TELEFONE_LOCAL = re.compile(
    r"(?<![\d-])(?:9\d{4}|[2-5]\d{3})[- ]\d{4}(?![\d-])"
    r"|(?i:\b(?:telefone|celular|whats(?:app)?)\s*[:=]?\s*)(?:9\d{8}|[2-5]\d{7})(?!\d)"
)
_RE_NOME_ROTULADO = re.compile(
    r"\b(?i:meu nome é|nome completo|nome do aluno|nome da aluna|nome do estudante|"
    r"nome do responsável|nome|solicitante)\s*[:=]?\s*"
    r"[A-ZÀ-Ý][a-zà-ÿ]+(?:[ \t]+(?:(?i:d[aeo]s?|e)[ \t]+)?[A-ZÀ-Ý][a-zà-ÿ]+){1,6}"
)
_RE_ENDERECO = re.compile(
    r"\b(?i:rua|avenida|alameda|travessa|rodovia|estrada|av\.)[ \t]+"
    r"[^,;.!?\r\n]{1,80}?(?:,?[ \t]+(?:(?i:n[º°o.]?)[ \t]*)?)\d{1,6}\b"
)
_RE_RG_ROTULADO = re.compile(r"(?i)\b(RG|R\.G\.|CI)\s*[:\-]?\s*\d[\d.\-]{4,14}\b")
_SUFIXOS_EMAIL_INSTITUCIONAL = (".gov.br", ".mt.gov.br", ".edu.mt.gov.br", ".jus.br", ".mp.br")


@dataclass(frozen=True)
class ResultadoPII:
    texto_mascarado: str
    pii_detectado: bool
    tipos_detectados: tuple[str, ...]


def _eh_email_institucional(email: str) -> bool:
    dominio = email.partition("@")[2].strip().lower()
    return any(dominio.endswith(sufixo) for sufixo in _SUFIXOS_EMAIL_INSTITUCIONAL)


def mascarar_pii(texto: str, *, preservar_institucional: bool = False) -> ResultadoPII:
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
        if preservar_institucional:
            mascarou_email = False

            def _substituir_email(match: re.Match[str]) -> str:
                nonlocal mascarou_email
                valor = match.group(0)
                if _eh_email_institucional(valor):
                    return valor
                mascarou_email = True
                return "[EMAIL_MASCARADO]"

            resultado = _RE_EMAIL.sub(_substituir_email, resultado)
            if mascarou_email:
                tipos.append("EMAIL")
        else:
            tipos.append("EMAIL")
            resultado = _RE_EMAIL.sub("[EMAIL_MASCARADO]", resultado)

    if not preservar_institucional:
        for tipo, padroes in (
            ("TELEFONE", (_RE_TELEFONE, _RE_TELEFONE_LOCAL)),
            ("NOME", (_RE_NOME_ROTULADO,)),
            ("ENDERECO", (_RE_ENDERECO,)),
        ):
            detectado = False
            for padrao in padroes:
                resultado, quantidade = padrao.subn(f"[{tipo}_MASCARADO]", resultado)
                detectado |= quantidade > 0
            if detectado:
                tipos.append(tipo)

    return ResultadoPII(
        texto_mascarado=resultado,
        pii_detectado=bool(tipos),
        tipos_detectados=tuple(tipos),
    )


def minimizar_para_modelo(valor):
    """Remove campos pessoais identificáveis e mascara PII em estruturas JSON.

    Preserva o conteúdo operacional necessário à análise. A estrutura original
    permanece no banco; a cópia minimizada é usada somente na saída para modelos.
    """
    if isinstance(valor, dict):
        restritos = {"nome", "name", "estudante", "student", "solicitante", "cpf", "rg",
                     "email", "telefone", "phone", "endereco", "endereço", "data_nascimento",
                     "nascimento", "responsavel", "responsável"}
        return {chave: minimizar_para_modelo(item) for chave, item in valor.items()
                if str(chave).casefold() not in restritos}
    if isinstance(valor, (list, tuple)):
        return [minimizar_para_modelo(item) for item in valor]
    if isinstance(valor, str):
        return mascarar_pii(valor).texto_mascarado
    return valor
