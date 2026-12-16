import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from bootstrap import ORIGIN, SUPERSET, Superset, read_env
from paineis import PAINEIS_PUBLICOS


def acesso_publico(path, token=None, query=None):
    headers = {'Origin': ORIGIN, 'Referer': ORIGIN + '/'}
    if token:
        headers.update({'Origin': SUPERSET, 'Referer': SUPERSET + '/', 'X-GuestToken': token})
    if query is not None:
        headers['Content-Type'] = 'application/json'
    payload = json.dumps(query).encode() if query is not None else None
    req = Request(SUPERSET + path, data=payload, headers=headers)
    try:
        with urlopen(req, timeout=60) as response:
            if response.geturl().startswith(SUPERSET + '/login'):
                raise RuntimeError(f'{path} redireciona para login')
            if path.startswith('/embedded/'):
                policies = response.headers.get('Content-Security-Policy', '').split(';')
                ancestors = next((policy.split()[1:] for policy in policies
                                  if policy.strip().startswith('frame-ancestors ')), [])
                if ORIGIN not in ancestors:
                    raise RuntimeError('A página incorporada não permite a origem do Live Server')
            return response.read()
    except HTTPError as erro:
        raise RuntimeError(f'{path} retornou HTTP {erro.code}') from None


def main():
    # A sessão administrativa serve apenas para inventariar painéis e gráficos.
    administrador = Superset(read_env()['SUPERSET_ADMIN_PASSWORD'])
    catalogo = administrador.call('dashboard/?q=(page_size:100)')
    if catalogo['count'] != len(catalogo['result']):
        raise RuntimeError('A verificação exige que o catálogo local caiba em uma página.')
    catalogo = {item['slug']: item for item in catalogo['result']}
    falhas = []
    for slug in dict.fromkeys((*PAINEIS_PUBLICOS, *catalogo)):
        try:
            painel = catalogo.get(slug)
            if not painel or not painel['published']:
                raise RuntimeError('Painel ausente ou não publicado')
            sessao = json.loads(acesso_publico(f'/seduc/guest/{slug}'))
            acesso_publico(f'/embedded/{sessao["embedId"]}')
            graficos = administrador.call(f'dashboard/{painel["id"]}/charts')['result']
            if not graficos:
                raise RuntimeError('Painel sem gráficos')
            for grafico in graficos:
                chart_id = grafico['id']
                chart = administrador.call(f'chart/{chart_id}')['result']
                query = json.loads(chart['query_context'])
                query['form_data'].update(dashboardId=painel['id'], slice_id=chart_id)
                resultado = json.loads(acesso_publico(
                    '/api/v1/chart/data', token=sessao['token'], query=query,
                ))
                if not resultado.get('result') or any(item.get('error') for item in resultado['result']):
                    raise RuntimeError(f'O gráfico {grafico["id"]} não retornou dados')
            print(f'{slug}: acesso sem login, {len(graficos)} consultas válidas', flush=True)
        except (RuntimeError, ValueError) as erro:
            falhas.append(slug)
            print(f'{slug}: {erro}', flush=True)
    if falhas:
        raise SystemExit('Verificação incompleta: ' + ', '.join(falhas))


if __name__ == '__main__':
    main()
