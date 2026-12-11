"""Complementos do portal sem alterar as tabelas operacionais do grupo."""

from typing import Any

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.banco.conexao import Base


class ControleProtocolos(Base):
    __tablename__ = "controle_protocolos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proximo_protocolo: Mapped[int] = mapped_column(Integer, nullable=False)
    origem_importacao: Mapped[str] = mapped_column(String(500), nullable=False)


class DadosSolicitacao(Base):
    __tablename__ = "dados_solicitacoes"

    solicitacao_id: Mapped[int] = mapped_column(ForeignKey("solicitacoes.id"), primary_key=True)
    identificador: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    finalidade: Mapped[str] = mapped_column(String(100), nullable=False)
    estudante: Mapped[str] = mapped_column(String(150), nullable=False)
    vinculo: Mapped[str] = mapped_column(String(100), nullable=False)
    dados_formulario: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    pendencias: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    versao_analise: Mapped[int | None] = mapped_column(Integer)
    resposta_publicada: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    avaliacao: Mapped[int | None] = mapped_column(Integer)
    encaminhada: Mapped[bool] = mapped_column(Boolean, nullable=False)
    respondida_em: Mapped[str | None] = mapped_column(String(60))
    chave_cliente: Mapped[str | None] = mapped_column(String(100))


class DadosAnexo(Base):
    __tablename__ = "dados_anexos"

    anexo_id: Mapped[int] = mapped_column(ForeignKey("anexos.id"), primary_key=True)
    identificador: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status_portal: Mapped[str] = mapped_column(String(100), nullable=False)


class DadosHistorico(Base):
    __tablename__ = "dados_historico"

    historico_id: Mapped[int] = mapped_column(ForeignKey("historico_estados.id"), primary_key=True)
    autor_nome: Mapped[str] = mapped_column(String(200), nullable=False)
    transicao_explicita: Mapped[bool] = mapped_column(Boolean, nullable=False)


class DadosRevisaoPortal(Base):
    __tablename__ = "dados_revisoes"

    revisao_id: Mapped[int] = mapped_column(ForeignKey("revisoes_humanas.id"), primary_key=True)
    decisao_portal: Mapped[str] = mapped_column(String(30), nullable=False)
    texto: Mapped[str | None] = mapped_column(Text)
    revisor_informado: Mapped[bool] = mapped_column(Boolean, nullable=False)


class RegistroAuditoriaPortal(Base):
    __tablename__ = "registros_auditoria"

    evento_id: Mapped[int] = mapped_column(ForeignKey("auditoria_eventos.id"), primary_key=True)


class Relatorio(Base):
    __tablename__ = "relatorios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    titulo: Mapped[str] = mapped_column(String(255), nullable=False)
    criado_em: Mapped[str] = mapped_column(String(60), nullable=False)
    criado_por: Mapped[str] = mapped_column(String(200), nullable=False)
    versao: Mapped[int] = mapped_column(Integer, nullable=False)
    situacao: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    indicadores: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    revisoes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    modo: Mapped[str] = mapped_column(String(30), nullable=False)
