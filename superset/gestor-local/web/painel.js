const paineis = {
  censo: {
    slug: 'seduc-censo-escolar',
    nome: 'Censo Escolar',
    titulo: 'Indicadores educacionais',
    descricao: 'Matrículas, escolas e vínculos docentes do Censo Escolar do Inep.',
    origem: 'Inep · Censo Escolar',
    nota: 'Cada escola é contada uma vez por ano. Docentes são vínculos com escolas. Matrículas na EJA e na educação especial podem se sobrepor a outros recortes.',
    fonte: 'https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar',
  },
  ideb: {
    slug: 'seduc-ideb',
    nome: 'Índice de Desenvolvimento da Educação Básica',
    titulo: 'Ideb',
    descricao: 'Notas e metas das escolas estaduais de Mato Grosso, por edição e etapa de ensino.',
    origem: 'Inep · Ideb',
    nota: 'O Inep combina aprovação escolar do Censo e desempenho no Saeb. As notas são resultados por escola. Campos vazios indicam que a série não tem nota ou meta publicada para aquele registro.',
    fonte: 'https://www.gov.br/inep/pt-br/areas-de-atuacao/pesquisas-estatisticas-e-indicadores/ideb/resultados',
  },
  atendimento: {
    slug: 'seduc-atendimento-gestor',
    nome: 'Painel de atendimento',
    titulo: 'Indicadores de atendimento',
    descricao: 'Solicitações da SEDUC por serviço, situação e tempo até a resolução.',
    origem: 'SEDUC-MT · Atendimento',
    nota: 'As contagens consideram as solicitações registradas. O tempo até a resolução considera entregas válidas ou a transição registrada para o estado respondido.',
  },
};
const modo = new URLSearchParams(location.search).get('painel');
const painel = Object.hasOwn(paineis, modo) ? paineis[modo] : paineis.censo;
const supersetDomain = 'http://127.0.0.1:8088';
const mountPoint = document.getElementById('dashboard');
const estado = document.getElementById('estado');
const repetir = document.getElementById('repetir');

document.title = painel.titulo + ' | SEDUC-MT';
for (const [id, valor] of Object.entries({
  titulo: painel.titulo,
  descricao: painel.descricao,
  'painel-titulo': painel.nome,
  origem: painel.origem,
  nota: painel.nota,
})) {
  document.getElementById(id).textContent = valor;
}
const linkFonte = document.getElementById('fonte');
linkFonte.hidden = !painel.fonte;
if (painel.fonte) linkFonte.href = painel.fonte;
for (const link of document.querySelectorAll('[data-painel]')) {
  if (paineis[link.dataset.painel] === painel) link.setAttribute('aria-current', 'page');
}
if (!painel.fonte) document.getElementById('contexto').textContent = 'ATENDIMENTO AO CIDADÃO';

async function convidado() {
  const resposta = await fetch(supersetDomain + '/seduc/guest/' + painel.slug, {
    credentials: 'omit',
    cache: 'no-store',
    signal: AbortSignal.timeout(12000),
  });
  if (!resposta.ok) {
    throw new Error('O painel está indisponível no Superset local. Tente novamente em instantes.');
  }
  return resposta.json();
}

async function carregar() {
  estado.hidden = false;
  estado.textContent = 'Carregando painel…';
  repetir.hidden = true;
  mountPoint.hidden = true;
  mountPoint.replaceChildren();
  try {
    const sessao = await convidado();
    if (!window.supersetEmbeddedSdk) {
      throw new Error('O componente de visualização do Superset não carregou. Atualize a página.');
    }
    let tokenInicial = sessao.token;
    mountPoint.hidden = false;
    await window.supersetEmbeddedSdk.embedDashboard({
      id: sessao.embedId,
      supersetDomain,
      mountPoint,
      referrerPolicy: 'strict-origin-when-cross-origin',
      fetchGuestToken: async () => {
        if (tokenInicial) {
          const token = tokenInicial;
          tokenInicial = null;
          return token;
        }
        return (await convidado()).token;
      },
      dashboardUiConfig: { hideTitle: true, hideChartControls: true, filters: { visible: true } },
    });
    const frame = mountPoint.querySelector('iframe');
    if (frame) frame.title = painel.nome;
    estado.hidden = true;
  } catch (erro) {
    mountPoint.hidden = true;
    estado.textContent = erro instanceof TypeError || erro.name === 'TimeoutError'
      ? 'O Superset local não respondeu. Tente novamente em instantes.'
      : erro.message;
    repetir.hidden = false;
  }
}

repetir.addEventListener('click', carregar);
carregar();
