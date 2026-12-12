"""Serialização canônica versionada e hashes SHA-256.

O contrato ``canonical-json-v1`` aceita somente valores JSON simples. A
serialização não aplica normalização Unicode: cada string é preservada e
codificada em UTF-8 exatamente como recebida.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

CANONICAL_SERIALIZATION_VERSION = "canonical-json-v1"


def _validar_valor(valor: Any, caminho: str = "$", ancestrais: set[int] | None = None) -> None:
    """Valida recursivamente o conjunto fechado de tipos do contrato."""
    if ancestrais is None:
        ancestrais = set()

    if valor is None or isinstance(valor, (str, bool, int)):
        return
    if isinstance(valor, float):
        if not math.isfinite(valor):
            raise ValueError(f"valor float não finito em {caminho}")
        return
    if isinstance(valor, dict):
        identidade = id(valor)
        if identidade in ancestrais:
            raise ValueError(f"estrutura cíclica em {caminho}")
        ancestrais.add(identidade)
        try:
            for chave, item in valor.items():
                if not isinstance(chave, str):
                    raise TypeError(f"chave não string em {caminho}: {type(chave).__name__}")
                _validar_valor(item, f"{caminho}.{chave}", ancestrais)
        finally:
            ancestrais.remove(identidade)
        return
    if isinstance(valor, (list, tuple)):
        identidade = id(valor)
        if identidade in ancestrais:
            raise ValueError(f"estrutura cíclica em {caminho}")
        ancestrais.add(identidade)
        try:
            for indice, item in enumerate(valor):
                _validar_valor(item, f"{caminho}[{indice}]", ancestrais)
        finally:
            ancestrais.remove(identidade)
        return
    raise TypeError(f"tipo não suportado em {caminho}: {type(valor).__name__}")


def canonical_json_bytes(valor: Any) -> bytes:
    """Retorna a representação ``canonical-json-v1`` codificada em UTF-8.

    São aceitos apenas ``dict`` com chaves string, ``list``, ``tuple``,
    ``str``, ``int`` (sem tratar ``bool`` como inteiro), ``float`` finito,
    ``bool`` e ``None``. Tuplas são representadas como arrays JSON e a ordem
    das listas é preservada.
    """
    _validar_valor(valor)
    representacao = json.dumps(
        valor,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return representacao.encode("utf-8")


def sha256_bytes(conteudo: bytes) -> str:
    """Calcula SHA-256 de bytes e retorna hexadecimal minúsculo."""
    if not isinstance(conteudo, bytes):
        raise TypeError(f"conteúdo deve ser bytes, recebido {type(conteudo).__name__}")
    return hashlib.sha256(conteudo).hexdigest()


def sha256_canonical(valor: Any) -> str:
    """Calcula SHA-256 da representação canônica de um valor aceito."""
    return sha256_bytes(canonical_json_bytes(valor))
