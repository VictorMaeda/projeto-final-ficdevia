from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPCookieProcessor, Request, build_opener

HERE = Path(__file__).resolve().parent
ORIGIN = 'http://127.0.0.1:5500'
SUPERSET = 'http://127.0.0.1:8088'
SLUG = 'seduc-atendimento-gestor'
DATASET = 'Indicadores gerenciais SEDUC'
TITLES = ('Solicitações por situação atual', 'Solicitações por serviço', 'Tempo até a resolução')
DIMENSIONS = ('situacao_atual', 'servico', 'faixa_tempo')
METRIC = {
    'expressionType': 'SIMPLE', 'column': {'column_name': 'quantidade', 'type': 'BIGINT'},
    'aggregate': 'SUM', 'label': 'Solicitações', 'hasCustomLabel': True,
    'optionName': 'metric_solicitacoes', 'sqlExpression': None,
}


def read_env():
    return dict(
        line.split('=', 1)
        for line in (HERE / '.env.local').read_text(encoding='utf-8').splitlines()
        if line and not line.startswith('#')
    )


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


def layout(chart_ids):
    result = {
        'DASHBOARD_VERSION_KEY': 'v2',
        'ROOT_ID': {'id': 'ROOT_ID', 'type': 'ROOT', 'children': ['GRID_ID']},
        'GRID_ID': {'id': 'GRID_ID', 'type': 'GRID', 'children': ['ROW-top', 'ROW-bottom'], 'parents': ['ROOT_ID']},
        'HEADER_ID': {'id': 'HEADER_ID', 'type': 'HEADER', 'meta': {'text': 'Painel de atendimento SEDUC'}},
    }
    for row_name, placements in (('ROW-top', [(0, 6), (1, 6)]), ('ROW-bottom', [(2, 12)])):
        result[row_name] = {
            'id': row_name, 'type': 'ROW', 'children': [f'CHART-{chart_ids[i]}' for i, width in placements],
            'parents': ['ROOT_ID', 'GRID_ID'], 'meta': {'background': 'BACKGROUND_TRANSPARENT'},
        }
        for index, width in placements:
            chart_id = chart_ids[index]
            key = f'CHART-{chart_id}'
            result[key] = {
                'id': key, 'type': 'CHART', 'children': [],
                'parents': ['ROOT_ID', 'GRID_ID', row_name],
                'meta': {'chartId': chart_id, 'width': width, 'height': 50 if width == 6 else 45,
                         'sliceName': TITLES[index]},
            }
    return result


def chart_settings(dataset_id, dimension, display_order):
    duration = dimension == 'faixa_tempo'
    predicate = [{'col': 'faixa_tempo', 'op': 'IS NOT NULL'}] if duration else []
    form = {
        'datasource': f'{dataset_id}__table', 'viz_type': 'echarts_timeseries_bar',
        'x_axis': dimension, 'metrics': [METRIC], 'groupby': [], 'row_limit': 50,
        'time_range': 'No filter', 'orientation': 'vertical' if duration else 'horizontal',
        'show_value': True, 'show_legend': False, 'color_scheme': 'supersetColors',
        'x_axis_sort': 'name' if duration else 'value', 'x_axis_sort_asc': duration,
        'xAxisLabelRotation': 0, 'y_axis_format': ',d', 'truncateYAxis': False,
        'adhoc_filters': ([{'expressionType': 'SIMPLE', 'subject': 'faixa_tempo',
                            'operator': 'IS NOT NULL', 'comparator': None, 'clause': 'WHERE',
                            'filterOptionName': 'somente_entregas_validas'}] if duration else []),
    }
    query = {
        'datasource': {'id': dataset_id, 'type': 'table'},
        'force': False, 'result_format': 'json', 'result_type': 'full', 'form_data': form,
        'queries': [{
            'columns': [dimension], 'metrics': [METRIC], 'filters': predicate,
            'orderby': [[dimension, True]] if display_order else [[METRIC, False]],
            'extras': {'having': '', 'where': ''}, 'row_limit': 50, 'order_desc': not display_order,
            'time_range': 'No filter', 'post_processing': [],
        }],
    }
    return form, query


def native_filters(dataset_id):
    scope = {'rootPath': ['ROOT_ID'], 'excluded': []}
    return [
        {'id': f'NATIVE_FILTER-{column}', 'name': label,
         'filterType': 'filter_select', 'type': 'NATIVE_FILTER',
         'targets': [{'datasetId': dataset_id, 'column': {'name': column}}],
         'scope': scope, 'cascadeParentIds': [], 'controlValues': {'multiSelect': True},
         'defaultDataMask': {'extraFormData': {}, 'filterState': {}, 'ownState': {}}}
        for column, label in [('situacao_atual', 'Situação'), ('servico', 'Serviço')]
    ] + [
        {'id': 'NATIVE_FILTER-periodo', 'name': 'Período de recebimento', 'filterType': 'filter_time',
         'type': 'NATIVE_FILTER', 'targets': [{}], 'scope': scope, 'cascadeParentIds': [],
         'controlValues': {}, 'defaultDataMask': {'extraFormData': {}, 'filterState': {}, 'ownState': {}}}
    ]


def main():
    settings = read_env()
    api = Superset(settings['SUPERSET_ADMIN_PASSWORD'])
    database_name = 'SEDUC · indicadores operacionais'
    database_id = api.find('database', 'database_name', database_name)
    if database_id is None:
        database_id = api.save('database', {
            'database_name': database_name,
            'sqlalchemy_uri': os.environ['SEDUC_SQLALCHEMY_URI'],
            'allow_dml': False, 'expose_in_sqllab': False,
        })
    print(f'Conexão de indicadores: {database_id}', flush=True)

    dataset_id = api.find('dataset', 'table_name', DATASET)
    if dataset_id is None:
        dataset_id = api.save('dataset', {
            'database': database_id, 'table_name': DATASET, 'schema': 'public',
            'sql': (HERE / 'dataset.sql').read_text(encoding='utf-8').strip(),
        })
    dataset = api.call(f'dataset/{dataset_id}')['result']
    columns = dataset.get('columns', [])
    if not any(column['column_name'] == 'dia_recebimento' for column in columns):
        api.call(f'dataset/{dataset_id}/refresh', 'PUT', {})
    api.call(f'dataset/{dataset_id}', 'PUT', {
        'main_dttm_col': 'dia_recebimento',
        'sql': (HERE / 'dataset.sql').read_text(encoding='utf-8').strip(),
    })
    print(f'Dataset agregado: {dataset_id}', flush=True)

    dashboard_id = api.find('dashboard', 'slug', SLUG)
    if dashboard_id is None:
        dashboard_id = api.save('dashboard', {
            'dashboard_title': 'Painel de atendimento SEDUC', 'slug': SLUG, 'published': True,
        })
    chart_ids = []
    for title, dimension in zip(TITLES, DIMENSIONS, strict=True):
        form, query = chart_settings(dataset_id, dimension, dimension == 'faixa_tempo')
        existing_chart = api.find('chart', 'slice_name', title)
        if existing_chart is None and dimension == 'faixa_tempo':
            existing_chart = api.find('chart', 'slice_name', 'Tempo até a primeira entrega')
        chart_id = api.save('chart', {
            'slice_name': title, 'datasource_id': dataset_id, 'datasource_type': 'table',
            'viz_type': form['viz_type'], 'params': json.dumps(form), 'query_context': json.dumps(query),
            'dashboards': [dashboard_id],
            'description': ('Tempo entre o recebimento e a primeira entrega válida. Na ausência de entrega, '
                            'usa a primeira transição registrada para Respondida das solicitações nesse estado.'
                            if dimension == 'faixa_tempo' else ''),
        }, existing_chart)
        chart_ids.append(chart_id)
        rows = api.call('chart/data', 'POST', query)['result'][0]['data']
        total = sum((row.get('Solicitações') or 0) for row in rows)
        print(f'Gráfico {chart_id}: {title} ({len(rows)} grupos, total {total})', flush=True)

    api.call(f'dashboard/{dashboard_id}', 'PUT', {
        'position_json': json.dumps(layout(chart_ids)),
        'json_metadata': json.dumps({'native_filter_configuration': native_filters(dataset_id),
                                     'chart_configuration': {}, 'color_scheme': 'supersetColors'}),
        'published': True,
    })
    api.call(f'dashboard/{dashboard_id}/embedded', 'POST', {'allowed_domains': [ORIGIN]})
    print(f'Dashboard {dashboard_id} com incorporação habilitada em {ORIGIN}', flush=True)


if __name__ == '__main__':
    main()
