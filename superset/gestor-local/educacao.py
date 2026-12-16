import json
from pathlib import Path

from paineis import CENSO, IDEB


HERE = Path(__file__).resolve().parent
CENSO_METRICAS = {
    'escolas': 'Escolas',
    'matriculas': 'Matrículas na educação básica',
    'fundamental': 'Matrículas no ensino fundamental',
    'medio': 'Matrículas no ensino médio',
    'eja': 'Matrículas na EJA',
    'especial': 'Matrículas na educação especial',
    'docentes': 'Vínculos docentes',
}


def metrica(coluna, rotulo, agregacao='SUM', tipo='BIGINT'):
    return {
        'expressionType': 'SIMPLE', 'column': {'column_name': coluna, 'type': tipo},
        'aggregate': agregacao, 'label': rotulo, 'hasCustomLabel': True,
        'optionName': f'metric_{coluna}', 'sqlExpression': None,
    }


def grafico(titulo, eixo, metricas, *, series=(), limite=100, horizontal=False, descricao=''):
    ordem = [[metricas[0], False]] if horizontal else [[eixo, True]]
    return {
        'titulo': titulo, 'descricao': descricao, 'ordem': ordem,
        'form': {
            'viz_type': 'echarts_timeseries_bar', 'time_range': 'No filter',
            'x_axis': eixo, 'groupby': list(series), 'metrics': metricas, 'row_limit': limite,
            'orientation': 'horizontal' if horizontal else 'vertical',
            'show_value': True, 'show_legend': bool(series) or len(metricas) > 1,
            'color_scheme': 'seduc_mt', 'x_axis_sort': 'value' if horizontal else 'name',
            'x_axis_sort_asc': not horizontal, 'truncateYAxis': False,
            'y_axis_format': '.1f' if metricas[0]['aggregate'] == 'MAX' else ',d',
            'adhoc_filters': [],
        },
        'colunas': [eixo, *series],
    }


def tabela(titulo, dimensoes, metricas, *, descricao=''):
    return {
        'titulo': titulo, 'descricao': descricao,
        'ordem': [[column, index != 0] for index, column in enumerate(dimensoes)],
        'form': {
            'viz_type': 'table', 'time_range': 'No filter', 'query_mode': 'aggregate',
            'groupby': dimensoes, 'metrics': metricas, 'row_limit': 50000, 'server_pagination': False,
            'include_search': True, 'page_length': 15, 'show_cell_bars': False,
            'adhoc_filters': [],
        },
        'colunas': dimensoes,
    }


def salvar_grafico(api, painel_id, dataset_id, item):
    form = {**item['form'], 'datasource': f'{dataset_id}__table'}
    query = {
        'datasource': {'id': dataset_id, 'type': 'table'}, 'form_data': form,
        'force': False, 'result_format': 'json', 'result_type': 'full',
        'queries': [{
            'columns': item['colunas'], 'metrics': form['metrics'], 'filters': [],
            'orderby': item['ordem'], 'extras': {'having': '', 'where': ''},
            'row_limit': form['row_limit'], 'order_desc': not item['ordem'][0][1],
            'time_range': 'No filter', 'post_processing': [],
        }],
    }
    resultado = api.call('chart/data', 'POST', query)['result'][0]
    if resultado.get('status') == 'failed' or resultado.get('error'):
        raise RuntimeError(f'Consulta falhou para {item["titulo"]}')
    if not resultado.get('data'):
        raise RuntimeError(f'A camada Gold não retornou dados para {item["titulo"]}')
    return api.save('chart', {
        'slice_name': item['titulo'], 'description': item['descricao'],
        'datasource_id': dataset_id, 'datasource_type': 'table', 'viz_type': form['viz_type'],
        'params': json.dumps(form), 'query_context': json.dumps(query), 'dashboards': [painel_id],
    }, api.find('chart', 'slice_name', item['titulo']))


def provisionar(api, database_id, layout, select_filters, publicar, *, slug, titulo,
                arquivo, visualizacoes, filtros, linhas):
    dataset_id = api.find('dataset', 'table_name', titulo)
    sql = (HERE / arquivo).read_text(encoding='utf-8').strip()
    if dataset_id is None:
        dataset_id = api.save('dataset', {
            'database': database_id, 'table_name': titulo, 'schema': 'analytics_gold', 'sql': sql,
        })
    else:
        api.save('dataset', {'sql': sql}, dataset_id)
    api.call(f'dataset/{dataset_id}/refresh', 'PUT', {})
    painel_id = api.find('dashboard', 'slug', slug)
    if painel_id is None:
        painel_id = api.save('dashboard', {'dashboard_title': titulo, 'slug': slug, 'published': False})
    chart_ids = [salvar_grafico(api, painel_id, dataset_id, item) for item in visualizacoes]
    posicao = layout(chart_ids, [item['titulo'] for item in visualizacoes], titulo, linhas)
    publicar(api, painel_id, posicao, select_filters(dataset_id, filtros))


def provisionar_censo(api, database_id, layout, select_filters, publicar):
    metricas = {coluna: metrica(coluna, rotulo) for coluna, rotulo in CENSO_METRICAS.items()}
    visualizacoes = [
        grafico('Escolas recenseadas por ano', 'ano', [metricas['escolas']]),
        grafico('Matrículas na educação básica por ano', 'ano', [metricas['matriculas']]),
        grafico('Matrículas no fundamental e no médio', 'ano', [metricas['fundamental'], metricas['medio']]),
        grafico('Vínculos docentes por ano', 'ano', [metricas['docentes']],
                descricao='Soma dos docentes registrados nas escolas. Uma pessoa pode atuar em mais de uma escola.'),
        grafico('Municípios com mais matrículas nos anos selecionados', 'municipio',
                [metricas['matriculas']], limite=12, horizontal=True),
        tabela('Censo Escolar por município e ano', ['ano', 'municipio'], list(metricas.values()),
               descricao='EJA e educação especial podem se sobrepor a outros recortes de matrícula.'),
    ]
    provisionar(api, database_id, layout, select_filters, publicar, slug=CENSO,
                titulo='Censo Escolar da rede estadual de Mato Grosso', arquivo='censo.sql',
                visualizacoes=visualizacoes, filtros=[('ano', 'Ano do Censo'), ('municipio', 'Município')],
                linhas=[[(0, 6, 48), (1, 6, 48)], [(2, 6, 50), (3, 6, 50)],
                        [(4, 12, 62)], [(5, 12, 65)]])


def provisionar_ideb(api, database_id, layout, select_filters, publicar):
    nota = metrica('ideb', 'Ideb observado', agregacao='MAX', tipo='NUMERIC')
    meta = metrica('meta', 'Meta publicada', agregacao='MAX', tipo='NUMERIC')
    com_nota = metrica('com_nota', 'Com nota publicada')
    sem_nota = metrica('sem_nota', 'Sem nota publicada')
    descricao = 'Notas e metas do Inep por escola, edição e etapa. Uma escola pode ter resultados em várias etapas.'
    visualizacoes = [
        grafico('Resultados do Ideb com e sem nota por edição', 'edicao', [com_nota, sem_nota],
                descricao=descricao),
        grafico('Resultados do Ideb publicados por etapa', 'edicao', [com_nota],
                series=['etapa'], descricao=descricao),
        tabela('Notas e metas do Ideb por escola', ['edicao', 'etapa', 'municipio', 'escola', 'situacao'],
               [nota, meta], descricao=descricao),
    ]
    provisionar(api, database_id, layout, select_filters, publicar, slug=IDEB,
                titulo='Ideb da rede estadual de Mato Grosso', arquivo='ideb.sql',
                visualizacoes=visualizacoes,
                filtros=[('edicao', 'Edição do Ideb'), ('etapa', 'Etapa'),
                         ('municipio', 'Município'), ('situacao', 'Situação da nota e da meta')],
                linhas=[[(0, 6, 55), (1, 6, 55)], [(2, 12, 65)]])
