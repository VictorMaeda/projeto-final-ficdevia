# Modelos SQLAlchemy para catalogo, acervo estruturado, auditoria de pipelines e camada Gold
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.banco.conexao import Base


def _agora_utc() -> datetime:
    return datetime.now(UTC)


class FonteAcervo(Base):
    """Catalogo documental institucional (Secao 6 de projeto_final.pdf)."""

    __tablename__ = "fontes_acervo"
    __table_args__ = ({"schema": "catalogo_local"},)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo_documento: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    titulo: Mapped[str] = mapped_column(String(300), nullable=False)
    orgao: Mapped[str] = mapped_column(String(120), nullable=False)
    tipo: Mapped[str] = mapped_column(String(60), nullable=False)
    formato: Mapped[str] = mapped_column(String(30), nullable=False)
    url_origem: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    data_publicacao: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_acesso: Mapped[date | None] = mapped_column(Date, nullable=True)
    versao_atual: Mapped[str] = mapped_column(String(40), nullable=False, default="1.0")
    vigencia_inicio: Mapped[date | None] = mapped_column(Date, nullable=True)
    vigencia_fim: Mapped[date | None] = mapped_column(Date, nullable=True)
    status_vigencia: Mapped[str] = mapped_column(
        String(30), nullable=False, default="vigente", index=True
    )
    autorizado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    servicos_relacionados: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    finalidade: Mapped[str | None] = mapped_column(Text, nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )

    versoes: Mapped[list["DocumentoVersao"]] = relationship(
        back_populates="fonte", cascade="all, delete-orphan"
    )


class DocumentoVersao(Base):
    """Versao fisica ingerida de uma fonte do acervo, deduplicada por SHA-256."""

    __tablename__ = "documentos_versoes"
    __table_args__ = (
        UniqueConstraint("fonte_id", "sha256", name="uq_doc_versao_fonte_sha256"),
        UniqueConstraint("fonte_id", "numero_versao", name="uq_doc_versao_fonte_numero"),
        {"schema": "acervo_estruturado"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fonte_id: Mapped[int] = mapped_column(
        ForeignKey("catalogo_local.fontes_acervo.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    numero_versao: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    caminho_silo: Mapped[str] = mapped_column(String(600), nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    metodo_extracao: Mapped[str] = mapped_column(String(60), nullable=False, default="pendente")
    vigente: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    nao_confiavel: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pii_detectado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    coletado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    processado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    fonte: Mapped[FonteAcervo] = relationship(back_populates="versoes")
    elementos: Mapped[list["DocumentoElemento"]] = relationship(
        back_populates="versao_documento", cascade="all, delete-orphan"
    )


class DocumentoElemento(Base):
    """Bloco textual ou tabela extraida com proveniencia completa (sem embeddings)."""

    __tablename__ = "documentos_elementos"
    __table_args__ = (
        UniqueConstraint("versao_documento_id", "ordem", name="uq_elemento_versao_ordem"),
        UniqueConstraint(
            "id", "versao_documento_id", name="uq_elemento_id_versao_documento"
        ),
        Index("ix_elemento_hash", "elemento_hash"),
        {"schema": "acervo_estruturado"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    versao_documento_id: Mapped[int] = mapped_column(
        ForeignKey("acervo_estruturado.documentos_versoes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False)
    tipo_elemento: Mapped[str] = mapped_column(String(40), nullable=False)
    secao_hierarquia: Mapped[str | None] = mapped_column(String(500), nullable=True)
    pagina: Mapped[int | None] = mapped_column(Integer, nullable=True)
    linha_inicio: Mapped[int | None] = mapped_column(Integer, nullable=True)
    linha_fim: Mapped[int | None] = mapped_column(Integer, nullable=True)
    conteudo_texto: Mapped[str] = mapped_column(Text, nullable=False)
    dados_tabela_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSON, nullable=True
    )
    elemento_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    metadados_origem: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    versao_documento: Mapped[DocumentoVersao] = relationship(back_populates="elementos")


class AcervoTrecho(Base):
    """Trecho físico do acervo, indexável independentemente do chunk canônico."""

    __tablename__ = "acervo_trechos"
    __table_args__ = (
        CheckConstraint("ordem >= 0", name="ck_acervo_trecho_ordem_nao_negativa"),
        CheckConstraint("length(trim(conteudo)) > 0", name="ck_acervo_trecho_conteudo"),
        CheckConstraint("pagina IS NULL OR pagina > 0", name="ck_acervo_trecho_pagina"),
        CheckConstraint("length(sha256) = 64", name="ck_acervo_trecho_sha256"),
        UniqueConstraint(
            "elemento_id", "ordem", "versao_segmentacao",
            name="uq_acervo_trecho_elemento_ordem_segmentacao",
        ),
        {"schema": "public"},
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    elemento_id: Mapped[int] = mapped_column(
        ForeignKey("acervo_estruturado.documentos_elementos.id"), nullable=False, index=True
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False)
    conteudo: Mapped[str] = mapped_column(Text, nullable=False)
    pagina: Mapped[int | None] = mapped_column(Integer, nullable=True)
    referencia_origem: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    versao_segmentacao: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)


class PipelineExecucao(Base):
    """Registro de execucao dos pipelines Hop, Spark e Python (RF12)."""

    __tablename__ = "pipeline_execucoes"
    __table_args__ = ({"schema": "auditoria"},)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    pipeline_nome: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    ferramenta: Mapped[str] = mapped_column(String(30), nullable=False)
    etapa: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    registros_lidos: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    registros_gravados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    registros_duplicados_ignorados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    registros_erro: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duracao_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tentativa: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    erro: Mapped[str | None] = mapped_column(Text, nullable=True)
    detalhes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    iniciado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    finalizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RegistroDLQ(Base):
    """Dead-Letter Queue para arquivos corrompidos ou falhas de API/extracao (RF12)."""

    __tablename__ = "dlq_registros"
    __table_args__ = (
        Index("ix_dlq_fonte_resolvido", "fonte", "resolvido"),
        {"schema": "auditoria"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    protocolo: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    fonte: Mapped[str] = mapped_column(String(120), nullable=False)
    caminho_bruto: Mapped[str] = mapped_column(String(600), nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    formato: Mapped[str | None] = mapped_column(String(40), nullable=True)
    etapa_falha: Mapped[str] = mapped_column(String(80), nullable=False)
    tipo_erro: Mapped[str] = mapped_column(String(120), nullable=False)
    mensagem_erro: Mapped[str] = mapped_column(Text, nullable=False)
    tentativas: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    resolvido: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_agora_utc)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class DimServicoSeduc(Base):
    """Catalogo estruturado dos servicos SED01-SED10 na camada Gold."""

    __tablename__ = "dim_servico_seduc"
    __table_args__ = ({"schema": "analytics_gold"},)

    codigo: Mapped[str] = mapped_column(String(16), primary_key=True)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    descricao: Mapped[str] = mapped_column(Text, nullable=False)
    publico_alvo: Mapped[str] = mapped_column(String(200), nullable=False)


class DimProjetoSeduc(Base):
    """Catalogo estruturado de projetos e programas atuantes da SEDUC-MT na camada Gold."""

    __tablename__ = "dim_projeto_seduc"
    __table_args__ = ({"schema": "analytics_gold"},)

    codigo_projeto: Mapped[str] = mapped_column(String(48), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    eixo_tematico: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resumo: Mapped[str] = mapped_column(Text, nullable=False)
    publico_alvo: Mapped[str] = mapped_column(String(300), nullable=False)
    modalidade_atendimento: Mapped[str] = mapped_column(String(120), nullable=False)
    abrangencia_territorial: Mapped[str] = mapped_column(String(250), nullable=False)
    como_acessar: Mapped[str] = mapped_column(Text, nullable=False)
    canais_contato: Mapped[str | None] = mapped_column(String(300), nullable=True)
    servicos_relacionados: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    palavras_chave: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    fontes_codigo: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    url_oficial: Mapped[str] = mapped_column(String(1000), nullable=False)
    status_vigencia: Mapped[str] = mapped_column(
        String(30), nullable=False, default="vigente", index=True
    )
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class DimDre(Base):
    """Diretorias Regionais de Educacao (Portaria 902/2026 + lista DREs)."""

    __tablename__ = "dim_dre"
    __table_args__ = ({"schema": "analytics_gold"},)

    codigo_dre: Mapped[str] = mapped_column(String(40), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    municipio_sede: Mapped[str | None] = mapped_column(String(120), nullable=True)
    endereco: Mapped[str | None] = mapped_column(String(400), nullable=True)
    telefone: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    fonte_codigo: Mapped[str] = mapped_column(String(32), nullable=False)
    vigente: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class DimEscolaMt(Base):
    """Dimensao de escolas estaduais de MT (Censo Escolar INEP + EJA + Tempo Integral)."""

    __tablename__ = "dim_escola_mt"
    __table_args__ = ({"schema": "analytics_gold"},)

    co_entidade: Mapped[str] = mapped_column(String(20), primary_key=True)
    no_entidade: Mapped[str] = mapped_column(String(250), nullable=False, index=True)
    co_municipio: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    no_municipio: Mapped[str] = mapped_column(String(150), nullable=False)
    dependencia_adm: Mapped[str] = mapped_column(String(40), nullable=False)
    situacao_funcionamento: Mapped[str] = mapped_column(String(40), nullable=False)
    etapas_ofertadas: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    tempo_integral: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    unidade_certificadora_eja: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ano_censo: Mapped[int] = mapped_column(Integer, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class FatoCensoEscolarMt(Base):
    """Metricas quantitativas do Censo Escolar INEP por escola e ano."""

    __tablename__ = "fato_censo_escolar_mt"
    __table_args__ = (
        UniqueConstraint("ano_censo", "co_entidade", name="uq_fato_censo_ano_escola"),
        {"schema": "analytics_gold"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ano_censo: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    co_entidade: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    qt_mat_bas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qt_mat_fund: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qt_mat_med: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qt_mat_eja: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qt_mat_esp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qt_doc_bas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class FatoOrcamentoSeduc(Base):
    """Receitas, despesas e transferencias da UO 14101 (Transparencia MT / FNDE / PTA)."""

    __tablename__ = "fato_orcamento_seduc"
    __table_args__ = (
        UniqueConstraint("chave_natural", name="uq_fato_orcamento_chave"),
        {"schema": "analytics_gold"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chave_natural: Mapped[str] = mapped_column(String(128), nullable=False)
    exercicio: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    uo: Mapped[str] = mapped_column(String(20), nullable=False, default="14101")
    tipo_movimento: Mapped[str] = mapped_column(String(40), nullable=False)
    programa: Mapped[str | None] = mapped_column(String(200), nullable=True)
    acao: Mapped[str | None] = mapped_column(String(200), nullable=True)
    valor_planejado: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    valor_empenhado: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    valor_pago: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    fonte_origem: Mapped[str] = mapped_column(String(80), nullable=False)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class FatoAgendaSecretario(Base):
    """Eventos da agenda executiva publica (iCal) atualizados idempotentemente por UID."""

    __tablename__ = "fato_agenda_secretario"
    __table_args__ = ({"schema": "analytics_gold"},)

    uid: Mapped[str] = mapped_column(String(255), primary_key=True)
    titulo: Mapped[str] = mapped_column(String(400), nullable=False)
    inicio_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    fim_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    local: Mapped[str | None] = mapped_column(String(300), nullable=True)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    dtstamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class FatoContratacaoPncp(Base):
    """Contratacoes e atas da SEDUC-MT (CNPJ 03.507.415/0008-10) via PNCP."""

    __tablename__ = "fato_contratacoes_pncp"
    __table_args__ = ({"schema": "analytics_gold"},)

    numero_controle_pncp: Mapped[str] = mapped_column(String(120), primary_key=True)
    ano_compra: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    modalidade: Mapped[str | None] = mapped_column(String(120), nullable=True)
    objeto: Mapped[str] = mapped_column(Text, nullable=False)
    valor_estimado: Mapped[float | None] = mapped_column(Numeric(16, 2), nullable=True)
    situacao: Mapped[str | None] = mapped_column(String(80), nullable=True)
    data_publicacao: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_atualizacao: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class FatoSolicitacaoMetrica(Base):
    """Agregados diarios das solicitacoes operacionais para consumo pelo Dashboard (RF07)."""

    __tablename__ = "fato_solicitacoes_metricas"
    __table_args__ = (
        UniqueConstraint(
            "data_ref", "categoria", "situacao", "canal_origem", name="uq_metrica_solicitacao_dia"
        ),
        {"schema": "analytics_gold"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    data_ref: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    categoria: Mapped[str] = mapped_column(String(32), nullable=False)
    situacao: Mapped[str] = mapped_column(String(40), nullable=False)
    canal_origem: Mapped[str] = mapped_column(String(50), nullable=False)
    total_solicitacoes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_duplicadas_evitadas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_pendencias: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_dados_ausentes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tempo_medio_processamento_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    denominador_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class FatoFndeRepasseSeduc(Base):
    """Repasses, execucao financeira e saldos FNDE da SEDUC-MT e escolas estaduais (Antonieta de Barros)."""

    __tablename__ = "fato_fnde_repasses_seduc"
    __table_args__ = (
        UniqueConstraint("chave_natural", name="uq_fato_fnde_repasse_chave"),
        {"schema": "analytics_gold"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chave_natural: Mapped[str] = mapped_column(String(128), nullable=False)
    programa: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    dataset_origem: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    produto_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exercicio: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    mes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uf: Mapped[str] = mapped_column(String(2), nullable=False, default="MT")
    esfera: Mapped[str] = mapped_column(String(60), nullable=False, default="Estadual")
    cnpj_entidade: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    co_entidade: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    no_entidade: Mapped[str | None] = mapped_column(String(250), nullable=True)
    municipio: Mapped[str | None] = mapped_column(String(150), nullable=True)
    valor_previsto: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    valor_pago: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    valor_saldo: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    qtd_alunos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    qtd_escolas: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dados_extras: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class FatoFndeSiopeSeduc(Base):
    """Receitas, despesas e indicadores SIOPE da rede estadual de Mato Grosso."""

    __tablename__ = "fato_fnde_siope_seduc"
    __table_args__ = (
        UniqueConstraint("chave_natural", name="uq_fato_fnde_siope_chave"),
        {"schema": "analytics_gold"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chave_natural: Mapped[str] = mapped_column(String(128), nullable=False)
    dataset_origem: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    produto_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exercicio: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    periodo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uf: Mapped[str] = mapped_column(String(2), nullable=False, default="MT")
    esfera: Mapped[str] = mapped_column(String(40), nullable=False, default="Estadual")
    tipo_registro: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    codigo_item: Mapped[str | None] = mapped_column(String(80), nullable=True)
    nome_item: Mapped[str] = mapped_column(String(400), nullable=False)
    classificacao: Mapped[str | None] = mapped_column(String(120), nullable=True)
    valor: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    valor_empenhado: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    valor_liquidado: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    valor_pago: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )


class FatoFndeMatriculaFundebSeduc(Base):
    """Matriculas da rede estadual de MT consideradas no calculo do FUNDEB."""

    __tablename__ = "fato_fnde_matriculas_fundeb_seduc"
    __table_args__ = (
        UniqueConstraint("chave_natural", name="uq_fato_fnde_fundeb_chave"),
        {"schema": "analytics_gold"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chave_natural: Mapped[str] = mapped_column(String(128), nullable=False)
    produto_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ano_censo: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    uf: Mapped[str] = mapped_column(String(2), nullable=False, default="MT")
    municipio: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    esfera_administrativa: Mapped[str] = mapped_column(String(80), nullable=False)
    tipo_rede: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tipo_educacao: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tipo_ensino: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tipo_turma: Mapped[str | None] = mapped_column(String(120), nullable=True)
    carga_horaria: Mapped[str | None] = mapped_column(String(80), nullable=True)
    localizacao: Mapped[str | None] = mapped_column(String(60), nullable=True)
    qtd_matricula: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_agora_utc, onupdate=_agora_utc
    )
