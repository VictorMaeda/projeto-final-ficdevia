"""Persistência SQL do portal sobre as tabelas operacionais compartilhadas.

O contrato snapshot/transaction mantém a API atual. Somente registros alterados
são gravados; pedidos, anexos, dicionários, revisões e histórico têm linhas próprias.
"""

from collections import defaultdict
from contextlib import contextmanager
from copy import deepcopy
from datetime import UTC, datetime
import hashlib
import json
import mimetypes
from pathlib import Path
import re
import shutil
import threading
import uuid

from sqlalchemy import func, select, text

from backend.banco.conexao import criar_engine_banco, criar_fabrica_sessao
from backend.banco.migracoes import migrar_nomes_tabelas, unificar_perfis_servidor
from backend.banco.modelos import (
    Anexo, DicionarioRespostaTabela, EventoAuditoria, HistoricoEstado,
    RevisaoHumana, Solicitacao, Solicitante,
)
from backend.banco.modelos_portal import (
    DadosAnexo, RegistroAuditoriaPortal, ControleProtocolos, DadosHistorico, Relatorio,
    DadosRevisaoPortal, DadosSolicitacao,
)
from backend.banco.repositorios import RepositorioDicionario, RepositorioSolicitante
from backend.configuracao import carregar_configuracao
from backend.domain import STATUS, TZ, USERS, seed_data
from backend.esquemas.dicionario_resposta import DicionarioResposta
from backend.esquemas.solicitacao import NovoSolicitante
from backend.integracao_dados import dicionario_da_solicitacao


TABLES = [model.__table__ for model in (
    Solicitante, Solicitacao, Anexo, DicionarioRespostaTabela, RevisaoHumana,
    HistoricoEstado, EventoAuditoria, ControleProtocolos, DadosSolicitacao, DadosAnexo,
    DadosHistorico, DadosRevisaoPortal, RegistroAuditoriaPortal, Relatorio,
)]


def _dt(value):
    return datetime.fromisoformat(value).astimezone(UTC)


def _iso(value):
    return value.replace(tzinfo=UTC).astimezone(TZ).isoformat() if value.tzinfo is None else value.astimezone(TZ).isoformat()


def _empty():
    return {"schema_version": 1, "requests": [], "reports": [], "audit": [], "next_protocol": 1}


class SQLRepository:
    def __init__(self, directory, database_url=None, *, seed_demo=True, import_json=True):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.uploads = self.directory / "uploads"
        self.uploads.mkdir(exist_ok=True)
        self.lock = threading.RLock()
        config = carregar_configuracao()
        self.database_url = database_url or (
            config.url_banco if "url_banco" in config.model_fields_set
            else f"sqlite:///{self.directory / 'portal.sqlite3'}"
        )
        self.engine = criar_engine_banco(self.database_url)
        if self.engine.dialect.name not in {"sqlite", "postgresql"}:
            self.engine.dispose()
            raise ValueError("O portal suporta PostgreSQL e SQLite.")
        self.factory = criar_fabrica_sessao(self.engine)
        try:
            migrar_nomes_tabelas(self.engine)
            # Cria apenas as tabelas operacionais/web, sem tocar nos schemas de ingestão.
            Solicitacao.metadata.create_all(self.engine, tables=TABLES)
            unificar_perfis_servidor(self.engine)
            self._initialize(seed_demo, import_json)
        except Exception:
            self.close()
            raise

    @contextmanager
    def _session(self, *, write=False):
        with self.lock, self.factory.begin() as session:
            if self.engine.dialect.name == "sqlite":
                # Inicia uma transação real também para SELECTs no driver SQLite.
                session.connection().exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
            yield session

    def _state(self, session, *, write=False):
        query = select(ControleProtocolos).where(ControleProtocolos.id == 1)
        if self.engine.dialect.name == "postgresql":
            # O contador também serializa gravações vindas de outras instâncias.
            query = query.with_for_update(read=not write)
        return session.scalar(query)

    def _initialize(self, seed_demo, import_json):
        with self._session(write=True) as session:
            if self._state(session, write=True) is not None:
                return
            data = _empty()
            origin = "vazio"
            legacy = self.directory / "demo.json"
            if import_json and legacy.is_file():
                data = json.loads(legacy.read_text(encoding="utf-8"))
                if data.get("schema_version") != 1:
                    raise ValueError("Versão do JSON de origem não suportada.")
                for record in data["requests"]:
                    analysis = record.get("analysis")
                    if analysis and ("versao" not in analysis or any(
                        not isinstance(check, dict) for check in analysis.get("verificacoes", [])
                    )):
                        # Formato da primeira prévia, anterior ao contrato compartilhado.
                        record["analysis"] = {**analysis, **dicionario_da_solicitacao(record).model_dump(mode="json")}
                backup = self.directory / "backups"
                backup.mkdir(exist_ok=True)
                shutil.copy2(legacy, backup / f"demo-antes-sql-{uuid.uuid4().hex}.json")
                origin = str(legacy)
            elif seed_demo and not session.scalar(select(func.count(Solicitacao.id))):
                data = seed_data()
                origin = "demonstracao"
            existing = session.scalars(select(Solicitacao.protocolo)).all()
            numbers = [int(match[1]) for protocol in existing if (match := re.fullmatch(r"SEDUC-\d{4}-(\d+)", protocol))]
            data["next_protocol"] = max(data["next_protocol"], max(numbers, default=0) + 1)
            state = ControleProtocolos(id=1, proximo_protocolo=data["next_protocol"], origem_importacao=origin)
            session.add(state)
            session.flush()
            self._write(session, _empty(), data, state)

    def check_connection(self):
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def close(self):
        self.engine.dispose()

    def snapshot(self):
        with self._session() as session:
            state = self._state(session)
            return self._read(session, state)

    @contextmanager
    def transaction(self):
        with self._session(write=True) as session:
            state = self._state(session, write=True)
            previous = self._read(session, state)
            data = deepcopy(previous)
            yield data
            self._write(session, previous, data, state)

    def _read(self, session, state):
        data = _empty()
        data["next_protocol"] = state.proximo_protocolo
        rows = session.execute(select(DadosSolicitacao, Solicitacao, Solicitante)
            .join(Solicitacao, Solicitacao.id == DadosSolicitacao.solicitacao_id)
            .join(Solicitante, Solicitante.id == Solicitacao.solicitante_id)
            .order_by(Solicitacao.id)).all()
        dictionaries = {(item.solicitacao_id, item.versao): deepcopy(item.dados_json)
            for item in session.scalars(select(DicionarioRespostaTabela).join(DadosSolicitacao,
                DadosSolicitacao.solicitacao_id == DicionarioRespostaTabela.solicitacao_id))}
        attachments, histories, reviews = defaultdict(list), defaultdict(list), defaultdict(list)
        for attachment, web in session.execute(select(Anexo, DadosAnexo).join(DadosAnexo).order_by(Anexo.id)):
            attachments[attachment.solicitacao_id].append({
                "id": web.identificador, "name": attachment.nome_original,
                "size": attachment.tamanho_bytes, "storage_name": Path(attachment.caminho_arquivo).name,
                "uploaded_at": _iso(attachment.criado_em), "status": web.status_portal,
            })
        for event, web in session.execute(select(HistoricoEstado, DadosHistorico).join(DadosHistorico).order_by(HistoricoEstado.id)):
            item = {"at": _iso(event.criado_em), "label": event.motivo, "actor": web.autor_nome}
            if web.transicao_explicita:
                item.update(situacao_anterior=event.situacao_anterior, situacao_nova=event.situacao_nova)
            histories[event.solicitacao_id].append(item)
        for review, web in session.execute(select(RevisaoHumana, DadosRevisaoPortal).join(DadosRevisaoPortal).order_by(RevisaoHumana.id)):
            item = {"decision": web.decisao_portal, "by": review.revisor_nome,
                "at": _iso(review.criado_em), "version": review.versao_revisada, "reason": review.justificativa}
            if web.texto is not None:
                item["text"] = web.texto
            if web.revisor_informado:
                item["reviewer_id"] = review.revisor_id
            reviews[review.solicitacao_id].append(item)
        for web, request, requester in rows:
            record = {
                "id": web.identificador, "protocol": request.protocolo,
                "owner_id": requester.identificador_externo, "requester_name": requester.nome,
                "service_id": request.categoria, "purpose": web.finalidade,
                "student": web.estudante, "relationship": web.vinculo,
                "description": request.texto_solicitacao, "fields": deepcopy(web.dados_formulario),
                "attachments": attachments[request.id], "status": request.situacao,
                "created_at": _iso(request.criado_em), "updated_at": _iso(request.atualizado_em),
                "version": request.versao_atual, "response": deepcopy(web.resposta_publicada),
                "analysis": dictionaries.get((request.id, web.versao_analise)),
                "pending": deepcopy(web.pendencias), "reviews": reviews[request.id],
                "history": histories[request.id], "rating": web.avaliacao, "escalated": web.encaminhada,
            }
            if web.respondida_em is not None:
                record["responded_at"] = web.respondida_em
            if web.chave_cliente is not None:
                record["client_token"] = web.chave_cliente
            data["requests"].append(record)
        for report in session.scalars(select(Relatorio).order_by(Relatorio.criado_em, Relatorio.id)):
            data["reports"].append({"id": report.id, "title": report.titulo,
                "created_at": report.criado_em, "created_by": report.criado_por,
                "version": report.versao, "status": report.situacao, "text": report.texto,
                "snapshot": deepcopy(report.indicadores), "reviews": deepcopy(report.revisoes), "mode": report.modo})
        data["audit"] = [deepcopy(event.detalhes["evento_web"]) for event in session.scalars(
            select(EventoAuditoria).join(RegistroAuditoriaPortal).order_by(EventoAuditoria.id))]
        return data

    def _write(self, session, previous, data, state):
        before = {item["id"]: item for item in previous["requests"]}
        if not set(before).issubset({item["id"] for item in data["requests"]}):
            raise ValueError("Exclusão de pedidos não é suportada pelo portal.")
        for record in data["requests"]:
            old = before.get(record["id"])
            if old != record:
                self._save_request(session, record, old)
        previous_reports = {item["id"]: item for item in previous["reports"]}
        for report in data["reports"]:
            if previous_reports.get(report["id"]) == report:
                continue
            row = session.get(Relatorio, report["id"])
            if row is None:
                row = Relatorio(id=report["id"])
                session.add(row)
            row.titulo, row.criado_em, row.criado_por = report["title"], report["created_at"], report["created_by"]
            row.versao, row.situacao, row.texto = report["version"], report["status"], report["text"]
            row.indicadores, row.revisoes, row.modo = deepcopy(report["snapshot"]), deepcopy(report["reviews"]), report["mode"]
        if data["audit"][:len(previous["audit"])] != previous["audit"]:
            raise ValueError("Eventos de auditoria existentes não podem ser alterados.")
        protocols = {item["id"]: item["protocol"] for item in data["requests"]}
        for event in data["audit"][len(previous["audit"]):]:
            row = EventoAuditoria(protocolo=protocols.get(event["id"], f"relatorio:{event['id']}"),
                etapa=event["action"], status="concluido", autor_id=event["actor"],
                detalhes={"origem": "portal_web", "evento_web": deepcopy(event)}, criado_em=_dt(event["at"]))
            session.add(row)
            session.flush()
            session.add(RegistroAuditoriaPortal(evento_id=row.id))
        state.proximo_protocolo = data["next_protocol"]
        session.flush()

    def _dictionary(self, session, request, analysis):
        number = analysis["versao"]
        row = session.scalar(select(DicionarioRespostaTabela).where(
            DicionarioRespostaTabela.solicitacao_id == request.id,
            DicionarioRespostaTabela.versao == number))
        if row is None:
            validated = DicionarioResposta.model_validate(analysis)
            row = RepositorioDicionario(session).salvar_versao(request, validated)
            row.dados_json = deepcopy(analysis)
        elif row.dados_json != analysis:
            raise ValueError("A alteração de uma análise exige uma nova versão.")
        return row

    def _save_request(self, session, record, old):
        web = session.scalar(select(DadosSolicitacao).where(DadosSolicitacao.identificador == record["id"]))
        if web is None:
            if session.scalar(select(Solicitacao.id).where(Solicitacao.protocolo == record["protocol"])):
                raise ValueError("Protocolo do JSON já existe no SQL sem vínculo ao portal. Importação cancelada.")
            user = next((user for user in USERS if user["id"] == record["owner_id"]), {})
            requester = RepositorioSolicitante(session).criar_ou_buscar(NovoSolicitante(
                nome=record["requester_name"], identificador_externo=record["owner_id"], email=user.get("email")))
            token = record.get("client_token")
            # A chave é única por cidadão, como no contrato HTTP.
            scoped_token = "web:" + hashlib.sha256(f"{record['owner_id']}\0{token}".encode()).hexdigest() if token else None
            request = Solicitacao(protocolo=record["protocol"], solicitante_id=requester.id,
                chave_idempotencia=scoped_token, canal_origem="web")
            session.add(request)
            session.flush()
            web = DadosSolicitacao(solicitacao_id=request.id, identificador=record["id"])
            session.add(web)
        else:
            request = session.get(Solicitacao, web.solicitacao_id)
        request.categoria, request.situacao = record["service_id"], record["status"]
        request.texto_solicitacao = record["description"]
        request.criado_em, request.atualizado_em = _dt(record["created_at"]), _dt(record["updated_at"])
        web.finalidade, web.estudante, web.vinculo = record["purpose"], record.get("student", ""), record.get("relationship", "")
        web.dados_formulario, web.pendencias = deepcopy(record["fields"]), deepcopy(record["pending"])
        web.resposta_publicada, web.avaliacao = deepcopy(record["response"]), record["rating"]
        web.encaminhada, web.respondida_em = record["escalated"], record.get("responded_at")
        web.chave_cliente = record.get("client_token")
        web.versao_analise = record["analysis"]["versao"] if record["analysis"] else None
        session.flush()
        if record["analysis"]:
            self._dictionary(session, request, record["analysis"])
        self._save_children(session, request, record, old)
        request.versao_atual = record["version"]

    def _save_children(self, session, request, record, old):
        old = old or {"attachments": [], "history": [], "reviews": []}
        for key in ("attachments", "history", "reviews"):
            if record[key][:len(old[key])] != old[key]:
                raise ValueError(f"Os registros existentes de {key} não podem ser alterados.")
        for file in record["attachments"][len(old["attachments"]):]:
            path = self.uploads / file["storage_name"]
            if path.parent != self.uploads or not path.is_file():
                raise ValueError("Anexo de origem ausente ou com caminho inválido. Importação cancelada.")
            formats = {".txt": "texto", ".docx": "docx", ".json": "json", ".csv": "csv", ".xlsx": "xlsx"}
            suffix = path.suffix.lower()
            format_name = formats.get(suffix, "audio" if suffix in {".mp3", ".wav", ".ogg", ".m4a", ".webm"} else "desconhecido")
            attachment = Anexo(solicitacao_id=request.id, nome_original=file["name"],
                tipo_mime=mimetypes.guess_type(file["name"])[0] or "application/octet-stream",
                formato=format_name, tamanho_bytes=file["size"], sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                caminho_arquivo=str(path), status_leitura="recebido", criado_em=_dt(file["uploaded_at"]))
            session.add(attachment)
            session.flush()
            session.add(DadosAnexo(anexo_id=attachment.id, identificador=file["id"], status_portal=file["status"]))
        last_state = old["status"] if "status" in old else "recebida"
        for event in record["history"][len(old["history"]):]:
            target = event.get("situacao_nova") or next((key for key, value in STATUS.items() if value == event["label"]), last_state)
            actor = next((user["id"] for user in USERS if user["name"] == event["actor"]), None)
            history = HistoricoEstado(solicitacao_id=request.id, situacao_anterior=event.get("situacao_anterior"),
                situacao_nova=target, motivo=event["label"], autor_id=actor, criado_em=_dt(event["at"]))
            session.add(history)
            session.flush()
            session.add(DadosHistorico(historico_id=history.id, autor_nome=event["actor"], transicao_explicita="situacao_nova" in event))
            last_state = target
        decisions = {"aprovar": "aprovada", "corrigir": "correcao_solicitada", "complementar": "correcao_solicitada"}
        for review in record["reviews"][len(old["reviews"]):]:
            dictionary = session.scalar(select(DicionarioRespostaTabela).where(
                DicionarioRespostaTabela.solicitacao_id == request.id,
                DicionarioRespostaTabela.versao == review["version"]))
            if dictionary is None:
                # O JSON antigo pode ter guardado a decisão sem a análise daquela versão.
                analysis = DicionarioResposta(protocolo=request.protocolo, categoria=record["service_id"],
                    versao=review["version"], minuta_resposta=review.get("text"),
                    observacoes_internas=["Versão histórica importada do JSON; análise original não disponível."]).model_dump(mode="json")
                dictionary = self._dictionary(session, request, analysis)
            row = RevisaoHumana(solicitacao_id=request.id, dicionario_id=dictionary.id,
                decisao=decisions[review["decision"]], revisor_id=review.get("reviewer_id", "revisor-demonstracao"),
                revisor_nome=review["by"], justificativa=review["reason"], versao_revisada=review["version"], criado_em=_dt(review["at"]))
            session.add(row)
            session.flush()
            session.add(DadosRevisaoPortal(revisao_id=row.id, decisao_portal=review["decision"],
                texto=review.get("text"), revisor_informado="reviewer_id" in review))
