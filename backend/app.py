"""API FastAPI do portal SEDUC Atende, integrada ao PostgreSQL, Silo e extratores."""

import hashlib
import mimetypes
import re
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from datetime import time as dt_time
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from backend.agente.adaptador_rf05 import AdaptadorRecuperacaoRF05
from backend.agente.contratos import ConsultaDocumental, ResultadoAgente
from backend.agente.coordenador import VERSAO_PROMPT, AgenteIndisponivel, CoordenadorAgno
from backend.agente.ferramentas import criar_ferramentas
from backend.agente.fontes_banco import RecuperadorPostgresSilo, servicos_do_banco
from backend.agente.processamento import CoordenadorProcessamento, FerramentaProcessamento
from backend.banco.conexao import criar_engine_banco, criar_fabrica_sessao, criar_tabelas
from backend.banco.metadados import tabela_existe
from backend.banco.modelos import (
    Anexo,
    Complementacao,
    Conversa,
    DicionarioRespostaTabela,
    EntregaResposta,
    EventoAuditoria,
    ExecucaoAgente,
    HistoricoEstado,
    MensagemChat,
    Pendencia,
    RelatorioGerencial,
    RevisaoHumana,
    RevisaoRelatorio,
    Solicitacao,
    Solicitante,
    Usuario,
)
from backend.banco.repositorios import RepositorioAuditoria, gerar_protocolo
from backend.configuracao import Configuracao, carregar_configuracao
from backend.domain import STATUS, TZ, normalize, now, service_for
from backend.esquemas.auditoria import NovoEventoAuditoria, StatusEtapa
from backend.esquemas.dicionario_resposta import (
    DadosRevisao,
    DecisaoRevisao,
    DicionarioResposta,
    RespostaPublica,
)
from backend.esquemas.solicitacao import PerfilUsuario, SituacaoSolicitacao
from backend.servicos.autenticacao import (
    CONTAS_DEMO_DEV,
    PERFIS_CRIADOS_POR_ADMIN,
    buscar_usuario_por_email,
    criar_sessao_usuario,
    criar_usuario,
    garantir_contas_iniciais,
    obter_usuario_da_sessao,
    revogar_sessao,
    serializar_usuario,
    verificar_senha,
)
from backend.servicos.estados import (
    ErroTransicaoInvalida,
    definir_contexto_sessao_pg,
    mudar_estado,
    trigger_historico_ativo,
)
from backend.servicos.minuta_individual import (
    VERSAO_PROMPT as VERSAO_PROMPT_INDIVIDUAL,
)
from backend.servicos.minuta_individual import (
    ProvedorOpenAIRedacao,
    redigir_minuta,
)
from backend.servicos.relatorios_rf08 import gerar_minuta_portal_rf08
from engenharia_dados.catalogo.cadastro_acervo import (
    DadosCadastroAcervo,
    cadastrar_documento_acervo,
    normalizar_servicos,
    vetorizar_versao_acervo,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.estruturador_solicitacao import ProcessadorSolicitacaoDados
from engenharia_dados.banco.modelos_dados import DimEscolaMt
from engenharia_dados.extracao.pii import mascarar_pii
from engenharia_dados.extracao.validador_entrada import (
    EXTENSOES_SUPORTADAS,
    ErroValidacaoEntrada,
)
from engenharia_dados.storage.silo_cliente import ClienteSilo, ProtocoloStorage

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
MAX_ATTACHMENTS = 10
COOKIE_NAME = "seduc_session"
PERFIS_GESTAO = {PerfilUsuario.SERVIDOR.value, PerfilUsuario.ADMIN.value}


class APIError(Exception):
    def __init__(self, status: int, message: str, fields: dict[str, str] | None = None) -> None:
        self.status = status
        self.message = message
        self.fields = fields or {}


class LoginPayload(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)


class CadastroCidadaoPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=8, max_length=200)
    phone: str | None = Field(default=None, max_length=30)


class AdminCriarUsuarioPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=8, max_length=200)
    role: str = Field(..., min_length=3, max_length=30)
    phone: str | None = Field(default=None, max_length=30)


class AdminAtualizarUsuarioPayload(BaseModel):
    active: bool


class CriarSolicitacaoPayload(BaseModel):
    service_id: str
    purpose: str
    description: str = Field(..., min_length=1, max_length=5000)
    student: str | None = Field(default="", max_length=150)
    relationship: str | None = Field(default="", max_length=100)
    fields: dict[str, Any] = Field(default_factory=dict)
    client_token: str | None = Field(default=None, max_length=100)


class ComplementacaoPayload(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)


class AvaliacaoPayload(BaseModel):
    rating: int = Field(..., ge=1, le=5)


class RevisaoSolicitacaoPayload(BaseModel):
    version: int = Field(..., ge=1)
    decision: str
    reason: str = Field(..., min_length=1, max_length=5000)
    text: str = Field(default="", max_length=20000)


class ReabrirSolicitacaoPayload(BaseModel):
    version: int = Field(..., ge=1)
    reason: str = Field(..., min_length=1, max_length=2000)


class ChatMensagemPayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class GerarRelatorioPayload(BaseModel):
    filters: dict[str, Any] = Field(default_factory=dict)


class RevisarRelatorioPayload(BaseModel):
    version: int = Field(..., ge=1)
    decision: str
    reason: str = Field(..., min_length=1, max_length=5000)
    text: str = Field(..., min_length=1, max_length=30000)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(TZ).isoformat(timespec="seconds")


def _tabela_existe(sessao: Session, schema: str, tabela: str) -> bool:
    return tabela_existe(sessao, schema, tabela)


def _listar_fontes_acervo(
    sessao: Session,
    *,
    servico: str | None = None,
    modelo_codigo: str | None = None,
) -> list[dict[str, Any]]:
    """Consulta dinamicamente o acervo autorizado e vigente em catalogo_local.fontes_acervo."""
    if not _tabela_existe(sessao, "catalogo_local", "fontes_acervo"):
        return []

    tem_versoes = _tabela_existe(sessao, "acervo_estruturado", "documentos_versoes")
    tem_vetorial_rf05 = (
        tem_versoes
        and bool(modelo_codigo)
        and _tabela_existe(sessao, "public", "acervo_embeddings")
        and _tabela_existe(sessao, "acervo_estruturado", "documentos_chunks_spans")
        and _tabela_existe(sessao, "acervo_estruturado", "documentos_chunks_spans_trechos")
    )
    params: dict[str, Any] = {}
    if tem_vetorial_rf05:
        params["modelo_codigo"] = modelo_codigo
        sql = text(
            """
            SELECT f.codigo_documento, f.titulo, f.orgao, f.tipo, f.formato,
                   f.url_origem, f.versao_atual, f.status_vigencia,
                   f.servicos_relacionados, f.finalidade, f.observacoes,
                   v.id AS versao_documento_id,
                   v.caminho_silo,
                   v.nao_confiavel,
                   COALESCE(emb.total_vetores, 0) AS embeddings_count
            FROM catalogo_local.fontes_acervo f
            LEFT JOIN LATERAL (
                SELECT dv.id, dv.caminho_silo, dv.nao_confiavel
                FROM acervo_estruturado.documentos_versoes dv
                WHERE dv.fonte_id = f.id AND dv.vigente = true
                ORDER BY dv.numero_versao DESC
                LIMIT 1
            ) v ON true
            LEFT JOIN LATERAL (
                SELECT COUNT(DISTINCT ae.trecho_id) AS total_vetores
                FROM acervo_estruturado.documentos_chunks_spans s
                JOIN acervo_estruturado.documentos_chunks_spans_trechos a
                  ON a.documento_chunk_span_id = s.id
                JOIN public.acervo_embeddings ae
                  ON ae.trecho_id = a.trecho_id
                 AND ae.modelo_codigo = :modelo_codigo
                WHERE s.versao_documento_id = v.id
            ) emb ON v.id IS NOT NULL
            WHERE f.autorizado = true
            ORDER BY f.codigo_documento
            """
        )
    elif tem_versoes:
        sql = text(
            """
            SELECT f.codigo_documento, f.titulo, f.orgao, f.tipo, f.formato,
                   f.url_origem, f.versao_atual, f.status_vigencia,
                   f.servicos_relacionados, f.finalidade, f.observacoes,
                   v.id AS versao_documento_id,
                   v.caminho_silo,
                   v.nao_confiavel,
                   0 AS embeddings_count
            FROM catalogo_local.fontes_acervo f
            LEFT JOIN LATERAL (
                SELECT dv.id, dv.caminho_silo, dv.nao_confiavel
                FROM acervo_estruturado.documentos_versoes dv
                WHERE dv.fonte_id = f.id AND dv.vigente = true
                ORDER BY dv.numero_versao DESC
                LIMIT 1
            ) v ON true
            WHERE f.autorizado = true
            ORDER BY f.codigo_documento
            """
        )
    else:
        sql = text(
            """
            SELECT f.codigo_documento, f.titulo, f.orgao, f.tipo, f.formato,
                   f.url_origem, f.versao_atual, f.status_vigencia,
                   f.servicos_relacionados, f.finalidade, f.observacoes,
                   NULL AS versao_documento_id,
                   NULL AS caminho_silo,
                   false AS nao_confiavel,
                   0 AS embeddings_count
            FROM catalogo_local.fontes_acervo f
            WHERE f.autorizado = true
            ORDER BY f.codigo_documento
            """
        )

    try:
        linhas = sessao.execute(sql, params).mappings().all()
    except SQLAlchemyError:
        return []

    itens: list[dict[str, Any]] = []
    for row in linhas:
        servicos_rel = row["servicos_relacionados"] or []
        if servico and servico not in servicos_rel:
            continue
        codigo = str(row["codigo_documento"])
        tem_silo = bool(row["caminho_silo"])
        url = (
            f"/api/acervo/{quote(codigo, safe='')}/documento"
            if tem_silo
            else ""
        )
        embeddings_count = int(row["embeddings_count"] or 0)
        nao_confiavel = bool(row["nao_confiavel"])
        itens.append(
            {
                "id": codigo,
                "title": row["titulo"],
                "orgao": row["orgao"],
                "kind": row["tipo"],
                "format": row["formato"],
                "version": row["versao_atual"],
                "status": row["status_vigencia"],
                "services": list(servicos_rel),
                "note": row["finalidade"] or row["observacoes"] or "",
                "url": url,
                "url_origem": row["url_origem"],
                "versao_documento_id": row["versao_documento_id"],
                "indexed": embeddings_count > 0 and not nao_confiavel,
                "embeddings_count": embeddings_count,
            }
        )
    return itens


def _carregar_solicitacao(sessao: Session, solicitacao_id: int) -> Solicitacao:
    sol = sessao.scalar(
        select(Solicitacao)
        .execution_options(populate_existing=True)
        .options(
            selectinload(Solicitacao.solicitante),
            selectinload(Solicitacao.execucoes),
            selectinload(Solicitacao.anexos).selectinload(Anexo.extracoes),
            selectinload(Solicitacao.dicionarios),
            selectinload(Solicitacao.revisoes).selectinload(RevisaoHumana.entrega),
            selectinload(Solicitacao.historico_estados),
            selectinload(Solicitacao.pendencias),
        )
        .where(Solicitacao.id == solicitacao_id)
    )
    if sol is None:
        raise APIError(404, "Solicitação não encontrada.")
    return sol


def _autorizar_solicitacao(user: Usuario, sol: Solicitacao, *, escrita_cidadao: bool = False) -> None:
    if user.perfil in PERFIS_GESTAO:
        if escrita_cidadao and sol.situacao not in {
            SituacaoSolicitacao.RECEBIDA.value,
            SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO.value,
            SituacaoSolicitacao.ERRO_PROCESSAMENTO.value,
        }:
            raise APIError(409, "Este pedido não está disponível para complementação agora.")
        return
    if user.perfil != PerfilUsuario.CIDADAO.value or sol.solicitante_id != user.solicitante_id:
        raise APIError(403, "Você não tem acesso a esta solicitação.")
    if escrita_cidadao and sol.situacao not in {
        SituacaoSolicitacao.RECEBIDA.value,
        SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO.value,
        SituacaoSolicitacao.ERRO_PROCESSAMENTO.value,
    }:
        raise APIError(409, "Este pedido não está disponível para complementação agora.")


def _resposta_publica_verificada(sol: Solicitacao) -> dict[str, Any] | None:
    if sol.situacao != SituacaoSolicitacao.RESPONDIDA.value:
        return None
    dic_atual = next((d for d in sol.dicionarios if d.versao == sol.versao_atual), None)
    if dic_atual is None or not dic_atual.publicavel:
        return None
    revisao = next(
        (
            r
            for r in sorted(sol.revisoes, key=lambda x: (x.criado_em, x.id), reverse=True)
            if r.dicionario_id == dic_atual.id
            and r.decisao == DecisaoRevisao.APROVADA.value
            and r.versao_revisada == sol.versao_atual
            and r.entrega is not None
        ),
        None,
    )
    if revisao is None or revisao.entrega is None:
        return None
    try:
        dic = DicionarioResposta.model_validate(dic_atual.dados_json)
        publica = RespostaPublica.montar_do_dicionario(dic)
    except ValueError:
        return None
    if revisao.entrega.resposta_publica != publica.resposta_final:
        return None
    return {
        "text": publica.resposta_final,
        "approved_by": revisao.revisor_nome or revisao.revisor_id,
        "approved_at": _iso(revisao.entrega.entregue_em or publica.aprovada_em),
        "version": publica.versao_aprovada,
        "sources": publica.fontes,
    }


def _serializar_solicitacao(sol: Solicitacao, user: Usuario) -> dict[str, Any]:
    dic_atual = next((d for d in sol.dicionarios if d.versao == sol.versao_atual), None)
    pendencias_abertas = [p.descricao for p in sol.pendencias if p.resolvida_em is None]
    anexos = [
        {
            "id": a.id,
            "name": a.nome_original,
            "size": a.tamanho_bytes,
            "format": a.formato,
            "status": a.status_leitura,
            "error": a.erro_leitura,
            "uploaded_at": _iso(a.criado_em),
            "url": f"/api/solicitacoes/{sol.id}/anexos/{a.id}",
            "extractions_count": len(a.extracoes),
        }
        for a in sorted(sol.anexos, key=lambda x: x.id)
    ]
    historico = [
        {
            "at": _iso(h.criado_em),
            "label": h.motivo or STATUS.get(h.situacao_nova, h.situacao_nova),
            "actor": h.autor_id or "Sistema",
            "situacao_anterior": h.situacao_anterior,
            "situacao_nova": h.situacao_nova,
        }
        for h in sorted(sol.historico_estados, key=lambda x: (x.criado_em, x.id))
    ]
    payload: dict[str, Any] = {
        "id": str(sol.id),
        "protocol": sol.protocolo,
        "owner_id": sol.solicitante.identificador_externo if sol.solicitante else str(sol.solicitante_id),
        "requester_name": sol.solicitante.nome if sol.solicitante else "",
        "service_id": sol.categoria,
        "purpose": sol.finalidade,
        "student": sol.estudante or "",
        "relationship": sol.vinculo or "",
        "description": sol.texto_solicitacao or "",
        "fields": dict(sol.dados_formulario or {}),
        "attachments": anexos,
        "status": sol.situacao,
        "created_at": _iso(sol.criado_em),
        "updated_at": _iso(sol.atualizado_em),
        "version": sol.versao_atual,
        "pending": pendencias_abertas,
        "history": historico,
        "rating": sol.avaliacao,
        "escalated": sol.encaminhada,
        "response": _resposta_publica_verificada(sol),
    }
    execucao = max(sol.execucoes, key=lambda item: item.id, default=None)
    payload["processing"] = {
        "interrupted": bool(execucao and execucao.erro),
        "retryable": bool(execucao and execucao.estado == "erro"
                          and execucao.tentativa < execucao.max_tentativas),
    }
    if user.perfil in PERFIS_GESTAO:
        payload["analysis"] = dict(dic_atual.dados_json) if dic_atual else None
        payload["reviews"] = [
            {
                "id": r.id,
                "decision": r.decisao,
                "by": r.revisor_nome or r.revisor_id,
                "reviewer_id": r.revisor_id,
                "at": _iso(r.criado_em),
                "version": r.versao_revisada,
                "reason": r.justificativa or "",
            }
            for r in sorted(sol.revisoes, key=lambda x: (x.criado_em, x.id))
        ]
    return payload


def _listar_resumos_solicitacoes(sessao: Session, usuario: Usuario, *, revisao: bool = False) -> list[dict[str, Any]]:
    consulta = select(
        Solicitacao.id, Solicitacao.protocolo, Solicitacao.categoria,
        Solicitacao.estudante, Solicitacao.finalidade, Solicitacao.situacao,
        Solicitacao.criado_em, Solicitacao.atualizado_em, Solicitacao.versao_atual,
        Solicitante.nome.label('solicitante_nome'),
    ).join(Solicitante, Solicitante.id == Solicitacao.solicitante_id)
    if usuario.perfil == PerfilUsuario.CIDADAO.value:
        consulta = consulta.where(Solicitacao.solicitante_id == usuario.solicitante_id)
    if revisao:
        consulta = consulta.where(Solicitacao.situacao.in_([
            SituacaoSolicitacao.AGUARDANDO_REVISAO.value, SituacaoSolicitacao.EM_CORRECAO.value,
            SituacaoSolicitacao.REPROVADA.value, SituacaoSolicitacao.ERRO_PROCESSAMENTO.value,
        ])).order_by(Solicitacao.criado_em.asc())
    else:
        consulta = consulta.order_by(Solicitacao.atualizado_em.desc())
    return [{
        'id': str(row.id), 'protocol': row.protocolo, 'service_id': row.categoria,
        'requester_name': row.solicitante_nome, 'student': row.estudante or '',
        'purpose': row.finalidade, 'status': row.situacao,
        'created_at': _iso(row.criado_em), 'updated_at': _iso(row.atualizado_em),
        'version': row.versao_atual,
    } for row in sessao.execute(consulta).all()]


def _servico_existe_gold(sessao: Session, codigo: str) -> bool:
    if not _tabela_existe(sessao, "analytics_gold", "dim_servico_seduc"):
        return False
    return bool(
        sessao.execute(
            text("SELECT 1 FROM analytics_gold.dim_servico_seduc WHERE codigo = :codigo"),
            {"codigo": codigo},
        ).scalar()
    )


def _calcular_indicadores(
    sessao: Session,
    *,
    inicio: str = "",
    fim: str = "",
    categoria: str = "",
    situacao: str = "",
) -> dict[str, Any]:
    for valor in (inicio, fim):
        if valor:
            try:
                datetime.strptime(valor, "%Y-%m-%d")
            except ValueError:
                raise APIError(422, "Informe um período válido no formato YYYY-MM-DD.")
    if inicio and fim and inicio > fim:
        raise APIError(422, "A data inicial deve vir antes da data final.")

    primeira_entrega = (
        select(RevisaoHumana.solicitacao_id,
               func.min(EntregaResposta.entregue_em).label('primeira_entrega'))
        .join(EntregaResposta, EntregaResposta.revisao_id == RevisaoHumana.id)
        .group_by(RevisaoHumana.solicitacao_id)
        .subquery()
    )
    consulta = select(
        Solicitacao.id, Solicitacao.categoria, Solicitacao.situacao,
        Solicitacao.criado_em, Solicitacao.avaliacao, Solicitacao.encaminhada,
        primeira_entrega.c.primeira_entrega,
    ).outerjoin(primeira_entrega, primeira_entrega.c.solicitacao_id == Solicitacao.id)
    # O filtro já é aplicado no SQL e não carrega documentos ou histórico.
    if inicio:
        limite = datetime.combine(datetime.strptime(inicio, '%Y-%m-%d').date(), dt_time.min, tzinfo=TZ)
        consulta = consulta.where(Solicitacao.criado_em >= limite.astimezone(UTC))
    if fim:
        dia_seguinte = datetime.strptime(fim, '%Y-%m-%d').date() + timedelta(days=1)
        limite = datetime.combine(dia_seguinte, dt_time.min, tzinfo=TZ)
        consulta = consulta.where(Solicitacao.criado_em < limite.astimezone(UTC))
    if categoria:
        consulta = consulta.where(Solicitacao.categoria == categoria)
    if situacao:
        consulta = consulta.where(Solicitacao.situacao == situacao)
    filtradas = list(sessao.execute(consulta).all())

    def _primeira_entrega(s) -> datetime | None:
        return s.primeira_entrega

    total = len(filtradas)
    respondidas = [s for s in filtradas if s.situacao == SituacaoSolicitacao.RESPONDIDA.value]
    horas_resposta: list[float] = []
    for s in respondidas:
        entregue = _primeira_entrega(s)
        if entregue is not None and s.criado_em is not None:
            e_utc = entregue.replace(tzinfo=UTC) if entregue.tzinfo is None else entregue.astimezone(UTC)
            c_utc = s.criado_em.replace(tzinfo=UTC) if s.criado_em.tzinfo is None else s.criado_em.astimezone(UTC)
            if e_utc >= c_utc:
                horas_resposta.append((e_utc - c_utc).total_seconds() / 3600)

    avaliacoes = [s.avaliacao for s in filtradas if s.avaliacao is not None]

    por_dia: dict[str, int] = {}
    for s in filtradas:
        chave = (_iso(s.criado_em) or "")[:10]
        if chave:
            por_dia[chave] = por_dia.get(chave, 0) + 1

    categories: list[dict[str, Any]] = []
    times: list[dict[str, Any]] = []
    escalations: list[dict[str, Any]] = []
    for registro in servicos_do_banco(sessao):
        srv = {'id': registro['codigo'], 'short': registro['nome']}
        grupo = [s for s in filtradas if s.categoria == srv["id"]]
        duracoes: list[float] = []
        for s in grupo:
            if s.situacao == SituacaoSolicitacao.RESPONDIDA.value:
                entregue = _primeira_entrega(s)
                if entregue is not None and s.criado_em is not None:
                    e_utc = entregue.replace(tzinfo=UTC) if entregue.tzinfo is None else entregue.astimezone(UTC)
                    c_utc = s.criado_em.replace(tzinfo=UTC) if s.criado_em.tzinfo is None else s.criado_em.astimezone(UTC)
                    if e_utc >= c_utc:
                        duracoes.append((e_utc - c_utc).total_seconds() / 3600)
        encaminhados = sum(1 for s in grupo if s.encaminhada)
        categories.append(
            {
                "label": srv["short"],
                "count": len(grupo),
                "rate": round(100 * len(grupo) / total, 1) if total else None,
            }
        )
        times.append(
            {
                "label": srv["short"],
                "value": round(sum(duracoes) / len(duracoes), 1) if duracoes else None,
                "count": len(duracoes),
            }
        )
        escalations.append(
            {
                "label": srv["short"],
                "count": encaminhados,
                "total": len(grupo),
                "rate": round(100 * encaminhados / len(grupo), 1) if grupo else None,
            }
        )

    total_auditoria = sessao.scalar(select(func.count(EventoAuditoria.id))) or 0

    return {
        "total": total,
        "completed": len(respondidas),
        "pending": sum(s.situacao == SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO.value for s in filtradas),
        "review": sum(s.situacao == SituacaoSolicitacao.AGUARDANDO_REVISAO.value for s in filtradas),
        "rejected": sum(
            s.situacao in {SituacaoSolicitacao.EM_CORRECAO.value, SituacaoSolicitacao.REPROVADA.value}
            for s in filtradas
        ),
        "approved": sum(
            s.situacao in {SituacaoSolicitacao.APROVADA.value, SituacaoSolicitacao.RESPONDIDA.value}
            for s in filtradas
        ),
        "completion_rate": round(100 * len(respondidas) / total, 1) if total else None,
        "average_hours": round(sum(horas_resposta) / len(horas_resposta), 1) if horas_resposta else None,
        "average_hours_count": len(horas_resposta),
        "satisfaction": round(sum(avaliacoes) / len(avaliacoes), 1) if avaliacoes else None,
        "rating_count": len(avaliacoes),
        "volume": [{"label": dia, "count": qtd} for dia, qtd in sorted(por_dia.items())],
        "categories": categories,
        "statuses": [
            {"key": k, "label": rotulo, "count": sum(s.situacao == k for s in filtradas)}
            for k, rotulo in STATUS.items()
        ],
        "times": times,
        "escalations": escalations,
        "filters": {
            "inicio": inicio,
            "fim": fim,
            "categoria": categoria,
            "situacao": situacao,
        },
        "generated_at": now(),
        "data_version": total_auditoria,
        "method": (
            "Protocolos únicos pela data de abertura (fuso America/Cuiaba). "
            "Tempo médio calculado entre abertura e primeira entrega apenas entre pedidos respondidos."
        ),
    }


def _serializar_relatorio(rel: RelatorioGerencial, sessao: Session) -> dict[str, Any]:
    versoes = list(
        sessao.scalars(
            select(RelatorioGerencial)
            .execution_options(populate_existing=True)
            .options(selectinload(RelatorioGerencial.revisao))
            .where(RelatorioGerencial.identificador == rel.identificador)
            .order_by(RelatorioGerencial.versao)
        ).all()
    )
    revisoes = []
    for item in versoes:
        if item.revisao is not None:
            revisor = sessao.get(Usuario, item.revisao.revisor_id)
            revisoes.append(
                {
                    "by": revisor.nome if revisor else item.revisao.revisor_id,
                    "reviewer_id": item.revisao.revisor_id,
                    "at": _iso(item.revisao.criado_em),
                    "decision": item.revisao.decisao,
                    "reason": item.revisao.justificativa,
                    "version": item.versao,
                }
            )
    ultima = versoes[-1]
    situacao = "aguardando_revisao"
    texto_atual = ultima.minuta
    if ultima.revisao is not None:
        mapa_sit = {"aprovada": "aprovado", "reprovada": "reprovado", "correcao": "em_correcao"}
        situacao = mapa_sit.get(ultima.revisao.decisao, ultima.revisao.decisao)
        texto_atual = ultima.revisao.texto_revisado
    criador = sessao.get(Usuario, ultima.criado_por)
    return {
        "id": ultima.identificador,
        "title": f"Relatório gerencial {ultima.identificador}",
        "created_at": _iso(versoes[0].criado_em),
        "created_by": criador.nome if criador else ultima.criado_por,
        "version": ultima.versao,
        "status": situacao,
        "text": texto_atual,
        "snapshot": dict(ultima.indicadores),
        "reviews": revisoes,
    }


def criar_app(
    *,
    engine: Engine | None = None,
    storage: ProtocoloStorage | None = None,
    config: Configuracao | None = None,
    config_dados: ConfiguracaoDados | None = None,
    agente_factory=None,
    recuperador_documental=None,
    provedor_minuta=None,
    provedor_minuta_individual=None,
    provedor_embeddings=None,
) -> FastAPI:
    cfg = config or carregar_configuracao()
    cfg_dados = config_dados or carregar_configuracao_dados()
    db_engine = engine or criar_engine_banco(cfg.url_banco, exibir_sql=cfg.exibir_sql)
    fabrica_sessao: sessionmaker[Session] = criar_fabrica_sessao(db_engine)
    storage_ativo: ProtocoloStorage = storage if storage is not None else ClienteSilo(cfg_dados)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> Iterator[None]:
        with db_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        criar_tabelas(db_engine)
        try:
            storage_ativo.garantir_buckets(cfg_dados.todos_buckets)
        except Exception:
            pass
        with fabrica_sessao.begin() as sessao:
            garantir_contas_iniciais(sessao, cfg)
        yield
        if engine is None:
            db_engine.dispose()

    app = FastAPI(
        title="SEDUC Atende API",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.engine = db_engine
    app.state.session_factory = fabrica_sessao
    app.state.storage = storage_ativo
    app.state.config = cfg
    app.state.config_dados = cfg_dados
    app.state.provedor_embeddings = provedor_embeddings
    if recuperador_documental is not None:
        app.state.recuperador_documental = recuperador_documental
    else:
        chave_openai = (
            cfg_dados.openai_api_key.get_secret_value()
            if cfg_dados.openai_api_key is not None
            else ""
        )
        recuperador_textual = RecuperadorPostgresSilo(
            db_engine,
            storage_ativo,
            (cfg_dados.bucket_landing, cfg_dados.bucket_bronze, cfg_dados.bucket_silver),
        )
        app.state.recuperador_documental = AdaptadorRecuperacaoRF05(
            db_engine,
            modelo_codigo=cfg_dados.openai_embedding_model,
            dimensoes=cfg_dados.openai_embedding_dimensions,
            openai_api_key=chave_openai,
            timeout=cfg.agente_timeout,
            provedor_embeddings=provedor_embeddings,
            fallback_textual=recuperador_textual,
        )
    app.state.agente_factory = agente_factory
    app.state.provedor_minuta = provedor_minuta
    app.state.provedor_minuta_individual = provedor_minuta_individual

    def obter_sessao() -> Iterator[Session]:
        sessao = fabrica_sessao()
        try:
            yield sessao
            sessao.commit()
        except Exception:
            sessao.rollback()
            raise
        finally:
            sessao.close()

    def exigir_usuario(
        request: Request,
        sessao: Session = Depends(obter_sessao),
    ) -> Usuario:
        token = request.cookies.get(COOKIE_NAME)
        usuario = obter_usuario_da_sessao(sessao, token)
        if usuario is None:
            raise APIError(401, "Entre com sua conta para continuar.")
        return usuario

    def exigir_perfis(perfis: set[str]):
        def _dep(usuario: Usuario = Depends(exigir_usuario)) -> Usuario:
            if usuario.perfil not in perfis:
                raise APIError(403, "Seu perfil não tem permissão para esta ação.")
            return usuario

        return _dep

    @app.exception_handler(APIError)
    async def tratar_api_error(_request: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={"error": exc.message, "fields": exc.fields},
        )

    @app.exception_handler(HTTPException)
    async def tratar_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": str(exc.detail), "fields": {}},
        )

    @app.middleware("http")
    async def middleware_seguranca(request: Request, call_next):
        inicio_requisicao = time.perf_counter()
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse(
                    status_code=403,
                    content={"error": "Origem da requisição não permitida.", "fields": {}},
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            duracao = (time.perf_counter() - inicio_requisicao) * 1000
            response.headers["Server-Timing"] = f"app;dur={duracao:.1f}"
        return response

    # --- Saúde e metadados ---

    @app.get("/api/health")
    def health(sessao: Session = Depends(obter_sessao)) -> dict[str, Any]:
        sessao.execute(text("SELECT 1"))
        return {"status": "ok", "database": db_engine.dialect.name}

    @app.get("/api/meta")
    def meta() -> dict[str, Any]:
        contas_demo: list[dict[str, str]] = []
        if cfg.ativar_contas_demo:
            contas_demo = [
                {"id": uid, "name": nome, "email": email, "password": senha, "role": perfil}
                for uid, nome, email, senha, perfil in CONTAS_DEMO_DEV
            ]
        return {
            "status": STATUS,
            "upload": {
                "max_file_mb": cfg_dados.extraction_max_file_mb,
                "max_files": MAX_ATTACHMENTS,
                "extensions": sorted(EXTENSOES_SUPORTADAS),
            },
            "demo_accounts_enabled": cfg.ativar_contas_demo,
            "demo_accounts": contas_demo,
            "assistant": {"framework": "agno", "configured": cfg.agente_ativo and bool(cfg_dados.openai_api_key)},
        }

    # --- Autenticação e gestão de contas ---

    def _aplicar_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            key=COOKIE_NAME,
            value=token,
            httponly=True,
            samesite="lax",
            secure=cfg.cookie_seguro,
            max_age=cfg.sessao_horas * 3600,
            path="/",
        )

    @app.post("/api/auth/cadastro", status_code=201)
    def cadastrar_cidadao(
        payload: CadastroCidadaoPayload,
        response: Response,
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        try:
            usuario = criar_usuario(
                sessao,
                nome=payload.name,
                email=payload.email,
                senha=payload.password,
                perfil=PerfilUsuario.CIDADAO.value,
                telefone=payload.phone,
            )
        except ValueError as exc:
            raise APIError(422, str(exc)) from exc
        token = criar_sessao_usuario(sessao, usuario, horas=cfg.sessao_horas)
        _aplicar_cookie(response, token)
        return {"user": serializar_usuario(usuario)}

    @app.post("/api/auth/login")
    def login(
        payload: LoginPayload,
        response: Response,
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        usuario = buscar_usuario_por_email(sessao, payload.email)
        if usuario is None or not usuario.ativo or not verificar_senha(payload.password, usuario.senha_hash):
            raise APIError(401, "E-mail ou senha incorretos.")
        token = criar_sessao_usuario(sessao, usuario, horas=cfg.sessao_horas)
        _aplicar_cookie(response, token)
        return {"user": serializar_usuario(usuario)}

    @app.get("/api/auth/me")
    def auth_me(usuario: Usuario = Depends(exigir_usuario)) -> dict[str, Any]:
        return {"user": serializar_usuario(usuario)}

    @app.post("/api/auth/logout")
    def logout(
        request: Request,
        response: Response,
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, bool]:
        revogar_sessao(sessao, request.cookies.get(COOKIE_NAME))
        response.delete_cookie(COOKIE_NAME, path="/")
        return {"ok": True}

    @app.get("/api/admin/usuarios")
    def listar_usuarios(
        _admin: Usuario = Depends(exigir_perfis({PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        usuarios = list(sessao.scalars(select(Usuario).order_by(Usuario.criado_em.desc())).all())
        return {"items": [serializar_usuario(u) for u in usuarios]}

    @app.post("/api/admin/usuarios", status_code=201)
    def admin_criar_usuario(
        payload: AdminCriarUsuarioPayload,
        admin: Usuario = Depends(exigir_perfis({PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        if payload.role not in PERFIS_CRIADOS_POR_ADMIN:
            raise APIError(422, "O administrador pode criar apenas contas de servidor ou admin.")
        try:
            usuario = criar_usuario(
                sessao,
                nome=payload.name,
                email=payload.email,
                senha=payload.password,
                perfil=payload.role,
                telefone=payload.phone,
                criado_por=admin.id,
            )
        except ValueError as exc:
            raise APIError(422, str(exc)) from exc
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=f"usuario:{usuario.id}",
                etapa="criar_usuario",
                status=StatusEtapa.CONCLUIDA,
                autor_id=admin.id,
                detalhes={"perfil": usuario.perfil, "email": usuario.email},
            )
        )
        return {"user": serializar_usuario(usuario)}

    @app.patch("/api/admin/usuarios/{usuario_id}")
    def admin_atualizar_usuario(
        usuario_id: str,
        payload: AdminAtualizarUsuarioPayload,
        admin: Usuario = Depends(exigir_perfis({PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        alvo = sessao.get(Usuario, usuario_id)
        if alvo is None:
            raise APIError(404, "Usuário não encontrado.")
        if alvo.id == admin.id and not payload.active:
            raise APIError(409, "Você não pode desativar a própria conta.")
        alvo.ativo = payload.active
        sessao.flush()
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=f"usuario:{alvo.id}",
                etapa="atualizar_usuario",
                status=StatusEtapa.CONCLUIDA,
                autor_id=admin.id,
                detalhes={"ativo": alvo.ativo},
            )
        )
        return {"user": serializar_usuario(alvo)}

    # --- Serviços, acervo dinâmico e escolas (analytics_gold) ---

    @app.get("/api/servicos")
    def listar_servicos(sessao: Session = Depends(obter_sessao)) -> dict[str, Any]:
        fontes = _listar_fontes_acervo(sessao)
        itens = []
        for registro in servicos_do_banco(sessao):
            srv = service_for(registro['codigo'])
            if srv is None:
                continue
            relacionadas = [f for f in fontes if registro['codigo'] in f.get('services', [])]
            # Campos e ícones são configuração de interface; conteúdo vem do banco.
            itens.append({**srv, 'title': registro['nome'], 'description': registro['descricao'],
                'guidance': '', 'documents': [],
                'note': 'Consulte as fontes cadastradas ou a equipe para confirmar os documentos necessários.',
                'sources': relacionadas})
        return {"items": itens}

    @app.get("/api/acervo")
    def listar_acervo(sessao: Session = Depends(obter_sessao)) -> dict[str, Any]:
        return {
            "items": _listar_fontes_acervo(
                sessao, modelo_codigo=cfg_dados.openai_embedding_model
            )
        }

    @app.post("/api/acervo", status_code=201)
    async def cadastrar_documento_no_acervo(
        file: UploadFile = File(...),
        titulo: str = Form(...),
        codigo_documento: str = Form(default=""),
        orgao: str = Form(default="SEDUC-MT"),
        tipo: str = Form(default="Documento Oficial"),
        servicos: str = Form(default=""),
        finalidade: str = Form(default=""),
        url_origem: str = Form(default=""),
        observacoes: str = Form(default=""),
        usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        if not (
            _tabela_existe(sessao, "catalogo_local", "fontes_acervo")
            and _tabela_existe(sessao, "acervo_estruturado", "documentos_versoes")
            and _tabela_existe(sessao, "acervo_estruturado", "documentos_elementos")
        ):
            raise APIError(
                503,
                "Catálogo documental não inicializado neste banco. Execute preparar-ambiente.",
            )

        conteudo = await file.read()
        nome_arquivo = Path((file.filename or "documento.bin").replace("\\", "/")).name[:180]
        dados = DadosCadastroAcervo(
            titulo=titulo,
            codigo_documento=codigo_documento,
            orgao=orgao,
            tipo=tipo,
            servicos_relacionados=normalizar_servicos(servicos),
            finalidade=finalidade,
            url_origem=url_origem or None,
            observacoes=observacoes or None,
        )

        inicio_ts = time.monotonic()
        try:
            ingestao = cadastrar_documento_acervo(
                sessao,
                storage_ativo,
                nome_arquivo=nome_arquivo,
                conteudo=conteudo,
                dados=dados,
                tipo_mime=file.content_type,
                config=cfg_dados,
            )
        except ErroValidacaoEntrada as exc:
            raise APIError(422, str(exc)) from exc

        protocolo_auditoria = f"ACERVO-{ingestao.codigo_documento}"[:64]
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=protocolo_auditoria,
                etapa="cadastrar_documento_acervo",
                status=StatusEtapa.CONCLUIDA,
                autor_id=usuario.id,
                fontes=[ingestao.codigo_documento],
                duracao_ms=int((time.monotonic() - inicio_ts) * 1000),
                detalhes={
                    "versao_documento_id": ingestao.versao_documento_id,
                    "numero_versao": ingestao.numero_versao,
                    "elementos_gravados": ingestao.elementos_gravados,
                    "formato": ingestao.formato,
                },
            )
        )
        # Persiste a ingestão antes da vetorização para evitar perda em caso de falha na OpenAI
        sessao.commit()

        inicio_vet = time.monotonic()
        sessao_idx = fabrica_sessao()
        try:
            vet = vetorizar_versao_acervo(
                sessao_idx,
                ingestao.versao_documento_id,
                config=cfg_dados,
                provedor=provedor_embeddings,
                worker_id=f"portal:{usuario.id}",
            )
            if vet.status == "indexado":
                sessao_idx.commit()
            else:
                sessao_idx.rollback()
        finally:
            sessao_idx.close()

        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=protocolo_auditoria,
                etapa="vetorizar_documento_acervo",
                status=StatusEtapa.CONCLUIDA if vet.status == "indexado" else StatusEtapa.ERRO,
                autor_id=usuario.id,
                fontes=[ingestao.codigo_documento],
                modelo=vet.modelo_codigo,
                duracao_ms=int((time.monotonic() - inicio_vet) * 1000),
                erro=vet.motivo,
                detalhes=vet.como_dict(),
            )
        )

        itens = _listar_fontes_acervo(sessao, modelo_codigo=cfg_dados.openai_embedding_model)
        item = next((i for i in itens if i["id"] == ingestao.codigo_documento), None)
        return {
            "item": item,
            "versao_documento_id": ingestao.versao_documento_id,
            "elementos_gravados": ingestao.elementos_gravados,
            "indexacao": vet.como_dict(),
        }

    @app.post("/api/acervo/{codigo}/reindexar")
    def reindexar_documento_acervo(
        codigo: str,
        usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        if not (
            _tabela_existe(sessao, "catalogo_local", "fontes_acervo")
            and _tabela_existe(sessao, "acervo_estruturado", "documentos_versoes")
        ):
            raise APIError(503, "Catálogo documental não inicializado neste banco.")

        row = sessao.execute(
            text(
                """
                SELECT v.id AS versao_documento_id, v.nao_confiavel
                FROM catalogo_local.fontes_acervo f
                JOIN acervo_estruturado.documentos_versoes v
                  ON v.fonte_id = f.id AND v.vigente = true
                WHERE f.codigo_documento = :codigo AND f.autorizado = true
                ORDER BY v.numero_versao DESC
                LIMIT 1
                """
            ),
            {"codigo": codigo},
        ).mappings().first()
        if row is None:
            raise APIError(404, "Documento vigente não encontrado no acervo.")

        versao_documento_id = int(row["versao_documento_id"])
        if row["nao_confiavel"]:
            sessao.execute(
                text(
                    "UPDATE acervo_estruturado.documentos_versoes "
                    "SET nao_confiavel = false WHERE id = :id"
                ),
                {"id": versao_documento_id},
            )
            sessao.commit()

        inicio_vet = time.monotonic()
        sessao_idx = fabrica_sessao()
        try:
            vet = vetorizar_versao_acervo(
                sessao_idx,
                versao_documento_id,
                config=cfg_dados,
                provedor=provedor_embeddings,
                worker_id=f"portal:{usuario.id}",
            )
            if vet.status == "indexado":
                sessao_idx.commit()
            else:
                sessao_idx.rollback()
        finally:
            sessao_idx.close()

        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=f"ACERVO-{codigo}"[:64],
                etapa="vetorizar_documento_acervo",
                status=StatusEtapa.CONCLUIDA if vet.status == "indexado" else StatusEtapa.ERRO,
                autor_id=usuario.id,
                fontes=[codigo],
                modelo=vet.modelo_codigo,
                duracao_ms=int((time.monotonic() - inicio_vet) * 1000),
                erro=vet.motivo,
                detalhes=vet.como_dict(),
            )
        )
        if vet.status != "indexado":
            raise APIError(502, vet.motivo or "Não foi possível vetorizar o documento.")

        itens = _listar_fontes_acervo(sessao, modelo_codigo=cfg_dados.openai_embedding_model)
        item = next((i for i in itens if i["id"] == codigo), None)
        return {
            "item": item,
            "versao_documento_id": versao_documento_id,
            "indexacao": vet.como_dict(),
        }

    @app.get("/api/acervo/{codigo}/documento")
    def baixar_documento_acervo(
        codigo: str,
        sessao: Session = Depends(obter_sessao),
    ) -> Response:
        if not _tabela_existe(sessao, "catalogo_local", "fontes_acervo"):
            raise APIError(404, "Acervo não disponível.")
        row = sessao.execute(
            text(
                """
                SELECT f.codigo_documento, f.titulo, f.formato, f.url_origem, v.caminho_silo
                FROM catalogo_local.fontes_acervo f
                LEFT JOIN acervo_estruturado.documentos_versoes v
                    ON v.fonte_id = f.id AND v.vigente = true
                WHERE f.codigo_documento = :codigo AND f.autorizado = true
                ORDER BY v.numero_versao DESC NULLS LAST
                LIMIT 1
                """
            ),
            {"codigo": codigo},
        ).mappings().first()
        if row is None:
            raise APIError(404, "Documento não encontrado no acervo.")
        caminho = row["caminho_silo"]
        if caminho:
            _, _, resto = str(caminho).partition("://")
            bucket, _, chave = resto.partition("/")
            try:
                conteudo = storage_ativo.ler_bytes(bucket, chave)
            except Exception as exc:
                raise APIError(404, "Arquivo não encontrado no armazenamento.") from exc
            nome = Path(chave).name or f"{codigo}.{str(row['formato'] or 'bin').lower()}"
            mime = mimetypes.guess_type(nome)[0] or "application/octet-stream"
            return Response(
                content=conteudo,
                media_type=mime,
                headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(nome, safe='')}"},
            )
        raise APIError(404, "Documento sem original disponível no Silo.")

    @app.get("/api/escolas")
    def listar_escolas(
        q: str = Query(default=""),
        municipio: str = Query(default=""),
        etapa: str = Query(default=""),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        if not _tabela_existe(sessao, "analytics_gold", "dim_escola_mt"):
            return {"items": [], "municipios": [], "etapas": [], "total": 0}
        escola = DimEscolaMt
        linhas = sessao.execute(
            select(escola.co_entidade, escola.no_entidade, escola.no_municipio,
                   escola.dependencia_adm, escola.situacao_funcionamento, escola.etapas_ofertadas,
                   escola.tempo_integral, escola.unidade_certificadora_eja, escola.ano_censo)
            .where(escola.is_current.is_(True))
            .order_by(escola.no_municipio, escola.no_entidade)
        ).mappings().all()

        busca = normalize(q)
        municipios_set: set[str] = set()
        etapas_set: set[str] = set()
        itens: list[dict[str, Any]] = []
        for row in linhas:
            mun = str(row["no_municipio"] or "")
            etapas_row = list(row["etapas_ofertadas"] or [])
            if mun:
                municipios_set.add(mun)
            for et in etapas_row:
                etapas_set.add(str(et))
            if busca and busca not in normalize(f"{row['no_entidade']} {mun} {row['co_entidade']}"):
                continue
            if municipio and mun != municipio:
                continue
            if etapa and etapa not in etapas_row:
                continue
            itens.append(
                {
                    "id": str(row["co_entidade"]),
                    "name": row["no_entidade"],
                    "city": mun,
                    "network": row["dependencia_adm"],
                    "status": row["situacao_funcionamento"],
                    "stages": etapas_row,
                    "full_time": bool(row["tempo_integral"]),
                    "eja_certifier": bool(row["unidade_certificadora_eja"]),
                    "census_year": row["ano_censo"],
                }
            )
        return {
            "items": itens[:200],
            "total": len(itens),
            "municipios": sorted(municipios_set),
            "etapas": sorted(etapas_set),
        }

    # --- Solicitações, anexos (Silo) e extração (Leonardo) ---

    @app.get("/api/solicitacoes")
    def listar_solicitacoes(
        usuario: Usuario = Depends(exigir_usuario),
        sessao: Session = Depends(obter_sessao),
        resumo: bool = False,
    ) -> dict[str, Any]:
        if resumo:
            return {"items": _listar_resumos_solicitacoes(sessao, usuario)}
        stmt = (
            select(Solicitacao)
            .options(
                selectinload(Solicitacao.solicitante),
            selectinload(Solicitacao.execucoes),
                selectinload(Solicitacao.anexos).selectinload(Anexo.extracoes),
                selectinload(Solicitacao.dicionarios),
                selectinload(Solicitacao.revisoes).selectinload(RevisaoHumana.entrega),
                selectinload(Solicitacao.historico_estados),
                selectinload(Solicitacao.pendencias),
            )
            .order_by(Solicitacao.atualizado_em.desc())
        )
        if usuario.perfil == PerfilUsuario.CIDADAO.value:
            stmt = stmt.where(Solicitacao.solicitante_id == usuario.solicitante_id)
        registros = list(sessao.scalars(stmt).all())
        return {"items": [_serializar_solicitacao(r, usuario) for r in registros]}

    @app.post("/api/solicitacoes", status_code=201)
    def criar_solicitacao(
        payload: CriarSolicitacaoPayload,
        usuario: Usuario = Depends(exigir_perfis({PerfilUsuario.CIDADAO.value, PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        srv = service_for(payload.service_id)
        if srv is None:
            raise APIError(422, "Selecione um serviço válido.", {"service_id": "Selecione um serviço."})
        if payload.purpose not in {"Orientação", "Registro de pedido", "Conferência de documentos"}:
            raise APIError(422, "Selecione a finalidade.", {"purpose": "Selecione a finalidade."})

        campos_limpos: dict[str, str] = {}
        erros: dict[str, str] = {}
        for f in srv["fields"]:  # type: ignore[union-attr]
            chave = str(f["key"])
            valor = str(payload.fields.get(chave, "") or "").strip()[:1000]
            campos_limpos[chave] = valor
            if f["required"] and not valor:
                erros[chave] = "Preencha este campo."
            elif valor and f.get("options") and valor not in f["options"]:
                erros[chave] = "Escolha uma das opções disponíveis."
            elif valor and f["type"] == "date":
                try:
                    datetime.strptime(valor, "%Y-%m-%d")
                except ValueError:
                    erros[chave] = "Informe uma data válida."
        if not payload.description.strip():
            erros["description"] = "Descreva o que você precisa."
        if erros:
            raise APIError(422, "Confira os campos do formulário.", erros)

        if usuario.solicitante_id is None:
            solicitante = Solicitante(
                nome=usuario.nome,
                identificador_externo=usuario.id,
                email=usuario.email,
                telefone=usuario.telefone,
                perfil=usuario.perfil,
            )
            sessao.add(solicitante)
            sessao.flush()
            usuario.solicitante_id = solicitante.id
            sessao.flush()

        chave_idemp: str | None = None
        if payload.client_token and payload.client_token.strip():
            chave_idemp = "web:" + hashlib.sha256(
                f"{usuario.id}\0{payload.client_token.strip()}".encode()
            ).hexdigest()
            existente = sessao.scalar(
                select(Solicitacao).where(Solicitacao.chave_idempotencia == chave_idemp)
            )
            if existente is not None:
                return _serializar_solicitacao(_carregar_solicitacao(sessao, existente.id), usuario)

        protocolo = gerar_protocolo(sessao)
        servico_codigo = str(srv["id"]) if _servico_existe_gold(sessao, str(srv["id"])) else None
        definir_contexto_sessao_pg(sessao, autor_id=usuario.id, motivo="Solicitação recebida")
        sol = Solicitacao(
            protocolo=protocolo,
            solicitante_id=usuario.solicitante_id,
            categoria=str(srv["id"]),
            servico_codigo=servico_codigo,
            situacao=SituacaoSolicitacao.RECEBIDA.value,
            canal_origem="web",
            texto_solicitacao=payload.description.strip(),
            chave_idempotencia=chave_idemp,
            versao_atual=1,
            finalidade=payload.purpose,
            estudante=(payload.student or "").strip() or usuario.nome,
            vinculo=(payload.relationship or "").strip() or "Próprio estudante",
            dados_formulario=campos_limpos,
        )
        sessao.add(sol)
        sessao.flush()
        if not trigger_historico_ativo(sessao):
            sessao.add(
                HistoricoEstado(
                    solicitacao_id=sol.id,
                    situacao_anterior=None,
                    situacao_nova=SituacaoSolicitacao.RECEBIDA.value,
                    motivo="Solicitação recebida",
                    autor_id=usuario.id,
                )
            )
            sessao.flush()
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=sol.protocolo,
                etapa="criar_solicitacao",
                status=StatusEtapa.CONCLUIDA,
                autor_id=usuario.id,
                detalhes={"categoria": sol.categoria, "finalidade": sol.finalidade},
            )
        )
        return _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    @app.get("/api/solicitacoes/{solicitacao_id}")
    def consultar_solicitacao(
        solicitacao_id: int,
        usuario: Usuario = Depends(exigir_usuario),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        _autorizar_solicitacao(usuario, sol)
        return _serializar_solicitacao(sol, usuario)

    @app.post("/api/solicitacoes/{solicitacao_id}/anexos", status_code=201)
    async def enviar_anexos(
        solicitacao_id: int,
        files: list[UploadFile] = File(...),
        usuario: Usuario = Depends(exigir_perfis({PerfilUsuario.CIDADAO.value, PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        _autorizar_solicitacao(usuario, sol, escrita_cidadao=True)
        if not files or len(sol.anexos) + len(files) > MAX_ATTACHMENTS:
            raise APIError(422, f"Cada pedido aceita no máximo {MAX_ATTACHMENTS} anexos.")

        processador = ProcessadorSolicitacaoDados(sessao, storage_ativo, config=cfg_dados)
        enviados = 0
        for arquivo in files:
            conteudo = await arquivo.read()
            nome = Path((arquivo.filename or "anexo.bin").replace("\\", "/")).name[:180]
            try:
                _, novo = processador.registrar_anexo_idempotente(
                    sol, nome, conteudo, tipo_mime=arquivo.content_type
                )
                if novo:
                    enviados += 1
            except ErroValidacaoEntrada as exc:
                raise APIError(422, str(exc)) from exc

        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=sol.protocolo,
                etapa="receber_anexos",
                status=StatusEtapa.CONCLUIDA,
                autor_id=usuario.id,
                detalhes={"anexos_novos": enviados, "total_anexos": len(sol.anexos)},
            )
        )
        return _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    @app.get("/api/solicitacoes/{solicitacao_id}/anexos/{anexo_id}")
    def baixar_anexo(
        solicitacao_id: int,
        anexo_id: int,
        usuario: Usuario = Depends(exigir_usuario),
        sessao: Session = Depends(obter_sessao),
    ) -> Response:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        _autorizar_solicitacao(usuario, sol)
        anexo = next((a for a in sol.anexos if a.id == anexo_id), None)
        if anexo is None:
            raise APIError(404, "Anexo não encontrado.")
        _, _, resto = anexo.caminho_arquivo.partition("://")
        bucket, _, chave = resto.partition("/")
        try:
            conteudo = storage_ativo.ler_bytes(bucket, chave)
        except Exception as exc:
            raise APIError(404, "Arquivo original não encontrado no armazenamento.") from exc
        return Response(
            content=conteudo,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(anexo.nome_original, safe='')}"
            },
        )

    def _executar_processamento(sessao: Session, sol: Solicitacao, autor_id: str,
                               *, versao_retomada: int | None = None) -> ExecucaoAgente:
        # O bloqueio também serializa a criação da execução idempotente no PostgreSQL.
        sessao.scalar(select(Solicitacao).where(Solicitacao.id == sol.id).with_for_update())
        sessao.refresh(sol, attribute_names=["situacao", "versao_atual"])
        versao = sol.versao_atual
        if sol.situacao in {"aguardando_complementacao", "em_correcao", "reprovada", "respondida"}:
            versao += 1
        if versao_retomada is not None:
            if (versao_retomada not in {sol.versao_atual, sol.versao_atual + 1}
                    or sol.situacao in {"aprovada", "respondida"}):
                raise APIError(409, "A solicitação foi atualizada; recarregue antes de retomar.")
            versao = versao_retomada
        coordenador = CoordenadorProcessamento(
            sessao, sol, autor_id=autor_id, tarefa="atendimento_individual", versao=versao,
        )
        if coordenador.execucao.estado == "erro":
            # Uma fonte pode ter sido revogada durante a interrupção. Reutilizar
            # a extração é seguro; as evidências institucionais devem ser atuais.
            checkpoint = dict(coordenador.execucao.checkpoint)
            resultados = checkpoint.get("resultados", {})
            coordenador.execucao.checkpoint = {
                **checkpoint,
                "resultados": {nome: valor for nome, valor in resultados.items()
                               if nome == "extrair_validar"},
            }

        def carregar_dicionario():
            return sessao.scalar(select(DicionarioRespostaTabela).where(
                DicionarioRespostaTabela.solicitacao_id == sol.id,
                DicionarioRespostaTabela.versao == versao,
            ))

        def extrair(_resultados):
            if sol.finalidade == "Conferência de documentos" and not sol.anexos:
                desc = "Envie os documentos para conferência documental."
                if not sessao.scalar(select(Pendencia.id).where(
                    Pendencia.solicitacao_id == sol.id, Pendencia.descricao == desc,
                    Pendencia.resolvida_em.is_(None),
                )):
                    sessao.add(Pendencia(solicitacao_id=sol.id, descricao=desc, campo="anexos"))
                mudar_estado(sessao, sol, SituacaoSolicitacao.EM_PROCESSAMENTO,
                             motivo="Verificação inicial de anexos", autor_id=autor_id)
                mudar_estado(sessao, sol, SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
                             motivo="Conferência documental sem anexos enviados", autor_id=autor_id)
                return {"sem_anexos": True}
            dicionario = ProcessadorSolicitacaoDados(sessao, storage_ativo, config=cfg_dados).processar_solicitacao(
                sol, usar_openai_estruturacao=cfg.agente_ativo,
                autor_id=autor_id,
                minuta_padrao="A equipe deverá conferir os dados e as evidências antes de responder.",
                resultado_proposto="Encaminhar orientação para revisão humana",
            )
            return {"dicionario": dicionario is not None}

        def recuperar(resultados):
            if not resultados["extrair_validar"].get("dicionario"):
                return ConsultaDocumental(estado="ausente").model_dump()
            consulta = mascarar_pii(
                f"{sol.categoria} {sol.finalidade or ''} {(sol.texto_solicitacao or '')[:1000]}"
            ).texto_mascarado
            inicio = time.monotonic()
            try:
                resposta = ConsultaDocumental.model_validate(
                    app.state.recuperador_documental.buscar(consulta, servico=sol.categoria)
                )
            except Exception:
                resposta = ConsultaDocumental(estado="indisponivel")
            # Conteúdo de candidatas/conflitos nunca passa para a redação ou checkpoint.
            if resposta.estado != "evidencia":
                resposta.evidencias = []
            sessao.add(EventoAuditoria(
                execucao_id=coordenador.execucao.id, protocolo=sol.protocolo,
                etapa="recuperacao_individual", ferramenta="recuperador_documental",
                status="concluida" if resposta.estado == "evidencia" else "falha",
                fontes=[f.id for f in resposta.evidencias], autor_id=autor_id,
                duracao_ms=int((time.monotonic() - inicio) * 1000),
                detalhes={"estado_recuperacao": resposta.estado},
            ))
            return resposta.model_dump()

        def redigir(resultados):
            registro = carregar_dicionario()
            if registro is None:
                return {"sem_dicionario": True}
            dicionario = DicionarioResposta.model_validate(registro.dados_json)
            consulta = ConsultaDocumental.model_validate(resultados["recuperar_fontes"])
            chave = cfg_dados.openai_api_key.get_secret_value().strip() if cfg_dados.openai_api_key else ""
            provedor = app.state.provedor_minuta_individual
            if provedor is None and cfg.agente_ativo and chave:
                provedor = ProvedorOpenAIRedacao(chave=chave, modelo=cfg.agente_modelo, timeout=cfg.agente_timeout)
            inicio = time.monotonic()
            resultado, minuta, referencias = redigir_minuta(dicionario, consulta, provedor=provedor)
            conteudo = dicionario.model_dump(mode="json")
            conteudo["resultado_proposto"] = resultado
            primeiro_nome = (sol.solicitante.nome or "Cidadão").split()[0]
            conteudo["minuta_resposta"] = f"Olá, {primeiro_nome}.\n\n{minuta}\n\nProtocolo: {sol.protocolo}."
            conteudo["fontes"] = [f for f in conteudo["fontes"] if f.get("origem") != "rag"]
            conteudo["fontes"].extend(
                {"origem": "rag", "id": f.id, "titulo": f.title, "url": f.url}
                for f in consulta.evidencias if f.id in referencias
            )
            registro.dados_json = DicionarioResposta.model_validate(conteudo).model_dump(mode="json")
            usou_ia = provedor is not None and bool(referencias)
            sessao.add(EventoAuditoria(
                execucao_id=coordenador.execucao.id, protocolo=sol.protocolo,
                etapa="minuta_individual", ferramenta="redigir_minuta", status="concluida",
                modelo=cfg.agente_modelo if usou_ia else None,
                versao_prompt=VERSAO_PROMPT_INDIVIDUAL, fontes=referencias, autor_id=autor_id,
                duracao_ms=int((time.monotonic() - inicio) * 1000),
                detalhes={"origem": "ia" if usou_ia else "deterministica", "versao": versao},
            ))
            return {"referencias": referencias, "versao": versao}

        def encaminhar(_resultados):
            return {"situacao": sol.situacao, "publicada": False}

        execucao = coordenador.executar([
            FerramentaProcessamento("extrair_validar", extrair),
            FerramentaProcessamento("recuperar_fontes", recuperar),
            FerramentaProcessamento("gerar_minuta", redigir, cfg.agente_modelo, VERSAO_PROMPT_INDIVIDUAL),
            FerramentaProcessamento("encaminhar_revisao", encaminhar),
        ])
        if execucao.erro and "extrair_validar" not in execucao.checkpoint.get("resultados", {}):
            if sol.situacao != SituacaoSolicitacao.ERRO_PROCESSAMENTO.value:
                if sol.situacao != SituacaoSolicitacao.EM_PROCESSAMENTO.value:
                    mudar_estado(sessao, sol, SituacaoSolicitacao.EM_PROCESSAMENTO,
                                 motivo="Processamento interrompido", autor_id=autor_id)
                mudar_estado(sessao, sol, SituacaoSolicitacao.ERRO_PROCESSAMENTO,
                             motivo="Falha de processamento; revisão ou retomada necessária", autor_id=autor_id)
        return execucao

    def _falha_processamento(execucao: ExecucaoAgente):
        if execucao.erro:
            return JSONResponse(status_code=503, content={
                "error": "Não foi possível concluir o processamento. Tente novamente ou solicite revisão à equipe.",
                "retryable": execucao.estado == "erro" and execucao.tentativa < execucao.max_tentativas,
            })
        return None

    @app.post("/api/solicitacoes/{solicitacao_id}/retomar", response_model=None)
    def retomar_processamento(
        solicitacao_id: int,
        usuario: Usuario = Depends(exigir_usuario),
        sessao: Session = Depends(obter_sessao),
    ):
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        _autorizar_solicitacao(usuario, sol)
        execucao = sessao.scalar(select(ExecucaoAgente).where(
            ExecucaoAgente.solicitacao_id == sol.id,
            ExecucaoAgente.estado == "erro",
        ).order_by(ExecucaoAgente.id.desc()))
        if (execucao is None
                or execucao.checkpoint.get("versao") not in {sol.versao_atual, sol.versao_atual + 1}
                or sol.situacao in {"aprovada", "respondida"}):
            raise APIError(409, "Não há processamento interrompido para retomar.")
        execucao = _executar_processamento(sessao, sol, usuario.id,
                                          versao_retomada=execucao.checkpoint["versao"])
        return _falha_processamento(execucao) or _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    @app.post("/api/solicitacoes/{solicitacao_id}/envio")
    def concluir_envio(
        solicitacao_id: int,
        usuario: Usuario = Depends(exigir_perfis({PerfilUsuario.CIDADAO.value, PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        _autorizar_solicitacao(usuario, sol, escrita_cidadao=True)
        try:
            execucao = _executar_processamento(sessao, sol, usuario.id)
        except ErroTransicaoInvalida as exc:
            raise APIError(409, str(exc)) from exc
        if falha := _falha_processamento(execucao):
            return falha
        return _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    @app.post("/api/solicitacoes/{solicitacao_id}/complementacoes")
    def complementar_solicitacao(
        solicitacao_id: int,
        payload: ComplementacaoPayload,
        usuario: Usuario = Depends(exigir_perfis({PerfilUsuario.CIDADAO.value, PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        _autorizar_solicitacao(usuario, sol, escrita_cidadao=True)
        texto_comp = payload.text.strip()
        if not texto_comp:
            raise APIError(422, "Descreva a informação complementar.")
        if sol.situacao == SituacaoSolicitacao.ERRO_PROCESSAMENTO.value:
            # Dados novos abrem uma versão e um orçamento próprios, sem reutilizar
            # o checkpoint da entrada que falhou ou esgotou suas tentativas.
            sol.versao_atual += 1
        sessao.add(
            Complementacao(
                solicitacao_id=sol.id,
                autor_id=usuario.id,
                texto=texto_comp,
            )
        )
        sol.texto_solicitacao = (sol.texto_solicitacao or "") + "\n\nComplementação: " + texto_comp
        agora = datetime.now(UTC)
        for pend in sol.pendencias:
            if pend.resolvida_em is None:
                pend.resolvida_em = agora
                pend.resolvida_por = usuario.id
                pend.resolucao = texto_comp
        sessao.flush()
        try:
            execucao = _executar_processamento(sessao, sol, usuario.id)
        except ErroTransicaoInvalida as exc:
            raise APIError(409, str(exc)) from exc
        if falha := _falha_processamento(execucao):
            return falha
        return _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    @app.post("/api/solicitacoes/{solicitacao_id}/avaliacao")
    def avaliar_solicitacao(
        solicitacao_id: int,
        payload: AvaliacaoPayload,
        usuario: Usuario = Depends(exigir_perfis({PerfilUsuario.CIDADAO.value, PerfilUsuario.ADMIN.value})),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        _autorizar_solicitacao(usuario, sol)
        if sol.situacao != SituacaoSolicitacao.RESPONDIDA.value:
            raise APIError(422, "Avalie apenas atendimentos já respondidos.")
        sol.avaliacao = payload.rating
        sessao.flush()
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=sol.protocolo,
                etapa="avaliar_atendimento",
                status=StatusEtapa.CONCLUIDA,
                autor_id=usuario.id,
                detalhes={"nota": payload.rating},
            )
        )
        return _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    # --- Revisão humana e entrega (RF09 + RF10) ---

    @app.get("/api/revisoes")
    def listar_fila_revisao(
        usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
        resumo: bool = False,
    ) -> dict[str, Any]:
        if resumo:
            return {"items": _listar_resumos_solicitacoes(sessao, usuario, revisao=True)}
        registros = list(
            sessao.scalars(
                select(Solicitacao)
                .options(
                    selectinload(Solicitacao.solicitante),
            selectinload(Solicitacao.execucoes),
                    selectinload(Solicitacao.anexos).selectinload(Anexo.extracoes),
                    selectinload(Solicitacao.dicionarios),
                    selectinload(Solicitacao.revisoes).selectinload(RevisaoHumana.entrega),
                    selectinload(Solicitacao.historico_estados),
                    selectinload(Solicitacao.pendencias),
                )
                .where(
                    Solicitacao.situacao.in_(
                        [
                            SituacaoSolicitacao.AGUARDANDO_REVISAO.value,
                            SituacaoSolicitacao.EM_CORRECAO.value,
                            SituacaoSolicitacao.REPROVADA.value,
                            SituacaoSolicitacao.ERRO_PROCESSAMENTO.value,
                        ]
                    )
                )
                .order_by(Solicitacao.criado_em.asc())
            ).all()
        )
        return {"items": [_serializar_solicitacao(r, usuario) for r in registros]}

    @app.post("/api/solicitacoes/{solicitacao_id}/revisoes")
    def revisar_solicitacao(
        solicitacao_id: int,
        payload: RevisaoSolicitacaoPayload,
        usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        if payload.version != sol.versao_atual:
            raise APIError(409, "Este item foi atualizado. Recarregue os dados antes de decidir.")
        if sol.situacao != SituacaoSolicitacao.AGUARDANDO_REVISAO.value:
            raise APIError(409, "A solicitação precisa estar aguardando revisão.")
        if payload.decision not in {"aprovar", "corrigir", "reprovar", "complementar"}:
            raise APIError(422, "Selecione uma decisão válida.")
        justificativa = payload.reason.strip()
        minuta = payload.text.strip()
        if payload.decision == "aprovar" and not minuta:
            raise APIError(422, "Preencha a resposta antes de aprovar.")

        dic_row = next((d for d in sol.dicionarios if d.versao == sol.versao_atual), None)
        if dic_row is None:
            raise APIError(409, "Dicionário da versão atual não encontrado.")

        agora = datetime.now(UTC)
        mapa_decisao = {
            "aprovar": DecisaoRevisao.APROVADA,
            "reprovar": DecisaoRevisao.REPROVADA,
            "corrigir": DecisaoRevisao.CORRECAO,
            "complementar": DecisaoRevisao.CORRECAO,
        }
        decisao_enum = mapa_decisao[payload.decision]
        nova_situacao = {
            "aprovar": SituacaoSolicitacao.APROVADA,
            "reprovar": SituacaoSolicitacao.REPROVADA,
            "corrigir": SituacaoSolicitacao.EM_CORRECAO,
            "complementar": SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
        }[payload.decision]

        if payload.decision == "aprovar":
            for pend in sol.pendencias:
                if pend.resolvida_em is None:
                    pend.resolvida_em = agora
                    pend.resolvida_por = usuario.id
                    pend.resolucao = justificativa
            sessao.flush()

        dic_atual = DicionarioResposta.model_validate(dic_row.dados_json)
        conteudo = dic_atual.model_dump()
        if minuta:
            conteudo["minuta_resposta"] = minuta
            conteudo["resposta_publica"] = minuta
        conteudo["situacao"] = nova_situacao
        conteudo["revisao"] = DadosRevisao(
            decisao=decisao_enum,
            revisor_id=usuario.id,
            revisor_nome=usuario.nome,
            data_revisao=agora,
            justificativa=justificativa,
            versao_revisada=sol.versao_atual,
        ).model_dump()
        if payload.decision == "aprovar":
            conteudo["pendencias"] = []
        elif payload.decision == "complementar":
            conteudo["pendencias"] = [justificativa]

        dic_validado = DicionarioResposta.model_validate(conteudo)
        dic_row.situacao = nova_situacao.value
        dic_row.dados_json = dic_validado.model_dump(mode="json")
        sessao.flush()

        revisao = RevisaoHumana(
            solicitacao_id=sol.id,
            dicionario_id=dic_row.id,
            decisao=decisao_enum.value,
            revisor_id=usuario.id,
            revisor_nome=usuario.nome,
            justificativa=justificativa,
            versao_revisada=sol.versao_atual,
            criado_em=agora,
        )
        sessao.add(revisao)
        sessao.flush()

        if db_engine.dialect.name != "postgresql":
            dic_row.publicavel = dic_validado.pode_publicar()
            sessao.flush()
        else:
            sessao.refresh(dic_row)

        if payload.decision == "complementar":
            sessao.add(Pendencia(solicitacao_id=sol.id, descricao=justificativa))
            sessao.flush()

        mudar_estado(sessao, sol, nova_situacao, motivo=justificativa, autor_id=usuario.id)

        if payload.decision == "aprovar":
            entrega = EntregaResposta(
                revisao_id=revisao.id,
                canal="portal",
                resposta_publica=minuta,
                entregue_em=datetime.now(UTC),
                chave_idempotencia=f"portal:{sol.protocolo}:v{sol.versao_atual}:{revisao.id}",
            )
            sessao.add(entrega)
            sessao.flush()
            mudar_estado(
                sessao,
                sol,
                SituacaoSolicitacao.RESPONDIDA,
                motivo="Resposta disponibilizada ao solicitante",
                autor_id=usuario.id,
            )

        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=sol.protocolo,
                etapa=f"revisao_{payload.decision}",
                status=StatusEtapa.CONCLUIDA,
                autor_id=usuario.id,
                decisao_humana=decisao_enum.value,
                detalhes={"versao_revisada": sol.versao_atual},
            )
        )
        return _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    @app.post("/api/solicitacoes/{solicitacao_id}/correcoes")
    def reabrir_revisao(
        solicitacao_id: int,
        payload: ReabrirSolicitacaoPayload,
        usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        sol = _carregar_solicitacao(sessao, solicitacao_id)
        if payload.version != sol.versao_atual:
            raise APIError(409, "Este item foi atualizado. Recarregue os dados antes de reabrir.")
        if sol.situacao not in {
            SituacaoSolicitacao.RESPONDIDA.value,
            SituacaoSolicitacao.EM_CORRECAO.value,
            SituacaoSolicitacao.REPROVADA.value,
            SituacaoSolicitacao.ERRO_PROCESSAMENTO.value,
        }:
            raise APIError(409, "Este pedido não pode ser reaberto no estado atual.")
        try:
            execucao = _executar_processamento(sessao, sol, usuario.id)
        except ErroTransicaoInvalida as exc:
            raise APIError(409, str(exc)) from exc
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=sol.protocolo,
                etapa="reabrir_revisao",
                status=StatusEtapa.FALHA if execucao.erro else StatusEtapa.CONCLUIDA,
                autor_id=usuario.id,
                detalhes={"motivo": payload.reason.strip(), "versao": sol.versao_atual},
            )
        )
        if falha := _falha_processamento(execucao):
            return falha
        return _serializar_solicitacao(_carregar_solicitacao(sessao, sol.id), usuario)

    # --- Chat (RF06 — persistido em conversas e mensagens_chat) ---

    @app.post("/api/chat/mensagens")
    def enviar_mensagem_chat(
        payload: ChatMensagemPayload,
        usuario: Usuario = Depends(exigir_usuario),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        mensagem = payload.message.strip()
        if not mensagem:
            raise APIError(422, "Digite uma pergunta.")

        if usuario.solicitante_id is None:
            solicitante = Solicitante(
                nome=usuario.nome,
                identificador_externo=usuario.id,
                email=usuario.email,
                telefone=usuario.telefone,
                perfil=usuario.perfil,
            )
            sessao.add(solicitante)
            sessao.flush()
            usuario.solicitante_id = solicitante.id
            sessao.flush()

        conversa = sessao.scalar(
            select(Conversa)
            .where(Conversa.solicitante_id == usuario.solicitante_id, Conversa.encerrado_em.is_(None))
            .order_by(Conversa.id.desc())
        )
        if conversa is None:
            conversa = Conversa(solicitante_id=usuario.solicitante_id)
            sessao.add(conversa)
            sessao.flush()

        sessao.add(MensagemChat(conversa_id=conversa.id, papel="usuario", conteudo=mensagem))

        resposta_texto = ""
        fontes: list[dict[str, Any]] = []
        extra: dict[str, Any] = {}

        protocolo_match = re.search(r"SEDUC-\d{4}-[\w-]+", mensagem, re.IGNORECASE)
        if protocolo_match:
            proto = protocolo_match[0].upper()
            sol = sessao.scalar(select(Solicitacao).where(Solicitacao.protocolo == proto))
            autorizado = sol is not None and (
                usuario.perfil in PERFIS_GESTAO or sol.solicitante_id == usuario.solicitante_id
            )
            if not autorizado or sol is None:
                resposta_texto = (
                    "Não encontrei esse protocolo entre os atendimentos autorizados para sua conta. "
                    "Confira o número na área de solicitações."
                )
            else:
                resposta_texto = f"O atendimento {sol.protocolo} está na situação: {STATUS.get(sol.situacao, sol.situacao)}."
                if sol.situacao == SituacaoSolicitacao.RESPONDIDA.value:
                    resposta_texto += " A resposta aprovada já está disponível nos detalhes do pedido."
                extra["request_id"] = str(sol.id)
        else:
            ferramentas = criar_ferramentas(sessao, usuario, calcular_indicadores=_calcular_indicadores,
                recuperador=app.state.recuperador_documental)
            historico = list(reversed(sessao.scalars(select(MensagemChat)
                .where(MensagemChat.conversa_id == conversa.id)
                .order_by(MensagemChat.id.desc()).limit(8)).all()))
            inicio = time.monotonic()
            modelo = cfg.agente_modelo
            try:
                if not cfg.agente_ativo:
                    raise AgenteIndisponivel("Orientações por IA estão temporariamente indisponíveis. Você pode consultar um protocolo ou abrir uma solicitação.")
                if app.state.agente_factory:
                    coordenador = app.state.agente_factory(ferramentas)
                else:
                    chave = cfg_dados.openai_api_key.get_secret_value() if cfg_dados.openai_api_key else ""
                    coordenador = CoordenadorAgno(ferramentas, modelo=modelo, chave=chave,
                        limite_ferramentas=cfg.agente_limite_ferramentas, timeout=cfg.agente_timeout)
                resultado = ResultadoAgente.model_validate(coordenador.responder(mascarar_pii(mensagem).texto_mascarado, [
                    {"papel": item.papel, "conteudo": mascarar_pii(item.conteudo[:2000]).texto_mascarado,
                     "assunto": "vagas" if any(f.get("id") == "WEB_SED07_01" for f in item.fontes or []) else ""}
                    for item in historico]))
                resposta_texto, fontes = resultado.texto, resultado.fontes
                extra = {"mode": "agno" if resultado.modelo else "orientacao",
                         "escalated": resultado.revisao_necessaria}
                modelo = resultado.modelo
                status_execucao, erro_execucao = "concluida", None
                ferramentas_executadas = resultado.ferramentas
            except AgenteIndisponivel as error:
                resposta_texto = str(error)
                status_execucao, erro_execucao = "falha", "agente_indisponivel"
                ferramentas_executadas = []
                extra = {"mode": "indisponivel", "escalated": True}
            sessao.add(EventoAuditoria(protocolo=f"chat:{conversa.id}", etapa="agente_chat",
                status=status_execucao, ferramenta="orientacao_chat" if extra.get("mode") == "orientacao" else "agno",
                modelo=modelo, versao_prompt=VERSAO_PROMPT,
                duracao_ms=int((time.monotonic()-inicio)*1000), autor_id=usuario.id,
                fontes=[fonte["id"] for fonte in fontes], erro=erro_execucao,
                detalhes={"conversa_id": conversa.id, "ferramentas": ferramentas_executadas}))

        sessao.add(
            MensagemChat(
                conversa_id=conversa.id,
                papel="assistente",
                conteudo=resposta_texto,
                fontes=fontes,
                modelo=modelo if extra.get("mode") == "agno" else None,
                versao_prompt=VERSAO_PROMPT if extra.get("mode") in {"agno", "orientacao"} else None,
            )
        )
        sessao.flush()
        if extra.get("mode") == "indisponivel":
            return JSONResponse(status_code=503, content={"error": resposta_texto, **extra})
        return {"text": resposta_texto, "sources": fontes, **extra}

    # --- Dashboard (RF07) e Relatórios Gerenciais (RF08 + RF09) ---

    @app.get("/api/indicadores")
    def consultar_indicadores(
        inicio: str = Query(default=""),
        fim: str = Query(default=""),
        categoria: str = Query(default=""),
        situacao: str = Query(default=""),
        _usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        return _calcular_indicadores(
            sessao, inicio=inicio, fim=fim, categoria=categoria, situacao=situacao
        )

    @app.get("/api/relatorios")
    def listar_relatorios(
        _usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        todos = list(
            sessao.scalars(
                select(RelatorioGerencial)
                .options(selectinload(RelatorioGerencial.revisao))
                .order_by(RelatorioGerencial.criado_em.desc(), RelatorioGerencial.versao.desc())
            ).all()
        )
        vistos: set[str] = set()
        itens = []
        for rel in todos:
            if rel.identificador in vistos:
                continue
            vistos.add(rel.identificador)
            itens.append(_serializar_relatorio(rel, sessao))
        return {"items": itens}

    @app.post("/api/relatorios", status_code=201)
    def gerar_relatorio(
        payload: GerarRelatorioPayload,
        usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        filtros = {
            k: str(v)
            for k, v in payload.filters.items()
            if k in {"inicio", "fim", "categoria", "situacao"} and v
        }
        snapshot = _calcular_indicadores(
            sessao,
            inicio=filtros.get("inicio", ""),
            fim=filtros.get("fim", ""),
            categoria=filtros.get("categoria", ""),
            situacao=filtros.get("situacao", ""),
        )
        # Datas abertas abrangem exatamente os dados consultados, inclusive quando
        # o painel solicita todo o histórico. O snapshot registra o mesmo período.
        dias = [item["label"] for item in snapshot["volume"]]
        hoje = datetime.now(TZ).date().isoformat()
        filtros.setdefault("inicio", min(dias) if dias else filtros.get("fim", hoje))
        filtros.setdefault("fim", max([hoje, filtros["inicio"], *dias]))
        snapshot = _calcular_indicadores(
            sessao, inicio=filtros["inicio"], fim=filtros["fim"],
            categoria=filtros.get("categoria", ""), situacao=filtros.get("situacao", ""),
        )
        p_inicio = datetime.combine(
            datetime.strptime(filtros["inicio"], "%Y-%m-%d").date(), dt_time.min, tzinfo=TZ,
        ).astimezone(UTC)
        p_fim = datetime.combine(
            datetime.strptime(filtros["fim"], "%Y-%m-%d").date(), dt_time.max, tzinfo=TZ,
        ).astimezone(UTC)

        chave_openai = (
            app.state.config_dados.openai_api_key.get_secret_value()
            if cfg.agente_ativo and app.state.config_dados.openai_api_key is not None
            else ""
        )
        resultado_minuta = gerar_minuta_portal_rf08(
            snapshot,
            periodo_inicio=p_inicio,
            periodo_fim=p_fim,
            filtros=filtros,
            modelo=cfg.agente_modelo,
            openai_api_key=chave_openai,
            timeout=cfg.agente_timeout,
            provedor_minuta=app.state.provedor_minuta,
        )
        identificador = f"REL-{datetime.now(TZ).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
        rel = RelatorioGerencial(
            identificador=identificador,
            versao=1,
            periodo_inicio=p_inicio,
            periodo_fim=p_fim,
            filtros=filtros,
            versao_dados=str(snapshot["data_version"]),
            indicadores=snapshot,
            fontes=[],
            minuta=resultado_minuta.minuta.texto,
            modelo=resultado_minuta.modelo,
            versao_prompt=resultado_minuta.versao_prompt,
            criado_por=usuario.id,
        )
        sessao.add(rel)
        sessao.flush()
        detalhes_auditoria: dict[str, Any] = {
            "versao": 1,
            "filtros": filtros,
            "rf08_origem": resultado_minuta.origem,
            "revisao_necessaria": resultado_minuta.minuta.revisao_necessaria,
            "limitacoes": list(resultado_minuta.minuta.limitacoes),
        }
        if resultado_minuta.fallback_motivo:
            detalhes_auditoria["fallback_motivo"] = resultado_minuta.fallback_motivo
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=f"relatorio:{identificador}",
                etapa="gerar_relatorio",
                status=StatusEtapa.CONCLUIDA,
                modelo=resultado_minuta.modelo,
                versao_prompt=resultado_minuta.versao_prompt,
                autor_id=usuario.id,
                detalhes=detalhes_auditoria,
            )
        )
        return _serializar_relatorio(rel, sessao)

    @app.get("/api/relatorios/{identificador}")
    def consultar_relatorio(
        identificador: str,
        _usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        rel = sessao.scalar(
            select(RelatorioGerencial)
            .where(RelatorioGerencial.identificador == identificador)
            .order_by(RelatorioGerencial.versao.desc())
        )
        if rel is None:
            raise APIError(404, "Relatório não encontrado.")
        return _serializar_relatorio(rel, sessao)

    @app.post("/api/relatorios/{identificador}/revisoes")
    def revisar_relatorio(
        identificador: str,
        payload: RevisarRelatorioPayload,
        usuario: Usuario = Depends(exigir_perfis(PERFIS_GESTAO)),
        sessao: Session = Depends(obter_sessao),
    ) -> dict[str, Any]:
        if payload.decision not in {"aprovar", "corrigir", "reprovar"}:
            raise APIError(422, "Selecione uma decisão válida.")
        atual = sessao.scalar(
            select(RelatorioGerencial)
            .options(selectinload(RelatorioGerencial.revisao))
            .where(RelatorioGerencial.identificador == identificador)
            .order_by(RelatorioGerencial.versao.desc())
        )
        if atual is None:
            raise APIError(404, "Relatório não encontrado.")
        if payload.version != atual.versao:
            raise APIError(409, "Este relatório foi atualizado. Recarregue antes de decidir.")

        alvo = atual
        if atual.revisao is not None:
            # Relatório revisado é imutável (tg_proteger_relatorio); cria nova versão.
            alvo = RelatorioGerencial(
                identificador=atual.identificador,
                versao=atual.versao + 1,
                periodo_inicio=atual.periodo_inicio,
                periodo_fim=atual.periodo_fim,
                filtros=dict(atual.filtros),
                versao_dados=atual.versao_dados,
                indicadores=dict(atual.indicadores),
                fontes=list(atual.fontes),
                minuta=payload.text.strip(),
                criado_por=usuario.id,
            )
            sessao.add(alvo)
            sessao.flush()

        mapa_decisao = {"aprovar": "aprovada", "corrigir": "correcao", "reprovar": "reprovada"}
        rev = RevisaoRelatorio(
            relatorio_id=alvo.id,
            decisao=mapa_decisao[payload.decision],
            revisor_id=usuario.id,
            justificativa=payload.reason.strip(),
            texto_revisado=payload.text.strip(),
        )
        sessao.add(rev)
        sessao.flush()
        RepositorioAuditoria(sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=f"relatorio:{identificador}",
                etapa="revisar_relatorio",
                status=StatusEtapa.CONCLUIDA,
                autor_id=usuario.id,
                decisao_humana=rev.decisao,
                detalhes={"versao": alvo.versao},
            )
        )
        return _serializar_relatorio(alvo, sessao)

    # --- Frontend estático ---

    if (FRONTEND_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")

    @app.get("/")
    @app.get("/index.html")
    def pagina_inicial() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    return app


app = criar_app()
