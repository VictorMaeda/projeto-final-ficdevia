"""Snapshots históricos e imutáveis das identidades de elementos RF05."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    and_,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.banco.conexao import Base
from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

from .modelos_dados import DocumentoElemento, DocumentoVersao

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_TECHNICAL_ID = BigInteger().with_variant(Integer, "sqlite")
_SCHEMA = DocumentoElemento.__table__.schema


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _hash_valido(valor: str, nome: str) -> None:
    if not isinstance(valor, str) or _HASH_RE.fullmatch(valor) is None:
        raise ValueError(f"{nome} deve ser SHA-256 hexadecimal minúsculo")


class DocumentoElementoIdentidade(Base):
    """Identidade RF05 com snapshots suficientes para auditoria histórica.

    A entidade não possui ``atualizado_em``: depois do INSERT, seus resultados e
    snapshots não podem ser alterados pela camada ORM. Proteção contra SQL direto
    exige permissões ou triggers PostgreSQL em uma etapa posterior.
    """

    __tablename__ = "documentos_elementos_identidades"
    __table_args__ = (
        ForeignKeyConstraint(
            ("elemento_id", "versao_documento_id"),
            (
                f"{_SCHEMA}.documentos_elementos.id",
                f"{_SCHEMA}.documentos_elementos.versao_documento_id",
            ),
            ondelete="RESTRICT",
            name="fk_elemento_identidade_elemento_versao",
        ),
        UniqueConstraint(
            "elemento_id",
            "versao_documento_id",
            "versao_ancora",
            "versao_fingerprint",
            "versao_normalizacao",
            name="uq_elemento_identidade_contrato",
        ),
        CheckConstraint("length(element_anchor) = 64", name="ck_identidade_anchor_tamanho"),
        CheckConstraint(
            "length(element_content_hash) = 64",
            name="ck_identidade_content_hash_tamanho",
        ),
        CheckConstraint(
            "length(element_fingerprint) = 64",
            name="ck_identidade_fingerprint_tamanho",
        ),
        CheckConstraint(
            "length(documento_sha256_snapshot) = 64",
            name="ck_identidade_documento_sha_tamanho",
        ),
        Index("ix_elemento_identidade_fingerprint", "element_fingerprint"),
        Index("ix_elemento_identidade_anchor", "element_anchor"),
        {"schema": _SCHEMA},
    )

    id: Mapped[int] = mapped_column(_TECHNICAL_ID, primary_key=True, autoincrement=True)
    elemento_id: Mapped[int] = mapped_column(_TECHNICAL_ID, nullable=False)
    versao_documento_id: Mapped[int] = mapped_column(
        ForeignKey(f"{_SCHEMA}.documentos_versoes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    versao_ancora: Mapped[str] = mapped_column(String(40), nullable=False)
    versao_fingerprint: Mapped[str] = mapped_column(String(40), nullable=False)
    versao_normalizacao: Mapped[str] = mapped_column(String(40), nullable=False)
    element_anchor: Mapped[str] = mapped_column(String(64), nullable=False)
    element_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    element_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    descritor_canonico: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    conteudo_normalizado: Mapped[str] = mapped_column(Text, nullable=False)
    nivel_confianca: Mapped[str] = mapped_column(String(20), nullable=False)
    justificativa_confianca: Mapped[str] = mapped_column(Text, nullable=False)
    metadados_operacionais: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    proveniencia: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    documento_sha256_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    elemento: Mapped[DocumentoElemento] = relationship(
        primaryjoin=lambda: and_(
            DocumentoElemento.id == DocumentoElementoIdentidade.elemento_id,
            DocumentoElemento.versao_documento_id
            == DocumentoElementoIdentidade.versao_documento_id,
        ),
        foreign_keys=lambda: [
            DocumentoElementoIdentidade.elemento_id,
            DocumentoElementoIdentidade.versao_documento_id,
        ],
    )
    versao_documento: Mapped[DocumentoVersao] = relationship(
        foreign_keys=[versao_documento_id], overlaps="elemento"
    )


def _validar_identidade(mapper: Any, connection: Any, target: DocumentoElementoIdentidade) -> None:
    del mapper, connection
    for nome in (
        "element_anchor",
        "element_content_hash",
        "element_fingerprint",
        "documento_sha256_snapshot",
    ):
        _hash_valido(getattr(target, nome), nome)
    for nome, valor in (
        ("descritor_canonico", target.descritor_canonico),
        ("metadados_operacionais", target.metadados_operacionais),
        ("proveniencia", target.proveniencia),
    ):
        if not isinstance(valor, dict):
            raise TypeError(f"{nome} deve ser um objeto JSON (dict)")
        canonical_json_bytes(valor)
    if not isinstance(target.conteudo_normalizado, str):
        raise TypeError("conteudo_normalizado deve ser string")
    if not isinstance(target.nivel_confianca, str) or not target.nivel_confianca.strip():
        raise ValueError("nivel_confianca deve ser texto não vazio")
    if not isinstance(target.justificativa_confianca, str):
        raise TypeError("justificativa_confianca deve ser string")


def _impedir_atualizacao(mapper: Any, connection: Any, target: DocumentoElementoIdentidade) -> None:
    del mapper, connection, target
    raise ValueError("identidades de elementos são imutáveis após a criação")


def _impedir_exclusao(mapper: Any, connection: Any, target: DocumentoElementoIdentidade) -> None:
    del mapper, connection, target
    raise ValueError("identidades históricas de elementos não podem ser excluídas")


event.listen(DocumentoElementoIdentidade, "before_insert", _validar_identidade)
event.listen(DocumentoElementoIdentidade, "before_update", _impedir_atualizacao)
event.listen(DocumentoElementoIdentidade, "before_delete", _impedir_exclusao)
