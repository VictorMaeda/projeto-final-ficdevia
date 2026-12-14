"""Regressões de consultas: reduzir viagens sem perder isolamento ou resultados."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, select

from backend.banco.modelos import (
    DicionarioRespostaTabela, EntregaResposta, RevisaoHumana, SessaoUsuario,
    Solicitacao, Usuario,
)
from backend.servicos.autenticacao import criar_usuario
from engenharia_dados.banco.modelos_dados import DimServicoSeduc
from testes.test_integracao_web_dados import _criar_cliente


def _medir_selects(client, path):
    statements = []
    def registrar(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith('SELECT'):
            statements.append(statement)
    engine = client.app.state.engine
    event.listen(engine, 'before_cursor_execute', registrar)
    try:
        response = client.get(path)
    finally:
        event.remove(engine, 'before_cursor_execute', registrar)
    assert response.status_code == 200
    return response.json(), statements


def test_resumos_tem_duas_consultas_e_preservam_dados_atuais_e_permissoes(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    with client:
        with client.app.state.session_factory.begin() as session:
            owner = session.get(Usuario, 'demo-cidadao')
            other = criar_usuario(session, nome='Outro cidadão', email='outro@example.com',
                senha='SenhaTeste123!', perfil='cidadao')
            first = Solicitacao(protocolo='PERF-001', solicitante_id=owner.solicitante_id,
                categoria='SED01', situacao='aguardando_revisao', estudante='Estudante da conta',
                dados_formulario={'escola': 'Dado do formulário'})
            second = Solicitacao(protocolo='PERF-002', solicitante_id=other.solicitante_id,
                categoria='SED02', situacao='recebida')
            session.add_all([first, second]); session.flush()
            first_id = first.id
        client.post('/api/auth/login', json={'email': 'cidadao@demo.local', 'password': 'demo1234'})
        data, statements = _medir_selects(client, '/api/solicitacoes?resumo=true')
        assert len(statements) == 2  # autenticação e lista com solicitante no mesmo SELECT
        assert [item['protocol'] for item in data['items']] == ['PERF-001']
        assert data['items'][0]['student'] == 'Estudante da conta'
        assert not {'analysis', 'history', 'attachments', 'fields'} & data['items'][0].keys()
        assert all('dados_formulario' not in sql and 'anexos' not in sql for sql in statements)
        assert client.get('/api/revisoes?resumo=true').status_code == 403
        # O detalhe continua completo; o resumo não substitui o contrato individual.
        full = client.get(f'/api/solicitacoes/{first_id}').json()
        assert full['fields'] == {'escola': 'Dado do formulário'}
        assert {'history', 'attachments'} <= full.keys()
        with client.app.state.session_factory.begin() as session:
            session.get(Solicitacao, first_id).situacao = 'aguardando_complementacao'
        fresh, _ = _medir_selects(client, '/api/solicitacoes?resumo=true')
        assert fresh['items'][0]['status'] == 'aguardando_complementacao'
        client.post('/api/auth/logout')
        client.post('/api/auth/login', json={'email': 'servidor@demo.local', 'password': 'demo1234'})
        all_items, queries = _medir_selects(client, '/api/solicitacoes?resumo=true')
        assert len(all_items['items']) == 2 and len(queries) == 2
        queue, queries = _medir_selects(client, '/api/revisoes?resumo=true')
        assert queue['items'] == [] and len(queries) == 2
        with client.app.state.session_factory.begin() as session:
            session.get(Solicitacao, first_id).situacao = 'aguardando_revisao'
        queue, queries = _medir_selects(client, '/api/revisoes?resumo=true')
        assert [item['protocol'] for item in queue['items']] == ['PERF-001']
        assert len(queries) == 2


@pytest.mark.parametrize('invalidacao', ['expirada', 'revogada', 'usuario_inativo'])
def test_autenticacao_em_um_select_mantem_invalidacoes(tmp_path, invalidacao):
    client, _ = _criar_cliente(tmp_path)
    with client:
        client.post('/api/auth/login', json={'email': 'cidadao@demo.local', 'password': 'demo1234'})
        _, queries = _medir_selects(client, '/api/auth/me')
        assert len(queries) == 1
        with client.app.state.session_factory.begin() as session:
            registro = session.scalar(select(SessaoUsuario))
            if invalidacao == 'expirada':
                registro.expira_em = datetime.now(UTC) - timedelta(seconds=1)
            elif invalidacao == 'revogada':
                registro.revogado_em = datetime.now(UTC)
            else:
                session.get(Usuario, 'demo-cidadao').ativo = False
        assert client.get('/api/auth/me').status_code == 401


def test_indicadores_filtram_no_sql_com_fuso_e_primeira_entrega(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    engine = client.app.state.engine
    engine.update_execution_options(schema_translate_map={'analytics_gold': None})
    DimServicoSeduc.__table__.create(engine, checkfirst=True)
    with client:
        with client.app.state.session_factory.begin() as session:
            session.add(DimServicoSeduc(codigo='SED01', nome='Matrícula', descricao='Serviço no SQL.', publico_alvo='Estudantes'))
            owner = session.get(Usuario, 'demo-cidadao')
            cases = [
                ('ANTES', '2026-12-13T03:59:59+00:00', 'SED01', None),
                ('INICIO', '2026-12-13T04:00:00+00:00', 'SED01', 5),
                ('FIM', '2026-12-14T03:59:59+00:00', 'SED01', 3),
                ('DEPOIS', '2026-12-14T04:00:00+00:00', 'SED01', None),
                ('OUTRO', '2026-12-13T15:00:00+00:00', 'SED02', None),
            ]
            for name, when, category, rating in cases:
                criado = datetime.fromisoformat(when)
                sol = Solicitacao(protocolo=f'DATA-{name}', solicitante_id=owner.solicitante_id,
                    categoria=category, criado_em=criado, avaliacao=rating,
                    situacao='respondida' if rating else 'recebida')
                session.add(sol); session.flush()
                if not rating:
                    continue
                duracao = 2 if name == 'INICIO' else 4
                # Duas entregas provam que a métrica continua usando a primeira.
                for version, hours in [(1, duracao), (2, duracao + 5)]:
                    dic = DicionarioRespostaTabela(solicitacao_id=sol.id, versao=version,
                        categoria=category, situacao='respondida', dados_json={})
                    session.add(dic); session.flush()
                    review = RevisaoHumana(solicitacao_id=sol.id, dicionario_id=dic.id,
                        decisao='aprovada', revisor_id='demo-servidor', versao_revisada=version)
                    session.add(review); session.flush()
                    session.add(EntregaResposta(revisao_id=review.id, resposta_publica='Texto da entrega de teste.',
                        entregue_em=criado + timedelta(hours=hours), chave_idempotencia=f'{name}-{version}'))
        client.get('/api/servicos')  # aquece apenas os metadados de estrutura
        client.post('/api/auth/login', json={'email': 'servidor@demo.local', 'password': 'demo1234'})
        result, queries = _medir_selects(client, '/api/indicadores?inicio=2026-12-13&fim=2026-12-13&categoria=SED01')
        assert len(queries) == 4  # auth, recorte projetado, catálogo, versão de auditoria
        assert result['total'] == 2 and result['completed'] == 2
        assert result['average_hours'] == 3 and result['average_hours_count'] == 2
        assert result['satisfaction'] == 4 and result['rating_count'] == 2
        assert result['volume'] == [{'label': '2026-12-13', 'count': 2}]
        assert result['categories'][0]['count'] == 2
        assert all('dados_formulario' not in sql for sql in queries)
        assert 'Server-Timing' in client.get('/api/meta').headers
