const publicPage = location.pathname.startsWith('/seduc/publico');
const panel = publicPage ? location.pathname.split('/')[3] || 'atendimento' : 'atendimento';
const endpoint = publicPage ? `/seduc/publico/token/${panel}` : '/seduc/guest';
const dashboard = document.getElementById('dashboard');
const status = document.getElementById('status');
if (location.pathname === '/seduc/publico') document.getElementById('paineis').hidden = false;

async function guest() {
  const response = await fetch(endpoint, { cache: 'no-store' });
  if (!response.ok) throw new Error('O painel está indisponível no momento.');
  return response.json();
}

try {
  let { embedId, token } = await guest();
  await window.supersetEmbeddedSdk.embedDashboard({
    id: embedId,
    supersetDomain: location.origin,
    mountPoint: dashboard,
    fetchGuestToken: async () => {
      if (!token) return (await guest()).token;
      const current = token;
      token = null;
      return current;
    },
    dashboardUiConfig: { hideTitle: true, hideChartControls: true, filters: { visible: true } },
  });
  status.hidden = true;
} catch (error) {
  status.textContent = error.message || 'Não foi possível carregar o painel.';
}
