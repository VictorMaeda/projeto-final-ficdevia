from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener

from educacao import provisionar_censo, provisionar_ideb
from paineis import ATENDIMENTO, ORIGENS_LOCAIS

HERE = Path(__file__).resolve().parent
ORIGIN = 'http://127.0.0.1:5500'
SUPERSET = 'http://127.0.0.1:8088'
SLUG = ATENDIMENTO
DATASET = 'Indicadores gerenciais SEDUC'
TITLES = ('Solicitações por mês', 'Solicitações por ano',
          'Solicitações por situação atual', 'Solicitações por serviço', 'Tempo até a resolução')
PERIOD_DIMENSIONS = ('mes_recebimento', 'ano_recebimento')
DIMENSIONS = (*PERIOD_DIMENSIONS, 'situacao_atual', 'servico', 'faixa_tempo')
DESCRIPTIONS = {
    'mes_recebimento': 'Solicitações pela data de recebimento, agrupadas por mês em ordem cronológica.',
    'ano_recebimento': 'Solicitações pela data de recebimento, agrupadas por ano em ordem cronológica.',
    'faixa_tempo': ('Tempo entre o recebimento e a primeira entrega válida. Na ausência de entrega, '
                    'usa a primeira transição registrada para Respondida das solicitações nesse estado.'),
}
METRIC = {
    'expressionType': 'SIMPLE', 'column': {'column_name': 'quantidade', 'type': 'BIGINT'},
    'aggregate': 'SUM', 'label': 'Solicitações', 'hasCustomLabel': True,
    'optionName': 'metric_solicitacoes', 'sqlExpression': None,
}


def read_env():
    return dict(
        line.split('=', 1)
        for line in (HERE / '.env.local').read_text(encoding='utf-8-sig').splitlines()
        if '=' in line and not line.lstrip().startswith('#')
    )


def database_uri(settings):
    uri = os.environ.get('SEDUC_SQLALCHEMY_URI') or settings.get('SEDUC_SQLALCHEMY_URI')
    if uri:
        parts = urlsplit(uri)
        if parts.scheme not in {'postgresql', 'postgresql+psycopg2'}:
            raise SystemExit('SEDUC_SQLALCHEMY_URI deve apontar para PostgreSQL.')
        options = dict(parse_qsl(parts.query, keep_blank_values=True))
        options['options'] = (options.get('options', '') + ' -c default_transaction_read_only=on').strip()
        return urlunsplit(parts._replace(query=urlencode(options, quote_via=quote)))
    keys = ('SEDUC_DB_HOST', 'SEDUC_DB_NAME', 'SEDUC_DB_USER', 'SEDUC_DB_PASSWORD')
    missing = [name for name in keys if not settings.get(name)]
    if missing:
        raise SystemExit('Preencha em .env.local: ' + ', '.join(missing))
    host, database, user, password = (settings[name] for name in keys)
    if ':' in host and not host.startswith('['):
        host = f'[{host}]'
    port = settings.get('SEDUC_DB_PORT') or '5432'
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise SystemExit('SEDUC_DB_PORT deve ser uma porta TCP válida.')
    options = urlencode({
        'sslmode': settings.get('SEDUC_DB_SSLMODE') or 'prefer',
        'options': '-c default_transaction_read_only=on',
    }, quote_via=quote)
    return (f'postgresql+psycopg2://{quote(user, safe="")}:{quote(password, safe="")}'
            f'@{host}:{port}/{quote(database, safe="")}?{options}')


class Superset:
    def __init__(self, secret):
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.headers = {'Content-Type': 'application/json', 'Referer': SUPERSET + '/'}
        login = self.call('security/login', 'POST', {
            'username': 'admin', 'password': secret, 'provider': 'db', 'refresh': False,
        })
        self.headers['Authorization'] = 'Bearer ' + login['access_token']
        self.headers['X-CSRFToken'] = self.call('security/csrf_token/')['result']

    def call(self, path, method='GET', body=None):
        payload = json.dumps(body).encode() if body is not None else None
        request = Request(f'{SUPERSET}/api/v1/{path}', data=payload, headers=self.headers, method=method)
        try:
            with self.opener.open(request, timeout=45) as response:
                return json.load(response)
        except HTTPError as error:
            raw = error.read().decode(errors='replace')
            # A mensagem do cadastro de conexão pode conter dados da URI.
            if path.startswith('database/') and method != 'GET':
                raw = 'A operação de conexão foi recusada.'
            raise RuntimeError(f'{method} {path.split("?")[0]}: HTTP {error.code} {raw[:700]}') from None

    def find(self, resource, field, value):
        query = {'filters': [{'col': field, 'opr': 'eq', 'value': value}]}
        matches = self.call(f'{resource}/?q={quote(json.dumps(query))}')['result']
        if len(matches) > 1:
            raise RuntimeError(f'Registro ambíguo em {resource}: {value}')
        return matches[0]['id'] if matches else None

    def save(self, resource, payload, existing=None):
        if existing is not None:
            self.call(f'{resource}/{existing}', 'PUT', payload)
            return existing
        return self.call(f'{resource}/', 'POST', payload)['id']


def layout(chart_ids, titles, dashboard_title, rows):
    result = {
        'DASHBOARD_VERSION_KEY': 'v2',
        'ROOT_ID': {'id': 'ROOT_ID', 'type': 'ROOT', 'children': ['GRID_ID']},
        'GRID_ID': {'id': 'GRID_ID', 'type': 'GRID', 'children': [], 'parents': ['ROOT_ID']},
        'HEADER_ID': {'id': 'HEADER_ID', 'type': 'HEADER', 'meta': {'text': dashboard_title}},
    }
    for row_index, placements in enumerate(rows):
        row_name = f'ROW-{row_index}'
        result['GRID_ID']['children'].append(row_name)
        result[row_name] = {
            'id': row_name, 'type': 'ROW', 'children': [f'CHART-{chart_ids[i]}' for i, _, _ in placements],
            'parents': ['ROOT_ID', 'GRID_ID'], 'meta': {'background': 'BACKGROUND_TRANSPARENT'},
        }
        for index, width, height in placements:
            chart_id = chart_ids[index]
            key = f'CHART-{chart_id}'
            result[key] = {
                'id': key, 'type': 'CHART', 'children': [],
                'parents': ['ROOT_ID', 'GRID_ID', row_name],
                'meta': {'chartId': chart_id, 'width': width, 'height': height,
                         'sliceName': titles[index]},
            }
    return result


def chart_settings(dataset_id, dimension):
    duration = dimension == 'faixa_tempo'
    period = dimension in PERIOD_DIMENSIONS
    monthly = dimension == 'mes_recebimento'
    display_order = period or duration
    required_column = 'dia_recebimento' if period else dimension if duration else None
    predicate = [{'col': required_column, 'op': 'IS NOT NULL'}] if required_column else []
    form = {
        'datasource': f'{dataset_id}__table', 'viz_type': 'echarts_timeseries_bar',
        'x_axis': dimension, 'metrics': [METRIC], 'groupby': [], 'row_limit': 10000 if period else 50,
        'time_range': 'No filter', 'granularity_sqla': 'dia_recebimento',
        'orientation': 'vertical' if display_order else 'horizontal',
        'show_value': not monthly, 'show_legend': False, 'color_scheme': 'seduc_mt',
        'x_axis_sort': 'name' if display_order else 'value', 'x_axis_sort_asc': display_order,
        'zoomable': monthly,
        'xAxisLabelRotation': 0, 'y_axis_format': ',d', 'truncateYAxis': False,
        'adhoc_filters': ([{'expressionType': 'SIMPLE', 'subject': required_column,
                            'operator': 'IS NOT NULL', 'comparator': None, 'clause': 'WHERE',
                            'filterOptionName': f'com_{required_column}'}] if required_column else []),
    }
    query = {
        'datasource': {'id': dataset_id, 'type': 'table'},
        'force': False, 'result_format': 'json', 'result_type': 'full', 'form_data': form,
        'queries': [{
            'columns': [dimension], 'metrics': [METRIC], 'filters': predicate,
            'orderby': [[dimension, True]] if display_order else [[METRIC, False]],
            'extras': {'having': '', 'where': ''}, 'row_limit': form['row_limit'], 'order_desc': not display_order,
            'time_range': 'No filter', 'granularity': 'dia_recebimento', 'post_processing': [],
        }],
    }
    return form, query


def select_filters(dataset_id, columns):
    scope = {'rootPath': ['ROOT_ID'], 'excluded': []}
    return [
        {'id': f'NATIVE_FILTER-{column}', 'name': label,
         'filterType': 'filter_select', 'type': 'NATIVE_FILTER',
         'targets': [{'datasetId': dataset_id, 'column': {'name': column}}],
         'scope': scope, 'cascadeParentIds': [], 'controlValues': {'multiSelect': True},
         'defaultDataMask': {'extraFormData': {}, 'filterState': {}, 'ownState': {}}}
        for column, label in columns
    ]


def native_filters(dataset_id):
    return select_filters(dataset_id, [('situacao_atual', 'Situação'), ('servico', 'Serviço')]) + [
        {'id': 'NATIVE_FILTER-periodo', 'name': 'Período de recebimento', 'filterType': 'filter_time',
         'type': 'NATIVE_FILTER', 'targets': [{}],
         'scope': {'rootPath': ['ROOT_ID'], 'excluded': []}, 'cascadeParentIds': [],
         'controlValues': {}, 'defaultDataMask': {'extraFormData': {}, 'filterState': {}, 'ownState': {}}}
    ]


def publicar(api, dashboard_id, position, filters):
    api.call(f'dashboard/{dashboard_id}', 'PUT', {
        'position_json': json.dumps(position),
        'json_metadata': json.dumps({'positions': position, 'native_filter_configuration': filters,
                                     'chart_configuration': {}, 'color_scheme': 'seduc_mt'}),
        'published': True,
    })
    api.call(f'dashboard/{dashboard_id}/embedded', 'POST', {'allowed_domains': list(ORIGENS_LOCAIS)})
    print(f'Dashboard {dashboard_id} disponível para incorporação em {ORIGIN}', flush=True)


def provisionar_atendimento(api, database_id):
    dataset_id = api.find('dataset', 'table_name', DATASET)
    sql = (HERE / 'dataset.sql').read_text(encoding='utf-8').strip()
    if dataset_id is None:
        dataset_id = api.save('dataset', {
            'database': database_id, 'table_name': DATASET, 'schema': 'public', 'sql': sql,
        })
    dataset = api.call(f'dataset/{dataset_id}')['result']
    columns = {column['column_name'] for column in dataset.get('columns', [])}
    api.call(f'dataset/{dataset_id}', 'PUT', {'main_dttm_col': 'dia_recebimento', 'sql': sql})
    if not {'dia_recebimento', *PERIOD_DIMENSIONS}.issubset(columns):
        api.call(f'dataset/{dataset_id}/refresh', 'PUT', {})
    print(f'Dataset agregado: {dataset_id}', flush=True)

    dashboard_id = api.find('dashboard', 'slug', SLUG)
    if dashboard_id is None:
        dashboard_id = api.save('dashboard', {
            'dashboard_title': 'Painel de atendimento SEDUC', 'slug': SLUG, 'published': True,
        })
    chart_ids = []
    for title, dimension in zip(TITLES, DIMENSIONS, strict=True):
        form, query = chart_settings(dataset_id, dimension)
        existing_chart = api.find('chart', 'slice_name', title)
        if existing_chart is None and dimension == 'faixa_tempo':
            existing_chart = api.find('chart', 'slice_name', 'Tempo até a primeira entrega')
        chart_id = api.save('chart', {
            'slice_name': title, 'datasource_id': dataset_id, 'datasource_type': 'table',
            'viz_type': form['viz_type'], 'params': json.dumps(form), 'query_context': json.dumps(query),
            'dashboards': [dashboard_id],
            'description': DESCRIPTIONS.get(dimension, ''),
        }, existing_chart)
        chart_ids.append(chart_id)
        rows = api.call('chart/data', 'POST', query)['result'][0]['data']
        total = sum((row.get('Solicitações') or 0) for row in rows)
        print(f'Gráfico {chart_id}: {title} ({len(rows)} grupos, total {total})', flush=True)

    position = layout(chart_ids, TITLES, 'Painel de atendimento SEDUC',
                      [[(0, 8, 54), (1, 4, 54)], [(2, 6, 50), (3, 6, 50)], [(4, 12, 45)]])
    publicar(api, dashboard_id, position, native_filters(dataset_id))


def main():
    settings = read_env()
    api = Superset(settings['SUPERSET_ADMIN_PASSWORD'])
    database_name = 'SEDUC · indicadores operacionais'
    database_id = api.find('database', 'database_name', database_name)
    if database_id is None:
        database_id = api.save('database', {
            'database_name': database_name, 'sqlalchemy_uri': database_uri(settings),
            'allow_dml': False, 'expose_in_sqllab': False,
        })
    print(f'Conexão de indicadores: {database_id}', flush=True)

    # Cada painel pode ser atualizado mesmo se a fonte de outro estiver indisponível.
    provisoes = [
        ('Censo Escolar', lambda: provisionar_censo(api, database_id, layout, select_filters, publicar)),
        ('Ideb', lambda: provisionar_ideb(api, database_id, layout, select_filters, publicar)),
        ('Atendimento', lambda: provisionar_atendimento(api, database_id)),
    ]
    falhas = []
    for nome, provisionar in provisoes:
        try:
            provisionar()
        except RuntimeError as erro:
            print(f'{nome}: {erro}', flush=True)
            falhas.append(nome)
    if falhas:
        raise SystemExit('Painéis com falha: ' + ', '.join(falhas))


if __name__ == '__main__':
    main()
