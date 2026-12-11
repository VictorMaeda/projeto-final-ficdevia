"""Persistência real, importação e concorrência sem acessar o .env da equipe."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
from sqlalchemy import func, inspect, select, text

from backend.banco.conexao import criar_engine_banco, criar_fabrica_sessao
from backend.banco.migracoes import TABELAS_RENOMEADAS, migrar_nomes_tabelas
from backend.banco.modelos import Anexo, DicionarioRespostaTabela, Solicitacao, Solicitante
from backend.banco.modelos_portal import ControleProtocolos, DadosSolicitacao
from backend.domain import seed_data
from backend.integracao_dados import resposta_publica_da_solicitacao
from backend.sql_repository import SQLRepository


@pytest.fixture
def sql_target(tmp_path):
    return tmp_path, f"sqlite:///{tmp_path / 'portal.sqlite3'}"


def test_json_import_preserves_every_record_and_upload_and_is_only_done_once(sql_target):
    directory, url = sql_target
    original = seed_data()
    original['reports'] = [{
        'id': 'relatorio-teste', 'title': 'Relatório preservado', 'created_at': original['requests'][0]['created_at'],
        'created_by': 'Rafael Costa', 'version': 1, 'status': 'aguardando_revisao',
        'text': 'Relatório fictício', 'snapshot': {'total': 36, 'filters': {'categoria': 'SED01'}},
        'reviews': [], 'mode': 'demonstracao',
    }]
    (directory / 'uploads').mkdir()
    content = b'{"ficticio": true}'
    upload = directory / 'uploads' / 'arquivo-preservado.json'
    upload.write_bytes(content)
    original['requests'][0]['attachments'].append({
        'id': 'arquivo-teste', 'name': 'exemplo.json', 'size': len(content),
        'storage_name': upload.name, 'uploaded_at': original['requests'][0]['created_at'],
        'status': 'Recebido · aguardando conferência',
    })
    legacy = directory / 'demo.json'
    legacy.write_text(json.dumps(original, ensure_ascii=False), encoding='utf-8')
    original_bytes = legacy.read_bytes()
    repository = SQLRepository(directory, url)
    try:
        assert repository.snapshot() == original
        with repository.factory() as session:
            assert session.scalar(select(func.count(Solicitacao.id))) == 36
            assert session.scalar(select(func.count(DadosSolicitacao.solicitacao_id))) == 36
            assert session.scalar(select(func.count(DicionarioRespostaTabela.id))) == 36
            attachment = session.scalar(select(Anexo))
            assert attachment.sha256 == hashlib.sha256(content).hexdigest()
            assert attachment.solicitacao_id is not None
        assert legacy.read_bytes() == original_bytes
        assert upload.read_bytes() == content
        assert len(list((directory / 'backups').glob('demo-antes-sql-*.json'))) == 1
        with repository.transaction() as data:
            data['requests'][0]['rating'] = 2
    finally:
        repository.close()
    restored = SQLRepository(directory, url)
    try:
        assert len(restored.snapshot()['requests']) == 36
        assert restored.snapshot()['requests'][0]['rating'] == 2
        assert len(list((directory / 'backups').glob('demo-antes-sql-*.json'))) == 1
    finally:
        restored.close()


def test_failed_sql_transaction_keeps_previous_committed_data(sql_target):
    directory, url = sql_target
    repository = SQLRepository(directory, url)
    try:
        before = repository.snapshot()
        with pytest.raises(RuntimeError):
            with repository.transaction() as data:
                data['requests'][0]['rating'] = 1
                data['next_protocol'] += 1
                raise RuntimeError('Falha simulada')
        assert repository.snapshot() == before
    finally:
        repository.close()


def test_first_preview_json_without_dictionary_versions_is_imported(sql_target):
    directory, url = sql_target
    data = seed_data()
    for record in data['requests']:
        current = record['analysis']
        record['analysis'] = {key: current[key] for key in (
            'dados_extraidos', 'fontes', 'minuta_resposta', 'pendencias',
            'resultado_proposto', 'mode',
        )}
        record['analysis']['verificacoes'] = ['Informação do formulário recebida.']
    original = json.dumps(data, ensure_ascii=False).encode()
    (directory / 'demo.json').write_bytes(original)
    repository = SQLRepository(directory, url)
    try:
        restored = repository.snapshot()
        assert len(restored['requests']) == 36
        for before, after in zip(data['requests'], restored['requests']):
            assert after['fields'] == before['fields']
            assert after['history'] == before['history']
            assert after['reviews'] == before['reviews']
            assert after['analysis']['versao'] == after['version']
            assert after['analysis']['verificacoes'][0]['descricao'] == 'Informação do formulário recebida.'
            if after['response']:
                assert resposta_publica_da_solicitacao(after)['text'] == before['response']['text']
        assert (directory / 'demo.json').read_bytes() == original
    finally:
        repository.close()


def test_missing_legacy_upload_rolls_back_the_whole_import(sql_target):
    directory, url = sql_target
    data = seed_data()
    data['requests'][-1]['attachments'].append({
        'id': 'ausente', 'name': 'ausente.txt', 'size': 1, 'storage_name': 'ausente.txt',
        'uploaded_at': data['requests'][-1]['created_at'], 'status': 'Recebido',
    })
    (directory / 'demo.json').write_text(json.dumps(data), encoding='utf-8')
    with pytest.raises(ValueError, match='Anexo de origem ausente'):
        SQLRepository(directory, url)
    engine = criar_engine_banco(url, exibir_sql=False)
    try:
        with criar_fabrica_sessao(engine)() as session:
            assert session.scalar(select(func.count(Solicitacao.id))) == 0
            assert session.scalar(select(func.count(Solicitante.id))) == 0
            assert session.get(ControleProtocolos, 1) is None
    finally:
        engine.dispose()


def test_two_instances_serialize_writes_and_do_not_lose_updates(sql_target):
    directory, url = sql_target
    first = SQLRepository(directory, url, seed_demo=False)
    second = SQLRepository(directory, url, seed_demo=False)
    def reserve(index):
        repository = first if index % 2 else second
        with repository.transaction() as data:
            number = data['next_protocol']
            data['next_protocol'] += 1
            return number
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            numbers = list(pool.map(reserve, range(18)))
        assert sorted(numbers) == list(range(1, 19))
        assert first.snapshot()['next_protocol'] == second.snapshot()['next_protocol'] == 19
    finally:
        first.close()
        second.close()


def test_conflicting_protocol_does_not_overwrite_existing_sql_data(sql_target):
    directory, url = sql_target
    repository = SQLRepository(directory, url, seed_demo=False)
    try:
        with repository.factory.begin() as session:
            person = Solicitante(nome='Pessoa já existente', identificador_externo='existente', perfil='cidadao')
            session.add(person)
            session.flush()
            session.add(Solicitacao(protocolo=seed_data()['requests'][0]['protocol'], solicitante_id=person.id))
        with pytest.raises(ValueError, match='Protocolo do JSON já existe'):
            with repository.transaction() as data:
                data['requests'].append(deepcopy(seed_data()['requests'][0]))
        with repository.factory() as session:
            assert session.scalar(select(func.count(Solicitacao.id))) == 1
            assert session.scalar(select(func.count(DadosSolicitacao.solicitacao_id))) == 0
    finally:
        repository.close()


def test_old_table_names_are_migrated_without_changing_records(sql_target):
    directory, url = sql_target
    repository = SQLRepository(directory, url)
    before = repository.snapshot()
    repository.close()
    engine = criar_engine_banco(url, exibir_sql=False)
    try:
        with engine.begin() as connection:
            for old, new in TABELAS_RENOMEADAS.items():
                connection.execute(text(f'ALTER TABLE "{new}" RENAME TO "{old}"'))
        restored = SQLRepository(directory, url)
        try:
            assert restored.snapshot() == before
            names = set(inspect(restored.engine).get_table_names())
            assert not names.intersection(TABELAS_RENOMEADAS)
            assert set(TABELAS_RENOMEADAS.values()).issubset(names)
            migrar_nomes_tabelas(restored.engine)
            assert restored.snapshot() == before
        finally:
            restored.close()
    finally:
        engine.dispose()


def test_rename_conflict_preserves_all_existing_tables(sql_target):
    _, url = sql_target
    engine = criar_engine_banco(url, exibir_sql=False)
    try:
        with engine.begin() as connection:
            for name in ('web_estado', 'web_relatorios', 'relatorios'):
                connection.execute(text(f'CREATE TABLE "{name}" (id INTEGER PRIMARY KEY)'))
                connection.execute(text(f'INSERT INTO "{name}" (id) VALUES (7)'))
        with pytest.raises(ValueError, match='nomes de tabelas já utilizados'):
            migrar_nomes_tabelas(engine)
        with engine.connect() as connection:
            assert set(inspect(connection).get_table_names()) == {'web_estado', 'web_relatorios', 'relatorios'}
            for name in ('web_estado', 'web_relatorios', 'relatorios'):
                assert connection.scalar(text(f'SELECT id FROM "{name}"')) == 7
    finally:
        engine.dispose()


def test_legacy_staff_profiles_are_unified_without_changing_person_ids(sql_target):
    directory, url = sql_target
    repository = SQLRepository(directory, url, seed_demo=False)
    try:
        with repository.factory.begin() as session:
            for profile in ('revisor', 'gestor', 'cidadao'):
                session.add(Solicitante(nome='Pessoa fictícia', identificador_externo=profile, perfil=profile))
        with repository.factory() as session:
            before = {person.identificador_externo: person.id for person in session.scalars(select(Solicitante))}
    finally:
        repository.close()
    restored = SQLRepository(directory, url, seed_demo=False)
    try:
        with restored.factory() as session:
            people = {person.identificador_externo: person for person in session.scalars(select(Solicitante))}
            assert {key: person.id for key, person in people.items()} == before
            assert people['revisor'].perfil == people['gestor'].perfil == 'servidor'
            assert people['cidadao'].perfil == 'cidadao'
    finally:
        restored.close()
