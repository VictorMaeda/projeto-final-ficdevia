import argparse
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import yaml

from validate_assets import ASSETS, SECTIONS, URI_PLACEHOLDER, validate


def normalize_layout(dashboard):
    layout = dashboard['position']
    chart_nodes = {key: node['meta'] for key, node in layout.items()
                   if isinstance(node, dict) and node.get('type') == 'CHART'}
    uuids = {meta['chartId']: meta['uuid'] for meta in chart_nodes.values() if 'uuid' in meta}
    seen = set()
    removed = set()

    def visit(key):
        node = layout[key]
        if key in chart_nodes:
            meta = chart_nodes[key]
            chart_id = meta['chartId']
            if chart_id in seen:
                removed.add(key)
                return False
            seen.add(chart_id)
            meta['uuid'] = uuids[chart_id]
        if node.get('children'):
            node['children'] = [child for child in node['children'] if visit(child)]
            if node['type'] == 'ROW' and not node['children']:
                removed.add(key)
                return False
        return True

    visit('ROOT_ID')
    for key in removed:
        del layout[key]


def read_export(filename):
    assets = {}
    with ZipFile(filename) as bundle:
        for name in bundle.namelist():
            # Superset agrupa o conteúdo sob um diretório dashboard_export_*.
            path = PurePosixPath(name)
            parts = path.parts[1:]
            if path.suffix != '.yaml' or not parts or '..' in parts or '\\' in name:
                continue
            if parts[0] != 'metadata.yaml' and parts[0] not in SECTIONS:
                continue
            asset = yaml.safe_load(bundle.read(name))
            if parts[0] == 'databases':
                asset.update(sqlalchemy_uri=URI_PLACEHOLDER, extra={}, allow_dml=False, expose_in_sqllab=False)
                for key in ('password', 'encrypted_extra', 'masked_encrypted_extra', 'ssh_tunnel'):
                    asset.pop(key, None)
            elif parts[0] == 'dashboards':
                normalize_layout(asset)
                asset.pop('theme_uuid', None)
            elif parts == ('metadata.yaml',):
                asset.pop('timestamp', None)
            assets[PurePosixPath(*parts).as_posix()] = asset
    validate(assets)
    return assets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('zip', type=Path)
    parser.add_argument('--output', type=Path, default=ASSETS)
    args = parser.parse_args()
    for name, asset in read_export(args.zip).items():
        destination = args.output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(yaml.safe_dump(asset, allow_unicode=True, sort_keys=False), encoding='utf-8')


if __name__ == '__main__':
    main()
