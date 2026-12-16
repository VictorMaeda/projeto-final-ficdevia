import { api } from './api.js';

const paineis = {
  atendimento: 'Atendimento',
  censo: 'Censo Escolar',
  ideb: 'Ideb',
};

export function secaoSuperset() {
  return `<section class="panel superset-panel" aria-label="Painéis do Superset">
    <div class="superset-selector" role="group" aria-label="Selecionar painel">
      ${Object.entries(paineis).map(([id, nome]) => `<button type="button" class="btn btn-secondary btn-sm" data-superset="${id}" aria-pressed="${id === 'atendimento'}">${nome}</button>`).join('')}
    </div>
    <p class="superset-status" role="status"></p>
    <button type="button" class="btn btn-secondary btn-sm superset-retry" hidden>Tentar novamente</button>
    <div class="superset-mount"></div>
  </section>`;
}

export function iniciarSuperset(section, pageSignal) {
  const status = section.querySelector('.superset-status');
  const retry = section.querySelector('.superset-retry');
  const host = section.querySelector('.superset-mount');
  const controls = section.querySelectorAll('[data-superset]');
  let selected = 'atendimento';
  let active;
  let embedded;

  function limpar() {
    active?.abort();
    embedded?.unmount();
    embedded = null;
  }

  async function abrir(painel) {
    limpar();
    const controller = new AbortController();
    const { signal } = controller;
    active = controller;
    selected = painel;
    for (const button of controls) {
      button.setAttribute('aria-pressed', String(button.dataset.superset === painel));
    }
    const mountPoint = document.createElement('div');
    host.replaceChildren(mountPoint);
    status.hidden = false;
    status.textContent = 'Carregando painel…';
    retry.hidden = true;

    try {
      const sessao = () => api(`/indicadores/superset/${painel}`, { signal });
      const inicial = await sessao();
      if (signal.aborted) return;
      if (inicial.publicUrl) {
        const frame = document.createElement('iframe');
        frame.src = inicial.publicUrl;
        frame.title = paineis[painel];
        mountPoint.append(frame);
        status.hidden = true;
        return;
      }
      const sdk = window.supersetEmbeddedSdk;
      if (!sdk) throw new Error('O componente do Superset não carregou. Atualize a página.');
      let primeiroToken = inicial.token;
      const result = await sdk.embedDashboard({
        id: inicial.embedId,
        supersetDomain: inicial.supersetDomain,
        mountPoint,
        referrerPolicy: 'strict-origin-when-cross-origin',
        fetchGuestToken: async () => {
          if (!primeiroToken) return (await sessao()).token;
          const token = primeiroToken;
          primeiroToken = null;
          return token;
        },
        dashboardUiConfig: { hideTitle: true, hideChartControls: true, filters: { visible: true } },
      });
      if (signal.aborted) {
        result.unmount();
        return;
      }
      embedded = result;
      const frame = mountPoint.querySelector('iframe');
      if (frame) frame.title = paineis[painel];
      status.hidden = true;
    } catch (error) {
      if (signal.aborted) return;
      mountPoint.replaceChildren();
      status.textContent = error.message || 'Não foi possível carregar o painel do Superset.';
      retry.hidden = false;
    }
  }

  for (const button of controls) {
    button.addEventListener('click', () => {
      if (button.dataset.superset !== selected) abrir(button.dataset.superset);
    });
  }
  retry.addEventListener('click', () => abrir(selected));
  pageSignal.addEventListener('abort', limpar, { once: true });
  abrir(selected);
}
