"""Normalização textual versionada para a identidade de elementos do RF05."""

from __future__ import annotations

NORMALIZACAO_ELEMENTO_VERSION = "normalization-v1"
"""Versão da normalização que remove NUL e uniformiza finais de linha."""


def normalizar_conteudo_elemento(
    conteudo: str, *, versao: str = NORMALIZACAO_ELEMENTO_VERSION
) -> str:
    """Normaliza o mínimo necessário sem descaracterizar o conteúdo documental.

    Unicode, espaços, tabs, pontuação e quebras de linha são preservados. Apenas
    NULs (incompatíveis com o armazenamento textual) são removidos e ``CRLF``/
    ``CR`` são convertidos para ``LF``. Não há remoção de acentos, ``strip`` ou
    colapso de espaços.
    """
    if versao != NORMALIZACAO_ELEMENTO_VERSION:
        raise ValueError(f"versão de normalização não suportada: {versao}")
    if not isinstance(conteudo, str):
        raise TypeError("conteúdo deve ser string")
    return conteudo.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
