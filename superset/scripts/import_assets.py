from io import BytesIO
import json
import os
import re
from zipfile import ZipFile

from sqlalchemy.engine import make_url
import yaml

from validate_assets import ASSETS, EXPECTED_COUNTS, load_assets, validate


IMPORTS = (
    ('database', 'Database', ('databases/',)),
    ('dataset', 'SqlaTable', ('databases/', 'datasets/')),
    ('chart', 'Slice', ('databases/', 'datasets/', 'charts/')),
    ('dashboard', 'Dashboard', ('databases/', 'datasets/', 'charts/', 'dashboards/')),
)


def pack(assets, metadata_type, prefixes):
    uri = make_url(os.environ['SEDUC_ANALYTICS_URI'])
    if uri.get_backend_name() != 'postgresql' or not uri.password:
        raise ValueError('SEDUC_ANALYTICS_URI deve apontar ao PostgreSQL com a conta de leitura')
    uri = uri.update_query_dict({'options': '-c default_transaction_read_only=on'})
    passwords = {}
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as bundle:
        for path, asset in assets.items():
            if path == 'metadata.yaml':
                asset = dict(asset, type=metadata_type)
            elif not path.startswith(prefixes):
                continue
            elif path.startswith('databases/'):
                passwords[path] = uri.password
                # Superset espera uma senha mascarada para consultar o mapa de senhas.
                asset = dict(asset, sqlalchemy_uri=uri.set(password='XXXXXXXXXX').render_as_string(hide_password=False))
            elif path.startswith('datasets/'):
                asset = dict(asset, catalog=uri.database)
            bundle.writestr(f'dashboard/{path}', yaml.safe_dump(asset, allow_unicode=True, sort_keys=False))
    buffer.seek(0)
    return buffer, passwords


def require(response, context):
    if response.status_code >= 300:
        raise RuntimeError(f'{context} falhou (HTTP {response.status_code})')
    return response.get_json()


def main():
    from superset import db
    from superset.app import create_app

    assets = load_assets(ASSETS)
    validate(assets)
    origin = os.environ['SUPERSET_PUBLIC_ORIGIN'].rstrip('/')
    app = create_app()
    from superset.models.dashboard import Dashboard

    client = app.test_client()
    login = require(client.post('/api/v1/security/login', base_url=origin, json={
        'username': os.environ.get('SUPERSET_ADMIN_USERNAME', 'admin'),
        'password': os.environ['SUPERSET_ADMIN_PASSWORD'], 'provider': 'db',
    }), 'Autenticação de importação')
    headers = {'Authorization': f"Bearer {login['access_token']}", 'Referer': origin + '/'}
    csrf = require(client.get('/api/v1/security/csrf_token/', base_url=origin, headers=headers), 'CSRF')
    headers['X-CSRFToken'] = csrf['result']
    # Na 6.0, overwrite no dashboard não atualiza a configuração dos assets vinculados.
    for resource, metadata_type, prefixes in IMPORTS:
        bundle, passwords = pack(assets, metadata_type, prefixes)
        require(client.post(f'/api/v1/{resource}/import/', base_url=origin, headers=headers, data={
            'formData': (bundle, f'{resource}.zip'), 'overwrite': 'true',
            'passwords': json.dumps(passwords),
        }), f'Importação de {resource}')

    public_client = app.test_client(use_cookies=False)

    def validar_pagina(caminho):
        page = public_client.get(caminho, base_url=origin)
        nonce = re.search(r"script-src [^;]*'nonce-([^']+)'", page.headers.get('Content-Security-Policy', ''))
        if page.status_code != 200 or not nonce or page.get_data(as_text=True).count(f'nonce="{nonce[1]}"') != 2:
            raise RuntimeError(f'Os scripts de {caminho} precisam do nonce definido pela política de segurança.')
        if not page.cache_control.no_store:
            raise RuntimeError(f'A página {caminho} não deve ser armazenada em cache.')

    validar_pagina('/seduc/publico')
    layouts = {
        asset['slug']: asset['position'] for path, asset in assets.items() if path.startswith('dashboards/')
    }
    for key, slug in app.config['PUBLIC_DASHBOARDS'].items():
        expected_uuids = {
            node['meta']['uuid'] for node in layouts[slug].values()
            if isinstance(node, dict) and node.get('type') == 'CHART'
        }
        with app.app_context():
            dashboard = db.session.query(Dashboard).filter_by(slug=slug).one()
            dashboard_id = dashboard.id
            charts = [chart for chart in dashboard.slices if str(chart.uuid) in expected_uuids]
            chart_ids = [(chart.id, chart.datasource_id) for chart in charts]
            if not dashboard.published or len(chart_ids) != EXPECTED_COUNTS[slug]:
                raise RuntimeError(f'Quantidade de gráficos inesperada em {slug}')
            if len(charts) != len(dashboard.slices):
                # A importação do Superset acrescenta vínculos e pode preservar gráficos de layouts anteriores.
                dashboard.slices = charts
                db.session.commit()
        require(client.post(f'/api/v1/dashboard/{dashboard_id}/embedded', base_url=origin, headers=headers,
                            json={'allowed_domains': []}), 'Configuração da incorporação')
        validar_pagina(f'/seduc/publico/{key}?incorporado=1')
        session = require(public_client.get(f'/seduc/publico/token/{key}', base_url=origin,
                                            headers={'Sec-Fetch-Site': 'same-origin'}), 'Token público')
        frame = public_client.get(f'/embedded/{session["embedId"]}', base_url=origin,
                                  headers={'Referer': f'{origin}/seduc/publico/{key}'})
        if frame.status_code != 200 or 'frame-ancestors http: https:' not in frame.headers.get('Content-Security-Policy', ''):
            raise RuntimeError(f'Incorporação externa indisponível em {slug}')
        guest_headers = {app.config['GUEST_TOKEN_HEADER_NAME']: session['token'], 'Referer': origin + '/'}
        for chart_id, dataset_id in chart_ids:
            chart = require(client.get(f'/api/v1/chart/{chart_id}', base_url=origin, headers=headers),
                            'Leitura de gráfico')['result']
            query = json.loads(chart['query_context'])
            query['force'] = True
            query['datasource'] = {'id': dataset_id, 'type': 'table'}
            query['form_data'].update(datasource=f'{dataset_id}__table', dashboardId=dashboard_id, slice_id=chart_id)
            result = require(public_client.post('/api/v1/chart/data', base_url=origin, headers=guest_headers,
                                                json=query), f'Consulta pública do gráfico {chart_id}')
            if not result.get('result') or any(entry.get('error') for entry in result['result']):
                raise RuntimeError(f'Gráfico {chart_id} não executou a consulta')
        print(f'{slug}: {len(chart_ids)} consultas verificadas sem login', flush=True)


if __name__ == '__main__':
    main()
