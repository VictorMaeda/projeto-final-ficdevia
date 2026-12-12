"""Primitivas determinísticas para identidade e rastreabilidade."""

from .chunking import (
    CHUNK_FINGERPRINT_CONTRACT_VERSION,
    CHUNK_ID_CONTRACT_VERSION,
    chunk_documento,
    gerar_chunks,
    representar_span_para_identidade,
)
from .contratos_chunking import (
    ChunkDraft,
    ChunkingConfig,
    ChunkingInput,
    ChunkingResult,
    ChunkSourceSpan,
    ElementoChunkInput,
    EstadoChunking,
    PapelSpan,
    UnidadeChunk,
    UnidadeOffset,
)
from .elementos import (
    ELEMENT_ANCHOR_VERSION,
    ELEMENT_FINGERPRINT_VERSION,
    DescritorElemento,
    IdentidadeElemento,
    NivelConfianca,
    calcular_element_anchor,
    calcular_element_content_hash,
    calcular_element_fingerprint,
    identificar_elemento,
)
from .serializacao_canonica import (
    CANONICAL_SERIALIZATION_VERSION,
    canonical_json_bytes,
    sha256_bytes,
    sha256_canonical,
)

__all__ = [
    "CANONICAL_SERIALIZATION_VERSION",
    "CHUNK_FINGERPRINT_CONTRACT_VERSION",
    "CHUNK_ID_CONTRACT_VERSION",
    "ELEMENT_ANCHOR_VERSION",
    "ELEMENT_FINGERPRINT_VERSION",
    "ChunkDraft",
    "ChunkSourceSpan",
    "ChunkingConfig",
    "ChunkingInput",
    "ChunkingResult",
    "DescritorElemento",
    "ElementoChunkInput",
    "EstadoChunking",
    "IdentidadeElemento",
    "NivelConfianca",
    "PapelSpan",
    "UnidadeChunk",
    "UnidadeOffset",
    "calcular_element_anchor",
    "calcular_element_content_hash",
    "calcular_element_fingerprint",
    "canonical_json_bytes",
    "chunk_documento",
    "gerar_chunks",
    "identificar_elemento",
    "representar_span_para_identidade",
    "sha256_bytes",
    "sha256_canonical",
]
