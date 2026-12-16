from pathlib import Path
from uuid import UUID

import yaml


ASSETS = Path(__file__).resolve().parents[1] / 'assets'
URI_PLACEHOLDER = 'postgresql+psycopg2://placeholder@database.invalid/seduc_dados'
SECTIONS = ('databases', 'datasets', 'charts', 'dashboards')
EXPECTED_CHARTS = {
    'seduc-atendimento-gestor': {'mes_recebimento', 'ano_recebimento', 'situacao_atual', 'servico', 'faixa_tempo'},
    'seduc-censo-escolar': {'ano', 'municipio'},
    'seduc-ideb': {'edicao'},
}
EXPECTED_COUNTS = {'seduc-atendimento-gestor': 5, 'seduc-censo-escolar': 5, 'seduc-ideb': 2}


def load_assets(root):
    paths = [root / 'metadata.yaml']
    paths.extend(path for section in SECTIONS for path in sorted((root / section).rglob('*.yaml')))
    return {path.relative_to(root).as_posix(): yaml.safe_load(path.read_text(encoding='utf-8')) for path in paths}


def validate(assets):
    def entries(section):
        return [entry for name, entry in assets.items() if name.startswith(f'{section}/')]

    if assets['metadata.yaml'].get('type') != 'Dashboard':
        raise ValueError('metadados devem descrever um bundle de dashboard')
    database, = entries('databases')
    datasets = entries('datasets')
    dashboards = entries('dashboards')
    charts = entries('charts')
    if {dashboard['slug'] for dashboard in dashboards} != EXPECTED_CHARTS.keys() or len(dashboards) != 3:
        raise ValueError('são esperados os três painéis públicos da SEDUC')
    objects = [database, *datasets, *dashboards, *charts]
    ids = {UUID(str(entry['uuid'])) for entry in objects}
    if len(ids) != len(objects):
        raise ValueError('UUIDs duplicados nos assets')
    if database['sqlalchemy_uri'] != URI_PLACEHOLDER or any(database.get(key) for key in (
        'password', 'encrypted_extra', 'masked_encrypted_extra', 'ssh_tunnel',
    )):
        raise ValueError('a conexão versionada deve usar o placeholder e estar sem segredos')
    if database.get('allow_dml') or database.get('expose_in_sqllab'):
        raise ValueError('a conexão analítica deve ser somente leitura e fora do SQL Lab')
    if database.get('extra') != {}:
        raise ValueError('os parâmetros extras da conexão devem ser definidos no ambiente de destino')
    dataset_ids = {dataset['uuid'] for dataset in datasets}
    if (len(datasets) != 3 or any(dataset['database_uuid'] != database['uuid'] for dataset in datasets)
            or any(chart['dataset_uuid'] not in dataset_ids for chart in charts)):
        raise ValueError('as referências do dataset não correspondem aos assets versionados')
    by_id = {chart['uuid']: chart for chart in charts}
    referenced = set()
    for dashboard in dashboards:
        slug = dashboard['slug']
        chart_ids = {
            node['meta']['uuid'] for node in dashboard['position'].values()
            if isinstance(node, dict) and node.get('type') == 'CHART'
        }
        if not dashboard['published'] or len(chart_ids) != EXPECTED_COUNTS[slug] or not chart_ids <= by_id.keys():
            raise ValueError(f'layout ou estado de publicação inválido em {slug}')
        dimensions = {by_id[chart_id]['params'].get('x_axis') for chart_id in chart_ids}
        if dimensions != EXPECTED_CHARTS[slug] or any(by_id[chart_id]['viz_type'] == 'table' for chart_id in chart_ids):
            raise ValueError(f'visualizações inesperadas em {slug}')
        referenced.update(chart_ids)
    if referenced != by_id.keys() or len(charts) != sum(EXPECTED_COUNTS.values()):
        raise ValueError('os gráficos versionados devem pertencer aos layouts públicos')


if __name__ == '__main__':
    assets = load_assets(ASSETS)
    validate(assets)
    print(f'{len(assets)} arquivos de configuração validados')
