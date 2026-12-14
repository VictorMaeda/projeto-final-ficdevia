from pathlib import Path
from uuid import UUID

import yaml


ASSETS = Path(__file__).resolve().parents[1] / 'assets'
URI_PLACEHOLDER = 'postgresql+psycopg2://placeholder@database.invalid/seduc_dados'
SECTIONS = ('databases', 'datasets', 'charts', 'dashboards')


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
    dataset, = entries('datasets')
    dashboard, = entries('dashboards')
    charts = entries('charts')
    if len(charts) != 3:
        raise ValueError('o painel gerencial deve conter três gráficos')

    objects = [database, dataset, dashboard, *charts]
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
    if dataset['database_uuid'] != database['uuid'] or any(chart['dataset_uuid'] != dataset['uuid'] for chart in charts):
        raise ValueError('as referências do dataset não correspondem aos assets versionados')
    if set(chart['uuid'] for chart in charts) != {
        node['meta']['uuid'] for node in dashboard['position'].values()
        if isinstance(node, dict) and node.get('type') == 'CHART'
    }:
        raise ValueError('o layout não referencia os três gráficos versionados')
    dimensions = {chart['params']['x_axis'] for chart in charts}
    if dimensions != {'situacao_atual', 'servico', 'faixa_tempo'}:
        raise ValueError('dimensões inesperadas nos gráficos')


if __name__ == '__main__':
    assets = load_assets(ASSETS)
    validate(assets)
    print(f'{len(assets)} arquivos de configuração validados')
