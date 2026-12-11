"""Testes de regras observáveis da API, executados em pasta temporária."""

from copy import deepcopy
from http.cookiejar import CookieJar
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, Request
import uuid

from backend.domain import SERVICES
from backend.sql_repository import SQLRepository
from backend.server import DemoHTTPServer


class Client:
    def __init__(self, base):
        self.base = base
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def call(self, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
        request = Request(self.base + path, data=data, headers=headers or ({"Content-Type": "application/json"} if body is not None else {}))
        try:
            response = self.opener.open(request, timeout=10)
        except HTTPError as error:
            response = error
        try:
            content = response.read()
            if "application/json" in response.headers.get("Content-Type", ""):
                content = json.loads(content)
            return response.status, content
        finally:
            response.close()

    def login(self, email):
        status, _ = self.call('/api/auth/login', {"email": email, "password": "demo123"})
        assert status == 200
        return self


class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='seduc-api-')
        cls.database_url = f"sqlite:///{Path(cls.directory.name) / 'test.sqlite3'}"
        cls.server = DemoHTTPServer(('127.0.0.1', 0), cls.directory.name, database_url=cls.database_url)
        cls.server.quiet = True
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.directory.cleanup()

    def setUp(self):
        self.citizen = Client(self.base).login('ana@demo.local')
        self.other = Client(self.base).login('bruno@demo.local')
        self.reviewer = Client(self.base).login('revisor@demo.local')
        self.manager = Client(self.base).login('gestor@demo.local')

    def create(self, purpose='Orientação', token=None):
        service = SERVICES[0]
        fields = {f['key']: (f['options'][0] if f.get('options') else '2008-06-10' if f['type'] == 'date' else 'Dado fictício') for f in service['fields']}
        payload = {"service_id": 'SED01', "purpose": purpose, "description": 'Pedido fictício para testar o fluxo de atendimento.', "student": 'Estudante fictício', "relationship": 'Próprio estudante', "fields": fields, "client_token": token or uuid.uuid4().hex}
        status, record = self.citizen.call('/api/solicitacoes', payload)
        self.assertIn(status, (200, 201))
        return record, payload

    def process(self, record):
        status, result = self.citizen.call(f"/api/solicitacoes/{record['id']}/envio", {})
        self.assertEqual(status, 200)
        return result

    def review(self, record, decision='aprovar', version=None):
        return self.reviewer.call(f"/api/solicitacoes/{record['id']}/revisoes", {"version": record['version'] if version is None else version, "decision": decision, "text": 'Orientação fictícia revisada pela equipe.', "reason": 'Conferência de demonstração registrada.'})

    def test_public_catalogue_and_frontend(self):
        guest = Client(self.base)
        self.assertEqual(guest.call('/')[0], 200)
        status, services = guest.call('/api/servicos')
        self.assertEqual(status, 200)
        self.assertEqual(len(services['items']), 10)
        self.assertEqual(guest.call('/assets/js/app.js')[0], 200)
        self.assertEqual(guest.call('/api/solicitacoes')[0], 401)

    def test_owner_isolation_in_list_detail_and_chat(self):
        record, _ = self.create()
        items = self.other.call('/api/solicitacoes')[1]['items']
        self.assertNotIn(record['id'], [r['id'] for r in items])
        self.assertEqual(self.other.call(f"/api/solicitacoes/{record['id']}")[0], 403)
        result = self.other.call('/api/chat/mensagens', {"message": record['protocol']})[1]
        self.assertNotIn('request_id', result)

    def test_staff_roles_are_enforced_in_backend(self):
        record = self.process(self.create()[0])
        payload = {"version": record['version'], "decision": 'aprovar', "text": 'Texto', "reason": 'Motivo'}
        self.assertEqual(self.citizen.call(f"/api/solicitacoes/{record['id']}/revisoes", payload)[0], 403)
        self.assertEqual(self.manager.call(f"/api/solicitacoes/{record['id']}")[0], 200)
        self.assertEqual(self.reviewer.call('/api/indicadores')[0], 200)
        self.assertEqual(self.citizen.call('/api/indicadores')[0], 403)
        self.assertEqual(self.other.call('/api/relatorios')[0], 403)
        guest = Client(self.base)
        self.assertEqual(guest.call('/api/auth/login', {'email': 'admin@demo.local', 'password': 'demo123'})[0], 401)

    def test_server_combines_review_and_management_permissions(self):
        staff = Client(self.base).login('servidor@demo.local')
        self.assertEqual(staff.call('/api/auth/me')[1]['user']['role'], 'servidor')
        self.assertEqual(staff.call('/api/revisoes')[0], 200)
        self.assertEqual(staff.call('/api/indicadores')[0], 200)
        record = self.process(self.create()[0])
        status, approved = staff.call(f"/api/solicitacoes/{record['id']}/revisoes", {
            'version': record['version'], 'decision': 'aprovar', 'text': 'Orientação revisada pelo servidor.', 'reason': 'Conferência concluída.',
        })
        self.assertEqual(status, 200)
        self.assertEqual(approved['status'], 'respondida')
        status, report = staff.call('/api/relatorios', {'filters': {}})
        self.assertEqual(status, 201)
        self.assertEqual(staff.call(f"/api/relatorios/{report['id']}/revisoes", {
            'version': report['version'], 'decision': 'aprovar', 'text': report['text'], 'reason': 'Indicadores conferidos.',
        })[0], 200)
        profiles = {user['role'] for user in staff.call('/api/meta')[1]['users']}
        self.assertEqual(profiles, {'cidadao', 'servidor'})

    def test_unapproved_draft_is_not_returned_to_citizen(self):
        record = self.process(self.create()[0])
        self.assertEqual(record['status'], 'aguardando_revisao')
        self.assertNotIn('analysis', record)
        self.assertNotIn('reviews', record)
        self.assertIsNone(record['response'])
        internal = self.reviewer.call(f"/api/solicitacoes/{record['id']}")[1]
        self.assertIn('minuta_resposta', internal['analysis'])

    def test_approval_releases_only_reviewed_text(self):
        record = self.process(self.create()[0])
        status, reviewed = self.review(record)
        self.assertEqual(status, 200)
        self.assertEqual(reviewed['status'], 'respondida')
        public = self.citizen.call(f"/api/solicitacoes/{record['id']}")[1]
        self.assertEqual(public['response']['text'], 'Orientação fictícia revisada pela equipe.')
        self.assertEqual(public['response']['version'], record['version'] + 1)
        self.assertNotIn('analysis', public)

    def test_stale_review_and_duplicate_approval_are_rejected(self):
        record = self.process(self.create()[0])
        self.assertEqual(self.review(record, version=record['version'] - 1)[0], 409)
        self.assertEqual(self.review(record)[0], 200)
        self.assertEqual(self.review(record)[0], 409)

    def test_correction_does_not_publish_and_can_be_reviewed_again(self):
        record = self.process(self.create()[0])
        status, corrected = self.review(record, 'corrigir')
        self.assertEqual(status, 200)
        public = self.citizen.call(f"/api/solicitacoes/{record['id']}")[1]
        self.assertEqual(public['status'], 'em_correcao')
        self.assertIsNone(public['response'])
        self.assertEqual(self.review(corrected)[0], 200)

    def test_reopening_suspends_previous_response(self):
        record = self.process(self.create()[0])
        approved = self.review(record)[1]
        status, reopened = self.reviewer.call(f"/api/solicitacoes/{record['id']}/correcoes", {"version": approved['version'], "reason": 'Nova informação exige revisão.'})
        self.assertEqual(status, 200)
        self.assertEqual(reopened['status'], 'aguardando_revisao')
        public = self.citizen.call(f"/api/solicitacoes/{record['id']}")[1]
        self.assertIsNone(public['response'])
        self.assertEqual(len(reopened['reviews']), 1)

    def test_complementation_returns_same_protocol_to_review(self):
        record = self.process(self.create()[0])
        status, pending = self.review(record, 'complementar')
        self.assertEqual(status, 200)
        self.assertEqual(pending['status'], 'aguardando_complementacao')
        status, completed = self.citizen.call(f"/api/solicitacoes/{record['id']}/complementacoes", {"text": 'Informação complementar fictícia.'})
        self.assertEqual(status, 200)
        self.assertEqual(completed['protocol'], record['protocol'])
        self.assertEqual(completed['status'], 'aguardando_revisao')

    def test_creation_is_idempotent_for_same_user_token(self):
        record, payload = self.create()
        status, repeated = self.citizen.call('/api/solicitacoes', payload)
        self.assertEqual(status, 200)
        self.assertEqual(record['id'], repeated['id'])
        self.assertEqual(record['protocol'], repeated['protocol'])

    def test_same_token_can_be_used_by_different_citizens(self):
        record, payload = self.create(token=uuid.uuid4().hex)
        status, other = self.other.call('/api/solicitacoes', payload)
        self.assertEqual(status, 201)
        self.assertNotEqual(record['id'], other['id'])

    def test_health_reports_real_sql_storage(self):
        status, health = self.citizen.call('/api/health')
        self.assertEqual(status, 200)
        self.assertEqual(health['storage'], 'sql')
        self.assertEqual(health['database'], 'sqlite')

    def test_birth_date_is_optional_and_invalid_dates_are_rejected(self):
        _, payload = self.create()
        payload['client_token'] = uuid.uuid4().hex
        payload['fields']['data_nascimento'] = ''
        self.assertEqual(self.citizen.call('/api/solicitacoes', payload)[0], 201)
        payload['client_token'] = uuid.uuid4().hex
        payload['fields']['data_nascimento'] = '2026-14-99'
        status, error = self.citizen.call('/api/solicitacoes', payload)
        self.assertEqual(status, 422)
        self.assertIn('data_nascimento', error['fields'])

    def test_upload_download_and_file_authorization(self):
        record, _ = self.create()
        boundary = 'seduc-test-boundary'
        raw = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="exemplo.json"\r\nContent-Type: application/json\r\n\r\n{{"ficticio":true}}\r\n--{boundary}--\r\n').encode()
        headers = {"Content-Type": f'multipart/form-data; boundary={boundary}'}
        status, result = self.citizen.call(f"/api/solicitacoes/{record['id']}/anexos", headers=headers, raw=raw)
        self.assertEqual(status, 201)
        attachment = result['attachments'][0]
        self.assertNotIn('storage_name', attachment)
        self.assertEqual(self.citizen.call(attachment['url'])[0], 200)
        self.assertEqual(self.other.call(attachment['url'])[0], 403)
        self.assertEqual(self.manager.call(attachment['url'])[0], 200)

    def test_invalid_json_file_does_not_persist(self):
        record, _ = self.create()
        raw = b'--test\r\nContent-Disposition: form-data; name="files"; filename="invalido.json"\r\nContent-Type: application/json\r\n\r\n{\r\n--test--\r\n'
        status, _ = self.citizen.call(f"/api/solicitacoes/{record['id']}/anexos", headers={"Content-Type": 'multipart/form-data; boundary=test'}, raw=raw)
        self.assertEqual(status, 422)
        self.assertEqual(self.citizen.call(f"/api/solicitacoes/{record['id']}")[1]['attachments'], [])

    def test_manager_report_snapshot_and_independent_review(self):
        record = self.process(self.create()[0])
        original = deepcopy(record)
        status, report = self.manager.call('/api/relatorios', {"filters": {"categoria": 'SED01'}})
        self.assertEqual(status, 201)
        self.assertEqual(set(['volume', 'categories', 'statuses', 'times', 'escalations']) - set(report['snapshot']), set())
        snapshot = deepcopy(report['snapshot'])
        self.review(record)
        self.assertEqual(self.manager.call(f"/api/relatorios/{report['id']}")[1]['snapshot'], snapshot)
        other = self.process(self.create()[0])
        status, approved = self.manager.call(f"/api/relatorios/{report['id']}/revisoes", {"version": report['version'], "text": report['text'], "reason": 'Dados conferidos.', "decision": 'aprovar'})
        self.assertEqual(status, 200)
        self.assertEqual(approved['status'], 'aprovado')
        self.assertEqual(self.citizen.call(f"/api/solicitacoes/{other['id']}")[1]['status'], 'aguardando_revisao')
        self.assertEqual(original['status'], 'aguardando_revisao')

    def test_empty_indicators_have_null_denominators(self):
        status, data = self.manager.call('/api/indicadores?inicio=2000-01-01&fim=2000-01-02')
        self.assertEqual(status, 200)
        self.assertEqual(data['total'], 0)
        self.assertIsNone(data['average_hours'])
        self.assertIsNone(data['completion_rate'])
        self.assertEqual(self.manager.call('/api/indicadores?inicio=2027-01-02&fim=2026-01-01')[0], 422)

    def test_persistence_reloads_created_requests(self):
        record, _ = self.create()
        restored = SQLRepository(self.directory.name, self.database_url)
        try:
            saved = next(r for r in restored.snapshot()['requests'] if r['id'] == record['id'])
            self.assertEqual(saved['protocol'], record['protocol'])
        finally:
            restored.close()

    def test_logout_invalidates_session(self):
        self.assertEqual(self.citizen.call('/api/auth/logout', {})[0], 200)
        self.assertEqual(self.citizen.call('/api/solicitacoes')[0], 401)

    def test_external_mutation_origin_is_rejected(self):
        status, _ = self.citizen.call('/api/chat/mensagens', {"message": 'Oi'}, headers={"Content-Type": 'application/json', "Origin": 'https://external.invalid'})
        self.assertEqual(status, 403)

    def test_private_repository_and_source_code_are_not_public(self):
        guest = Client(self.base)
        for path in ['/.local/demo.json', '/backend/server.py', '/assets/../../.local/demo.json']:
            self.assertEqual(guest.call(path)[0], 404)


if __name__ == '__main__':
    unittest.main()
