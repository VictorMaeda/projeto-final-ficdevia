"""Verificação opcional em navegador. Requer Playwright e Chromium de teste.

Execução: python -m tests.browser_smoke ou PYTHONPATH=. python tests/browser_smoke.py
SEDUC_BROWSER pode indicar um Chromium já instalado. Os dados são temporários.
"""

import json
import os
from pathlib import Path
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect

from backend.server import DemoHTTPServer


def run():
    output = Path(tempfile.mkdtemp(prefix='seduc-browser-evidencias-'))
    with tempfile.TemporaryDirectory(prefix='seduc-browser-data-') as directory:
        server = DemoHTTPServer(('127.0.0.1', 0), directory, database_url=f"sqlite:///{Path(directory) / 'test.sqlite3'}")
        server.quiet = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_address[1]}'
        errors = []
        try:
            with sync_playwright() as p:
                options = {"headless": True}
                if os.getenv('SEDUC_BROWSER'):
                    options['executable_path'] = os.environ['SEDUC_BROWSER']
                browser = p.chromium.launch(**options)
                page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(base, wait_until='networkidle')
                expect(page.get_by_role('heading', name='Seu atendimento, mais simples.')).to_be_visible()
                page.keyboard.press('Tab')
                expect(page.locator('.skip-link')).to_be_focused()
                page.keyboard.press('Enter')
                expect(page.locator('#main')).to_be_focused()
                expect(page.get_by_role('heading', name='Seu atendimento, mais simples.')).to_be_visible()
                page.goto(base + '/#/servicos')
                expect(page.locator('.service-card')).to_have_count(10)
                page.locator('[data-category="Documentos"]').click()
                expect(page.locator('.service-card')).to_have_count(4)
                page.locator('[data-category="Todos"]').click()
                page.locator('#service-search').fill('histórico')
                expect(page.locator('.service-card')).to_have_count(1)
                page.locator('.service-card').click()
                page.get_by_role('button', name='Entrar no portal', exact=True).click()
                page.locator('.login-personas [data-demo="ana"]').click()
                expect(page.locator('#request-form')).to_be_visible()
                expect(page.locator('#request-example option')).to_have_count(11)
                examples = page.evaluate("async () => (await import('/assets/js/request-examples.js')).requestExamples")
                assert len(examples) == 10
                before_count = len(page.request.get(base + '/api/solicitacoes').json()['items'])
                page.locator('#request-example').select_option('SED10')
                expect(page.locator('#selected-files .file-item')).to_have_count(2)
                page.locator('#request-description').fill('Pedido em preenchimento, preservado entre páginas.')
                page.locator('.form-progress a').filter(has_text='Preencha o pedido').click()
                expect(page.locator('#request-example')).to_be_focused()
                page.locator('.form-progress a').filter(has_text='Revisão da equipe').click()
                expect(page.locator('#request-status')).to_have_value('aguardando_revisao')
                expect(page.locator('h1')).to_have_text('Minhas solicitações')
                page.locator('.breadcrumb-home').click()
                expect(page.locator('h1')).to_contain_text('Olá, Ana')
                page.locator('a.stat-card').filter(has_text='Em acompanhamento').click()
                expect(page.locator('#request-status')).to_have_value('em_acompanhamento')
                expect(page.locator('#request-results .badge').filter(has_text='Respondida')).to_have_count(0)
                page.locator('.breadcrumb-home').click()
                page.locator('a.stat-card').filter(has_text='Respostas disponíveis').click()
                expect(page.locator('#request-status')).to_have_value('respondida')
                page.locator('.breadcrumb-home').click()
                page.locator('.hero a[href="#/nova"]').click()
                expect(page.locator('#request-description')).to_have_value('Pedido em preenchimento, preservado entre páginas.')
                expect(page.locator('#service-select')).to_have_value('SED10')
                expect(page.locator('#selected-files .file-item')).to_have_count(2)
                page.locator('.form-progress a').filter(has_text='Resposta no portal').click()
                expect(page.locator('#request-status')).to_have_value('respondida')
                page.go_back()
                expect(page.locator('#request-description')).to_have_value('Pedido em preenchimento, preservado entre páginas.')
                expect(page.locator('#selected-files .file-item')).to_have_count(2)
                page.set_viewport_size({'width': 390, 'height': 844})
                page.wait_for_timeout(350)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'Overflow na navegação'
                page.locator('.breadcrumb a[href="#/solicitacoes"]').click()
                expect(page.locator('#request-status')).to_have_value('')
                page.go_back()
                expect(page.locator('#request-form')).to_be_visible()
                page.screenshot(path=str(output / 'navegacao-mobile.png'), full_page=True)
                page.set_viewport_size({'width': 1440, 'height': 1000})
                page.locator('[data-action="clear-request-form"]').click()
                expect(page.locator('#request-example')).to_have_value('')
                expect(page.locator('#request-description')).to_have_value('')
                expect(page.locator('#selected-files .file-item')).to_have_count(0)
                expect(page.locator('#student-fields')).not_to_be_visible()
                expect(page.locator('[data-action="reapply-request-example"]')).to_be_disabled()
                for i, example in enumerate(examples):
                    page.locator('#request-example').select_option(example['id'])
                    expect(page.locator('#service-select')).to_have_value(example['id'])
                    expect(page.locator('#requester-name')).to_have_value('Ana Oliveira')
                    expect(page.locator('#request-purpose')).to_have_value(example['purpose'])
                    expect(page.locator('#request-description')).to_have_value(example['description'])
                    expect(page.locator('#selected-files .file-item')).to_have_count(len(example.get('files', [])))
                    for key, value in example['fields'].items():
                        expect(page.locator(f'#field-{key}')).to_have_value(value)
                    if example['beneficiary'] == 'self':
                        expect(page.locator('#student-fields')).not_to_be_visible()
                    else:
                        expect(page.locator('#student-fields')).to_be_visible()
                        expect(page.locator('#student-name')).to_have_value(example['student'])
                        expect(page.locator('#relationship')).to_have_value(example['relationship'])
                    assert page.locator('#request-form').evaluate('(form) => form.checkValidity()')
                    if i == 0:
                        page.locator('#request-description').fill('Descrição editada manualmente para teste.')
                        page.locator('#field-municipio').fill('Município editado')
                        page.locator('[data-action="reapply-request-example"]').click()
                        expect(page.locator('#request-description')).to_have_value(example['description'])
                        expect(page.locator('#field-municipio')).to_have_value(example['fields']['municipio'])
                    if example['id'] == 'SED10':
                        page.set_viewport_size({'width': 390, 'height': 844})
                        page.wait_for_timeout(350)
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'Overflow nos exemplos de solicitação'
                        page.locator('.request-examples').screenshot(path=str(output / 'exemplos-cidadao-mobile.png'))
                        page.set_viewport_size({'width': 1440, 'height': 1000})
                    # Selecionar e editar não cadastra um pedido antes do envio.
                    assert len(page.request.get(base + '/api/solicitacoes').json()['items']) == before_count + i
                    page.locator('#submit-request').click()
                    expect(page.locator('h1')).to_contain_text('SEDUC-')
                    record_id = page.url.rsplit('/', 1)[-1]
                    saved = page.request.get(base + f'/api/solicitacoes/{record_id}').json()
                    assert saved['service_id'] == example['id']
                    assert saved['fields'] == example['fields']
                    assert saved['description'] == example['description']
                    assert saved['student'] == ('Ana Oliveira' if example['beneficiary'] == 'self' else example['student'])
                    assert saved['relationship'] == ('Próprio estudante' if example['beneficiary'] == 'self' else example['relationship'])
                    assert len(saved['attachments']) == len(example.get('files', []))
                    for attachment, fixture in zip(saved['attachments'], example.get('files', [])):
                        received = page.request.get(base + attachment['url'])
                        assert received.ok and received.body().decode() == fixture['content']
                    page.goto(base + '/#/nova?servico=SED04')
                    expect(page.locator('#request-form')).to_be_visible()
                assert len(page.request.get(base + '/api/solicitacoes').json()['items']) == before_count + 10
                page.locator('#field-municipio').fill('Cuiabá')
                page.locator('#field-escola').fill('Escola Demonstração Ipê')
                page.locator('#field-periodo').fill('2022 a 2024')
                page.locator('#field-etapa').select_option('Ensino Médio')
                page.locator('#field-situacao_escola').select_option('Em funcionamento')
                page.locator('#beneficiary').select_option('other')
                page.locator('#student-name').fill('Estudante fictício de teste')
                page.locator('#relationship').select_option('Responsável legal')
                page.locator('#request-description').fill('Preciso de orientação sobre meu histórico. <script>window.injecao=true</script>')
                page.locator('#request-files').set_input_files({"name": 'exemplo.json', "mimeType": 'application/json', "buffer": b'{"ficticio": true}'})
                page.screenshot(path=str(output / 'formulario-desktop.png'), full_page=True)
                page.locator('#submit-request').click()
                expect(page.locator('h1')).to_contain_text('SEDUC-')
                protocol = page.locator('h1').inner_text()
                identifier = page.url.rsplit('/', 1)[-1]
                expect(page.locator('.badge-blue').filter(has_text='Aguardando revisão')).to_be_visible()
                assert page.evaluate('window.injecao') is None
                expect(page.locator('#review-draft')).to_have_count(0)

                def switch(user):
                    page.locator('.user-button').click()
                    page.locator(f'.login-personas [data-demo="{user}"]').click()
                    expect(page.locator('#login-dialog')).not_to_be_visible()
                    expect(page.locator('.user-name')).to_have_text({'ana': 'Ana Oliveira', 'clara': 'Clara Mendes', 'rafael': 'Rafael Costa'}[user])

                def open_review():
                    page.locator('#request-search').fill(protocol)
                    page.get_by_role('link', name=protocol, exact=True).click()
                    expect(page.locator('#review-form')).to_be_visible()

                switch('clara')
                expect(page.locator('.user-role')).to_have_text('Servidor')
                expect(page.locator('#sidebar a[href="#/revisoes"]')).to_be_visible()
                expect(page.locator('#sidebar a[href="#/dashboard"]')).to_be_visible()
                expect(page.locator('#sidebar a[href="#/relatorios"]')).to_be_visible()
                open_review()
                expect(page.locator('.breadcrumb a[href="#/revisoes"]')).to_be_visible()
                page.locator('.form-progress a').filter(has_text='Revisão da equipe').click()
                expect(page.locator('#pedido-analise')).to_be_focused()
                page.locator('.form-progress a').filter(has_text='Documentos').click()
                expect(page.locator('#pedido-anexos')).to_be_focused()
                page.locator('.form-progress a').filter(has_text='Histórico').click()
                expect(page.locator('#pedido-historico')).to_be_focused()
                page.locator('.breadcrumb a[href="#/revisoes"]').click()
                open_review()
                page.locator('#review-reason').fill('Informe o ano exato de conclusão, se souber.')
                page.locator('button[value="complementar"]').click()
                expect(page.locator('.status-title')).to_contain_text('Aguardando complementação')
                switch('ana')
                page.goto(base + f'/#/solicitacao/{identifier}')
                expect(page.locator('#complement-form')).to_be_visible()
                page.locator('#complement-text').fill('Concluí em 2024. Informação fictícia.')
                page.locator('#complement-form button[type="submit"]').click()
                expect(page.locator('.status-title')).to_contain_text('Aguardando revisão')
                switch('clara')
                open_review()
                page.locator('#review-draft').fill('Sua orientação revisada: procure a unidade escolar de referência. <img src=x onerror="window.injecao=true">')
                page.locator('#review-reason').fill('Informações fictícias conferidas e orientação revisada.')
                page.screenshot(path=str(output / 'revisao-desktop.png'), full_page=True)
                page.locator('button[value="aprovar"]').click()
                expect(page.locator('.status-title')).to_contain_text('Respondida')
                switch('ana')
                page.goto(base + f'/#/solicitacao/{identifier}')
                expect(page.locator('.response-box')).to_contain_text('Sua orientação revisada')
                page.locator('.form-progress a').filter(has_text='Resposta no portal').click()
                expect(page.locator('#pedido-resposta')).to_be_focused()
                assert page.evaluate('window.injecao') is None
                page.locator('[data-rating="4"]').click()
                expect(page.locator('[data-rating="4"]')).to_have_attribute('aria-pressed', 'true')
                page.goto(base + '/#/inicio')
                expect(page.get_by_role('heading', name='Olá, Ana. Que bom ter você aqui!')).to_be_visible()
                page.wait_for_timeout(300)
                page.screenshot(path=str(output / 'inicio-desktop.png'), full_page=True)
                page.goto(base + '/#/chat')
                page.locator('#chat-input').fill('Como solicitar uma transferência?')
                page.locator('#chat-form button').click()
                expect(page.locator('#chat-messages .source-item')).to_have_count(2)
                page.screenshot(path=str(output / 'chat-desktop.png'), full_page=True)
                switch('clara')
                page.locator('#sidebar a[href="#/dashboard"]').click()
                expect(page.locator('.chart-panel')).to_have_count(5)
                expect(page.locator('.chart-panel table')).to_have_count(5)
                page.locator('#filter-category').select_option('SED04')
                page.locator('#dashboard-filters button[type="submit"]').click()
                expect(page.locator('#filter-category')).to_have_value('SED04')
                page.screenshot(path=str(output / 'dashboard-desktop.png'), full_page=True)
                page.locator('[data-action="generate-report"]').click()
                expect(page.locator('#report-review-form')).to_be_visible()
                expect(page.locator('.breadcrumb a[href="#/relatorios"]')).to_be_visible()
                expect(page.locator('.report-snapshot table')).to_have_count(5)
                page.locator('#report-reason').fill('Dados do recorte conferidos na demonstração.')
                page.locator('button[value="aprovar"]').click()
                expect(page.locator('[data-action="download-report"]')).to_be_visible()
                with page.expect_download() as download_info:
                    page.locator('[data-action="download-report"]').click()
                assert download_info.value.suggested_filename == 'relatorio-aprovado.txt'
                page.goto(base + '/#/escolas')
                page.locator('#school-city').select_option('Sinop')
                page.locator('#school-filters button[type="submit"]').click()
                expect(page.locator('.school-card')).to_have_count(1)
                expect(page.locator('.school-card')).to_contain_text('Sabiá')
                page.set_viewport_size({"width": 390, "height": 844})
                page.locator('.menu-toggle').click()
                expect(page.locator('#sidebar')).to_have_class('sidebar open')
                page.locator('#sidebar a[href="#/servicos"]').click()
                expect(page.locator('#sidebar')).to_have_class('sidebar')
                for view in ['servicos', 'dashboard', 'escolas', 'acervo', 'relatorios', 'chat']:
                    page.goto(base + '/#/' + view)
                    page.wait_for_timeout(170)
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'Overflow em {view}'
                switch('ana')
                page.goto(base + '/#/inicio')
                expect(page.get_by_role('heading', name='Olá, Ana. Que bom ter você aqui!')).to_be_visible()
                page.screenshot(path=str(output / 'inicio-mobile.png'), full_page=True)
                page.goto(base + '/#/nova?servico=SED01')
                expect(page.locator('#request-form')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                page.screenshot(path=str(output / 'formulario-mobile.png'), full_page=True)
                page.goto(base + f'/#/solicitacao/{identifier}')
                expect(page.locator('.response-box')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                browser.close()
            assert not errors, errors
            print(json.dumps({"status": 'ok', "ciclos": ['10 exemplos de pedidos preenchidos e enviados como cidadão', 'limpar e reaplicar exemplos', 'anexos fictícios preservados', 'pedido com anexo', 'complementação', 'revisão humana', 'resposta aprovada', 'avaliação', 'chat e fontes', 'cinco tabelas e gráficos', 'relatório e download', 'busca de escolas', 'telas móveis sem overflow', 'texto recebido sem execução de HTML'], "erros_javascript": errors, "evidencias": str(output)}, ensure_ascii=False))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == '__main__':
    run()
