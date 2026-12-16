# tabelas operacionais do schema public (alinhadas com migrations 001, 002 e 003)
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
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

from backend.banco.conexao import Base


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


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)
    telefone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    perfil: Mapped[str] = mapped_column(String(30), nullable=False)
    solicitante_id: Mapped[int | None] = mapped_column(
        ForeignKey("solicitantes.id"), nullable=True, unique=True
    )
    senha_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    criado_por: Mapped[str | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    solicitante: Mapped[Solicitante | None] = relationship()


class SessaoUsuario(Base):
    __tablename__ = "sessoes_usuarios"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[str] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    usuario: Mapped[Usuario] = relationship()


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
    servico_codigo: Mapped[str | None] = mapped_column(String(16), nullable=True)
    situacao: Mapped[str] = mapped_column(
        String(40), nullable=False, default="recebida", index=True
    )
    canal_origem: Mapped[str] = mapped_column(String(50), nullable=False, default="web")
    texto_solicitacao: Mapped[str | None] = mapped_column(Text, nullable=True)
    chave_idempotencia: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    versao_atual: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    finalidade: Mapped[str] = mapped_column(String(100), nullable=False, default="Orientação")
    estudante: Mapped[str | None] = mapped_column(String(150), nullable=True)
    vinculo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dados_formulario: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    avaliacao: Mapped[int | None] = mapped_column(Integer, nullable=True)
    encaminhada: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )

    solicitante: Mapped[Solicitante] = relationship(back_populates="solicitacoes")
    execucoes: Mapped[list["ExecucaoAgente"]] = relationship()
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
    pendencias: Mapped[list["Pendencia"]] = relationship(
        back_populates="solicitacao", cascade="all, delete-orphan"
    )
    complementacoes: Mapped[list["Complementacao"]] = relationship(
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
    extracoes: Mapped[list["ExtracaoDocumento"]] = relationship(
        back_populates="anexo", cascade="all, delete-orphan"
    )


class ExtracaoDocumento(Base):
    __tablename__ = "extracoes_documentos"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    anexo_id: Mapped[int] = mapped_column(
        ForeignKey("anexos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    versao: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    metodo: Mapped[str] = mapped_column(String(40), nullable=False)
    pagina: Mapped[int | None] = mapped_column(Integer, nullable=True)
    linha: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aba: Mapped[str | None] = mapped_column(Text, nullable=True)
    referencia_origem: Mapped[str] = mapped_column(Text, nullable=False)
    texto_extraido: Mapped[str | None] = mapped_column(Text, nullable=True)
    dados_estruturados: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    inconsistencias: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    versao_esquema: Mapped[str] = mapped_column(Text, nullable=False, default="1.0.0")
    ferramenta: Mapped[str] = mapped_column(Text, nullable=False)
    modelo: Mapped[str | None] = mapped_column(Text, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    anexo: Mapped[Anexo] = relationship(back_populates="extracoes")


class Pendencia(Base):
    __tablename__ = "pendencias"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int] = mapped_column(
        ForeignKey("solicitacoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    descricao: Mapped[str] = mapped_column(Text, nullable=False)
    campo: Mapped[str | None] = mapped_column(Text, nullable=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    resolvida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolvida_por: Mapped[str | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    resolucao: Mapped[str | None] = mapped_column(Text, nullable=True)

    solicitacao: Mapped[Solicitacao] = relationship(back_populates="pendencias")


class Complementacao(Base):
    __tablename__ = "complementacoes"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int] = mapped_column(
        ForeignKey("solicitacoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    autor_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    solicitacao: Mapped[Solicitacao] = relationship(back_populates="complementacoes")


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
    entrega: Mapped["EntregaResposta | None"] = relationship(
        back_populates="revisao", uselist=False
    )


class EntregaResposta(Base):
    __tablename__ = "entregas_respostas"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    revisao_id: Mapped[int] = mapped_column(
        ForeignKey("revisoes_humanas.id"), nullable=False, unique=True
    )
    canal: Mapped[str] = mapped_column(Text, nullable=False, default="portal")
    resposta_publica: Mapped[str] = mapped_column(Text, nullable=False)
    entregue_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    chave_idempotencia: Mapped[str] = mapped_column(Text, nullable=False, unique=True)

    revisao: Mapped[RevisaoHumana] = relationship(back_populates="entrega")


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


class ExecucaoAgente(Base):
    __tablename__ = "execucoes_agente"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    solicitacao_id: Mapped[int | None] = mapped_column(
        ForeignKey("solicitacoes.id"), nullable=True, index=True
    )
    chave_idempotencia: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    tarefa: Mapped[str] = mapped_column(Text, nullable=False)
    estado: Mapped[str] = mapped_column(String(40), nullable=False, default="pendente")
    tentativa: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_tentativas: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    chamadas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_chamadas: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    limite_segundos: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    erro: Mapped[str | None] = mapped_column(Text, nullable=True)
    iniciado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )
    finalizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EventoAuditoria(Base):
    __tablename__ = "auditoria_eventos"
    __table_args__ = (Index("ix_auditoria_protocolo_etapa", "protocolo", "etapa"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    execucao_id: Mapped[int | None] = mapped_column(
        ForeignKey("execucoes_agente.id"), nullable=True, index=True
    )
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


class Conversa(Base):
    __tablename__ = "conversas"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    solicitante_id: Mapped[int] = mapped_column(
        ForeignKey("solicitantes.id"), nullable=False, index=True
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    mensagens: Mapped[list["MensagemChat"]] = relationship(
        back_populates="conversa", cascade="all, delete-orphan"
    )


class MensagemChat(Base):
    __tablename__ = "mensagens_chat"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    conversa_id: Mapped[int] = mapped_column(
        ForeignKey("conversas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    papel: Mapped[str] = mapped_column(String(30), nullable=False)
    conteudo: Mapped[str] = mapped_column(Text, nullable=False)
    fontes: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    modelo: Mapped[str | None] = mapped_column(Text, nullable=True)
    versao_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    conversa: Mapped[Conversa] = relationship(back_populates="mensagens")


class RelatorioGerencial(Base):
    __tablename__ = "relatorios_gerenciais"
    __table_args__ = (UniqueConstraint("identificador", "versao", name="uq_relatorio_identificador_versao"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    identificador: Mapped[str] = mapped_column(Text, nullable=False)
    versao: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    periodo_inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    periodo_fim: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    filtros: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    versao_dados: Mapped[str] = mapped_column(Text, nullable=False)
    indicadores: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    fontes: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    minuta: Mapped[str] = mapped_column(Text, nullable=False)
    modelo: Mapped[str | None] = mapped_column(Text, nullable=True)
    versao_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    criado_por: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    revisao: Mapped["RevisaoRelatorio | None"] = relationship(
        back_populates="relatorio", uselist=False
    )


class RevisaoRelatorio(Base):
    __tablename__ = "revisoes_relatorios"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    relatorio_id: Mapped[int] = mapped_column(
        ForeignKey("relatorios_gerenciais.id"), nullable=False, unique=True
    )
    decisao: Mapped[str] = mapped_column(String(30), nullable=False)
    revisor_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    justificativa: Mapped[str] = mapped_column(Text, nullable=False)
    texto_revisado: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)

    relatorio: Mapped[RelatorioGerencial] = relationship(back_populates="revisao")


class Notificacao(Base):
    __tablename__ = "notificacoes"
    __table_args__ = (Index("ix_notificacoes_usuario_criado", "usuario_id", "criado_em"),)

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    usuario_id: Mapped[str] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    mensagem: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str | None] = mapped_column(String(255), nullable=True)
    protocolo: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    lida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
