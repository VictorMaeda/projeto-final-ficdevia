"""Testes de integração da API FastAPI, contratos compartilhados, Silo e extratores."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.app import criar_app
from backend.banco.conexao import criar_engine_banco
from backend.banco.modelos import (
    Conversa,
    EntregaResposta,
    ExtracaoDocumento,
    MensagemChat,
    Pendencia,
    RelatorioGerencial,
    RevisaoHumana,
    Solicitacao,
)
from backend.configuracao import Configuracao
from backend.domain import SERVICES, STATUS
from backend.dominio.seduc import CodigoServico
from backend.esquemas import (
    DecisaoRevisao,
    DicionarioResposta,
    PerfilUsuario,
    SituacaoSolicitacao,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados
from engenharia_dados.storage.silo_cliente import ClienteStorageLocal


def _criar_cliente(tmp_path: Path, *, ativar_demo: bool = True) -> tuple[TestClient, Path]:
    db_path = tmp_path / "teste.sqlite3"
    engine = criar_engine_banco(f"sqlite:///{db_path}", exibir_sql=False)
    storage = ClienteStorageLocal(tmp_path / "silo")
    cfg = Configuracao(
        DATABASE_URL=f"sqlite:///{db_path}",
        ADMIN_NOME="Admin Inicial",
        ADMIN_EMAIL="admin.inicial@seduc.mt.gov.br",
        ADMIN_SENHA="SenhaAdmin123!",
        ATIVAR_CONTAS_DEMO=ativar_demo,
    )
    cfg_dados = ConfiguracaoDados(DATABASE_URL=f"sqlite:///{db_path}", OPENAI_API_KEY=None)
    app = criar_app(engine=engine, storage=storage, config=cfg, config_dados=cfg_dados)
    return TestClient(app), db_path


def test_contratos_compartilhados_e_perfis_unificados():
    assert {item["id"] for item in SERVICES} == {
        item.value for item in CodigoServico if item != CodigoServico.OUTROS
    }
    assert set(STATUS) == {item.value for item in SituacaoSolicitacao}
    assert {p.value for p in PerfilUsuario} == {"cidadao", "servidor", "admin", "sistema"}
    assert {d.value for d in DecisaoRevisao} == {"aprovada", "reprovada", "correcao"}


def test_migration_003_contem_perfis_sessoes_e_triggers():
    sql = Path("engenharia_dados/banco/migrations/003_perfis_autenticacao_portal.sql").read_text(
        encoding="utf-8"
    )
    assert "003_perfis_autenticacao_portal" in sql
    assert "perfil IN ('cidadao', 'servidor', 'admin')" in sql
    assert "perfil IN ('servidor','admin')" in sql
    assert "CREATE TABLE IF NOT EXISTS public.sessoes_usuarios" in sql
    assert "dados_formulario jsonb" in sql


def test_meta_oculta_contas_demo_quando_desativado(tmp_path: Path):
    client, _ = _criar_cliente(tmp_path, ativar_demo=False)
    with client:
        resp = client.get("/api/meta")
        assert resp.status_code == 200
        data = resp.json()
        assert data["demo_accounts_enabled"] is False
        assert data["demo_accounts"] == []


def test_autenticacao_cadastro_cidadao_e_gestao_admin(tmp_path: Path):
    client, _ = _criar_cliente(tmp_path, ativar_demo=True)
    with client:
        meta = client.get("/api/meta").json()
        assert meta["demo_accounts_enabled"] is True
        assert {a["role"] for a in meta["demo_accounts"]} == {"cidadao", "servidor", "admin"}

        # Auto-cadastro de cidadão
        cad = client.post(
            "/api/auth/cadastro",
            json={
                "name": "Maria Silva",
                "email": "maria@exemplo.local",
                "password": "SenhaForte123",
                "phone": "65999990000",
            },
        )
        assert cad.status_code == 201
        assert cad.json()["user"]["role"] == "cidadao"

        # Cidadão não acessa gestão de usuários nem revisão
        assert client.get("/api/admin/usuarios").status_code == 403
        assert client.get("/api/revisoes").status_code == 403

        # Logout e login como admin inicial
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/me").status_code == 401

        login_admin = client.post(
            "/api/auth/login",
            json={"email": "admin.inicial@seduc.mt.gov.br", "password": "SenhaAdmin123!"},
        )
        assert login_admin.status_code == 200
        assert login_admin.json()["user"]["role"] == "admin"

        # Admin cria novo servidor e novo admin
        novo_srv = client.post(
            "/api/admin/usuarios",
            json={
                "name": "João Servidor",
                "email": "joao@seduc.mt.gov.br",
                "password": "SenhaServidor123",
                "role": "servidor",
            },
        )
        assert novo_srv.status_code == 201
        srv_id = novo_srv.json()["user"]["id"]

        novo_adm = client.post(
            "/api/admin/usuarios",
            json={
                "name": "Paula Admin",
                "email": "paula@seduc.mt.gov.br",
                "password": "SenhaAdmin456",
                "role": "admin",
            },
        )
        assert novo_adm.status_code == 201

        # Admin não pode criar cidadão por essa rota (usa /auth/cadastro)
        assert (
            client.post(
                "/api/admin/usuarios",
                json={
                    "name": "X",
                    "email": "x@x.local",
                    "password": "SenhaLonga123",
                    "role": "cidadao",
                },
            ).status_code
            == 422
        )

        # Desativar e reativar servidor
        desat = client.patch(f"/api/admin/usuarios/{srv_id}", json={"active": False})
        assert desat.status_code == 200
        assert desat.json()["user"]["active"] is False

        # Servidor desativado não consegue logar
        client.post("/api/auth/logout")
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "joao@seduc.mt.gov.br", "password": "SenhaServidor123"},
            ).status_code
            == 401
        )


def test_fluxo_completo_extracao_silo_revisao_entrega_chat_e_relatorios(tmp_path: Path):
    client, db_path = _criar_cliente(tmp_path, ativar_demo=True)
    with client:
        # 1. Cidadão 1 abre pedido com anexo JSON e conclui envio (dispara ProcessadorSolicitacaoDados)
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "cidadao@demo.local", "password": "demo1234"},
            ).status_code
            == 200
        )
        criado = client.post(
            "/api/solicitacoes",
            json={
                "service_id": "SED10",
                "purpose": "Conferência de documentos",
                "description": "Envio meu documento para conferência. CPF 123.456.789-01.",
                "student": "Lucas Oliveira",
                "relationship": "Mãe / pai",
                "fields": {
                    "ano_letivo": "2027",
                    "municipio": "Cuiabá",
                    "etapa": "Ensino Fundamental",
                    "serie": "6º ano",
                    "situacao": "Novo ingresso",
                },
                "client_token": "tok-idempotente-1",
            },
        )
        assert criado.status_code == 201
        req_id = criado.json()["id"]
        protocolo = criado.json()["protocol"]

        # Repetição com mesmo client_token não duplica
        repetido = client.post(
            "/api/solicitacoes",
            json={
                "service_id": "SED10",
                "purpose": "Conferência de documentos",
                "description": "Duplicado",
                "fields": {
                    "ano_letivo": "2027",
                    "municipio": "Cuiabá",
                    "etapa": "Ensino Fundamental",
                    "situacao": "Novo ingresso",
                },
                "client_token": "tok-idempotente-1",
            },
        )
        assert repetido.json()["id"] == req_id

        # Upload de anexo no Silo
        up = client.post(
            f"/api/solicitacoes/{req_id}/anexos",
            files=[("files", ("checklist.json", b'{"documento":"RG","valido":true}', "application/json"))],
        )
        assert up.status_code == 201
        anexo_id = up.json()["attachments"][0]["id"]

        # Download autorizado do anexo
        dl = client.get(f"/api/solicitacoes/{req_id}/anexos/{anexo_id}")
        assert dl.status_code == 200
        assert b'"documento":"RG"' in dl.content

        # Conclui envio -> executa extração multiformato + mascaramento PII + ExtracaoDocumento
        envio = client.post(f"/api/solicitacoes/{req_id}/envio", json={})
        assert envio.status_code == 200
        dados_cidadao = envio.json()
        assert dados_cidadao["status"] == "aguardando_revisao"
        assert "analysis" not in dados_cidadao
        assert dados_cidadao["response"] is None

        # Verifica persistência da extração na tabela extracoes_documentos
        with client.app.state.session_factory() as sessao:
            assert sessao.scalar(select(func.count(ExtracaoDocumento.id))) >= 1

        # 2. Outro cidadão NÃO acessa pedido nem protocolo no chat
        client.post("/api/auth/logout")
        client.post(
            "/api/auth/cadastro",
            json={"name": "Outro Cidadao", "email": "outro@demo.local", "password": "SenhaOutra123"},
        )
        assert client.get(f"/api/solicitacoes/{req_id}").status_code == 403
        assert client.get(f"/api/solicitacoes/{req_id}/anexos/{anexo_id}").status_code == 403
        chat_bloqueado = client.post("/api/chat/mensagens", json={"message": f"Qual a situação de {protocolo}?"})
        assert chat_bloqueado.status_code == 200
        assert "Não encontrei" in chat_bloqueado.json()["text"]

        # 3. Servidor pede complementação -> cidadão complementa -> versão incrementa -> servidor aprova
        client.post("/api/auth/logout")
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "servidor@demo.local", "password": "demo1234"},
            ).status_code
            == 200
        )
        fila = client.get("/api/revisoes")
        assert fila.status_code == 200
        assert any(item["id"] == req_id for item in fila.json()["items"])

        detalhe_srv = client.get(f"/api/solicitacoes/{req_id}").json()
        assert detalhe_srv["analysis"] is not None
        assert "123.456.789-01" not in str(detalhe_srv["analysis"]["dados_extraidos"])
        DicionarioResposta.model_validate(detalhe_srv["analysis"])

        # Conflito de versão recusado
        assert (
            client.post(
                f"/api/solicitacoes/{req_id}/revisoes",
                json={"version": 99, "decision": "aprovar", "reason": "ok", "text": "texto"},
            ).status_code
            == 409
        )

        # Solicitar complementação
        comp_req = client.post(
            f"/api/solicitacoes/{req_id}/revisoes",
            json={
                "version": 1,
                "decision": "complementar",
                "reason": "Envie comprovante de residência.",
                "text": "",
            },
        )
        assert comp_req.status_code == 200
        assert comp_req.json()["status"] == "aguardando_complementacao"

        # Cidadão envia complementação
        client.post("/api/auth/logout")
        client.post("/api/auth/login", json={"email": "cidadao@demo.local", "password": "demo1234"})
        comp = client.post(
            f"/api/solicitacoes/{req_id}/complementacoes",
            json={"text": "Endereço atualizado: Bairro Centro, Cuiabá."},
        )
        assert comp.status_code == 200
        assert comp.json()["version"] == 2
        assert comp.json()["status"] == "aguardando_revisao"

        # Admin (acesso total) aprova versão 2 -> cria EntregaResposta e libera ao cidadão
        client.post("/api/auth/logout")
        client.post("/api/auth/login", json={"email": "admin@demo.local", "password": "demo1234"})
        aprov = client.post(
            f"/api/solicitacoes/{req_id}/revisoes",
            json={
                "version": 2,
                "decision": "aprovar",
                "reason": "Documentação conferida e validada.",
                "text": "Seus documentos estão completos para a matrícula de 2027.",
            },
        )
        assert aprov.status_code == 200
        assert aprov.json()["status"] == "respondida"
        assert aprov.json()["response"]["text"] == "Seus documentos estão completos para a matrícula de 2027."

        # Cidadão vê resposta aprovada, avalia e consulta no chat
        client.post("/api/auth/logout")
        client.post("/api/auth/login", json={"email": "cidadao@demo.local", "password": "demo1234"})
        visao_cid = client.get(f"/api/solicitacoes/{req_id}").json()
        assert visao_cid["response"]["text"] == "Seus documentos estão completos para a matrícula de 2027."
        assert client.post(f"/api/solicitacoes/{req_id}/avaliacao", json={"rating": 5}).status_code == 200

        chat_ok = client.post("/api/chat/mensagens", json={"message": f"Status do {protocolo}"})
        assert chat_ok.status_code == 200
        assert chat_ok.json()["request_id"] == req_id

        # 4. Indicadores e relatório gerencial (revisão independente)
        client.post("/api/auth/logout")
        client.post("/api/auth/login", json={"email": "servidor@demo.local", "password": "demo1234"})
        ind = client.get("/api/indicadores")
        assert ind.status_code == 200
        assert ind.json()["total"] == 1
        assert ind.json()["completed"] == 1
        assert ind.json()["satisfaction"] == 5.0

        rel = client.post("/api/relatorios", json={"filters": {}})
        assert rel.status_code == 201
        rel_id = rel.json()["id"]
        rev_rel = client.post(
            f"/api/relatorios/{rel_id}/revisoes",
            json={
                "version": 1,
                "decision": "aprovar",
                "reason": "Indicadores conferidos.",
                "text": "Relatório gerencial aprovado.",
            },
        )
        assert rev_rel.status_code == 200
        assert rev_rel.json()["status"] == "aprovado"

        with client.app.state.session_factory() as sessao:
            assert sessao.scalar(select(func.count(EntregaResposta.id))) == 1
            assert sessao.scalar(select(func.count(RevisaoHumana.id))) == 2
            assert sessao.scalar(select(func.count(Conversa.id))) >= 2
            assert sessao.scalar(select(func.count(MensagemChat.id))) >= 4
            assert sessao.scalar(select(func.count(RelatorioGerencial.id))) == 1
            assert sessao.scalar(select(func.count(Pendencia.id))) >= 1
            assert sessao.scalar(select(func.count(Solicitacao.id))) == 1
