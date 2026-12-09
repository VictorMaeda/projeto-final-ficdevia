# tabelas base do banco de dados operacional e de auditoria
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from engenharia_dados.banco.conexao import Base


def _agora_utc() -> datetime:
    return datetime.now(UTC)


class Solicitante(Base):
    __tablename__ = "solicitantes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    identificador_externo: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    telefone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    perfil: Mapped[str] = mapped_column(String(30), nullable=False, default="cidadao")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    solicitacoes: Mapped[list["Solicitacao"]] = relationship(
        back_populates="solicitante",
        cascade="all, delete-orphan",
    )


class Solicitacao(Base):
    __tablename__ = "solicitacoes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    protocolo: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    solicitante_id: Mapped[int] = mapped_column(
        ForeignKey("solicitantes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    categoria: Mapped[str] = mapped_column(String(32), nullable=False, default="OUTROS", index=True)
    situacao: Mapped[str] = mapped_column(
        String(40), nullable=False, default="recebida", index=True
    )
    canal_origem: Mapped[str] = mapped_column(String(50), nullable=False, default="web")
    texto_solicitacao: Mapped[str | None] = mapped_column(Text, nullable=True)
    chave_idempotencia: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    versao_atual: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )

    solicitante: Mapped[Solicitante] = relationship(back_populates="solicitacoes")
    anexos: Mapped[list["Anexo"]] = relationship(
        back_populates="solicitacao", cascade="all, delete-orphan"
    )
    dicionarios: Mapped[list["DicionarioRespostaTabela"]] = relationship(
        back_populates="solicitacao", cascade="all, delete-orphan"
    )
    revisoes: Mapped[list["RevisaoHumana"]] = relationship(
        back_populates="solicitacao", cascade="all, delete-orphan"
    )
    historico_estados: Mapped[list["HistoricoEstado"]] = relationship(
        back_populates="solicitacao", cascade="all, delete-orphan"
    )


class Anexo(Base):
    __tablename__ = "anexos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int] = mapped_column(
        ForeignKey("solicitacoes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    nome_original: Mapped[str] = mapped_column(String(255), nullable=False)
    tipo_mime: Mapped[str] = mapped_column(String(120), nullable=False)
    formato: Mapped[str] = mapped_column(String(40), nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    caminho_arquivo: Mapped[str] = mapped_column(String(500), nullable=False)
    status_leitura: Mapped[str] = mapped_column(String(30), nullable=False, default="recebido")
    erro_leitura: Mapped[str | None] = mapped_column(Text, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    solicitacao: Mapped[Solicitacao] = relationship(back_populates="anexos")


class DicionarioRespostaTabela(Base):
    __tablename__ = "dicionarios_resposta"
    __table_args__ = (
        UniqueConstraint("solicitacao_id", "versao", name="uq_dicionario_solicitacao_versao"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int] = mapped_column(
        ForeignKey("solicitacoes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    versao: Mapped[int] = mapped_column(Integer, nullable=False)
    versao_esquema: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")
    categoria: Mapped[str] = mapped_column(String(32), nullable=False)
    situacao: Mapped[str] = mapped_column(String(40), nullable=False)
    dados_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    publicavel: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )

    solicitacao: Mapped[Solicitacao] = relationship(back_populates="dicionarios")
    revisoes: Mapped[list["RevisaoHumana"]] = relationship(
        back_populates="dicionario", cascade="all, delete-orphan"
    )


class RevisaoHumana(Base):
    __tablename__ = "revisoes_humanas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int] = mapped_column(
        ForeignKey("solicitacoes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dicionario_id: Mapped[int] = mapped_column(
        ForeignKey("dicionarios_resposta.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    decisao: Mapped[str] = mapped_column(String(30), nullable=False)
    revisor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    revisor_nome: Mapped[str | None] = mapped_column(String(200), nullable=True)
    justificativa: Mapped[str | None] = mapped_column(Text, nullable=True)
    versao_revisada: Mapped[int] = mapped_column(Integer, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    solicitacao: Mapped[Solicitacao] = relationship(back_populates="revisoes")
    dicionario: Mapped[DicionarioRespostaTabela] = relationship(back_populates="revisoes")


class HistoricoEstado(Base):
    __tablename__ = "historico_estados"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int] = mapped_column(
        ForeignKey("solicitacoes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    situacao_anterior: Mapped[str | None] = mapped_column(String(40), nullable=True)
    situacao_nova: Mapped[str] = mapped_column(String(40), nullable=False)
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    autor_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    solicitacao: Mapped[Solicitacao] = relationship(back_populates="historico_estados")


class EventoAuditoria(Base):
    __tablename__ = "auditoria_eventos"
    __table_args__ = (Index("ix_auditoria_protocolo_etapa", "protocolo", "etapa"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    protocolo: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    etapa: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    ferramenta: Mapped[str | None] = mapped_column(String(120), nullable=True)
    fontes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    modelo: Mapped[str | None] = mapped_column(String(80), nullable=True)
    versao_prompt: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duracao_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tentativa: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    erro: Mapped[str | None] = mapped_column(Text, nullable=True)
    autor_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decisao_humana: Mapped[str | None] = mapped_column(String(50), nullable=True)
    detalhes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
