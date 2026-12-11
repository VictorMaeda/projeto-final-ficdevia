"""API HTTP local do portal, integrada aos contratos de engenharia de dados."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta
from email.parser import BytesParser
from email.policy import default as email_policy
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qs, quote, unquote, urlsplit
import uuid
import zipfile

from backend.servicos.estados import (
    ErroTransicaoInvalida,
    exige_nova_versao,
    validar_transicao,
)

from .domain import REFERENCE_DATE, SERVICES, SOURCES, SCHOOLS, STATUS, USERS, TZ, make_analysis, normalize, now, service_for, sources_for
from .sql_repository import SQLRepository
from .integracao_dados import resposta_publica_da_solicitacao, sincronizar_dicionario

ROOT = Path(__file__).resolve().parent.parent
MAX_BODY = 25 * 1024 * 1024
MAX_FILE = 10 * 1024 * 1024
EXTENSIONS = {".pdf", ".docx", ".json", ".xlsx", ".csv", ".mp3", ".wav", ".ogg", ".m4a", ".webm", ".txt"}
DEMO_PASSWORD = "demo123"


class APIError(Exception):
    def __init__(self, status, message, fields=None):
        self.status, self.message, self.fields = status, message, fields or {}


def text(value, limit=5000):
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def find_record(data, identifier):
    record = next((r for r in data["requests"] if r["id"] == identifier), None)
    if record is None:
        raise APIError(404, "Solicitação não encontrada.")
    return record


def authorize_record(user, record, write=False):
    if user["role"] == "servidor":
        return
    if user["role"] != "cidadao" or record["owner_id"] != user["id"]:
        raise APIError(403, "Você não tem acesso a esta solicitação.")
    if write and record["status"] not in {"recebida", "aguardando_complementacao", "erro_processamento"}:
        raise APIError(409, "Este pedido não está disponível para complementação agora.")


def public_record(record, user):
    result = deepcopy(record)
    if result.get("response"):
        try:
            result["response"] = resposta_publica_da_solicitacao(record)
        except ValueError:
            result["response"] = None
            result["response_unavailable"] = True
    for attachment in result["attachments"]:
        attachment.pop("storage_name", None)
        attachment["url"] = f"/api/solicitacoes/{record['id']}/anexos/{attachment['id']}"
    if user["role"] != "servidor":
        result.pop("analysis", None)
        result.pop("reviews", None)
        if result["status"] != "respondida":
            result["response"] = None
    return result


def audit(data, actor, action, identifier, version=None):
    data["audit"].append({"at": now(), "actor": actor["id"], "action": action, "id": identifier, "version": version})


def event(record, label, actor):
    record["updated_at"] = now()
    record["history"].append({"at": record["updated_at"], "label": label, "actor": actor["name"]})


def transition(record, target, actor, label=None):
    previous = record["status"]
    try:
        validar_transicao(previous, target)
    except ErroTransicaoInvalida as error:
        raise APIError(409, str(error)) from error
    if exige_nova_versao(previous, target):
        record["version"] += 1
    record["status"] = target
    event(record, label or STATUS[target], actor)
    record["history"][-1].update(situacao_anterior=previous, situacao_nova=target)


def check_version(payload, record):
    if payload.get("version") != record["version"]:
        raise APIError(409, "Este item foi atualizado. Recarregue os dados antes de decidir.")


def indicators(data, query):
    start, end = query.get("inicio", [""])[0], query.get("fim", [""])[0]
    for value in (start, end):
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                raise APIError(422, "Informe um período válido.")
    if start and end and start > end:
        raise APIError(422, "A data inicial deve vir antes da data final.")
    category = query.get("categoria", [""])[0]
    status = query.get("situacao", [""])[0]
    records = [r for r in data["requests"] if (not start or r["created_at"][:10] >= start) and (not end or r["created_at"][:10] <= end) and (not category or r["service_id"] == category) and (not status or r["status"] == status)]
    total = len(records)
    replied = [r for r in records if r["status"] == "respondida" and r.get("responded_at")]
    hours = [(datetime.fromisoformat(r["responded_at"]) - datetime.fromisoformat(r["created_at"])).total_seconds() / 3600 for r in replied]
    ratings = [r["rating"] for r in records if r.get("rating") is not None]
    by_day = {}
    for record in records:
        key = record["created_at"][:10]
        by_day[key] = by_day.get(key, 0) + 1
    categories, times, escalations = [], [], []
    for service in SERVICES:
        group = [r for r in records if r["service_id"] == service["id"]]
        completed = [r for r in group if r["status"] == "respondida" and r.get("responded_at")]
        durations = [(datetime.fromisoformat(r["responded_at"]) - datetime.fromisoformat(r["created_at"])).total_seconds() / 3600 for r in completed]
        categories.append({"label": service["short"], "count": len(group), "rate": round(100 * len(group) / total, 1) if total else None})
        times.append({"label": service["short"], "value": round(sum(durations) / len(durations), 1) if durations else None, "count": len(durations)})
        count = sum(bool(r["escalated"]) for r in group)
        escalations.append({"label": service["short"], "count": count, "total": len(group), "rate": round(100 * count / len(group), 1) if group else None})
    return {
        "total": total, "completed": len(replied), "pending": sum(r["status"] == "aguardando_complementacao" for r in records),
        "review": sum(r["status"] == "aguardando_revisao" for r in records), "rejected": sum(r["status"] == "em_correcao" for r in records),
        "approved": sum(r["status"] in {"aprovada", "respondida"} for r in records),
        "completion_rate": round(100 * len(replied) / total, 1) if total else None,
        "average_hours": round(sum(hours) / len(hours), 1) if hours else None, "average_hours_count": len(hours),
        "satisfaction": round(sum(ratings) / len(ratings), 1) if ratings else None, "rating_count": len(ratings),
        "volume": [{"label": day, "count": count} for day, count in sorted(by_day.items())],
        "categories": categories,
        "statuses": [{"key": key, "label": label, "count": sum(r["status"] == key for r in records)} for key, label in STATUS.items()],
        "times": times, "escalations": escalations,
        "filters": {"inicio": start, "fim": end, "categoria": category, "situacao": status}, "generated_at": now(),
        "data_version": len(data["audit"]),
        "method": "Pedidos únicos pela data de abertura. Situação atual. Tempo entre abertura e resposta, apenas entre respondidos. Encaminhamento excepcional não inclui a revisão obrigatória. Dados fictícios.",
    }


class DemoHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, data_dir, *, database_url=None, seed_demo=True, import_json=True):
        self.repository = SQLRepository(data_dir, database_url, seed_demo=seed_demo, import_json=import_json)
        self.sessions = {}
        try:
            super().__init__(address, Handler)
        except Exception:
            self.repository.close()
            raise

    def server_close(self):
        super().server_close()
        self.repository.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "SeducDemo/0.1"

    def log_message(self, fmt, *args):
        if getattr(self.server, "quiet", False):
            return
        super().log_message(fmt, *args)

    def headers_for(self, status, content_type="application/json; charset=utf-8", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def respond(self, payload, status=200, extra=None):
        encoded = json.dumps(payload, ensure_ascii=False).encode()
        self.headers_for(status, extra=extra)
        self.wfile.write(encoded)

    def user(self, roles=None):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except Exception:
            raise APIError(401, "Entre com um perfil para continuar.")
        token = cookies.get("seduc_session")
        session = self.server.sessions.get(token.value if token else "")
        if not session or session["expires"] <= datetime.now(TZ):
            raise APIError(401, "Entre com um perfil para continuar.")
        user = next(u for u in USERS if u["id"] == session["user_id"])
        if roles and user["role"] not in roles:
            raise APIError(403, "Seu perfil não tem permissão para esta ação.")
        return user

    def body(self, raw=False):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise APIError(400, "Tamanho da requisição inválido.")
        if length < 0 or length > MAX_BODY:
            raise APIError(413, "O envio deve ter no máximo 25 MB no total.")
        content = self.rfile.read(length)
        if raw:
            return content
        if self.headers.get_content_type() != "application/json":
            raise APIError(415, "Envie os dados em JSON.")
        try:
            payload = json.loads(content or b"{}")
        except (ValueError, UnicodeDecodeError):
            raise APIError(400, "Não foi possível ler os dados enviados.")
        if not isinstance(payload, dict):
            raise APIError(422, "Os dados devem ser um objeto.")
        return payload

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def dispatch(self, method):
        try:
            parsed = urlsplit(self.path)
            path = unquote(parsed.path).rstrip("/") or "/"
            query = parse_qs(parsed.query, keep_blank_values=True)
            if method == "POST":
                origin = self.headers.get("Origin")
                if self.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and origin != "http://" + self.headers.get("Host", "")):
                    raise APIError(403, "Origem da requisição não permitida.")
                return self.post(path, query)
            return self.get(path, query)
        except APIError as error:
            self.respond({"error": error.message, "fields": error.fields}, error.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.respond({"error": "Não foi possível concluir a operação. Tente novamente."}, 500)

    def get(self, path, query):
        if path == "/api/health":
            self.server.repository.check_connection()
            return self.respond({"status": "ok", "mode": "demonstracao", "storage": "sql", "database": self.server.repository.engine.dialect.name})
        if path == "/api/meta":
            return self.respond({"mode": "demonstracao", "reference_date": REFERENCE_DATE, "users": USERS, "status": STATUS, "upload": {"max_file_mb": 10, "max_files": 10, "max_total_mb": 25, "extensions": sorted(EXTENSIONS)}})
        if path == "/api/servicos":
            return self.respond({"items": [dict(s, sources=sources_for(s)) for s in SERVICES]})
        if path == "/api/acervo":
            return self.respond({"items": [dict(s, url="/documentos/" + s["file"]) for s in SOURCES], "mode": "Referencia local; indexação vetorial ainda não integrada."})
        if path == "/api/escolas":
            search = normalize(query.get("q", [""])[0])
            city, stage = query.get("municipio", [""])[0], query.get("etapa", [""])[0]
            items = [s for s in SCHOOLS if (not search or search in normalize(s["name"] + " " + s["city"] + " " + s["district"])) and (not city or s["city"] == city) and (not stage or stage in s["stages"])]
            return self.respond({"items": items, "demo": True, "note": "Escolas fictícias. Disponibilidade de vagas não consultada."})
        if path == "/api/auth/me":
            return self.respond({"user": self.user()})
        if path == "/api/solicitacoes":
            user = self.user({"cidadao", "servidor"})
            records = self.server.repository.snapshot()["requests"]
            if user["role"] == "cidadao":
                records = [r for r in records if r["owner_id"] == user["id"]]
            return self.respond({"items": [public_record(r, user) for r in sorted(records, key=lambda r: r["updated_at"], reverse=True)]})
        if path == "/api/revisoes":
            user = self.user({"servidor"})
            records = self.server.repository.snapshot()["requests"]
            records = [r for r in records if r["status"] in {"aguardando_revisao", "em_correcao", "erro_processamento"}]
            return self.respond({"items": [public_record(r, user) for r in sorted(records, key=lambda r: r["created_at"])]})
        if path == "/api/indicadores":
            self.user({"servidor"})
            return self.respond(indicators(self.server.repository.snapshot(), query))
        if path == "/api/relatorios":
            self.user({"servidor"})
            return self.respond({"items": list(reversed(self.server.repository.snapshot()["reports"]))})
        match = re.fullmatch(r"/api/relatorios/([\w-]+)", path)
        if match:
            self.user({"servidor"})
            report = next((r for r in self.server.repository.snapshot()["reports"] if r["id"] == match[1]), None)
            if not report:
                raise APIError(404, "Relatório não encontrado.")
            return self.respond(report)
        match = re.fullmatch(r"/api/solicitacoes/([\w-]+)(?:/anexos/([\w-]+))?", path)
        if match:
            user = self.user()
            record = find_record(self.server.repository.snapshot(), match[1])
            authorize_record(user, record)
            if match[2]:
                attachment = next((a for a in record["attachments"] if a["id"] == match[2]), None)
                if not attachment:
                    raise APIError(404, "Anexo não encontrado.")
                return self.send_file(self.server.repository.uploads / attachment["storage_name"], download=attachment["name"])
            return self.respond(public_record(record, user))
        if path.startswith("/api/"):
            raise APIError(404, "Endereço de API não encontrado.")
        if path.startswith("/documentos/"):
            filename = path.removeprefix("/documentos/")
            if filename not in {s["file"] for s in SOURCES}:
                raise APIError(404, "Documento não encontrado.")
            return self.send_file(ROOT / "documentos" / filename)
        if path in {"/", "/index.html"}:
            return self.send_file(ROOT / "frontend" / "index.html")
        if path.startswith("/assets/"):
            target = (ROOT / "frontend" / path.lstrip("/")).resolve()
            if not target.is_relative_to((ROOT / "frontend" / "assets").resolve()):
                raise APIError(404, "Arquivo não encontrado.")
            return self.send_file(target)
        raise APIError(404, "Página não encontrada.")

    def send_file(self, path, download=None):
        if not path.is_file():
            raise APIError(404, "Arquivo não encontrado.")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        extra = {}
        if download:
            mime = "application/octet-stream"
            extra["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(download, safe="")
        self.headers_for(200, mime, extra)
        with path.open("rb") as handle:
            while chunk := handle.read(65536):
                self.wfile.write(chunk)

    def post(self, path, query):
        if path == "/api/auth/login":
            payload = self.body()
            email = text(payload.get("email"), 100).lower()
            aliases = {"revisor@demo.local": "servidor@demo.local", "gestor@demo.local": "rafael@demo.local"}
            email = aliases.get(email, email)
            user = next((u for u in USERS if u["email"] == email), None)
            if not user or not secrets.compare_digest(text(payload.get("password"), 100), DEMO_PASSWORD):
                raise APIError(401, "E-mail ou senha de demonstração incorretos.")
            token = secrets.token_urlsafe(32)
            self.server.sessions[token] = {"user_id": user["id"], "expires": datetime.now(TZ) + timedelta(hours=8)}
            return self.respond({"user": user}, extra={"Set-Cookie": f"seduc_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=28800"})
        if path == "/api/auth/logout":
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            token = cookies.get("seduc_session")
            if token:
                self.server.sessions.pop(token.value, None)
            return self.respond({"ok": True}, extra={"Set-Cookie": "seduc_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"})
        if path == "/api/solicitacoes":
            user = self.user({"cidadao"})
            payload = self.body()
            service = service_for(text(payload.get("service_id")))
            if not service:
                raise APIError(422, "Selecione um serviço válido.", {"service_id": "Selecione um serviço."})
            fields = payload.get("fields", {})
            if not isinstance(fields, dict):
                raise APIError(422, "Os campos do pedido são inválidos.")
            clean = {f["key"]: text(fields.get(f["key"]), 1000) for f in service["fields"]}
            errors = {}
            for f in service["fields"]:
                if f["required"] and not clean[f["key"]]:
                    errors[f["key"]] = "Preencha este campo."
                elif clean[f["key"]] and f.get("options") and clean[f["key"]] not in f["options"]:
                    errors[f["key"]] = "Escolha uma das opções disponíveis."
                elif clean[f["key"]] and f["type"] == "date":
                    try:
                        datetime.strptime(clean[f["key"]], "%Y-%m-%d")
                    except ValueError:
                        errors[f["key"]] = "Informe uma data válida."
            if not text(payload.get("description")):
                errors["description"] = "Descreva o que você precisa."
            purpose = text(payload.get("purpose"))
            if purpose not in {"Orientação", "Registro de pedido", "Conferência de documentos"}:
                errors["purpose"] = "Selecione a finalidade."
            if errors:
                raise APIError(422, "Confira os campos do formulário.", errors)
            client_token = text(payload.get("client_token"), 100)
            with self.server.repository.transaction() as data:
                existing = next((r for r in data["requests"] if client_token and r.get("client_token") == client_token and r["owner_id"] == user["id"]), None)
                if existing:
                    return self.respond(public_record(existing, user))
                number = data["next_protocol"]
                data["next_protocol"] += 1
                created = now()
                record = {"id": uuid.uuid4().hex[:16], "protocol": f"SEDUC-{REFERENCE_DATE[:4]}-{number:04}", "owner_id": user["id"], "requester_name": user["name"],
                    "service_id": service["id"], "purpose": purpose, "student": text(payload.get("student"), 150), "relationship": text(payload.get("relationship"), 100),
                    "description": text(payload["description"]), "fields": clean, "attachments": [], "status": "recebida", "created_at": created, "updated_at": created,
                    "version": 1, "response": None, "analysis": None, "pending": [], "reviews": [], "history": [{"at": created, "label": "Solicitação recebida", "actor": user["name"]}], "escalated": False, "rating": None, "client_token": client_token}
                data["requests"].append(record)
                audit(data, user, "criar_solicitacao", record["id"], 1)
            return self.respond(public_record(record, user), 201)
        match = re.fullmatch(r"/api/solicitacoes/([\w-]+)/(anexos|envio|complementacoes|revisoes|correcoes|avaliacao)", path)
        if match:
            return self.change_request(match[1], match[2])
        if path == "/api/chat/mensagens":
            self.user({"cidadao", "servidor"})
            payload = self.body()
            message = text(payload.get("message"), 2000)
            if not message:
                raise APIError(422, "Digite uma pergunta.")
            clean = normalize(message)
            protocol = re.search(r"SEDUC-\d{4}-\d+", message, re.I)
            if protocol:
                user = self.user()
                record = next((r for r in self.server.repository.snapshot()["requests"] if r["protocol"] == protocol[0].upper()), None)
                if not record or user["role"] not in {"cidadao", "servidor"} or (user["role"] == "cidadao" and record["owner_id"] != user["id"]):
                    return self.respond({"text": "Não encontrei esse protocolo entre os atendimentos autorizados para seu perfil. Confira o número na área de solicitações.", "sources": [], "mode": "demonstracao"})
                message = f"O atendimento {record['protocol']} está com a situação: {STATUS[record['status']]}."
                if record["status"] == "respondida":
                    message += " A resposta aprovada está disponível nos detalhes do pedido."
                return self.respond({"text": message, "sources": [], "request_id": record["id"], "mode": "demonstracao"})
            matches = [(sum(len(word) for word in s["keywords"] if word in clean), s) for s in SERVICES]
            score, service = max(matches, key=lambda pair: pair[0])
            if score:
                return self.respond({"text": service["guidance"], "sources": sources_for(service), "service_id": service["id"], "mode": "demonstracao"})
            return self.respond({"text": "Não encontrei uma orientação específica para essa pergunta nesta prévia. Posso ajudar com matrícula, transferência, documentos escolares, EJA e Educação Especial. Para análise do seu caso, abra uma solicitação para a equipe humana.", "sources": [], "escalated": True, "mode": "demonstracao"})
        if path == "/api/relatorios":
            user = self.user({"servidor"})
            payload = self.body()
            filters = payload.get("filters", {})
            if not isinstance(filters, dict):
                raise APIError(422, "Filtros inválidos.")
            with self.server.repository.transaction() as data:
                snapshot = indicators(data, {k: [str(v)] for k, v in filters.items() if k in {"inicio", "fim", "categoria", "situacao"}})
                rate = f"{snapshot['completion_rate']}%" if snapshot["completion_rate"] is not None else "sem base de cálculo"
                body = f"O recorte contém {snapshot['total']} solicitações únicas, das quais {snapshot['completed']} tiveram resposta disponibilizada. A taxa de atendimento concluído é {rate}.\n\nHá {snapshot['pending']} solicitações aguardando complementação e {snapshot['review']} aguardando revisão. Esses estados representam o acompanhamento do atendimento, sem comprovar a efetivação de serviços escolares.\n\nOs dados são fictícios e refletem a situação dos pedidos no momento da geração. O tempo médio considera somente pedidos respondidos. Encaminhamentos excepcionais são contados separadamente da revisão humana obrigatória. Não é possível inferir causalidade a partir destes indicadores."
                report = {"id": uuid.uuid4().hex[:16], "title": f"Relatório de atendimento {len(data['reports']) + 1:02}", "created_at": now(), "created_by": user["name"], "version": 1, "status": "aguardando_revisao", "text": body, "snapshot": snapshot, "reviews": [], "mode": "demonstracao"}
                data["reports"].append(report)
                audit(data, user, "gerar_relatorio", report["id"], 1)
            return self.respond(report, 201)
        match = re.fullmatch(r"/api/relatorios/([\w-]+)/revisoes", path)
        if match:
            user = self.user({"servidor"})
            payload = self.body()
            if payload.get("decision") not in {"aprovar", "corrigir", "reprovar"}:
                raise APIError(422, "Selecione uma decisão válida.")
            if not text(payload.get("reason")):
                raise APIError(422, "Registre a justificativa da decisão.")
            with self.server.repository.transaction() as data:
                report = next((r for r in data["reports"] if r["id"] == match[1]), None)
                if not report:
                    raise APIError(404, "Relatório não encontrado.")
                check_version(payload, report)
                if not text(payload.get("text")):
                    raise APIError(422, "A minuta não pode ficar vazia.")
                report["text"] = text(payload["text"], 30000)
                report["version"] += 1
                report["status"] = {"aprovar": "aprovado", "corrigir": "em_correcao", "reprovar": "reprovado"}[payload["decision"]]
                report["reviews"].append({"by": user["name"], "at": now(), "decision": payload["decision"], "reason": text(payload["reason"]), "version": report["version"]})
                audit(data, user, "revisar_relatorio", report["id"], report["version"])
            return self.respond(report)
        raise APIError(404, "Operação não encontrada.")

    def change_request(self, identifier, action):
        if action == "anexos":
            return self.upload(identifier)
        user = self.user({"servidor"} if action in {"revisoes", "correcoes"} else {"cidadao"})
        payload = self.body()
        with self.server.repository.transaction() as data:
            record = find_record(data, identifier)
            authorize_record(user, record)
            if action == "avaliacao":
                value = payload.get("rating")
                if record["status"] != "respondida" or type(value) is not int or value not in range(1, 6):
                    raise APIError(422, "Avalie um atendimento respondido com nota de 1 a 5.")
                record["rating"] = value
                audit(data, user, "avaliar_atendimento", identifier)
            elif action in {"envio", "complementacoes"}:
                authorize_record(user, record, write=True)
                if action == "complementacoes":
                    addition = text(payload.get("text"))
                    if not addition:
                        raise APIError(422, "Descreva a informação complementar.")
                    record["description"] += "\n\nComplementação: " + addition
                    event(record, "Informações complementares recebidas", user)
                before_processing = record["version"]
                transition(record, "em_processamento", user, "Em processamento demonstrativo")
                if record["version"] == before_processing:
                    record["version"] += 1
                record["analysis"] = make_analysis(record)
                record["pending"] = record["analysis"]["pendencias"]
                transition(record, "aguardando_complementacao" if record["pending"] else "aguardando_revisao", user)
                sincronizar_dicionario(record)
                audit(data, user, "processamento_demonstrativo", identifier, record["version"])
            elif action == "correcoes":
                check_version(payload, record)
                if record["status"] not in {"respondida", "em_correcao", "erro_processamento"}:
                    raise APIError(409, "Este pedido não precisa ser reaberto.")
                if not text(payload.get("reason")):
                    raise APIError(422, "Informe o motivo da nova revisão.")
                record["response"] = None
                record.pop("responded_at", None)
                if record["status"] == "respondida":
                    transition(record, "em_correcao", user, "Resposta suspensa para nova revisão")
                transition(record, "em_processamento", user, "Reprocessamento demonstrativo")
                record["analysis"] = make_analysis(record)
                transition(record, "aguardando_revisao", user, "Nova revisão solicitada")
                sincronizar_dicionario(record)
                audit(data, user, "reabrir_revisao", identifier, record["version"])
            elif action == "revisoes":
                check_version(payload, record)
                if record["status"] not in {"aguardando_revisao", "em_correcao"}:
                    raise APIError(409, "O pedido não está aguardando revisão.")
                decision = payload.get("decision")
                reason = text(payload.get("reason"))
                draft = text(payload.get("text"), 20000)
                if decision not in {"aprovar", "corrigir", "complementar"} or not reason:
                    raise APIError(422, "Selecione uma decisão e informe a justificativa.")
                if decision == "aprovar" and not draft:
                    raise APIError(422, "Preencha a resposta antes de aprovar.")
                if record["status"] == "em_correcao":
                    transition(record, "em_processamento", user, "Correção da minuta recebida")
                    transition(record, "aguardando_revisao", user, "Minuta corrigida em revisão")
                if record["analysis"] is None:
                    record["analysis"] = make_analysis(record)
                record["analysis"]["minuta_resposta"] = draft
                record["version"] += 1
                review = {"decision": decision, "by": user["name"], "reviewer_id": user["id"], "at": now(), "version": record["version"], "reason": reason, "text": draft}
                record["reviews"].append(review)
                record["response"] = None
                if decision == "aprovar":
                    record["pending"] = []
                    transition(record, "aprovada", user, "Resposta aprovada pela revisão humana")
                    record["responded_at"] = now()
                    record["response"] = {"text": draft, "approved_by": user["name"], "approved_at": review["at"], "version": record["version"], "sources": record["analysis"]["fontes"]}
                    transition(record, "respondida", user, "Resposta disponibilizada ao solicitante")
                elif decision == "complementar":
                    record["pending"] = [reason]
                    transition(record, "em_correcao", user, "Minuta depende de informações adicionais")
                    transition(record, "em_processamento", user, "Pendência registrada para complementação")
                    transition(record, "aguardando_complementacao", user, "Complementação solicitada pela equipe")
                else:
                    transition(record, "em_correcao", user, "Minuta devolvida para correção")
                sincronizar_dicionario(record)
                audit(data, user, "revisao_" + decision, identifier, record["version"])
        return self.respond(public_record(record, user))

    def upload(self, identifier):
        user = self.user({"cidadao"})
        original = find_record(self.server.repository.snapshot(), identifier)
        authorize_record(user, original, write=True)
        content_type = self.headers.get("Content-Type", "")
        if self.headers.get_content_type() != "multipart/form-data" or "boundary=" not in content_type:
            raise APIError(415, "Envie os anexos como formulário multipart.")
        body = self.body(raw=True)
        message = BytesParser(policy=email_policy).parsebytes(b"Content-Type: " + content_type.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
        uploads = []
        for part in message.iter_parts():
            name = part.get_filename()
            if not name:
                continue
            name = Path(name.replace("\\", "/")).name[:180]
            suffix = Path(name).suffix.lower()
            content = part.get_payload(decode=True) or b""
            if suffix not in EXTENSIONS:
                raise APIError(422, f"Formato não aceito: {name}.")
            if not content or len(content) > MAX_FILE:
                raise APIError(422, f"O arquivo {name} está vazio ou ultrapassa 10 MB.")
            if suffix == ".pdf" and not content.startswith(b"%PDF-"):
                raise APIError(422, f"O arquivo {name} não possui um cabeçalho PDF válido.")
            if suffix in {".docx", ".xlsx"} and not zipfile.is_zipfile(io.BytesIO(content)):
                raise APIError(422, f"O arquivo {name} não possui uma estrutura de documento válida.")
            if suffix == ".json":
                try:
                    json.loads(content)
                except (ValueError, UnicodeDecodeError):
                    raise APIError(422, f"O JSON {name} está inválido.")
            uploads.append((name, suffix, content))
        if not uploads or len(original["attachments"]) + len(uploads) > 10:
            raise APIError(422, "Selecione arquivos; cada pedido aceita no máximo 10 anexos.")
        written = []
        try:
            with self.server.repository.transaction() as data:
                record = find_record(data, identifier)
                authorize_record(user, record, write=True)
                if len(record["attachments"]) + len(uploads) > 10:
                    raise APIError(422, "Este pedido já atingiu o limite de 10 anexos.")
                for name, suffix, content in uploads:
                    file_id = uuid.uuid4().hex
                    storage = file_id + suffix
                    target = self.server.repository.uploads / storage
                    target.write_bytes(content)
                    written.append(target)
                    record["attachments"].append({"id": file_id, "name": name, "size": len(content), "storage_name": storage, "uploaded_at": now(), "status": "Recebido · aguardando conferência"})
                record["version"] += 1
                event(record, "Anexos recebidos", user)
                audit(data, user, "receber_anexos", identifier, record["version"])
        except Exception:
            for target in written:
                target.unlink(missing_ok=True)
            raise
        return self.respond(public_record(record, user), 201)


def main():
    parser = argparse.ArgumentParser(description="Protótipo local SEDUC Atende")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", type=Path, default=ROOT / ".local")
    parser.add_argument("--banco-local", action="store_true", help="Usa SQLite dentro de --data-dir, independentemente do DATABASE_URL")
    parser.add_argument("--sem-dados-demo", action="store_true", help="Não cria os 36 pedidos fictícios em um banco novo")
    parser.add_argument("--nao-importar-json", action="store_true", help="Não importa demo.json ao inicializar um banco novo")
    args = parser.parse_args()
    local_url = f"sqlite:///{args.data_dir.resolve() / 'portal.sqlite3'}" if args.banco_local else None
    from sqlalchemy.exc import SQLAlchemyError
    try:
        server = DemoHTTPServer((args.host, args.port), args.data_dir,
            database_url=local_url, seed_demo=not args.sem_dados_demo, import_json=not args.nao_importar_json)
    except SQLAlchemyError:
        parser.exit(1, "Não foi possível inicializar o banco SQL. Confira DATABASE_URL no .env, a disponibilidade do serviço e as permissões do usuário. Para testar com SQLite, use --banco-local.\n")
    print(f"SEDUC Atende · demonstração local · SQL ({server.repository.engine.dialect.name})\nhttp://{args.host}:{server.server_address[1]}\nCtrl+C para encerrar.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
