"""Primitivas determinísticas para identidade e rastreabilidade."""

from .serializacao_canonica import (
    CANONICAL_SERIALIZATION_VERSION,
    canonical_json_bytes,
    sha256_bytes,
    sha256_canonical,
)

__all__ = [
    "CANONICAL_SERIALIZATION_VERSION",
    "canonical_json_bytes",
    "sha256_bytes",
    "sha256_canonical",
]
