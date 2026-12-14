"""Modelos de persistência das gerações de chunking do RF05.

As chaves ``id`` são técnicas. Os identificadores contratuais de geração e
chunk permanecem nos campos próprios e não são substituídos pela chave do
banco. A publicação e as migrações de produção pertencem a etapas posteriores.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.banco.conexao import Base

from .modelos_dados import AcervoTrecho, DocumentoElemento, DocumentoVersao

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_TECHNICAL_ID = BigInteger().with_variant(Integer, "sqlite")

ESTADOS_GERACAO = frozenset({"pendente", "processando", "concluida", "falha", "cancelada"})
_TRANSICOES: dict[str, frozenset[str]] = {
    "pendente": frozenset({"processando", "cancelada"}),
    "processando": frozenset({"concluida", "falha", "cancelada", "pendente"}),
    "falha": frozenset({"processando"}),
    "concluida": frozenset(),
    "cancelada": frozenset(),
}


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _hash_valido(valor: str | None, nome: str, *, obrigatorio: bool = True) -> None:
    if valor is None and not obrigatorio:
        return
    if not isinstance(valor, str) or _HASH_RE.fullmatch(valor) is None:
        raise ValueError(f"{nome} deve ser SHA-256 hexadecimal minúsculo")


def _nao_negativo(valor: int | None, nome: str) -> None:
    if valor is not None and (isinstance(valor, bool) or not isinstance(valor, int) or valor < 0):
        raise ValueError(f"{nome} deve ser inteiro não negativo")


def _validar_intervalo(inicio: int | None, fim: int | None, nome: str) -> None:
    for campo, valor in ((f"{nome}_inicio", inicio), (f"{nome}_fim", fim)):
        _nao_negativo(valor, campo)
    if inicio is not None and fim is not None and fim < inicio:
        raise ValueError(f"{nome}_fim não pode anteceder {nome}_inicio")


def _utc_para_comparacao(valor: datetime) -> datetime:
    """Normaliza timestamps ingênuos do SQLite para comparação segura."""
    return valor if valor.tzinfo is not None else valor.replace(tzinfo=UTC)


class DocumentoGeracaoChunking(Base):
    """Execução imutável (após conclusão) de geração de chunks."""

    __tablename__ = "documentos_geracoes_chunking"
    __table_args__ = (
        UniqueConstraint("generation_id", name="uq_geracao_chunking_generation_id"),
        UniqueConstraint("id", "versao_documento_id", name="uq_geracao_chunking_id_versao"),
        CheckConstraint("length(generation_id) = 64", name="ck_geracao_generation_id_tamanho"),
        CheckConstraint("length(config_hash) = 64", name="ck_geracao_config_hash_tamanho"),
        CheckConstraint("length(input_hash) = 64", name="ck_geracao_input_hash_tamanho"),
        CheckConstraint(
            "estado IN ('pendente', 'processando', 'concluida', 'falha', 'cancelada')",
            name="ck_geracao_estado",
        ),
        CheckConstraint("quantidade_elementos >= 0", name="ck_geracao_elementos_nao_negativos"),
        CheckConstraint("quantidade_chunks >= 0", name="ck_geracao_chunks_nao_negativos"),
        CheckConstraint("quantidade_spans >= 0", name="ck_geracao_spans_nao_negativos"),
        CheckConstraint("tentativa_atual >= 0", name="ck_geracao_tentativa_atual_nao_negativa"),
        CheckConstraint("fencing_token >= 0", name="ck_geracao_fencing_token_nao_negativo"),
        Index("ix_geracao_estado_lease", "estado", "lease_expires_at"),
        {"schema": "acervo_estruturado"},
    )

    id: Mapped[int] = mapped_column(_TECHNICAL_ID, primary_key=True, autoincrement=True)
    generation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    versao_documento_id: Mapped[int] = mapped_column(
        ForeignKey("acervo_estruturado.documentos_versoes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    estrategia_versao: Mapped[str] = mapped_column(String(100), nullable=False)
    versao_algoritmo: Mapped[str] = mapped_column(String(100), nullable=False)
    config_canonica: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    versao_serializacao: Mapped[str] = mapped_column(String(80), nullable=False)
    contrato_identidade: Mapped[str] = mapped_column(String(80), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendente", index=True)
    tentativa_atual: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    fencing_token: Mapped[int] = mapped_column(_TECHNICAL_ID, nullable=False, default=0)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    iniciado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    concluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quantidade_elementos: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quantidade_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quantidade_spans: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avisos: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    erros: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    motivo_cancelamento: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadados_auditoria: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    def __init__(self, **kwargs: Any) -> None:
        self._campos_fornecidos = frozenset(kwargs)
        super().__init__(**kwargs)

    versao_documento: Mapped[DocumentoVersao] = relationship(overlaps="geracao,chunks")
    chunks: Mapped[list[DocumentoChunk]] = relationship(
        back_populates="geracao",
        cascade="all, delete-orphan",
        foreign_keys=lambda: [DocumentoChunk.geracao_id],
    )
    tentativas: Mapped[list[DocumentoGeracaoChunkingTentativa]] = relationship(
        back_populates="geracao",
        cascade="all, delete-orphan",
        order_by="DocumentoGeracaoChunkingTentativa.numero",
    )


ESTADOS_TENTATIVA = frozenset(
    {"reservada", "processando", "concluida", "falha", "cancelada", "expirada", "liberada", "perdeu_posse"}
)


class DocumentoGeracaoChunkingTentativa(Base):
    """Registro histórico de uma execução concreta de uma geração.

    ``lease_expires_at`` nesta entidade é apenas uma fotografia histórica. A
    posse operacional vigente permanece exclusivamente na geração.
    """

    __tablename__ = "documentos_geracoes_chunking_tentativas"
    __table_args__ = (
        UniqueConstraint("geracao_id", "numero", name="uq_tentativa_geracao_numero"),
        UniqueConstraint("geracao_id", "fencing_token", name="uq_tentativa_geracao_fencing"),
        CheckConstraint("numero > 0", name="ck_tentativa_numero_positivo"),
        CheckConstraint("fencing_token > 0", name="ck_tentativa_fencing_positivo"),
        CheckConstraint(
            "finalizada_em IS NULL OR finalizada_em >= iniciada_em",
            name="ck_tentativa_finalizacao_apos_inicio",
        ),
        CheckConstraint(
            "estado IN ('reservada', 'processando', 'concluida', 'falha', 'cancelada', 'expirada', 'liberada', 'perdeu_posse')",
            name="ck_tentativa_estado",
        ),
        Index("ix_tentativa_geracao_estado", "geracao_id", "estado"),
        Index("ix_tentativa_estado_lease", "estado", "lease_expires_at"),
        {"schema": "acervo_estruturado"},
    )

    id: Mapped[int] = mapped_column(_TECHNICAL_ID, primary_key=True, autoincrement=True)
    geracao_id: Mapped[int] = mapped_column(
        _TECHNICAL_ID,
        ForeignKey("acervo_estruturado.documentos_geracoes_chunking.id", ondelete="CASCADE"),
        nullable=False,
    )
    numero: Mapped[int] = mapped_column(Integer, nullable=False)
    worker_id: Mapped[str] = mapped_column(String(128), nullable=False)
    fencing_token: Mapped[int] = mapped_column(_TECHNICAL_ID, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="reservada")
    iniciada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    heartbeat_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    finalizada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tipo_falha: Mapped[str | None] = mapped_column(String(80), nullable=True)
    erro: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    metadados_diagnostico: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    def __init__(self, **kwargs: Any) -> None:
        self._campos_fornecidos = frozenset(kwargs)
        super().__init__(**kwargs)

    geracao: Mapped[DocumentoGeracaoChunking] = relationship(back_populates="tentativas")


def _validar_tentativa(mapper: Any, connection: Any, target: DocumentoGeracaoChunkingTentativa) -> None:
    del mapper, connection
    fornecidos = getattr(target, "_campos_fornecidos", frozenset())
    if target.estado is None and "estado" not in fornecidos:
        target.estado = "reservada"
    if target.iniciada_em is None and "iniciada_em" not in fornecidos:
        target.iniciada_em = _agora_utc()
    if target.heartbeat_em is None and "heartbeat_em" not in fornecidos:
        target.heartbeat_em = target.iniciada_em
    if isinstance(target.numero, bool) or not isinstance(target.numero, int) or target.numero <= 0:
        raise ValueError("numero da tentativa deve ser inteiro positivo")
    if isinstance(target.fencing_token, bool) or not isinstance(target.fencing_token, int) or target.fencing_token <= 0:
        raise ValueError("fencing_token deve ser inteiro positivo")
    if target.estado not in ESTADOS_TENTATIVA:
        raise ValueError("estado de tentativa invalido")
    if (
        target.finalizada_em is not None
        and target.iniciada_em is not None
        and _utc_para_comparacao(target.finalizada_em)
        < _utc_para_comparacao(target.iniciada_em)
    ):
        raise ValueError("finalizada_em nao pode anteceder iniciada_em")
    if target.erro is not None and not isinstance(target.erro, dict):
        raise TypeError("erro deve ser um objeto JSON (dict) ou None")
    if target.metadados_diagnostico is not None and not isinstance(target.metadados_diagnostico, dict):
        raise TypeError("metadados_diagnostico deve ser um objeto JSON (dict) ou None")


event.listen(DocumentoGeracaoChunkingTentativa, "before_insert", _validar_tentativa)
event.listen(DocumentoGeracaoChunkingTentativa, "before_update", _validar_tentativa)


def _validar_geracao(
    mapper: Any,
    connection: Any,
    target: DocumentoGeracaoChunking,
    *,
    insercao: bool,
) -> None:
    del mapper, connection
    fornecidos = getattr(target, "_campos_fornecidos", frozenset())
    if insercao and target.estado is None and "estado" not in fornecidos:
        target.estado = "pendente"
    if insercao and target.avisos is None and "avisos" not in fornecidos:
        target.avisos = []
    if insercao and target.erros is None and "erros" not in fornecidos:
        target.erros = []
    if insercao and target.metadados_auditoria is None and "metadados_auditoria" not in fornecidos:
        target.metadados_auditoria = {}
    _hash_valido(target.generation_id, "generation_id")
    _hash_valido(target.config_hash, "config_hash")
    _hash_valido(target.input_hash, "input_hash")
    for nome in (
        "quantidade_elementos",
        "quantidade_chunks",
        "quantidade_spans",
        "tentativa_atual",
        "fencing_token",
    ):
        _nao_negativo(getattr(target, nome), nome)
    if target.estado not in ESTADOS_GERACAO:
        raise ValueError("estado de geração inválido")
    if target.estado == "concluida" and (target.concluido_em is None or target.erros):
        raise ValueError("geração concluída exige concluido_em e não pode conter erros")
    if target.estado == "cancelada" and (
        not target.motivo_cancelamento or target.cancelado_em is None
    ):
        raise ValueError("geração cancelada exige motivo_cancelamento e cancelado_em")
    if target.estado != "cancelada" and (
        target.motivo_cancelamento is not None or target.cancelado_em is not None
    ):
        raise ValueError("dados de cancelamento so podem existir em geracao cancelada")
    if not isinstance(target.config_canonica, dict):
        raise TypeError("config_canonica deve ser um objeto JSON (dict)")
    if not isinstance(target.avisos, list):
        raise TypeError("avisos deve ser uma lista JSON (list)")
    if not isinstance(target.erros, list):
        raise TypeError("erros deve ser uma lista JSON (list)")
    if not isinstance(target.metadados_auditoria, dict):
        raise TypeError("metadados_auditoria deve ser um objeto JSON (dict)")


def _validar_atualizacao_geracao(mapper: Any, connection: Any, target: DocumentoGeracaoChunking) -> None:
    del mapper
    if inspect(target).attrs.config_hash.history.has_changes():
        existe_chunk = connection.execute(
            select(DocumentoChunk.id)
            .where(DocumentoChunk.geracao_id == target.id)
            .limit(1)
        ).scalar_one_or_none()
        if existe_chunk is not None:
            raise ValueError("config_hash nao pode ser alterado apos a criacao de chunks")
    estado_anterior = inspect(target).attrs.estado.history.deleted
    if not estado_anterior:
        if target.estado in {"concluida", "cancelada"}:
            raise ValueError("gerações concluídas ou canceladas são imutáveis")
        _validar_geracao(None, None, target, insercao=False)
        return
    anterior = estado_anterior[0]
    if anterior in {"concluida", "cancelada"}:
        raise ValueError("gerações concluídas ou canceladas são imutáveis")
    if target.estado != anterior and target.estado not in _TRANSICOES[anterior]:
        raise ValueError(f"transição de geração inválida: {anterior} -> {target.estado}")
    _validar_geracao(None, None, target, insercao=False)


def _validar_geracao_insercao(mapper: Any, connection: Any, target: DocumentoGeracaoChunking) -> None:
    _validar_geracao(mapper, connection, target, insercao=True)


event.listen(DocumentoGeracaoChunking, "before_insert", _validar_geracao_insercao)
event.listen(DocumentoGeracaoChunking, "before_update", _validar_atualizacao_geracao)
# Operações bulk e SQL direto não disparam estes eventos; a garantia definitiva
# contra DML direto ou concorrente deverá ser implementada no PostgreSQL.


class DocumentoChunk(Base):
    """Chunk persistido dentro de uma geração específica."""

    __tablename__ = "documentos_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ("geracao_id", "versao_documento_id"),
            (
                "acervo_estruturado.documentos_geracoes_chunking.id",
                "acervo_estruturado.documentos_geracoes_chunking.versao_documento_id",
            ),
            ondelete="CASCADE",
            name="fk_chunk_geracao_versao",
        ),
        UniqueConstraint("id", "versao_documento_id", name="uq_chunk_id_versao"),
        UniqueConstraint("geracao_id", "chunk_id", name="uq_chunk_geracao_chunk_id"),
        UniqueConstraint("geracao_id", "ordem_apresentacao", name="uq_chunk_geracao_ordem"),
        CheckConstraint("length(chunk_id) = 64", name="ck_chunk_id_tamanho"),
        CheckConstraint("length(chunk_fingerprint) = 64", name="ck_chunk_fingerprint_tamanho"),
        CheckConstraint("length(conteudo_hash) = 64", name="ck_chunk_conteudo_hash_tamanho"),
        CheckConstraint("ordem_apresentacao >= 0", name="ck_chunk_ordem_nao_negativa"),
        {"schema": "acervo_estruturado"},
    )

    id: Mapped[int] = mapped_column(_TECHNICAL_ID, primary_key=True, autoincrement=True)
    geracao_id: Mapped[int] = mapped_column(_TECHNICAL_ID, nullable=False)
    versao_documento_id: Mapped[int] = mapped_column(
        ForeignKey("acervo_estruturado.documentos_versoes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    chunk_id: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    conteudo_indexavel: Mapped[str] = mapped_column(Text, nullable=False)
    conteudo_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ordem_apresentacao: Mapped[int] = mapped_column(Integer, nullable=False)
    tipo_semantico: Mapped[str | None] = mapped_column(String(80), nullable=True)
    secao: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadados: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    contrato_identidade: Mapped[str] = mapped_column(String(80), nullable=False, default="chunk-id-v3")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    def __init__(self, **kwargs: Any) -> None:
        self._campos_fornecidos = frozenset(kwargs)
        super().__init__(**kwargs)

    geracao: Mapped[DocumentoGeracaoChunking] = relationship(
        back_populates="chunks", foreign_keys=[geracao_id]
    )
    versao_documento: Mapped[DocumentoVersao] = relationship(
        foreign_keys=[versao_documento_id], overlaps="geracao,chunks"
    )
    spans: Mapped[list[DocumentoChunkSpan]] = relationship(
        back_populates="chunk",
        cascade="all, delete-orphan",
        order_by="DocumentoChunkSpan.ordem_span",
        foreign_keys=lambda: [DocumentoChunkSpan.documento_chunk_id],
    )


def _validar_chunk(
    mapper: Any, connection: Any, target: DocumentoChunk, *, insercao: bool
) -> None:
    del mapper
    fornecidos = getattr(target, "_campos_fornecidos", frozenset())
    if insercao and target.metadados is None and "metadados" not in fornecidos:
        target.metadados = {}
    for nome in ("chunk_id", "chunk_fingerprint", "conteudo_hash", "config_hash"):
        _hash_valido(getattr(target, nome), nome)
    _nao_negativo(target.ordem_apresentacao, "ordem_apresentacao")
    if not isinstance(target.metadados, dict):
        raise TypeError("metadados deve ser um objeto JSON (dict)")
    if target.geracao_id is not None and target.config_hash is not None:
        esperado = connection.execute(
            select(DocumentoGeracaoChunking.config_hash).where(
                DocumentoGeracaoChunking.id == target.geracao_id
            )
        ).scalar_one_or_none()
        if esperado is not None and esperado != target.config_hash:
            raise ValueError("config_hash do chunk deve coincidir com a geração")


def _validar_chunk_insercao(mapper: Any, connection: Any, target: DocumentoChunk) -> None:
    _validar_chunk(mapper, connection, target, insercao=True)


def _validar_chunk_atualizacao(mapper: Any, connection: Any, target: DocumentoChunk) -> None:
    _validar_chunk(mapper, connection, target, insercao=False)


event.listen(DocumentoChunk, "before_insert", _validar_chunk_insercao)
event.listen(DocumentoChunk, "before_update", _validar_chunk_atualizacao)


class DocumentoChunkSpan(Base):
    """Proveniência persistida de conteúdo ou contexto de um chunk."""

    __tablename__ = "documentos_chunks_spans"
    __table_args__ = (
        ForeignKeyConstraint(
            ("documento_chunk_id", "versao_documento_id"),
            (
                "acervo_estruturado.documentos_chunks.id",
                "acervo_estruturado.documentos_chunks.versao_documento_id",
            ),
            ondelete="CASCADE",
            name="fk_span_chunk_versao",
        ),
        ForeignKeyConstraint(
            ("elemento_id", "versao_documento_id"),
            (
                "acervo_estruturado.documentos_elementos.id",
                "acervo_estruturado.documentos_elementos.versao_documento_id",
            ),
            ondelete="RESTRICT",
            name="fk_span_elemento_versao",
        ),
        UniqueConstraint("documento_chunk_id", "ordem_span", name="uq_span_chunk_ordem"),
        CheckConstraint("ordem_span >= 0", name="ck_span_ordem_nao_negativa"),
        CheckConstraint(
            "(offset_original_inicio IS NULL OR offset_original_inicio >= 0) AND "
            "(offset_original_fim IS NULL OR offset_original_fim >= 0) AND "
            "(offset_normalizado_inicio IS NULL OR offset_normalizado_inicio >= 0) AND "
            "(offset_normalizado_fim IS NULL OR offset_normalizado_fim >= 0)",
            name="ck_span_offsets_nao_negativos",
        ),
        CheckConstraint(
            "(offset_original_inicio IS NULL OR offset_original_fim IS NULL OR "
            "offset_original_fim >= offset_original_inicio) AND "
            "(offset_normalizado_inicio IS NULL OR offset_normalizado_fim IS NULL OR "
            "offset_normalizado_fim >= offset_normalizado_inicio)",
            name="ck_span_intervalos_validos",
        ),
        CheckConstraint(
            "(offset_original_inicio IS NULL AND offset_original_fim IS NULL AND "
            "offset_normalizado_inicio IS NULL AND offset_normalizado_fim IS NULL) OR "
            "unidade_offset IS NOT NULL",
            name="ck_span_unidade_com_offsets",
        ),
        CheckConstraint("papel IN ('conteudo', 'contexto')", name="ck_span_papel"),
        {"schema": "acervo_estruturado"},
    )

    id: Mapped[int] = mapped_column(_TECHNICAL_ID, primary_key=True, autoincrement=True)
    documento_chunk_id: Mapped[int] = mapped_column(
        _TECHNICAL_ID,
        ForeignKey("acervo_estruturado.documentos_chunks.id", ondelete="CASCADE"),
        nullable=False,
    )
    versao_documento_id: Mapped[int] = mapped_column(nullable=False)
    ordem_span: Mapped[int] = mapped_column(Integer, nullable=False)
    papel: Mapped[str] = mapped_column(String(20), nullable=False)
    elemento_id: Mapped[int] = mapped_column(nullable=False)
    element_anchor: Mapped[str] = mapped_column(String(64), nullable=False)
    localizacao: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSON, nullable=True)
    offset_original_inicio: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offset_original_fim: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offset_normalizado_inicio: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offset_normalizado_fim: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unidade_offset: Mapped[str | None] = mapped_column(String(20), nullable=True)
    hash_segmento_origem: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hash_conteudo_normalizado: Mapped[str | None] = mapped_column(String(64), nullable=True)
    parcial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    offsets_mapeados: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadados_mapeamento: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    chunk: Mapped[DocumentoChunk] = relationship(
        back_populates="spans", foreign_keys=[documento_chunk_id]
    )
    elemento: Mapped[DocumentoElemento] = relationship(
        foreign_keys=lambda: [DocumentoChunkSpan.elemento_id, DocumentoChunkSpan.versao_documento_id]
    )
    trechos_acervo: Mapped[list[DocumentoChunkSpanTrecho]] = relationship(
        back_populates="span", cascade="all, delete-orphan"
    )


def _validar_span(mapper: Any, connection: Any, target: DocumentoChunkSpan) -> None:
    del mapper, connection
    _nao_negativo(target.ordem_span, "ordem_span")
    if target.papel not in {"conteudo", "contexto"}:
        raise ValueError("papel deve ser conteudo ou contexto")
    _validar_intervalo(
        target.offset_original_inicio, target.offset_original_fim, "offset_original"
    )
    _validar_intervalo(
        target.offset_normalizado_inicio, target.offset_normalizado_fim, "offset_normalizado"
    )
    offsets = (
        target.offset_original_inicio,
        target.offset_original_fim,
        target.offset_normalizado_inicio,
        target.offset_normalizado_fim,
    )
    if any(offset is not None for offset in offsets) and target.unidade_offset is None:
        raise ValueError("unidade_offset é obrigatória quando há offsets")
    if target.offsets_mapeados and any(offset is None for offset in offsets):
        raise ValueError("offsets_mapeados exige os quatro offsets completos")
    _hash_valido(target.element_anchor, "element_anchor")
    _hash_valido(target.hash_segmento_origem, "hash_segmento_origem", obrigatorio=False)
    _hash_valido(
        target.hash_conteudo_normalizado, "hash_conteudo_normalizado", obrigatorio=False
    )
    if target.parcial is None:
        target.parcial = False
    if target.offsets_mapeados is None:
        target.offsets_mapeados = False
    if not isinstance(target.parcial, bool) or not isinstance(target.offsets_mapeados, bool):
        raise TypeError("parcial e offsets_mapeados devem ser booleanos")
    if target.localizacao is not None and not isinstance(target.localizacao, dict):
        raise TypeError("localizacao deve ser um objeto JSON (dict) ou None")
    if target.metadados_mapeamento is not None and not isinstance(
        target.metadados_mapeamento, dict
    ):
        raise TypeError("metadados_mapeamento deve ser um objeto JSON (dict) ou None")
    if target.papel == "contexto" and target.elemento_id is None:
        raise ValueError("span de contexto exige elemento de origem")


event.listen(DocumentoChunkSpan, "before_insert", _validar_span)
event.listen(DocumentoChunkSpan, "before_update", _validar_span)


class DocumentoChunkSpanTrecho(Base):
    """Associação explícita entre proveniência canônica e trecho físico."""

    __tablename__ = "documentos_chunks_spans_trechos"
    __table_args__ = (
        UniqueConstraint("documento_chunk_span_id", name="uq_span_trecho_unico"),
        Index("ix_span_trecho_trecho_id", "trecho_id"),
        {"schema": "acervo_estruturado"},
    )

    id: Mapped[int] = mapped_column(_TECHNICAL_ID, primary_key=True, autoincrement=True)
    documento_chunk_span_id: Mapped[int] = mapped_column(
        ForeignKey("acervo_estruturado.documentos_chunks_spans.id", ondelete="CASCADE"),
        nullable=False,
    )
    trecho_id: Mapped[int] = mapped_column(
        ForeignKey("public.acervo_trechos.id", ondelete="RESTRICT"), nullable=False
    )
    ordem_projecao: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    span: Mapped[DocumentoChunkSpan] = relationship(back_populates="trechos_acervo")
    trecho: Mapped[AcervoTrecho] = relationship()
