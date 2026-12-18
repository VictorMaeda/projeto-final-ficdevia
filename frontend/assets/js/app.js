import { api } from './api.js';
import { setupRecorder } from './audio-recorder.js';
import { iniciarSuperset, secaoSuperset } from './superset.js';

const paths = {
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8"/>',
  stop: '<rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/>',
  home: '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',
  school: '<path d="m3 9 9-6 9 6M5 8v13h14V8M9 21v-6h6v6M9 10h.01M15 10h.01"/>',
  book: '<path d="M12 6c-3-3-7-3-10-2v15c4-1 7 0 10 2 3-2 6-3 10-2V4c-3-1-7-1-10 2Zm0 0v15"/>',
  document: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Zm0 0v6h6M8 12h8M8 16h8"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Zm0 0v6h6M8 13h5M8 17h8"/>',
  folder: '<path d="M3 7V5a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
  chat: '<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-2 2V11.5a9.5 9.5 0 0 1 19 0Z"/><path d="M7 10h10M7 14h6"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  chart: '<path d="M4 3v17h17M9 15V9M14 15V5M19 15v-4"/>',
  checklist: '<rect x="5" y="4" width="16" height="18" rx="2"/><path d="m2 9 2 2 4-4m2 2h7M10 14h7M10 18h7M9 4V2h8v2"/>',
  transfer: '<path d="M4 7h16m-4-4 4 4-4 4M20 17H4m4 4-4-4 4-4"/>',
  renew: '<path d="M20 8a8 8 0 1 0 .4 7M20 3v5h-5"/>',
  award: '<circle cx="12" cy="8" r="5"/><path d="m8 12-2 9 6-3 6 3-2-9"/>',
  pin: '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
  heart: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  chevron: '<path d="m9 5 7 7-7 7"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/>',
  user: '<circle cx="12" cy="7" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M22 21v-2a4 4 0 0 0-3-3.9M16 3a4 4 0 0 1 0 8"/><circle cx="9" cy="7" r="4"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 2-3 4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
  upload: '<path d="M12 16V3m-5 5 5-5 5 5M3 15v5a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1v-5"/>',
  download: '<path d="M12 3v13m-5-5 5 5 5-5M3 16v4a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1v-4"/>',
  eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  shield: '<path d="m12 2 8 4v6c0 5-8 10-8 10S4 17 4 12V6Zm-4 9 3 3 5-5"/>',
  send: '<path d="m22 2-7 20-4-9-9-4Zm0 0L11 13"/>',
  star: '<path d="m12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z"/>',
  trash: '<path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2m2 0v14a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V6"/><path d="M10 11v6M14 11v6"/>',
  logout: '<path d="M9 5H4v14h5M10 12h11m-4-4 4 4-4 4"/>',
};
const icon = (name, size = 20) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.file}</svg>`;
const e = value => String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
const $ = (selector, root = document) => root.querySelector(selector);
const state = { user: null, intakeChat: [], intakeDraft: null, intakeBusy: false, services: [], servicesLoaded: false, meta: {}, records: [], schools: [], schoolClusters: [], schoolTotal: 0, schoolPage: 1, schoolMapStyle: 'm', schoolFilters: schoolFiltersFromParams(), selectedSchoolId: null, notifications: [], unreadNotifications: 0, notifOpen: false, notifFilter: 'all', category: 'Todos', page: 1, files: [], acervoFile: null, chat: [], conversations: [], activeConversationId: null, chatBusy: false, submission: null, afterLogin: null, authTab: 'login' };
let schoolSearchTimer;
let schoolFilterRequest;
let schoolsLeafletMap = null;
let schoolsTileLayer = null;
let schoolsMarkersLayer = null;
const svcOk = name => state.meta.services?.[name]?.ok !== false;
const svcDetail = name => state.meta.services?.[name]?.detail || '';

function renderServiceBanner() {
  const region = $('#service-status-region');
  if (!region) return;
  const services = state.meta.services || {};
  const offline = ['database', 'storage', 'ai']
    .map(key => ({ key, ...(services[key] || {}) }))
    .filter(item => item.ok === false);
  if (!offline.length) { region.innerHTML = ''; return; }
  const critical = !svcOk('database');
  const title = critical
    ? 'Serviço essencial indisponível'
    : 'Atenção: integração indisponível no momento';
  region.innerHTML = `<div class="service-banner ${critical ? 'critical' : 'degraded'}" role="alert">
    <div class="service-banner-body">${icon('info', 20)}<div>
      <strong>${title}</strong>
      <ul>${offline.map(item => `<li><b>${e(item.label || item.key)}:</b> ${e(item.detail || 'Serviço indisponível.')}</li>`).join('')}</ul>
    </div></div>
    <button type="button" class="btn btn-sm" data-action="recheck-services">${icon('renew', 14)}Verificar conexão</button>
  </div>`;
}

async function refreshServiceStatus(rerender = false) {
  try {
    const nextMeta = await api('/meta?refresh=true');
    const prevDb = svcOk('database');
    state.meta = nextMeta;
    renderServiceBanner();
    if (!prevDb && svcOk('database')) {
      state.servicesLoaded = false;
      const session = await api('/auth/me').catch(() => ({ user: null }));
      state.user = session.user;
    }
    if (rerender) await route();
  } catch (error) {
    toast(error.message, true);
  }
}
let routeVersion = 0;
let pollTimer;
let toastTimer;
let pageController;

const PAGE_ROLES = {
  inicio: null, servicos: null, escolas: null, acervo: null,
  nova: ['cidadao', 'admin'], solicitacoes: ['cidadao', 'servidor', 'admin'],
  solicitacao: ['cidadao', 'servidor', 'admin'], chat: ['cidadao', 'servidor', 'admin'],
  notificacoes: ['cidadao', 'servidor', 'admin'],
  revisar: ['servidor', 'admin'], revisoes: ['servidor', 'admin'],
  dashboard: ['servidor', 'admin'], relatorios: ['servidor', 'admin'],
  relatorio: ['servidor', 'admin'], usuarios: ['admin'],
};
function canAccessPage(page) {
  return Object.hasOwn(PAGE_ROLES, page) && (PAGE_ROLES[page] === null || PAGE_ROLES[page].includes(state.user?.role));
}
function pageFromLink(href) {
  return typeof href === 'string' && href.startsWith('#/') ? href.slice(2).split(/[/?]/)[0] : null;
}
function isSourceLink(url) {
  return /^(?:https?:\/\/|\/(?!\/|\\)|#\/)/i.test(url || '') && canFollowLink(url);
}

function canFollowLink(href) {
  if (!href || href === '#') return false;
  const page = pageFromLink(href);
  return !page || canAccessPage(page);
}
const loginActionLabel = page => ({ nova: 'Entrar para solicitar', chat: 'Entrar para conversar', solicitacoes: 'Entrar para acompanhar' })[page] || 'Entrar para continuar';

const isStaff = () => ['servidor', 'admin'].includes(state.user?.role);
const isAdmin = () => state.user?.role === 'admin';
const isCitizen = () => state.user?.role === 'cidadao';
const service = id => state.services.find(s => s.id === id);
const date = value => value ? new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'America/Cuiaba' }).format(new Date(value.length === 10 ? `${value}T12:00:00-04:00` : value)).replace(' de ', ' ').replace(' de ', ' ') : 'Não informado';
const datetime = value => value ? `${date(value)} às ${new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Cuiaba' }).format(new Date(value))}` : '';
const number = value => value === null || value === undefined ? '—' : new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 }).format(value);
const option = (value, label = value, selected = '') => `<option value="${e(value)}"${String(value) === String(selected) ? ' selected' : ''}>${e(label)}</option>`;
const FIELD_LABELS = {
  municipio: 'Município',
  etapa_ensino: 'Etapa de ensino',
  escola_citada: 'Escola citada',
  documentos_mencionados: 'Documentos mencionados',
  servico_identificado: 'Serviço identificado',
  serie_ano: 'Ano ou série',
  turno: 'Turno',
  modalidade: 'Modalidade',
  nome_estudante: 'Estudante',
};
const fieldLabel = key => FIELD_LABELS[key] || String(key || '').replaceAll('_', ' ');
const cleanSourceId = value => String(value || '').split(':chunk:')[0].trim();
const isRequestTextSource = s => {
  const vals = [s?.id, s?.origem, s?.title, s?.titulo, s?.arquivo].map(v => String(v || '').trim().toLowerCase());
  return vals.includes('texto_solicitacao');
};
function normalizeSources(sources) {
  const byDoc = new Map();
  for (const s of sources || []) {
    if (!s || isRequestTextSource(s)) continue;
    const rawId = String(s.id || s.origem || '').trim();
    const cleanId = cleanSourceId(rawId);
    const title = String(s.title || s.titulo || s.arquivo || cleanId || 'Documento institucional').trim();
    const key = (title || cleanId || rawId).toLowerCase();
    if (!byDoc.has(key)) {
      byDoc.set(key, {
        num: byDoc.size + 1,
        title,
        sub: cleanId || 'Documento institucional',
        url: s.url || '',
        rawIds: rawId ? [rawId] : [],
      });
    } else if (rawId && !byDoc.get(key).rawIds.includes(rawId)) {
      byDoc.get(key).rawIds.push(rawId);
    }
  }
  return Array.from(byDoc.values());
}
function formatTextWithSources(text, sources) {
  let out = String(text || '');
  for (const item of normalizeSources(sources)) {
    for (const rawId of item.rawIds) {
      if (rawId) out = out.replaceAll(`[${rawId}]`, `[${item.num}]`);
    }
  }
  return out;
}
const sourceList = (sources, { numbered = false } = {}) => {
  const items = normalizeSources(sources);
  if (!items.length) return '';
  return `<div class="source-list">${items.map(s => {
    const prefix = numbered ? `<strong>[${s.num}]</strong> ` : '';
    const label = `${prefix}${e(s.title)}`;
    const sub = e(s.sub);
    if (!isSourceLink(s.url)) return `<div class="source-item">${icon('document', 17)}<span>${label}<small>${sub}</small></span></div>`;
    const external = s.url.startsWith('#/') ? '' : ' target="_blank" rel="noopener noreferrer"';
    return `<a class="source-item" href="${e(s.url)}"${external}>${icon('document', 17)}<span>${label}<small>${sub}</small></span></a>`;
  }).join('')}</div>`;
};
const colors = ['green', 'blue', 'amber', 'purple'];
const statusClass = value => ({ respondida: 'success', aprovada: 'success', reprovada: 'red', aguardando_revisao: 'blue', aguardando_complementacao: 'amber', em_correcao: 'amber', erro_processamento: 'red', em_processamento: 'purple', aprovado: 'success', reprovado: 'red' })[value] || 'gray';
const statusLabel = value => state.meta.status?.[value] || ({ aprovado: 'Aprovado', reprovado: 'Reprovado' })[value] || value;
const badge = value => `<span class="badge badge-${statusClass(value)} badge-dot">${e(statusLabel(value))}</span>`;
const heading = (title, description, actions = '') => `<div class="page-heading"><div><h1>${e(title)}</h1>${description ? `<p>${e(description)}</p>` : ''}</div>${actions ? `<div class="heading-actions">${actions}</div>` : ''}</div>`;
const button = (label, href, symbol = 'plus', cls = '') => {
  if (canFollowLink(href)) return `<a class="btn ${cls}" href="${e(href)}">${icon(symbol, 16)}${e(label)}</a>`;
  if (state.user || !pageFromLink(href)) return '';
  return `<button type="button" class="btn ${cls}" data-action="login" data-login-target="${e(href)}">${icon(symbol, 16)}${e(loginActionLabel(pageFromLink(href)))}</button>`;
};
const empty = (title, description, action = '') => `<div class="empty-state">${icon('folder', 37)}<h3>${e(title)}</h3><p>${e(description)}</p>${action}</div>`;
const callout = (text, kind = '') => `<div class="callout ${kind}">${icon('info', 18)}<div>${e(text)}</div></div>`;
const stat = (label, value, caption, symbol, color = '', target = '') => { const href = canFollowLink(target) ? target : ''; return `<${href ? 'a' : 'div'} class="stat-card"${href ? ` href="${e(href)}"` : ''}><div class="stat-top"><span>${e(label)}</span><span class="stat-icon ${color}">${icon(symbol, 18)}</span></div><div class="stat-number">${e(value)}</div><div class="stat-caption">${caption}</div></${href ? 'a' : 'div'}>`; };

// O catálogo vem da API somente quando a tela precisa dele. Uma mesma consulta
// em andamento atende a navegação concorrente; não há base alternativa local.
let servicesRequest = null;
async function ensureServices() {
  if (state.servicesLoaded) return state.services;
  if (!svcOk('database')) return [];
  if (!servicesRequest) {
    servicesRequest = api('/servicos').then(result => {
      state.services = result.items;
      state.servicesLoaded = true;
      return result.items;
    }).finally(() => { servicesRequest = null; });
  }
  return servicesRequest;
}

function breadcrumbs(current, labels) {
  const parents = {
    nova: ['solicitacoes', 'Solicitações'],
    solicitacao: ['solicitacoes', isStaff() ? 'Solicitações' : 'Minhas solicitações'],
    revisar: ['revisoes', 'Fila de revisão'],
    relatorio: ['relatorios', 'Relatórios'],
  };
  const parent = parents[current];
  return `<div class="header-navigation"><a class="portal-title" href="#/inicio">${icon('home', 17)}<span>Portal de atendimento</span></a><nav class="breadcrumb" aria-label="Caminho da página">${parent ? `${canAccessPage(parent[0]) ? `<a href="#/${parent[0]}">${e(parent[1])}</a>` : `<span class="breadcrumb-parent" aria-disabled="true">${e(parent[1])}</span>`}${icon('chevron', 11)}` : ''}<span class="breadcrumb-current" aria-current="page" title="${e(labels[current] || 'Início')}">${e(labels[current] || 'Início')}</span></nav></div>`;
}

function statusExplanation(record, reviewing = false) {
  const hints = {
    recebida: 'Pedido salvo. Envie os anexos (se houver) e conclua o envio para iniciar a análise.',
    em_processamento: 'Estamos processando as informações e documentos enviados.',
    aguardando_revisao: reviewing
      ? 'Confira os dados extraídos, os anexos e a minuta abaixo para registrar sua decisão.'
      : 'Seu pedido está na fila de revisão da equipe da SEDUC.',
    aguardando_complementacao: 'A equipe solicitou informações adicionais. Veja o aviso abaixo e envie a complementação.',
    em_correcao: 'O atendimento está em revisão interna pela equipe.',
    reprovada: 'A versão anterior foi reprovada na revisão e aguarda novo encaminhamento.',
    erro_processamento: 'Ocorreu uma falha no processamento automático. Tente retomar ou aguarde a equipe.',
    aprovada: 'A resposta foi aprovada e está sendo disponibilizada.',
    respondida: 'A resposta oficial já está disponível abaixo.',
  };
  const jumps = [
    record.response ? '<a class="btn btn-secondary btn-sm" href="#pedido-resposta" data-scroll-to="pedido-resposta">Ver resposta</a>' : '',
    reviewing && (record.analysis || record.reviews?.length) ? '<a class="btn btn-secondary btn-sm" href="#pedido-analise" data-scroll-to="pedido-analise">Ir para análise</a>' : '',
    record.attachments?.length ? '<a class="btn btn-secondary btn-sm" href="#pedido-anexos" data-scroll-to="pedido-anexos">Anexos</a>' : '',
    !reviewing && isStaff() ? `<a class="btn btn-secondary btn-sm" href="#/revisar/${e(record.id)}">Abrir revisão</a>` : '',
  ].filter(Boolean).join('');
  return `<div class="status-summary"><div><div class="status-title">${badge(record.status)}<strong>Protocolo ${e(record.protocol)}</strong></div><p>${e(hints[record.status] || 'Acompanhe os detalhes deste atendimento abaixo.')}</p></div>${jumps ? `<div class="button-row">${jumps}</div>` : ''}</div>`;
}

function saveRequestDraft() {
  const form = $('#request-form');
  if (!form || form.dataset.submitted || form.dataset.owner !== state.user?.id) return;
  state.requestDraft = {
    owner: state.user.id,
    values: Object.fromEntries(new FormData(form)),
    files: [...state.files],
    submission: state.submission,
  };
}

function scrollToSection(id) {
  const target = document.getElementById(id);
  if (!target) return;
  target.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth', block: 'start' });
  const focus = target.matches('form') ? target.querySelector('select, input, textarea, button') : target;
  if (!focus.hasAttribute('tabindex') && !focus.matches('input, select, textarea, button, a')) focus.setAttribute('tabindex', '-1');
  focus.focus({ preventScroll: true });
}

const backToTop = $('#back-to-top');
function updateBackToTop() {
  const page = document.scrollingElement;
  const maxScroll = page.scrollHeight - page.clientHeight;
  backToTop.classList.toggle('is-visible', maxScroll > 0 && page.scrollTop > 0 && maxScroll - page.scrollTop <= 4);
}

window.addEventListener('scroll', updateBackToTop, { passive: true });
window.addEventListener('resize', updateBackToTop);
new ResizeObserver(updateBackToTop).observe($('.workspace'));
backToTop.addEventListener('click', () => {
  $('#main').focus({ preventScroll: true });
  window.scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
});

function toast(title, variant = 'success', detail = '') {
  clearTimeout(toastTimer);
  const type = variant === true ? 'error' : variant === false ? 'success' : (['success', 'warning', 'error', 'info'].includes(variant) ? variant : 'success');
  const iconName = type === 'success' ? 'check' : 'info';
  const role = type === 'error' || type === 'warning' ? 'alert' : 'status';
  const body = detail
    ? `<strong class="toast-title">${e(title)}</strong><span class="toast-detail">${e(detail)}</span>`
    : `<strong class="toast-title">${e(title)}</strong>`;
  $('#toast-region').innerHTML = `<div class="toast ${type}" role="${role}"><span>${icon(iconName, 19)}</span><div class="toast-body">${body}</div><button type="button" class="toast-close" data-action="close-toast" aria-label="Fechar aviso">${icon('close', 15)}</button></div>`;
  toastTimer = setTimeout(() => { $('#toast-region').textContent = ''; }, 6000);
}

function updateNotificationIndicators() {
  const count = Number(state.unreadNotifications || 0);
  const bell = $('[data-action="notifications"]');
  if (bell) {
    bell.setAttribute('aria-expanded', String(state.notifOpen));
    bell.setAttribute('aria-label', count > 0 ? `Notificações (${count} não lida${count === 1 ? '' : 's'})` : 'Notificações');
    const existing = bell.querySelector('.notif-badge');
    if (count > 0) {
      const text = count > 99 ? '99+' : String(count);
      if (existing) existing.textContent = text;
      else bell.insertAdjacentHTML('beforeend', `<span class="notif-badge" aria-hidden="true">${text}</span>`);
    } else if (existing) {
      existing.remove();
    }
  }
  const navPill = $('[data-nav-notif-count]');
  if (navPill) {
    navPill.textContent = count > 99 ? '99+' : String(count);
    navPill.classList.toggle('hidden', count <= 0);
  }
}

function renderNotificationPopover() {
  const pop = $('#notif-popover');
  if (!pop) return;
  if (!state.notifOpen) { pop.classList.add('hidden'); pop.innerHTML = ''; return; }
  const items = state.notifications.slice(0, 8);
  pop.classList.remove('hidden');
  pop.innerHTML = `<div class="notif-popover-head"><h3>Notificações${state.unreadNotifications ? ` (${state.unreadNotifications})` : ''}</h3>${state.unreadNotifications ? '<button type="button" class="btn btn-ghost btn-sm" data-action="mark-all-notifs">Marcar todas como lidas</button>' : ''}</div>
    <div class="notif-popover-list">${items.length ? items.map(n => `<button type="button" class="notif-item ${n.read ? '' : 'is-unread'}" data-open-notif="${e(n.id)}" data-notif-link="${e(n.link)}"><span class="notif-dot ${n.read ? 'is-read' : ''}" aria-hidden="true"></span><span class="notif-content"><span class="notif-title">${e(n.title)}</span><span class="notif-msg">${e(n.message)}</span><span class="notif-time">${e(datetime(n.created_at))}</span></span></button>`).join('') : '<div class="notification-empty empty-state"><p class="m-0">Você ainda não tem notificações. Avisaremos aqui quando houver novidades nos seus pedidos.</p></div>'}</div>
    <div class="notif-popover-foot"><a href="#/notificacoes" data-action="close-notifs">Ver todas as notificações</a><button type="button" class="btn btn-secondary btn-sm" data-action="close-notifs">Fechar</button></div>`;
}

function closeNotificationsPopover() {
  if (!state.notifOpen) return;
  state.notifOpen = false;
  renderNotificationPopover();
  updateNotificationIndicators();
}

async function loadNotifications(limit = 30) {
  if (!state.user || !svcOk('database')) return;
  try {
    const data = await api(`/notificacoes?limite=${limit}`);
    state.notifications = data.items || [];
    state.unreadNotifications = Number(data.unread_count || 0);
    updateNotificationIndicators();
    if (state.notifOpen) renderNotificationPopover();
  } catch {}
}

async function notificationsPage(token) {
  if (!requireRole(['cidadao', 'servidor', 'admin'])) return;
  closeNotificationsPopover();
  const data = svcOk('database')
    ? await api('/notificacoes?limite=100', { signal: pageController.signal })
    : { items: [], unread_count: 0 };
  if (token !== routeVersion) return;
  state.notifications = data.items || [];
  state.unreadNotifications = Number(data.unread_count || 0);
  updateNotificationIndicators();
  const unreadCount = state.unreadNotifications;
  const visible = state.notifFilter === 'unread'
    ? state.notifications.filter(n => !n.read)
    : state.notifications;
  $('#main').innerHTML = heading(
    'Notificações',
    'Acompanhe mudanças na situação dos seus pedidos, solicitações de complementação e respostas.',
    unreadCount ? `<button type="button" class="btn btn-secondary" data-action="mark-all-notifs">${icon('check', 16)}Marcar todas como lidas (${unreadCount})</button>` : ''
  ) + `<div class="tabs" role="group" aria-label="Filtrar notificações"><button type="button" class="tab ${state.notifFilter === 'all' ? 'active' : ''}" data-notif-filter="all" aria-pressed="${state.notifFilter === 'all'}">Todas (${state.notifications.length})</button><button type="button" class="tab ${state.notifFilter === 'unread' ? 'active' : ''}" data-notif-filter="unread" aria-pressed="${state.notifFilter === 'unread'}">Não lidas (${unreadCount})</button></div>
    <div class="panel">${visible.length ? visible.map(n => `<article class="notif-page-item ${n.read ? '' : 'is-unread'}">
      <div class="notif-page-main"><span class="notif-dot ${n.read ? 'is-read' : ''}" aria-hidden="true"></span><div class="notif-content"><strong class="notif-title">${e(n.title)}</strong><p class="notif-msg">${e(n.message)}</p><span class="notif-time">${e(datetime(n.created_at))}${n.read ? ' · Lida' : ' · Nova'}</span></div></div>
      <div class="notif-page-actions">${!n.read ? `<button type="button" class="btn btn-secondary btn-sm" data-mark-notif="${e(n.id)}">Marcar como lida</button>` : ''}${n.link && canFollowLink(n.link) ? `<button type="button" class="btn btn-sm" data-open-notif="${e(n.id)}" data-notif-link="${e(n.link)}">Abrir</button>` : ''}</div>
    </article>`).join('') : empty(state.notifFilter === 'unread' ? 'Nenhuma notificação pendente' : 'Você ainda não tem notificações', state.notifFilter === 'unread' ? 'Todas as suas notificações já foram lidas.' : 'As novidades sobre seus pedidos aparecerão aqui.')}</div>`;
}

function shell() {
  const current = (location.hash.split('?')[0].split('/')[1] || 'inicio');
  const nav = (id, label, symbol, pill = '') => {
    if (!canAccessPage(id)) return state.user ? '' : `<button type="button" class="nav-item" data-action="login" data-login-target="#/${e(id)}">${icon(symbol, 18)}<span>${id === 'chat' ? 'Entrar no assistente' : 'Entrar para continuar'}</span></button>`;
    return `<a class="nav-item ${current === id || (id === 'solicitacoes' && current === 'solicitacao') || (id === 'revisoes' && current === 'revisar') || (id === 'relatorios' && current === 'relatorio') ? 'active' : ''}" href="#/${id}" ${current === id ? 'aria-current="page"' : ''}>${icon(symbol, 18)}<span>${label}</span>${pill}</a>`;
  };
  const staff = isStaff();
  const notifCount = Number(state.unreadNotifications || 0);
  const notifPill = `<span class="nav-count${notifCount > 0 ? '' : ' hidden'}" data-nav-notif-count>${notifCount > 99 ? '99+' : notifCount}</span>`;
  $('#sidebar').innerHTML = `<div class="sidebar-head"><a class="brand brand-logo-link" href="#/inicio" aria-label="Portal de atendimento — página inicial"><span class="brand-logo-frame"><img class="brand-logo" src="/assets/images/logo_seduc.png" width="533" height="144" alt="SEDUC — Secretaria de Estado de Educação do Governo de Mato Grosso"></span></a><button type="button" class="icon-button sidebar-close" data-action="close-menu" aria-label="Fechar navegação">${icon('close', 18)}</button></div>
    <div class="sidebar-navigation"><div class="nav-section-label">${staff ? 'ÁREA DE TRABALHO' : 'SEU ATENDIMENTO'}</div>
    <nav aria-label="Atendimento">
      ${nav('inicio', 'Visão geral', 'grid')}
      ${state.user ? nav('notificacoes', 'Notificações', 'bell', notifPill) : ''}
      ${state.user ? nav('solicitacoes', staff ? 'Solicitações' : 'Minhas solicitações', 'folder') : ''}
      ${staff ? nav('revisoes', 'Fila de revisão', 'checklist') : ''}
      ${staff ? nav('dashboard', 'Indicadores', 'chart') + nav('relatorios', 'Relatórios', 'document') : ''}
      ${isAdmin() ? nav('usuarios', 'Usuários', 'users') : ''}
      ${nav('servicos', 'Serviços disponíveis', 'school')}
      ${nav('chat', 'Assistente virtual', 'chat')}
    </nav>
    <div class="nav-section-label">INFORMAÇÕES ÚTEIS</div>
    <nav aria-label="Informações úteis">${nav('escolas', 'Encontre uma escola', 'pin')}${nav('acervo', 'Documentos e fontes', 'book')}</nav></div>
    <div class="sidebar-bottom"><div class="sidebar-help">${icon('help', 20)}${canAccessPage('chat') ? '<a href="#/chat">Precisa de orientação?</a>' : '<button type="button" class="sidebar-help-action" data-action="login" data-login-target="#/chat">Entrar para conversar</button>'}</div></div>`;
  const labels = { inicio: 'Visão geral', notificacoes: 'Notificações', servicos: 'Serviços', solicitacoes: 'Solicitações', solicitacao: 'Detalhes do pedido', nova: 'Nova solicitação', revisar: 'Revisão individual', revisoes: 'Fila de revisão', chat: 'Assistente virtual', dashboard: 'Indicadores', relatorios: 'Relatórios', relatorio: 'Revisão gerencial', usuarios: 'Usuários', escolas: 'Escolas', acervo: 'Documentos e fontes' };
  $('#topbar').innerHTML = `<button class="icon-button menu-toggle" data-action="menu" aria-label="Abrir navegação" aria-controls="sidebar" aria-expanded="false">${icon('menu')}</button>${breadcrumbs(current, labels)}<div class="top-actions">${state.user ? `<div class="notif-wrap" id="notif-wrap"><button class="icon-button notification-button" data-action="notifications" aria-label="Notificações" aria-haspopup="dialog" aria-expanded="false">${icon('bell', 18)}${notifCount > 0 ? `<span class="notif-badge" aria-hidden="true">${notifCount > 99 ? '99+' : notifCount}</span>` : ''}</button><div id="notif-popover" class="notif-popover hidden" role="dialog" aria-label="Notificações recentes"></div></div><span class="header-divider"></span><button class="user-button" data-action="profile" aria-label="Gerenciar perfil de ${e(state.user.name)}"><span class="avatar">${e(state.user.initials)}</span><span class="user-info"><span class="user-name">${e(state.user.name)}</span><span class="user-role">${e(state.user.label)}</span></span>${icon('down', 14)}</button>` : `<button class="btn btn-secondary btn-sm" data-action="login">${icon('user', 15)}Entrar</button>`}</div>`;
  state.notifOpen = false;
  closeMenu();
}

const DRAWER_BREAKPOINT = '(max-width:960px)';

function setMenu(open) {
  const mobile = matchMedia(DRAWER_BREAKPOINT).matches;
  const isOpen = mobile && open;
  const sidebar = $('#sidebar');
  sidebar.classList.toggle('open', isOpen);
  $('#mobile-backdrop').classList.toggle('open', isOpen);
  document.body.classList.toggle('menu-open', isOpen);
  sidebar.inert = mobile && !open;
  if (mobile && !open) sidebar.setAttribute('aria-hidden', 'true'); else sidebar.removeAttribute('aria-hidden');
  const toggle = $('[data-action="menu"]');
  toggle?.setAttribute('aria-expanded', String(isOpen));
  toggle?.setAttribute('aria-label', isOpen ? 'Fechar navegação' : 'Abrir navegação');
}
function closeMenu() {
  const restoreFocus = $('#sidebar').contains(document.activeElement) && matchMedia(DRAWER_BREAKPOINT).matches;
  setMenu(false);
  if (restoreFocus) $('[data-action="menu"]')?.focus();
}

function openLogin(tab = 'login') {
  state.authTab = tab;
  const dialog = $('#login-dialog');
  const isRegister = tab === 'register';
  const dbDown = !svcOk('database');
  const devBlock = state.meta.demo_accounts_enabled && state.meta.demo_accounts?.length
    ? `<div class="auth-demo"><div class="login-divider">Contas de demonstração</div><div class="login-personas auth-personas">${state.meta.demo_accounts.map(acc => {
        const meta = { cidadao: ['Cidadão', 'user'], servidor: ['Servidor', 'checklist'], admin: ['Admin', 'shield'] }[acc.role] || [acc.role, 'user'];
        return `<button type="button" class="persona-btn" data-demo="${e(acc.id)}"${dbDown ? ' disabled' : ''}>${icon(meta[1], 17)}<span>${e(meta[0])}</span></button>`;
      }).join('')}</div></div>`
    : '';
  const dbWarning = dbDown ? `<div class="form-error" role="alert">O banco de dados está indisponível. Aguarde para entrar ou criar uma conta.</div>` : '';
  const activePanel = isRegister ? 'register' : 'login';
  dialog.setAttribute('aria-labelledby', `${activePanel}-title`);
  dialog.setAttribute('aria-describedby', `${activePanel}-description`);
  dialog.innerHTML = `
    <div class="auth-card">
      <button type="button" class="icon-button auth-close" data-action="close-login" aria-label="Fechar">${icon('close', 18)}</button>
      <div class="auth-brand">
        <a class="auth-logo-link" href="#/inicio" data-action="close-login" aria-label="SEDUC — página inicial"><span class="brand-logo-frame"><img class="brand-logo" src="/assets/images/logo_seduc.png" width="533" height="144" alt="SEDUC — Governo de Mato Grosso"></span></a>
        <div class="auth-brand-copy"><p class="auth-brand-title">Portal de atendimento</p><p class="auth-brand-description">Serviços educacionais e acompanhamento dos seus pedidos em um só lugar.</p></div>
        <p class="auth-brand-footer">Secretaria de Estado de Educação<br>Governo de Mato Grosso</p>
      </div>
      <div class="auth-content">
        <div class="auth-tabs" role="group" aria-label="Acesso ao portal">
          <button type="button" class="auth-tab" data-auth-tab="login" aria-pressed="${!isRegister}">Entrar</button>
          <button type="button" class="auth-tab" data-auth-tab="register" aria-pressed="${isRegister}">Criar conta</button>
        </div>
        ${dbWarning}
        <div class="auth-panels">
          <div class="auth-panel"${isRegister ? ' inert' : ''}>
            <div class="auth-heading"><h2 id="login-title">Acesse sua conta</h2><p id="login-description">Entre com seu e-mail e senha para acessar seus atendimentos.</p></div>
            <form id="login-form" class="auth-form">
              <div class="auth-fields auth-login-fields">
                <div class="field"><label for="login-email">E-mail</label><input id="login-email" name="email" type="email" required autocomplete="username"${dbDown ? ' disabled' : ''}></div>
                <div class="field"><label for="login-password">Senha</label><input id="login-password" name="password" type="password" required autocomplete="current-password"${dbDown ? ' disabled' : ''}></div>
              </div>
              <div class="form-error" id="login-error" role="alert"></div>
              <button class="btn btn-wide" type="submit"${dbDown ? ' disabled' : ''}>Entrar no portal</button>
            </form>
            ${devBlock}
          </div>
          <div class="auth-panel"${isRegister ? '' : ' inert'}>
            <div class="auth-heading"><h2 id="register-title">Criar conta de cidadão</h2><p id="register-description">Cadastre-se para solicitar serviços e acompanhar seus atendimentos.</p></div>
            <form id="register-form" class="auth-form">
              <div class="auth-fields">
                <div class="field auth-field-wide"><label for="reg-name">Nome completo</label><input id="reg-name" name="name" required minlength="2" maxlength="200" autocomplete="name"${dbDown ? ' disabled' : ''}></div>
                <div class="field"><label for="reg-email">E-mail</label><input id="reg-email" name="email" type="email" required autocomplete="email"${dbDown ? ' disabled' : ''}></div>
                <div class="field"><label for="reg-phone">Telefone <span class="optional">(opcional)</span></label><input id="reg-phone" name="phone" type="tel" maxlength="30" autocomplete="tel"${dbDown ? ' disabled' : ''}></div>
                <div class="field"><label for="reg-password">Senha <span class="optional">(mín. 8)</span></label><input id="reg-password" name="password" type="password" required minlength="8" autocomplete="new-password"${dbDown ? ' disabled' : ''}></div>
                <div class="field"><label for="reg-confirm">Confirmar senha</label><input id="reg-confirm" name="confirm" type="password" required minlength="8" autocomplete="new-password"${dbDown ? ' disabled' : ''}></div>
              </div>
              <div class="form-error" id="register-error" role="alert"></div>
              <button class="btn btn-wide" type="submit"${dbDown ? ' disabled' : ''}>Criar conta</button>
            </form>
          </div>
        </div>
        ${state.user ? `<button type="button" class="btn btn-ghost btn-wide auth-logout" data-action="logout">${icon('logout', 16)}Sair da conta atual</button>` : ''}
      </div>
    </div>`;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  if (!dbDown) $(isRegister ? '#reg-name' : '#login-email')?.focus({ preventScroll: true });
}

function resetSessionState() {
  state.chat = [];
  state.conversations = [];
  state.activeConversationId = null;
  state.intakeChat = [];
  state.intakeDraft = null;
  state.intakeBusy = false;
  state.submission = null;
  state.files = [];
  state.requestDraft = null;
  state.records = [];
  state.notifications = [];
  state.unreadNotifications = 0;
  state.notifOpen = false;
  state.notifFilter = 'all';
  state.current = null;
  state.currentReport = null;
}

async function login(email, password) {
  const result = await api('/auth/login', { method: 'POST', body: { email, password } });
  state.user = result.user; resetSessionState();
  await loadNotifications();
  $('#login-dialog').close();
  const target = (state.afterLogin && canFollowLink(state.afterLogin) ? state.afterLogin : null) || (isStaff() ? '#/revisoes' : '#/inicio');
  state.afterLogin = null;
  if (location.hash === target) route(); else location.hash = target;
  toast('Acesso liberado', 'success', `Bem-vindo(a), ${state.user.name.split(' ')[0]}!`);
}

async function loginDemo(id) {
  const result = await api('/auth/demo', { method: 'POST', body: { id } });
  state.user = result.user; resetSessionState();
  await loadNotifications();
  $('#login-dialog').close();
  const target = (state.afterLogin && canFollowLink(state.afterLogin) ? state.afterLogin : null) || (isStaff() ? '#/revisoes' : '#/inicio');
  state.afterLogin = null;
  if (location.hash === target) route(); else location.hash = target;
  toast('Acesso liberado', 'success', `Bem-vindo(a), ${state.user.name.split(' ')[0]}!`);
}

async function registerCitizen(values) {
  if (values.password !== values.confirm) throw new Error('As senhas não coincidem.');
  const result = await api('/auth/cadastro', {
    method: 'POST',
    body: { name: values.name, email: values.email, password: values.password, phone: values.phone || null },
  });
  state.user = result.user; resetSessionState();
  await loadNotifications();
  $('#login-dialog').close();
  const target = state.afterLogin || '#/inicio';
  state.afterLogin = null;
  if (location.hash === target) route(); else location.hash = target;
  toast('Conta criada com sucesso', 'success', `Bem-vindo(a), ${state.user.name.split(' ')[0]}!`);
}

function requireRole(roles) {
  if (state.user && roles.includes(state.user.role)) return true;
  if (!state.user) {
    state.afterLogin = location.hash && location.hash !== '#/inicio' ? location.hash : null;
    openLogin('login');
    if (location.hash !== '#/inicio') {
      location.hash = '#/inicio';
    } else {
      home(routeVersion);
    }
    return false;
  }
  $('#main').innerHTML = heading('Acesso restrito', 'Esta área exige um perfil autorizado.') + `<div class="panel">${empty('Permissão insuficiente', 'Sua conta atual não tem acesso a esta área.', `<div class="justify-center button-row"><button class="btn" data-action="login">${icon('user', 16)}Trocar conta</button></div>`)}</div>`;
  return false;
}

function serviceCard(s, index = 0) {
  const href = s.id === 'SED07' ? '#/escolas' : `#/nova?servico=${s.id}`;
  const accessible = canFollowLink(href);
  const action = s.id === 'SED07' ? 'Buscar escolas no mapa' : 'Iniciar atendimento';
  const tail = accessible
    ? `<span class="service-link">${action}</span>`
    : !state.user
      ? `<button type="button" class="service-link service-start" data-action="login" data-login-target="${e(href)}">Entrar para solicitar</button>`
      : '<span class="service-link service-unavailable">Solicitações abertas pelo cidadão.</span>';
  return `<${accessible ? 'a' : 'article'} class="service-card"${accessible ? ` href="${e(href)}"` : ''}><span class="service-icon ${colors[index % 4] === 'green' ? '' : colors[index % 4]}">${icon(s.icon, 23)}</span><span class="card-code">${e(s.id)}</span><h3>${e(s.title)}</h3><p>${e(s.description)}</p>${tail}</${accessible ? 'a' : 'article'}>`;
}

async function staffHome(token) {
  const dbUp = svcOk('database');
  const [reqRes, revRes] = await Promise.all([
    dbUp ? api('/solicitacoes?resumo=true', { signal: pageController.signal }) : Promise.resolve({ items: [] }),
    dbUp ? api('/revisoes?resumo=true', { signal: pageController.signal }) : Promise.resolve({ items: [] }),
    dbUp ? ensureServices() : Promise.resolve([]),
  ]);
  if (token !== routeVersion) return;
  const records = reqRes.items || [];
  const queue = revRes.items || [];
  state.records = records;
  const first = state.user?.name.split(' ')[0] || 'Equipe';
  const admin = isAdmin();
  const aguardandoRevisao = records.filter(r => r.status === 'aguardando_revisao').length;
  const aguardandoComp = records.filter(r => r.status === 'aguardando_complementacao').length;
  const emCorrecao = records.filter(r => ['em_correcao', 'reprovada', 'erro_processamento'].includes(r.status)).length;
  const respondidas = records.filter(r => r.status === 'respondida').length;

  const svcBadge = (key, label) => {
    const ok = svcOk(key);
    return `<li style="display:flex;align-items:center;justify-content:space-between;gap:8px"><span>${e(label)}</span><span class="badge ${ok ? 'badge-success' : 'badge-red'}">${ok ? 'Operacional' : 'Indisponível'}</span></li>`;
  };

  $('#main').innerHTML = heading(
    `Olá, ${first}!`,
    admin
      ? 'Central operacional e administrativa da SEDUC-MT. Para gráficos e painéis do Superset, acesse Indicadores.'
      : 'Central operacional de atendimento. Acompanhe pendências e priorize a fila de revisão.',
    `${button('Fila de revisão', '#/revisoes', 'checklist')}${button('Painel de indicadores', '#/dashboard', 'chart', 'btn-secondary')}`
  ) + `<div class="stat-grid">
      ${stat('Aguardando revisão', aguardandoRevisao, 'Pedidos prontos para decisão humana', 'checklist', '', '#/revisoes?status=aguardando_revisao')}
      ${stat('Aguardando complementação', aguardandoComp, 'Pendências abertas com o cidadão', 'info', 'amber', '#/solicitacoes?status=aguardando_complementacao')}
      ${stat('Correção / atenção', emCorrecao, 'Em correção, reprovadas ou erro', 'clock', 'blue', '#/revisoes?status=em_correcao')}
      ${stat('Respostas aprovadas', respondidas, `${records.length} solicitações no total`, 'check', 'purple', '#/solicitacoes?status=respondida')}
    </div>
    <div class="two-columns">
      <section class="panel">
        <div class="panel-head">
          <div><h2>Próximos na fila de revisão</h2><p>Atendimentos encaminhados para conferência humana.</p></div>
          <a href="#/revisoes" class="btn btn-secondary btn-sm">Ver fila (${queue.length})</a>
        </div>
        ${queue.length
          ? requestTable(queue.slice(0, 6), true)
          : empty(dbUp ? 'Fila de revisão em dia' : 'Banco de dados fora do ar', dbUp ? 'Não há pedidos aguardando revisão humana neste momento.' : 'A fila voltará assim que a conexão com o banco for restabelecida.')}
      </section>
      <aside class="aside-stack">
        <section class="panel">
          <div class="panel-head"><div><h2>Atalhos da equipe</h2><p>Acesso direto às rotinas diárias.</p></div></div>
          <div class="link-list">
            <a href="#/revisoes"><span>Fila de revisão humana</span>${icon('checklist', 16)}</a>
            <a href="#/dashboard"><span>Indicadores e Superset</span>${icon('chart', 16)}</a>
            <a href="#/relatorios"><span>Relatórios gerenciais</span>${icon('document', 16)}</a>
            <a href="#/acervo"><span>Documentos e acervo</span>${icon('book', 16)}</a>
            ${admin ? `<a href="#/usuarios"><span>Gestão de usuários</span>${icon('users', 16)}</a><a href="#/nova"><span>Abrir atendimento</span>${icon('plus', 16)}</a>` : ''}
          </div>
        </section>
        <section class="panel">
          <div class="panel-body">
            <h3>Saúde da infraestrutura</h3>
            <ul class="audit-list" style="margin-top:8px">
              ${svcBadge('database', 'Banco de dados')}
              ${svcBadge('storage', 'Silo (arquivos)')}
              ${svcBadge('ai', 'IA (OpenAI)')}
            </ul>
            <button type="button" class="btn btn-secondary btn-sm btn-wide" data-action="check-services" style="margin-top:12px">${icon('renew', 15)}Verificar serviços</button>
          </div>
        </section>
      </aside>
    </div>`;
}

async function home(token) {
  if (isStaff()) return staffHome(token);
  const dbUp = svcOk('database');
  const [result] = await Promise.all([
    state.user && dbUp ? api('/solicitacoes?resumo=true', { signal: pageController.signal }) : Promise.resolve({ items: [] }),
    dbUp ? ensureServices() : Promise.resolve([]),
  ]);
  const records = result.items;
  if (token !== routeVersion) return;
  state.records = records;
  const first = state.user?.name.split(' ')[0];
  const featured = state.services.slice(0, 4);
  const topActions = dbUp ? `${button('Nova solicitação', '#/nova', 'plus')}${button('Ver serviços', '#/servicos', 'book', 'btn-secondary')}` : '';
  $('#main').innerHTML = heading(first ? `Olá, ${first}!` : 'Atendimento educacional da SEDUC-MT', 'Acompanhe solicitações, envie documentos e consulte orientações oficiais.', topActions) + (state.user && records.length ? `<div class="stat-grid">${stat('Meus atendimentos', records.length, 'Pedidos registrados no portal', 'folder', '', '#/solicitacoes')}${stat('Em acompanhamento', records.filter(r => r.status !== 'respondida').length, 'Etapas em andamento', 'clock', 'blue', '#/solicitacoes?status=em_acompanhamento')}${stat('Aguardando informações', records.filter(r => r.status === 'aguardando_complementacao').length, 'Pendências abertas', 'info', 'amber', '#/solicitacoes?status=aguardando_complementacao')}${stat('Respostas disponíveis', records.filter(r => r.status === 'respondida').length, '<span>Revisadas pela equipe</span>', 'check', 'purple', '#/solicitacoes?status=respondida')}</div>` : '') + `<div class="section-head"><div><h2>Serviços mais procurados</h2><p>Escolha o atendimento desejado.</p></div><a href="#/servicos">Ver todos os serviços</a></div><div class="service-grid">${featured.length ? featured.map(serviceCard).join('') : empty(dbUp ? 'Catálogo indisponível' : 'Banco de dados fora do ar', dbUp ? 'Nenhum serviço disponível na base neste momento. Tente novamente mais tarde.' : 'Os serviços voltarão a aparecer assim que a conexão com o banco de dados for restabelecida.')}</div><div class="section-head"><div><h2>${state.user ? 'Suas solicitações recentes' : 'Como funciona o atendimento'}</h2><p>${state.user ? 'Acompanhe o andamento e as respostas da equipe.' : 'Fluxo estruturado com protocolo e revisão humana.'}</p></div>${state.user && records.length ? '<a href="#/solicitacoes">Ver solicitações</a>' : ''}</div><div class="two-columns"><section class="panel">${records.length ? requestTable(records.slice(0, 4), false) : `<div class="panel-body"><h3>Do primeiro contato à resposta</h3><ul class="checklist"><li>${icon('check', 17)}Escolha o serviço, preencha os dados e anexe documentos.</li><li>${icon('check', 17)}Acompanhe seu protocolo e envie complementações quando necessário.</li><li>${icon('check', 17)}Consulte a resposta final após revisão humana.</li></ul>${button('Consultar serviços', '#/servicos', 'book', 'btn-secondary')}</div>`}</section><aside class="support-card"><div class="support-illustration">${icon('chat', 33)}<span class="support-pill">Orientação inicial</span></div><h3>Tire dúvidas com o assistente</h3><p>Consulte orientações sobre os serviços e a situação dos seus protocolos.</p>${button('Conversar com o assistente', '#/chat', 'chat', 'btn-secondary btn-wide')}</aside></div>`;
}

function requestTable(records, review = false) {
  if (!records.length) return empty('Nenhuma solicitação encontrada', 'Tente outros filtros ou registre uma nova solicitação.', review ? '' : button('Nova solicitação', '#/nova'));
  return `<div class="table-wrap${review ? '' : ' compact-mobile'}"><table><thead><tr><th>PROTOCOLO / SERVIÇO</th><th>${review ? 'SOLICITANTE' : 'DATA DO PEDIDO'}</th><th>SITUAÇÃO</th><th><span class="sr-only">Ações</span></th></tr></thead><tbody>${records.map(r => `<tr><td><a class="protocol" href="#/${review ? 'revisar' : 'solicitacao'}/${e(r.id)}">${e(r.protocol)}</a><span class="table-subtext">${e(service(r.service_id)?.title || r.service_id)}</span></td><td>${review ? e(r.requester_name) : e(date(r.created_at))}${review ? `<span class="table-subtext">${e(date(r.created_at))}</span>` : ''}</td><td>${badge(r.status)}</td><td><a class="table-action" href="#/${review ? 'revisar' : 'solicitacao'}/${e(r.id)}" aria-label="Abrir ${e(r.protocol)}">${icon('eye', 16)}</a></td></tr>`).join('')}</tbody></table></div>`;
}

async function catalogue(token) {
  await ensureServices();
  if (token !== routeVersion) return;
  $('#main').innerHTML = heading('Serviços disponíveis', 'Escolha o atendimento de que você precisa para ver os dados solicitados e iniciar o pedido.', `<span class="badge badge-green">${state.services.length} SERVIÇOS</span>`) + `<div class="filterbar"><div class="field search-field"><label for="service-search">Buscar serviço</label><div class="search-inline">${icon('search', 17)}<input id="service-search" type="search" placeholder="Matrícula, histórico, EJA…"></div></div></div><div class="tabs" role="group" aria-label="Categorias de serviços">${['Todos', 'Matrículas', 'Documentos', 'Orientações'].map(c => `<button class="tab ${c === state.category ? 'active' : ''}" data-category="${e(c)}" aria-pressed="${c === state.category}">${e(c)}</button>`).join('')}</div><div id="catalogue-results" class="service-grid catalog-grid"></div>`;
  filterCatalogue();
}
function filterCatalogue() {
  const search = $('#service-search')?.value.toLocaleLowerCase('pt-BR') || '';
  const items = state.services.filter(s => (state.category === 'Todos' || s.group === state.category) && `${s.title} ${s.description}`.toLocaleLowerCase('pt-BR').includes(search));
  $('#catalogue-results').innerHTML = items.length ? items.map(serviceCard).join('') : empty(state.services.length ? 'Nenhum serviço encontrado' : 'Catálogo indisponível', state.services.length ? 'Experimente outra palavra ou categoria.' : 'Nenhum serviço disponível na base neste momento. Tente novamente mais tarde.');
}

async function listRequests(token, review = false, query = new URLSearchParams()) {
  if (!requireRole(review ? ['servidor', 'admin'] : ['cidadao', 'servidor', 'admin'])) return;
  const [result] = await Promise.all([api(review ? '/revisoes?resumo=true' : '/solicitacoes?resumo=true', { signal: pageController.signal }), ensureServices()]);
  if (token !== routeVersion) return;
  state.records = result.items; state.page = 1;
  const canCreate = isCitizen() || isAdmin();
  $('#main').innerHTML = heading(review ? 'Fila de revisão humana' : isStaff() ? 'Solicitações' : 'Minhas solicitações', review ? 'Confira os dados extraídos, anexos, fontes e minuta antes de decidir.' : 'Acompanhe protocolos, pendências e respostas.', review ? `<span class="badge badge-blue">${result.items.length} NA FILA</span>` : canCreate ? button('Nova solicitação', '#/nova') : button('Fila de revisão', '#/revisoes', 'checklist', 'btn-secondary')) + `<form class="filterbar" id="request-filters"><div class="field search-field"><label for="request-search">Buscar atendimento</label><div class="search-inline">${icon('search', 17)}<input id="request-search" name="q" type="search" placeholder="Protocolo, serviço ou estudante"></div></div><div class="field"><label for="request-service">Serviço</label><select id="request-service" name="service">${option('', 'Todos os serviços')}${state.services.map(s => option(s.id, s.title)).join('')}</select></div><div class="field"><label for="request-status">Situação</label><select id="request-status" name="status">${option('', 'Todas as situações')}${option('em_acompanhamento', 'Em acompanhamento (não respondidos)')}${Object.entries(state.meta.status).map(([k, v]) => option(k, v)).join('')}</select></div></form><div class="panel" id="request-results"></div>`;
  for (const [key, selector] of [['q', '#request-search'], ['service', '#request-service'], ['status', '#request-status']]) {
    const value = query.get(key);
    if (value && (key === 'q' || [...$(selector).options].some(item => item.value === value))) $(selector).value = value;
  }
  filterRequests(review);
}
function filterRequests(review = location.hash.startsWith('#/revisoes')) {
  const form = $('#request-filters'); if (!form) return;
  const values = Object.fromEntries(new FormData(form));
  const q = (values.q || '').toLocaleLowerCase('pt-BR');
  const records = state.records.filter(r => (!values.service || values.service === r.service_id) && (!values.status || (values.status === 'em_acompanhamento' ? r.status !== 'respondida' : values.status === r.status)) && `${r.protocol} ${service(r.service_id)?.title || ''} ${r.student}`.toLocaleLowerCase('pt-BR').includes(q));
  const maxPage = Math.max(1, Math.ceil(records.length / 8)); state.page = Math.min(state.page, maxPage);
  $('#request-results').innerHTML = requestTable(records.slice((state.page - 1) * 8, state.page * 8), review) + (records.length ? `<div class="table-footer"><span>${records.length} atendimento${records.length === 1 ? '' : 's'}</span><div class="button-row"><button class="btn btn-secondary btn-sm" data-action="previous-page" ${state.page === 1 ? 'disabled' : ''}>Anterior</button><span>${state.page} de ${maxPage}</span><button class="btn btn-secondary btn-sm" data-action="next-page" ${state.page === maxPage ? 'disabled' : ''}>Próxima</button></div></div>` : '');
}

function renderField(f) {
  return `<div class="field"><label for="field-${e(f.key)}">${e(f.label)}${!f.required ? '<span class="optional">opcional</span>' : ''}</label>${f.type === 'select' ? `<select id="field-${e(f.key)}" name="${e(f.key)}" ${f.required ? 'required' : ''}>${option('', 'Selecione')}${f.options.map(v => option(v)).join('')}</select>` : `<input id="field-${e(f.key)}" name="${e(f.key)}" type="${e(f.type)}" maxlength="1000" ${f.required ? 'required' : ''} placeholder="${f.required ? 'Informe' : 'Opcional'}">`}<span class="field-error" data-error="${e(f.key)}"></span></div>`;
}

function defaultIntakeDraft() {
  return {
    service_id: null,
    service_title: null,
    purpose: null,
    beneficiary: null,
    student: '',
    relationship: '',
    fields: {},
    description: '',
    contexto_suficiente: false,
    perguntas_realizadas: 0,
    fase_atual: 'servico_e_objetivo',
    fases: [
      { id: 'servico_e_objetivo', titulo: 'Serviço e objetivo', status: 'atual' },
      { id: 'beneficiario', titulo: 'Identificação do beneficiário', status: 'pendente' },
      { id: 'dados_obrigatorios', titulo: 'Dados obrigatórios do serviço', status: 'pendente' },
      { id: 'esclarecimento_contexto', titulo: 'Esclarecimento do contexto', status: 'pendente' },
      { id: 'confirmacao_envio', titulo: 'Revisão e envio', status: 'pendente' },
    ],
    campos_faltantes: [],
    sugestao_contexto: '',
    pronto_para_enviar: false,
  };
}

function renderIntakeChatView(dbDown, storageDown, aiUp, maxMb) {
  if (!state.intakeDraft) state.intakeDraft = defaultIntakeDraft();
  if (!state.intakeChat.length) {
    state.intakeChat.push({
      role: 'assistant',
      text: dbDown
        ? 'O banco de dados está fora do ar no momento. A abertura por chat voltará quando a conexão retornar.'
        : `Olá, ${state.user.name.split(' ')[0]}! Vou conduzir você pelas etapas do protocolo de abertura antes de enviar seu pedido.\n\nPara começar, conte o que você precisa (ex.: matrícula, transferência, histórico, EJA ou lista de escolas) e se busca uma orientação, um registro formal ou conferência de documentos.`,
    });
  }
  const draft = state.intakeDraft;
  const starterChips = [
    'Quero matricular meu filho no Ensino Médio em Cuiabá.',
    'Preciso saber quais escolas têm EJA Médio e as 10 melhores por IDEB.',
    'Quero conferir documentos para matrícula em 2027.',
  ];
  const fasesHtml = (draft.fases || []).map(f => {
    const cls = f.status === 'concluida' ? 'is-done' : f.status === 'atual' ? 'is-current' : '';
    const badgeCls = f.status === 'concluida' ? 'badge-green' : f.status === 'atual' ? 'badge-blue' : 'badge-gray';
    const rotulo = f.status === 'concluida' ? 'Concluída' : f.status === 'atual' ? 'Atual' : 'Pendente';
    return `<li class="intake-phase ${cls}"><span>${e(f.titulo)}</span><span class="badge ${badgeCls}">${rotulo}</span></li>`;
  }).join('');
  const camposColetados = Object.entries(draft.fields || {}).filter(([, v]) => v);
  const resumoEnvio = draft.pronto_para_enviar ? `<div class="intake-summary-card" id="intake-summary-card">
    <h3>Resumo estruturado pronto para abertura</h3>
    <p class="text-sm"><strong>Serviço:</strong> ${e(draft.service_title || draft.service_id)} · <strong>Objetivo:</strong> ${e(draft.purpose)}</p>
    <p class="text-sm"><strong>Beneficiário:</strong> ${e(draft.student)} (${e(draft.relationship)})</p>
    ${camposColetados.length ? `<p class="text-sm"><strong>Dados:</strong> ${camposColetados.map(([k, v]) => `${e(fieldLabel(k))}: ${e(v)}`).join(' · ')}</p>` : ''}
    <p class="text-sm pre-wrap" style="margin-top:6px"><strong>Descrição consolidada:</strong> ${e(draft.description)}</p>
    <div class="button-row" style="margin-top:12px">
      <button type="button" class="btn" data-action="submit-intake-request" id="submit-intake-btn"${dbDown ? ' disabled' : ''}>${icon('plus', 16)}Confirmar e enviar solicitação</button>
      <button type="button" class="btn btn-secondary" data-action="reset-intake-chat">Reiniciar conversa</button>
    </div>
  </div>` : '';

  return `<div class="chat-layout"><section class="chat-panel">
    <div class="chat-head">
      <span class="bot-avatar">${icon('chat', 22)}</span>
      <div><h2>Triagem guiada por chat</h2><p>${dbDown ? 'Bloqueado: banco de dados fora do ar' : aiUp ? 'Assistente IA coletando fases obrigatórias do protocolo' : 'Modo protocolo guiado ativo'}</p></div>
      <span class="badge ${dbDown ? 'badge-red' : aiUp ? 'badge-green' : 'badge-amber'}" style="margin-left:auto">${dbDown ? 'OFFLINE' : aiUp ? 'IA GUIADA' : 'PROTOCOLO'}</span>
    </div>
    <div class="chat-messages" id="intake-messages" tabindex="0" role="log" aria-label="Triagem para abertura de atendimento" aria-live="polite">
      ${state.intakeChat.map(m => `<div class="chat-message ${m.role === 'user' ? 'user' : ''}">
        <span class="${m.role === 'user' ? 'avatar' : 'bot-avatar'}" aria-hidden="true">${m.role === 'user' ? e(state.user.initials) : icon('chat', 17)}</span>
        <div class="bubble"><div class="pre-wrap">${chatText(m)}</div></div>
      </div>`).join('') + (state.intakeBusy ? '<div class="chat-message"><span class="bot-avatar"><span class="spinner"></span></span><div class="bubble">Validando fase do protocolo…</div></div>' : '')}
    </div>
    ${state.intakeChat.length <= 1 ? `<div class="chat-mobile-suggestions" style="display:flex" aria-label="Exemplos de abertura">${starterChips.map(s => `<button type="button" class="filter-chip" data-intake-question="${e(s)}"${dbDown ? ' disabled' : ''}>${e(s)}</button>`).join('')}</div>` : ''}
    ${resumoEnvio}
    <div class="intake-attach-bar">
      <label class="dropzone${storageDown || dbDown ? ' is-disabled' : ''}" id="dropzone" for="request-files">${icon('upload', 20)}<span><strong>${storageDown ? 'Anexos indisponíveis no momento' : 'Anexar documentos (opcional)'}</strong> · Até ${maxMb} MB</span><input id="request-files" type="file" multiple accept="${(state.meta.upload?.extensions || []).join(',')}"${storageDown || dbDown ? ' disabled' : ''}></label>
      <ul class="file-list" id="selected-files"></ul>
    </div>
    <div class="form-error" id="intake-error" role="alert" style="padding:0 16px"></div>
    <form class="chat-input-form" id="intake-chat-form">
      <label for="intake-input" class="sr-only">Sua resposta</label>
      <input id="intake-input" name="message" maxlength="2000" placeholder="${dbDown ? 'Banco de dados fora do ar…' : 'Responda às perguntas ou detalhe o seu pedido…'}" autocomplete="off" required${dbDown || state.intakeBusy ? ' disabled' : ''}>
      <button class="btn" type="submit" aria-label="Enviar resposta"${dbDown || state.intakeBusy ? ' disabled' : ''}>${icon('send', 17)}</button>
    </form>
  </section>
  <aside class="aside-stack">
    <section class="panel"><div class="panel-body">
      <h3>Protocolo de abertura</h3>
      <p class="text-sm muted">Fases obrigatórias antes da criação do protocolo.</p>
      <ul class="intake-phases">${fasesHtml}</ul>
      <div class="service-guide-section">
        <h4>Dados coletados</h4>
        <dl class="definition-grid">
          <div><dt>Serviço</dt><dd>${e(draft.service_title || 'A definir')}</dd></div>
          <div><dt>Objetivo</dt><dd>${e(draft.purpose || 'A definir')}</dd></div>
          <div><dt>Beneficiário</dt><dd>${e(draft.student ? `${draft.student} (${draft.relationship})` : 'A definir')}</dd></div>
          ${camposColetados.map(([k, v]) => `<div><dt>${e(fieldLabel(k))}</dt><dd>${e(v)}</dd></div>`).join('')}
        </dl>
      </div>
      ${draft.campos_faltantes?.length ? `<div class="service-guide-section"><h4>Campos obrigatórios pendentes</h4><ul class="guide-chips">${draft.campos_faltantes.map(c => `<li>${e(c)}</li>`).join('')}</ul></div>` : ''}
      <div class="service-guide-section button-row">
        <button type="button" class="btn btn-secondary btn-wide" data-action="intake-to-form"${!draft.service_id ? ' disabled' : ''}>Transferir para formulário manual</button>
        <button type="button" class="btn btn-secondary btn-wide" data-action="reset-intake-chat">Limpar conversa</button>
      </div>
    </div></section>
  </aside></div>`;
}

async function sendIntakeChat(message) {
  if (state.intakeBusy || !message.trim()) return;
  if (!state.intakeDraft) state.intakeDraft = defaultIntakeDraft();
  const texto = message.trim();
  state.intakeChat.push({ role: 'user', text: texto });
  state.intakeBusy = true;
  route();
  const session = state.user?.id;
  try {
    const res = await api('/solicitacoes/assistente', {
      method: 'POST',
      body: {
        message: texto,
        history: state.intakeChat.slice(0, -1),
        draft: state.intakeDraft,
      },
    });
    if (session === state.user?.id) {
      state.intakeDraft = res.draft_state;
      state.intakeChat.push({ role: 'assistant', text: res.assistant_message });
    }
  } catch (error) {
    if (error.status === 503) refreshServiceStatus(false);
    if (session === state.user?.id) {
      state.intakeChat.push({ role: 'assistant', text: error.message });
    }
  } finally {
    state.intakeBusy = false;
    await route();
    $('#intake-input')?.focus();
  }
}

async function submitIntakeRequest(btn) {
  const draft = state.intakeDraft;
  if (!draft || !draft.pronto_para_enviar || !draft.service_id) return;
  if (btn) { btn.disabled = true; btn.textContent = 'Abrindo protocolo…'; }
  if ($('#intake-error')) $('#intake-error').textContent = '';
  try {
    if (!state.submission) state.submission = { token: crypto.randomUUID(), record: null };
    if (!state.submission.record) {
      state.submission.record = await api('/solicitacoes', {
        method: 'POST',
        body: {
          service_id: draft.service_id,
          purpose: draft.purpose,
          description: draft.description,
          student: draft.student || state.user.name,
          relationship: draft.relationship || 'Próprio estudante',
          fields: draft.fields || {},
          client_token: state.submission.token,
          source: 'web_chat',
        },
      });
    }
    const record = await api(`/solicitacoes/${state.submission.record.id}`);
    const pendingFiles = state.files.filter(f => !record.attachments.some(a => a.name === f.name && a.size === f.size));
    if (pendingFiles.length) {
      const files = new FormData();
      pendingFiles.forEach(f => files.append('files', f));
      await api(`/solicitacoes/${record.id}/anexos`, { method: 'POST', body: files });
    }
    await api(`/solicitacoes/${record.id}/envio`, { method: 'POST', body: {} });
    state.submission = null; state.files = []; state.requestDraft = null; state.intakeChat = []; state.intakeDraft = null;
    loadNotifications();
    location.hash = `#/solicitacao/${record.id}`;
    toast('Solicitação enviada por chat', 'success', `Protocolo ${record.protocol} registrado para análise.`);
  } catch (error) {
    if ($('#intake-error')) $('#intake-error').textContent = error.message;
    toast('Erro ao abrir solicitação', 'error', error.message);
  } finally {
    if (btn?.isConnected) { btn.disabled = false; btn.innerHTML = `${icon('plus', 16)}Confirmar e enviar solicitação`; }
  }
}
async function newRequest(query, token) {
  if (!requireRole(['cidadao', 'admin'])) return;
  await ensureServices();
  if (token !== routeVersion) return;
  const draft = state.requestDraft?.owner === state.user.id ? state.requestDraft : null;
  const modoChat = query.get('modo') === 'chat';
  if (!modoChat) {
    state.files = [];
    state.submission = null;
  }
  const dbDown = !svcOk('database');
  const storageDown = !svcOk('storage');
  const aiUp = svcOk('ai');
  const selected = service(query.get('servico')) || service(draft?.values.service_id) || state.services[0];
  if (!selected) {
    $('#main').innerHTML = heading('Abrir atendimento', 'Escolha o serviço desejado para registrar seu pedido.') + `<div class="panel">${empty(dbDown ? 'Banco de dados fora do ar' : 'Catálogo indisponível', dbDown ? 'Não é possível abrir solicitações enquanto o banco de dados estiver indisponível.' : 'Nenhum serviço disponível na base neste momento. Tente novamente mais tarde.', button('Ver serviços', '#/servicos', 'book', 'btn-secondary'))}</div>`;
    return;
  }
  const maxMb = state.meta.upload?.max_file_mb || 50;
  const servicoParam = query.get('servico') ? `?servico=${encodeURIComponent(query.get('servico'))}` : '';
  const modeTabs = `<div class="tabs" role="tablist" aria-label="Forma de abertura do atendimento" style="margin-bottom:16px">
    <a class="tab ${!modoChat ? 'active' : ''}" href="#/nova${servicoParam}" role="tab" aria-selected="${!modoChat}">Formulário manual (principal)</a>
    <a class="tab ${modoChat ? 'active' : ''}" href="#/nova?modo=chat" role="tab" aria-selected="${modoChat}">Abrir por chat (assistido)</a>
  </div>`;
  if (modoChat) {
    $('#main').innerHTML = heading('Abrir atendimento', 'Converse com o assistente para cumprir as etapas obrigatórias antes de protocolar seu pedido.', button('Minhas solicitações', '#/solicitacoes', 'folder', 'btn-secondary'))
      + modeTabs
      + renderIntakeChatView(dbDown, storageDown, aiUp, maxMb);
    addFiles([]);
    const container = $('#intake-messages');
    if (container) container.scrollTop = container.scrollHeight;
    return;
  }
  $('#main').innerHTML = heading('Abrir atendimento', 'Preencha os dados abaixo. Após o envio, você receberá um protocolo para acompanhar a resposta.', button('Minhas solicitações', '#/solicitacoes', 'folder', 'btn-secondary'))
    + modeTabs
    + `<div class="two-columns"><form class="panel" id="request-form" novalidate>
      <div class="form-section">
        <div class="form-section-title"><span class="step-number">1</span><h2>Serviço e beneficiário</h2></div>
        <div class="form-grid">
          <div class="field"><label for="service-select">Serviço desejado</label><select id="service-select" name="service_id"${dbDown ? ' disabled' : ''}>${state.services.map(s => option(s.id, s.title, selected.id)).join('')}</select></div>
          <div class="field"><label for="request-purpose">Objetivo do pedido</label><select name="purpose" id="request-purpose"${dbDown ? ' disabled' : ''}>${['Orientação', 'Registro de pedido', 'Conferência de documentos'].map(v => option(v)).join('')}</select></div>
        </div>
        <div class="form-grid">
          <div class="field"><label for="beneficiary">Para quem é o atendimento?</label><select id="beneficiary" name="beneficiary"${dbDown ? ' disabled' : ''}>${option('self', `Para mim (${state.user.name})`)}${option('other', 'Para outro estudante')}</select></div>
        </div>
        <div class="form-grid hidden" id="student-fields">
          <div class="field"><label for="student-name">Nome do estudante</label><input id="student-name" name="student" maxlength="150"${dbDown ? ' disabled' : ''}><span class="field-error" data-error="student"></span></div>
          <div class="field"><label for="relationship">Vínculo com o estudante</label><select id="relationship" name="relationship"${dbDown ? ' disabled' : ''}>${option('', 'Selecione')}${['Mãe / pai', 'Responsável legal', 'Representante', 'Outro'].map(v => option(v)).join('')}</select><span class="field-error" data-error="relationship"></span></div>
        </div>
      </div>
      <div class="form-section">
        <div class="form-section-title"><span class="step-number">2</span><h2>Dados do pedido</h2></div>
        <div class="form-grid" id="dynamic-fields"></div>
        <div class="field"><label for="request-description">Explique sua necessidade</label><textarea id="request-description" name="description" maxlength="5000" required placeholder="Descreva com clareza o que você precisa, citando escola, série ou dúvidas específicas."${dbDown ? ' disabled' : ''}></textarea><span class="field-error" data-error="description"></span></div>
      </div>
      <div class="form-section">
        <div class="form-section-title"><span class="step-number">3</span><h2>Anexos <span class="optional">(opcional)</span></h2></div>
        ${storageDown ? callout('O armazenamento de arquivos (Silo) está fora do ar. O envio de anexos foi bloqueado temporariamente, mas você ainda pode enviar o pedido em texto.', 'warning') : ''}
        <label class="dropzone${storageDown || dbDown ? ' is-disabled' : ''}" id="dropzone" for="request-files">${icon('upload', 26)}<p><strong>${storageDown ? 'Envio de anexos indisponível no momento' : 'Escolha os arquivos'}</strong>${storageDown ? '' : ' ou arraste para esta área'}</p><small>PDF, DOCX, XLSX, CSV, JSON, Texto ou Áudio · Até ${maxMb} MB por arquivo</small><input id="request-files" type="file" multiple accept="${(state.meta.upload?.extensions || []).join(',')}"${storageDown || dbDown ? ' disabled' : ''}></label>
        <ul class="file-list" id="selected-files"></ul>
        <div class="form-error" id="request-error" role="alert"></div>
      </div>
      <div class="form-actions"><p>${icon('shield', 13)}${dbDown ? 'Envio bloqueado: banco de dados fora do ar.' : 'Revisão humana obrigatória antes da resposta oficial.'}</p><div class="button-row">${button('Cancelar', '#/solicitacoes', 'close', 'btn-secondary')}<button type="submit" class="btn" id="submit-request"${dbDown ? ' disabled' : ''}>${icon('plus', 16)}Enviar solicitação</button></div></div>
    </form><aside class="aside-stack sticky-aside" id="service-aside"></aside></div>`;
  updateService(selected.id);
  $('#request-form').dataset.owner = state.user.id;
  setupAudioAttachments();
  if (draft && draft.values.service_id === selected.id) {
    for (const [name, value] of Object.entries(draft.values)) {
      const input = $('#request-form').elements.namedItem(name);
      if (input && input.type !== 'file') input.value = value;
    }
    $('#beneficiary').dispatchEvent(new Event('change', { bubbles: true }));
    state.files = [...draft.files]; state.submission = draft.submission;
    addFiles([]);
  }
}

function updateService(id) {
  const selected = service(id);
  $('#dynamic-fields').innerHTML = selected.fields.map(renderField).join('');
  if (!svcOk('database')) $('#dynamic-fields').querySelectorAll('input, select').forEach(el => { el.disabled = true; });
  const obrigatorios = selected.fields.filter(f => f.required).map(f => f.label);
  $('#service-aside').innerHTML = `<section class="panel service-guide"><div class="panel-body">
    <span class="service-icon">${icon(selected.icon, 24)}</span>
    <h3>${e(selected.title)}</h3>
    <p class="text-sm muted">${e(selected.description)}</p>
    ${selected.audience ? `<div class="service-guide-section"><h4>Para quem é</h4><p class="text-sm muted">${e(selected.audience)}</p></div>` : ''}
    ${obrigatorios.length ? `<div class="service-guide-section"><h4>Informações solicitadas neste formulário</h4><ul class="guide-chips">${obrigatorios.map(item => `<li>${e(item)}</li>`).join('')}</ul></div>` : ''}
    <div class="service-guide-section"><h4>O que acontece após o envio</h4>
      <ol class="guide-steps">
        <li>Você recebe um número de protocolo ao registrar o pedido.</li>
        <li>A equipe da SEDUC analisa os dados e os documentos enviados.</li>
        <li>A resposta oficial aparece em <strong>Minhas solicitações</strong>.</li>
      </ol>
    </div>
    <div class="service-guide-section">${button('Tirar dúvidas antes de enviar', '#/chat', 'chat', 'btn-secondary btn-wide')}</div>
  </div></section>`;
}

function remainingAttachments() {
  const existing = $('#complement-form') ? (state.current?.attachments?.length || 0) : 0;
  return Math.max(0, (state.meta.upload?.max_files || 10) - existing);
}

function setupAudioAttachments() {
  setupRecorder({
    input: $('#request-files'), icon, upload: state.meta.upload || {}, signal: pageController.signal,
    hasSpace: () => state.files.length < remainingAttachments(),
    attach(file) {
      addFiles([file]);
      return state.files.includes(file);
    },
  });
}

function releaseAudioPreviews() {
  document.querySelectorAll('#selected-files audio').forEach(player => {
    player.pause();
    URL.revokeObjectURL(player.src);
  });
}

function addFiles(files) {
  if (!svcOk('storage')) {
    toast('Envio de anexos bloqueado: armazenamento de arquivos (Silo) fora do ar.', true);
    return;
  }
  const errors = [];
  const maxBytes = (state.meta.upload?.max_file_mb || 50) * 1024 * 1024;
  const exts = state.meta.upload?.extensions || [];
  for (const file of files) {
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    if (exts.length && !exts.includes(extension)) errors.push(`Formato não aceito: ${file.name}.`);
    else if (file.size === 0 || file.size > maxBytes) errors.push(`${file.name}: arquivo vazio ou acima do limite.`);
    else if (!state.files.some(f => f.name === file.name && f.size === file.size)) state.files.push(file);
  }
  const maxFiles = state.meta.upload?.max_files || 10;
  const remaining = remainingAttachments();
  if (state.files.length > remaining) { state.files = state.files.slice(0, remaining); errors.push(`Limite de ${maxFiles} arquivos por pedido.`); }
  releaseAudioPreviews();
  $('#selected-files').innerHTML = state.files.map((file, i) => {
    const audio = /\.(webm|m4a|ogg|wav|mp3)$/i.test(file.name);
    const player = audio
      ? `<audio class="file-audio" controls preload="metadata" aria-label="Ouvir ${e(file.name)}" src="${URL.createObjectURL(file)}"></audio>` : '';
    return `<li class="file-item">
      <div class="file-row">
        <span class="file-badge">${icon(audio ? 'mic' : 'file', 18)}</span>
        <div class="file-meta">
          <div class="file-title">${e(file.name)}</div>
          <div class="file-size">${number(file.size / 1024)} KB${audio ? ' · Áudio pronto para envio' : ''}</div>
        </div>
        <div class="file-actions">
          <button class="icon-button icon-button-danger" type="button" data-remove-file="${i}" aria-label="Remover ${e(file.name)}" title="Remover documento da lista">${icon('trash', 15)}</button>
        </div>
      </div>
      ${player}
    </li>`;
  }).join('');
  const finalize = $('[data-action="finalize-request"]');
  if (finalize) finalize.classList.toggle('hidden', state.files.length > 0);
  if (errors.length) toast(errors.join(' '), true);
}

function showFormError(form, error, target) {
  $(target).textContent = error.message;
  for (const [key, message] of Object.entries(error.fields || {})) {
    const input = form.elements.namedItem(key);
    if (input instanceof HTMLElement) { input.setAttribute('aria-invalid', 'true'); input.focus(); }
    const label = [...form.querySelectorAll('[data-error]')].find(el => el.dataset.error === key);
    if (label) label.textContent = message;
  }
}

function openSubmittedRequest(form, record) {
  state.submission = null;
  state.files = [];
  state.requestDraft = null;
  form.dataset.submitted = 'true';
  location.hash = `#/solicitacao/${record.id}`;
}

async function submitRequest(form) {
  const submit = $('#submit-request');
  form.querySelectorAll('[aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
  form.querySelectorAll('.field-error').forEach(el => { el.textContent = ''; });
  $('#request-error').textContent = '';
  if (!form.reportValidity()) return;
  const values = Object.fromEntries(new FormData(form));
  if (values.beneficiary === 'other' && (!values.student.trim() || !values.relationship)) {
    showFormError(form, { message: 'Informe o estudante e o vínculo.', fields: { student: 'Preencha o nome do estudante.', relationship: 'Selecione o vínculo.' } }, '#request-error'); return;
  }
  submit.disabled = true; submit.textContent = 'Processando solicitação…';
  try {
    const selected = service(values.service_id);
    if (!state.submission) state.submission = { token: crypto.randomUUID(), record: null };
    if (!state.submission.record) {
      state.submission.record = await api('/solicitacoes', {
        method: 'POST',
        body: {
          service_id: selected.id,
          purpose: values.purpose,
          description: values.description,
          student: values.beneficiary === 'other' ? values.student : state.user.name,
          relationship: values.beneficiary === 'other' ? values.relationship : 'Próprio estudante',
          fields: Object.fromEntries(selected.fields.map(f => [f.key, values[f.key] || ''])),
          client_token: state.submission.token,
        },
      });
    }
    const record = await api(`/solicitacoes/${state.submission.record.id}`);
    if (record.processing?.interrupted) {
      openSubmittedRequest(form, record);
      toast('Pedido salvo com pendência', 'warning', `Protocolo ${record.protocol} aguarda retomada do processamento.`);
      return;
    }
    if (!['recebida', 'aguardando_complementacao', 'erro_processamento'].includes(record.status)) {
      openSubmittedRequest(form, record);
      toast('Pedido registrado', 'success', `Protocolo ${record.protocol} atualizado.`);
      return;
    }
    const pendingFiles = state.files.filter(f => !record.attachments.some(a => a.name === f.name && a.size === f.size));
    if (pendingFiles.length) {
      const files = new FormData();
      pendingFiles.forEach(f => files.append('files', f));
      await api(`/solicitacoes/${record.id}/anexos`, { method: 'POST', body: files });
    }
    let sent = null;
    try {
      sent = await api(`/solicitacoes/${record.id}/envio`, { method: 'POST', body: {} });
    } catch (error) {
      if (error.status !== 503 || typeof error.payload?.retryable !== 'boolean') throw error;
      if (error.payload.retryable) {
        submit.textContent = 'Finalizando análise…';
        try {
          await new Promise(resolve => setTimeout(resolve, 400));
          sent = await api(`/solicitacoes/${record.id}/retomar`, { method: 'POST', body: {} });
        } catch (retryError) {
          if (retryError.status !== 503 || typeof retryError.payload?.retryable !== 'boolean') throw retryError;
          openSubmittedRequest(form, record);
          toast('Envio salvo com ressalva', 'warning', retryError.message);
          return;
        }
      } else {
        openSubmittedRequest(form, record);
        toast('Envio salvo com ressalva', 'warning', error.message);
        return;
      }
    }
    loadNotifications();
    openSubmittedRequest(form, record);
    if (sent?.status === 'aguardando_complementacao') {
      toast(
        'Solicitação registrada com pendência',
        'warning',
        sent.pending?.length
          ? `Faltam informações para concluir esta etapa: ${sent.pending.join(' · ')}`
          : 'Ainda faltam informações obrigatórias para enviar à revisão.',
      );
    } else {
      toast('Solicitação enviada', 'success', `Protocolo ${record.protocol} encaminhado para análise.`);
    }
  } catch (error) {
    showFormError(form, error, '#request-error');
    if (state.submission?.record) $('#request-error').textContent += ` Protocolo salvo: ${state.submission.record.protocol}.`;
  } finally {
    if (submit.isConnected) { submit.disabled = false; submit.innerHTML = `${icon('plus', 16)}${state.submission?.record ? 'Concluir envio' : 'Enviar solicitação'}`; }
  }
}

async function detail(id, token, reviewing = false) {
  if (!requireRole(reviewing ? ['servidor', 'admin'] : ['cidadao', 'servidor', 'admin'])) return;
  const [record] = await Promise.all([api(`/solicitacoes/${encodeURIComponent(id)}`, { signal: pageController.signal }), ensureServices()]);
  if (token !== routeVersion) return;
  state.current = record; state.files = [];
  const selected = service(record.service_id);
  const canReview = reviewing && record.status === 'aguardando_revisao' && Boolean(record.analysis);
  const canComplement = !reviewing && (isCitizen() || isAdmin()) && ['aguardando_complementacao', 'erro_processamento', 'recebida'].includes(record.status);
  const fields = Object.entries(record.fields || {}).filter(([, value]) => value);
  const retry = record.processing?.interrupted ? `<div class="callout warning" role="status"><p>O processamento não foi concluído.${record.processing.retryable ? ' Você pode tentar novamente.' : ' A equipe deverá conferir o pedido.'}</p>${record.processing.retryable ? '<button class="btn btn-secondary btn-sm" data-action="retry-processing">Tentar novamente</button>' : ''}</div>` : '';
  const pending = retry + (record.pending?.length ? callout(`${record.status === 'aguardando_complementacao' ? 'Etapa incompleta — informe os itens pendentes abaixo para avançar para revisão: ' : ''}${record.pending.join(' · ')}`, 'warning') : '');
  const canRate = record.owner_id === state.user?.id;
  const response = record.response ? `<section class="detail-section" id="pedido-resposta"><div class="mb-17 section-head"><h2>Resposta oficial</h2><span class="badge badge-green">APROVADA</span></div><div class="response-box"><p class="pre-wrap">${chatText({ role: 'assistant', text: formatTextWithSources(record.response.text, record.response.sources) })}</p><p class="mt-15 field-hint">Revisada por ${e(record.response.approved_by)} · ${e(datetime(record.response.approved_at))} · Versão ${record.response.version}</p></div><div class="mt-17">${sourceList(record.response.sources, { numbered: true })}</div>${canRate ? `<div class="mt-25"><h3>Avalie este atendimento</h3><div class="rating-buttons" aria-label="Avaliar atendimento">${[1, 2, 3, 4, 5].map(n => `<button class="rating-btn ${record.rating === n ? 'selected' : ''}" data-rating="${n}" data-id="${e(id)}" aria-label="Nota ${n} de 5" aria-pressed="${record.rating === n}">${n}</button>`).join('')}</div></div>` : ''}</section>` : '';
  const extractedAnexos = record.analysis?.dados_extraidos?.anexos || [];
  const extractedFields = Object.entries(record.analysis?.dados_extraidos?.campos_estruturados || {}).filter(([, val]) => val !== null && val !== '' && (!Array.isArray(val) || val.length));
  const verificacoes = record.analysis?.verificacoes || [];
  const observacoesInternas = record.analysis?.observacoes_internas || [];
  const extractedHtml = (extractedAnexos.length || extractedFields.length || verificacoes.length || observacoesInternas.length) ? `
    ${observacoesInternas.length ? `<div class="mt-16">${callout(observacoesInternas.join(' · '), 'warning')}</div>` : ''}
    ${extractedFields.length ? `<div class="mt-16"><h3>Campos estruturados extraídos</h3><dl class="definition-grid">${extractedFields.map(([k, v]) => `<div><dt>${e(fieldLabel(k))}</dt><dd>${e(Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : v)}</dd></div>`).join('')}</dl></div>` : ''}
    ${verificacoes.length ? `<div class="mt-16"><h3>Verificações automáticas</h3><ul class="audit-list">${verificacoes.map(v => {
      if (typeof v === 'string') return `<li>${e(v)}</li>`;
      const ruleLabels = {
        extracao_anexo_rf02_rf03: 'Leitura e extração de anexo',
        campo_com_evidencia: 'Conferência de dado informado',
        verificacao_conteudo: 'Verificação de conteúdo',
        verificacao_anexo: 'Verificação de anexo',
      };
      const rawRule = v.regra || v.titulo || v.nome || v.tipo || v.item || v.etapa || '';
      const rawStatus = v.status || v.resultado || v.situacao || (typeof v.aprovado === 'boolean' ? (v.aprovado ? 'aprovada' : 'falha') : typeof v.ok === 'boolean' ? (v.ok ? 'ok' : 'falha') : '');
      const statusTexto = ({ extraido: 'Extraído', inconsistente: 'Inconsistente', aprovada: 'Aprovada', ok: 'OK', falha: 'Falha' })[rawStatus] || rawStatus || 'Registrada';
      const badgeCls = ['aprovada', 'ok', 'extraido'].includes(rawStatus) ? 'badge-success' : 'badge-amber';
      const origemArq = v.arquivo || v.origem?.arquivo;
      const origemLabel = origemArq === 'texto_solicitacao' ? 'Texto da solicitação' : origemArq;
      let detalhe = v.detalhe || v.descricao || v.mensagem || v.motivo || v.observacao || (v.valor ? `Valor: ${Array.isArray(v.valor) ? v.valor.join(', ') : v.valor}` : '');
      if (!detalhe && v && typeof v === 'object') {
        const ignorar = new Set(['campo', 'regra', 'titulo', 'nome', 'tipo', 'item', 'etapa', 'status', 'resultado', 'situacao', 'aprovado', 'ok', 'arquivo', 'origem', 'valor']);
        const extras = Object.entries(v).filter(([k, val]) => !ignorar.has(k) && val !== null && val !== undefined && val !== '');
        if (extras.length) detalhe = extras.map(([k, val]) => `${k}: ${typeof val === 'object' ? JSON.stringify(val) : val}`).join(' · ');
      }
      const fallbackRule = !rawRule && detalhe
        ? (/anexo|arquivo|documento/i.test(detalhe) ? 'Verificação de anexo' : /formul[aá]rio|conte[uú]do|dados/i.test(detalhe) ? 'Verificação de conteúdo' : 'Verificação')
        : 'Verificação';
      const ruleLabel = ruleLabels[rawRule] || (rawRule ? rawRule.replace(/_/g, ' ').replace(/^\w/, c => c.toUpperCase()) : fallbackRule);
      const titulo = v.campo ? fieldLabel(v.campo) : ruleLabel;
      return `<li><strong>${e(titulo)}</strong> · <span class="badge ${badgeCls}">${e(statusTexto)}</span>${origemLabel ? ` · <span class="muted">${e(origemLabel)}</span>` : ''}${detalhe ? `<br><span class="muted">${e(detalhe)}</span>` : ''}</li>`;
    }).join('')}</ul></div>` : ''}
    ${extractedAnexos.length ? `<div class="mt-16"><h3>Extração documental</h3><ul class="audit-list">${extractedAnexos.map(a => `<li><strong>${e(a.arquivo)}</strong> · ${e(a.formato)} (${e(a.metodo_extracao)}) · ${a.total_elementos} elemento(s), ${a.total_tabelas} tabela(s)${a.trechos_origem?.length ? `<details class="mt-6"><summary>Ver trechos extraídos (${a.trechos_origem.length})</summary><ul class="audit-list">${a.trechos_origem.slice(0, 5).map(t => `<li><small class="muted">${t.pagina ? `Pág. ${t.pagina}` : ''}${t.linha_inicio ? ` · Linha ${t.linha_inicio}` : ''}${t.secao ? ` · ${e(t.secao)}` : ''}</small><br>${e(t.trecho)}</li>`).join('')}</ul></details>` : ''}</li>`).join('')}</ul></div>` : ''}` : '';

  const historyActionLabels = {
    recebida: 'Solicitação recebida',
    em_processamento: 'Em processamento',
    aguardando_complementacao: 'Complementação solicitada',
    aguardando_revisao: 'Encaminhado para revisão',
    em_correcao: 'Devolvido para correção',
    aprovada: 'Resposta aprovada',
    respondida: 'Resposta disponibilizada',
    reprovada: 'Atendimento reprovado',
    erro_processamento: 'Erro de processamento',
  };
  const historyHtml = record.history.slice().reverse().map(h => {
    const acao = historyActionLabels[h.situacao_nova] || statusLabel(h.situacao_nova) || h.label || 'Atualização';
    const motivo = (h.label || '').trim();
    const mostrarMotivo = motivo && motivo.toLowerCase() !== acao.toLowerCase();
    return `<li><strong>${e(acao)}</strong>${mostrarMotivo ? `<span class="timeline-detail">${e(motivo)}</span>` : ''}<small>${e(datetime(h.at))}</small></li>`;
  }).join('');

  $('#main').innerHTML = heading(selected?.title || record.service_id, `Protocolo ${record.protocol} · Registrado em ${datetime(record.created_at)}`, button(reviewing ? 'Fila de revisão' : 'Solicitações', reviewing ? '#/revisoes' : '#/solicitacoes', 'folder', 'btn-secondary')) + statusExplanation(record, reviewing) + pending + `<div class="two-columns"><div class="panel"><section class="detail-section" id="pedido-informacoes"><div class="status-title"><h2>Informações do pedido</h2>${badge(record.status)}</div><p class="request-created-at field-hint">Registrado em ${e(datetime(record.created_at))}</p><dl class="definition-grid"><div><dt>Solicitante</dt><dd>${e(record.requester_name)}</dd></div><div><dt>Estudante</dt><dd>${e(record.student || 'Não informado')}</dd></div><div><dt>Finalidade</dt><dd>${e(record.purpose)}</dd></div><div><dt>Vínculo</dt><dd>${e(record.relationship || 'Não informado')}</dd></div>${fields.map(([key, value]) => `<div><dt>${e(selected?.fields.find(f => f.key === key)?.label || key)}</dt><dd>${e(value)}</dd></div>`).join('')}</dl></section><section class="detail-section"><h2>Descrição do atendimento</h2><p class="pre-wrap">${e(record.description)}</p></section><section class="detail-section" id="pedido-anexos"><h2>Documentos enviados <span class="count-pill">${record.attachments.length}</span></h2>${record.attachments.length ? `<ul class="file-list">${record.attachments.map(a => `<li class="file-item"><div class="file-row"><span class="file-badge">${icon(a.format === 'audio' ? 'mic' : 'file', 18)}</span><div class="file-meta"><div class="file-title"><a href="${e(a.url)}" target="_blank" rel="noopener noreferrer">${e(a.name)}</a></div><div class="file-size">${number(a.size / 1024)} KB · ${e(a.format)} · ${e(({ recebido: 'Recebido', extraido: 'Extraído', erro: 'Erro de leitura' })[a.status] || a.status)}${a.error ? ` (${e(a.error)})` : ''}</div></div><div class="file-actions"><a class="icon-button" href="${e(a.url)}" target="_blank" rel="noopener noreferrer" aria-label="Baixar ${e(a.name)}" title="Baixar documento">${icon('download', 16)}</a>${canComplement ? `<button class="icon-button icon-button-danger" type="button" data-delete-attachment="${e(a.id)}" data-attachment-name="${e(a.name)}" aria-label="Excluir ${e(a.name)}" title="Excluir documento da solicitação"${!svcOk('database') ? ' disabled' : ''}>${icon('trash', 16)}</button>` : ''}</div></div></li>`).join('')}</ul>` : '<p class="text-sm muted">Nenhum anexo enviado.</p>'}</section>${response}${!record.response ? `<section class="detail-section" id="pedido-resposta">${callout('A resposta será disponibilizada após a revisão humana.', 'blue')}</section>` : ''}${canComplement ? `<section class="detail-section"><h2>${record.status === 'recebida' ? 'Concluir envio' : 'Complementar informações'}</h2><form id="complement-form" data-id="${e(id)}"><div class="field"><label for="complement-text">Informações adicionais</label><textarea id="complement-text" name="text" required maxlength="5000" placeholder="Informe os dados solicitados pela equipe."${!svcOk('database') ? ' disabled' : ''}></textarea></div>${!svcOk('storage') ? callout('Envio de anexos bloqueado: armazenamento de arquivos (Silo) fora do ar.', 'warning') : ''}<label class="dropzone${!svcOk('storage') || !svcOk('database') ? ' is-disabled' : ''}" id="dropzone" for="request-files">${icon('upload', 25)}<p><strong>${!svcOk('storage') ? 'Anexos indisponíveis no momento' : 'Adicionar anexos'}</strong>${!svcOk('storage') ? '' : ' ou arraste para esta área'}</p><input id="request-files" type="file" multiple accept="${(state.meta.upload?.extensions || []).join(',')}"${!svcOk('storage') || !svcOk('database') ? ' disabled' : ''}></label><ul class="file-list" id="selected-files"></ul><div class="form-error" id="complement-error" role="alert"></div><div class="mt-17 button-row"><button class="btn" type="submit"${!svcOk('database') ? ' disabled' : ''}>Enviar complementação</button>${record.status === 'recebida' ? `<button class="btn btn-secondary" type="button" data-action="finalize-request"${!svcOk('database') ? ' disabled' : ''}>Concluir sem complementar</button>` : ''}</div></form></section>` : ''}${reviewing ? `<section class="detail-section" id="pedido-analise"><h2>Análise e minuta</h2><dl class="definition-grid"><div><dt>Versão em análise</dt><dd>${record.version}${record.analysis?.versao_esquema ? ` · Esquema ${e(record.analysis.versao_esquema)}` : ''}</dd></div><div><dt>Resultado proposto</dt><dd>${e(record.analysis?.resultado_proposto || 'Aguardando processamento')}</dd></div></dl>${extractedHtml}<div class="mt-20">${sourceList(record.analysis?.fontes || selected?.sources, { numbered: true })}</div>${canReview ? `<form id="review-form" data-id="${e(id)}" data-version="${record.version}" class="mt-23"><div class="field"><label for="review-draft">Minuta da resposta individual</label><textarea id="review-draft" class="report-editor" name="text" maxlength="20000"${!svcOk('database') ? ' disabled' : ''}>${e(record.analysis?.minuta_resposta || '')}</textarea></div><div class="field"><label for="review-reason">Justificativa ou pendência</label><textarea id="review-reason" name="reason" required placeholder="Registre a justificativa da decisão."${!svcOk('database') ? ' disabled' : ''}></textarea></div><div class="form-error" id="review-error" role="alert"></div><div class="button-row"><button class="btn" type="submit" name="decision" value="aprovar"${!svcOk('database') ? ' disabled' : ''}>${icon('check', 16)}Aprovar e disponibilizar</button><button class="btn btn-secondary" type="submit" name="decision" value="complementar"${!svcOk('database') ? ' disabled' : ''}>Solicitar complementação</button><button class="btn btn-secondary" type="submit" name="decision" value="corrigir"${!svcOk('database') ? ' disabled' : ''}>Devolver para correção</button><button class="btn btn-danger" type="submit" name="decision" value="reprovar"${!svcOk('database') ? ' disabled' : ''}>Reprovar</button></div></form>` : ['respondida', 'em_correcao', 'reprovada', 'erro_processamento'].includes(record.status) ? `<form id="reopen-form" data-id="${e(id)}" data-version="${record.version}" class="mt-23"><div class="field"><label for="reopen-reason">Motivo para abrir nova revisão</label><input id="reopen-reason" name="reason" required maxlength="1000"${!svcOk('database') ? ' disabled' : ''}></div><button class="btn btn-secondary" type="submit"${!svcOk('database') ? ' disabled' : ''}>${icon('renew', 16)}Abrir nova revisão</button><p class="field-hint">Ao reabrir, a resposta anterior deixa de ser exibida até nova aprovação.</p></form>` : ''}</section>${record.reviews?.length ? `<section class="detail-section"><h2>Decisões registradas</h2><ul class="audit-list">${record.reviews.slice().reverse().map(r => `<li><strong>${e(r.by)}</strong> · ${e(datetime(r.at))}<br>${e(r.reason)}<br><span class="muted">Versão ${r.version} · ${e(r.decision)}</span></li>`).join('')}</ul></section>` : ''}` : ''}</div><aside class="aside-stack sticky-aside"><section class="panel" id="pedido-historico"><div class="panel-body"><h3>Histórico do atendimento</h3><ol class="timeline">${historyHtml}</ol></div></section><section class="support-card">${icon('shield', 27)}<h3>Revisão humana obrigatória</h3><p>Toda resposta individual é revisada por um servidor antes da disponibilização.</p><p class="field-hint">Este protocolo acompanha o atendimento e não efetiva matrícula ou emissão oficial na unidade escolar.</p></section></aside></div>`;
  if (canComplement) setupAudioAttachments();
  if (['em_processamento', 'recebida'].includes(record.status)) pollTimer = setTimeout(async () => { try { const next = await api(`/solicitacoes/${id}`); if (token === routeVersion && next.status !== record.status) route(); } catch {} }, 12000);
}

function barChart(rows, key, unit = '') {
  const maximum = Math.max(1, ...rows.map(r => Number(r[key]) || 0));
  return `<div role="list" aria-label="Gráfico de barras">${rows.map(r => `<div class="bar-row" role="listitem"><span class="bar-label" title="${e(r.label)}">${e(r.label)}</span><progress class="bar-track" aria-hidden="true" max="${maximum}" value="${r[key] == null ? 0 : Math.max(0, Number(r[key]))}"></progress><span class="bar-value">${number(r[key])}${r[key] == null ? '' : unit}</span></div>`).join('')}</div>`;
}

function lineChart(rows) {
  if (!rows.length) return empty('Sem dados no período', 'Selecione outro recorte para visualizar o volume.');
  const max = Math.max(1, ...rows.map(r => r.count));
  const points = rows.map((r, i) => [42 + i * (610 / Math.max(1, rows.length - 1)), 150 - (r.count / max) * 120]);
  const path = points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const ticks = [0, .5, 1].map(f => `<line x1="42" x2="652" y1="${150 - f * 120}" y2="${150 - f * 120}" stroke="#e0e6f0" stroke-dasharray="3 5"/><text x="25" y="${154 - f * 120}" fill="#5e6b83" font-size="11" text-anchor="end">${number(max * f)}</text>`).join('');
  const labels = rows.filter((r, i) => i === 0 || i === rows.length - 1 || i % Math.max(1, Math.ceil(rows.length / 6)) === 0).map(r => { const i = rows.indexOf(r); return `<text x="${points[i][0]}" y="177" fill="#5e6b83" font-size="11" text-anchor="middle">${e(r.label.slice(8) + '/' + r.label.slice(5, 7))}</text>`; }).join('');
  return `<svg class="line-chart" viewBox="0 0 690 190" role="img" aria-label="Evolução das solicitações."><defs><linearGradient id="chart-area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#b9ccef" stop-opacity=".6"/><stop offset="1" stop-color="#eff4fb" stop-opacity=".15"/></linearGradient></defs>${ticks}<polygon points="42,150 ${path} ${points.at(-1)[0]},150" fill="url(#chart-area)"/><polyline points="${path}" fill="none" stroke="#354987" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>${points.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="3" fill="#354987" stroke="white" stroke-width="1.5"/>`).join('')}${labels}</svg>`;
}

function chartPanel(title, description, rows, headers, cells, chart, wide = false) {
  return `<section class="chart-panel ${wide ? 'wide' : ''}"><div class="panel-head"><div><h2>${e(title)}</h2><p>${e(description)}</p></div>${icon('chart', 18)}</div><div class="chart">${chart}</div><details><summary>Consultar tabela · ${rows.length} registro${rows.length === 1 ? '' : 's'}</summary><div class="table-wrap"><table><thead><tr>${headers.map(h => `<th>${e(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${cells(r).map(c => `<td>${e(c)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${headers.length}">Sem dados neste recorte.</td></tr>`}</tbody></table></div></details></section>`;
}

function charts(data) {
  return `<div class="chart-grid">${chartPanel('Evolução dos atendimentos', 'Solicitações por data de abertura', data.volume, ['Data', 'Solicitações'], r => [date(r.label), r.count], lineChart(data.volume), true)}${chartPanel('Distribuição por serviço', 'Quantidade e participação no recorte', data.categories, ['Serviço', 'Quantidade', 'Participação'], r => [r.label, r.count, r.rate == null ? 'Sem base' : number(r.rate) + '%'], barChart(data.categories, 'count'))}${chartPanel('Situação dos pedidos', 'Uma contagem por protocolo, no estado atual', data.statuses, ['Situação', 'Quantidade'], r => [r.label, r.count], barChart(data.statuses, 'count'))}${chartPanel('Tempo até a resposta', 'Média em horas para os pedidos respondidos', data.times, ['Serviço', 'Média (h)', 'Pedidos usados'], r => [r.label, r.value == null ? 'Sem dados' : number(r.value), r.count], barChart(data.times, 'value', 'h'))}${chartPanel('Encaminhamento especializado', 'Casos excepcionais por serviço', data.escalations, ['Serviço', 'Encaminhados', 'Total', 'Taxa'], r => [r.label, r.count, r.total, r.rate == null ? 'Sem base' : number(r.rate) + '%'], barChart(data.escalations, 'rate', '%'))}</div>`;
}

async function dashboard(token) {
  if (!requireRole(['servidor', 'admin'])) return;
  const { signal } = pageController;
  const data = await api('/indicadores', { signal });
  if (token !== routeVersion) return;
  $('#main').innerHTML = heading('Painel de indicadores', 'Indicadores do atendimento e painéis do Superset.')
    + `<div class="stat-grid">${stat('Solicitações recebidas', data.total, 'Protocolos únicos no recorte', 'folder', '', '#/solicitacoes')}${stat('Atendimentos concluídos', `${number(data.completion_rate)}${data.completion_rate == null ? '' : '%'}`, `${data.completed} respostas disponibilizadas`, 'check', 'blue', '#/solicitacoes?status=respondida')}${stat('Tempo médio de resposta', data.average_hours == null ? '—' : number(data.average_hours) + ' h', `${data.average_hours_count} pedidos respondidos na base`, 'clock', 'amber', '#/solicitacoes?status=respondida')}${stat('Satisfação do cidadão', data.satisfaction == null ? '—' : number(data.satisfaction) + ' / 5', `${data.rating_count} avaliações recebidas`, 'star', 'purple', '#/solicitacoes?status=respondida')}</div>` + secaoSuperset();
  iniciarSuperset($('#main .superset-panel'), signal);
}

async function reports(token) {
  if (!requireRole(['servidor', 'admin'])) return;
  const [data] = await Promise.all([api('/relatorios', { signal: pageController.signal }), ensureServices()]);
  if (token !== routeVersion) return;
  const dbDown = !svcOk('database');
  const filterForm = `<form class="filterbar" id="report-generate-form">
    <div class="field"><label for="report-filter-start">A partir de</label><input id="report-filter-start" name="inicio" type="date"${dbDown ? ' disabled' : ''}></div>
    <div class="field"><label for="report-filter-end">Até</label><input id="report-filter-end" name="fim" type="date"${dbDown ? ' disabled' : ''}></div>
    <div class="field"><label for="report-filter-category">Serviço</label><select id="report-filter-category" name="categoria"${dbDown ? ' disabled' : ''}>${option('', 'Todos')}${state.services.map(s => option(s.id, s.short)).join('')}</select></div>
    <div class="field"><label for="report-filter-status">Situação</label><select id="report-filter-status" name="situacao"${dbDown ? ' disabled' : ''}>${option('', 'Todas')}${Object.entries(state.meta.status || {}).map(([k, v]) => option(k, v)).join('')}</select></div>
    <button class="btn" type="submit"${dbDown ? ' disabled' : ''}>${icon('plus', 15)}Gerar relatório</button>
  </form>`;
  const reportScope = r => {
    const f = r.snapshot?.filters || {};
    const periodo = f.inicio && f.fim ? `${date(f.inicio)} a ${date(f.fim)}` : f.inicio ? `A partir de ${date(f.inicio)}` : f.fim ? `Até ${date(f.fim)}` : 'Todo o período';
    const servico = f.categoria ? (service(f.categoria)?.short || f.categoria) : 'Todos os serviços';
    const sit = f.situacao ? statusLabel(f.situacao) : 'Todas as situações';
    return `${periodo} · ${servico} · ${sit}`;
  };
  $('#main').innerHTML = heading('Relatórios gerenciais', 'Defina o período e os filtros para gerar minutas a partir dos indicadores e registrar a revisão gerencial.')
    + callout('A aprovação do relatório gerencial é independente da aprovação individual de cada solicitação.')
    + filterForm
    + `<div class="panel">${data.items.length ? data.items.map(r => `<article class="report-card"><div><h3><a href="#/relatorio/${e(r.id)}">${e(r.title)}</a></h3><p>${e(datetime(r.created_at))} · ${r.snapshot.total} solicitações · Versão ${r.version}<br><span class="muted">${e(reportScope(r))}</span></p></div><div class="button-row">${badge(r.status)}${button('Abrir relatório', `#/relatorio/${r.id}`, 'eye', 'btn-secondary btn-sm')}</div></article>`).join('') : empty('Nenhum relatório gerado', 'Escolha o recorte acima e gere uma minuta a partir dos indicadores.')}</div>`;
}

async function reportDetail(id, token) {
  if (!requireRole(['servidor', 'admin'])) return;
  const [report] = await Promise.all([api(`/relatorios/${encodeURIComponent(id)}`, { signal: pageController.signal }), ensureServices()]);
  if (token !== routeVersion) return;
  state.currentReport = report;
  const filters = report.snapshot.filters || {};
  const canReprocess = ['reprovado', 'em_correcao'].includes(report.status);
  const reportSources = report.sources?.length ? `<section class="panel"><div class="panel-body"><h3>Fontes e rastreabilidade</h3>${sourceList(report.sources)}</div></section>` : '';
  $('#main').innerHTML = heading(report.title, `Criado em ${datetime(report.created_at)} · Versão ${report.version}`, button('Relatórios', '#/relatorios', 'folder', 'btn-secondary')) + `<div class="two-columns"><form class="panel" id="report-review-form" data-id="${e(id)}" data-version="${report.version}"><div class="form-section"><div class="mb-20 section-head"><h2>Minuta do relatório</h2>${badge(report.status)}</div><div class="field"><label for="report-text">Texto para revisão</label><textarea id="report-text" name="text" class="report-editor" maxlength="30000" required>${e(report.text)}</textarea></div><div class="field"><label for="report-reason">Justificativa da decisão</label><textarea id="report-reason" name="reason" required placeholder="Registre a justificativa da decisão gerencial."></textarea></div><div class="form-error" id="report-error" role="alert"></div><div class="button-row"><button class="btn" type="submit" value="aprovar" name="decision">${icon('check', 16)}Aprovar versão</button><button class="btn btn-secondary" type="submit" value="corrigir" name="decision">Solicitar correção</button><button class="btn btn-danger" type="submit" value="reprovar" name="decision">Reprovar</button>${canReprocess ? `<button class="btn btn-secondary" type="button" data-action="reprocess-report" data-id="${e(id)}">${icon('renew', 16)}Reprocessar com indicadores atuais</button>` : ''}</div>${report.status === 'aprovado' ? '<button class="mt-18 btn btn-secondary" type="button" data-action="download-report">Baixar versão aprovada</button>' : ''}</div></form><aside class="aside-stack"><section class="panel"><div class="panel-body"><h3>Recorte preservado</h3><dl class="mt-17 definition-grid"><div><dt>Início</dt><dd>${filters.inicio ? e(date(filters.inicio)) : 'Sem limite'}</dd></div><div><dt>Fim</dt><dd>${filters.fim ? e(date(filters.fim)) : 'Sem limite'}</dd></div><div><dt>Serviço</dt><dd>${e(service(filters.categoria)?.short || 'Todos')}</dd></div><div><dt>Situação</dt><dd>${filters.situacao ? e(statusLabel(filters.situacao)) : 'Todas'}</dd></div><div><dt>Protocolos únicos</dt><dd>${report.snapshot.total}</dd></div><div><dt>Versão dos dados</dt><dd>${report.snapshot.data_version}</dd></div>${report.model ? `<div><dt>Modelo</dt><dd>${e(report.model)}</dd></div>` : ''}${report.prompt_version ? `<div><dt>Prompt</dt><dd>${e(report.prompt_version)}</dd></div>` : ''}</dl></div></section>${reportSources}${report.reviews.length ? `<section class="panel"><div class="panel-body"><h3>Decisões registradas</h3><ul class="audit-list">${report.reviews.slice().reverse().map(r => `<li><strong>${e(r.by)}</strong> · ${e(r.decision)}<br>${e(r.reason)}<br><span class="muted">${e(datetime(r.at))} · versão ${r.version}</span></li>`).join('')}</ul></div></section>` : ''}</aside></div><section class="report-snapshot"><h2>Indicadores utilizados nesta minuta</h2>${charts(report.snapshot)}</section>`;
}

async function usersPage(token) {
  if (!requireRole(['admin'])) return;
  const result = await api('/admin/usuarios', { signal: pageController.signal });
  if (token !== routeVersion) return;
  $('#main').innerHTML = heading('Gestão de usuários', 'Crie contas de servidor e administrador e gerencie o status de acesso.', `<span class="badge badge-blue">${result.items.length} CONTAS</span>`) + `<div class="two-columns">
    <section class="panel"><div class="panel-head"><div><h2>Contas cadastradas</h2><p>Cidadãos, servidores e administradores.</p></div></div>
      <div class="table-wrap"><table><thead><tr><th>USUÁRIO</th><th>PERFIL</th><th>STATUS</th><th>AÇÃO</th></tr></thead><tbody>
      ${result.items.map(u => `<tr>
        <td><strong>${e(u.name)}</strong><span class="table-subtext">${e(u.email || u.id)}</span></td>
        <td><span class="badge badge-gray">${e(u.label)}</span></td>
        <td><span class="badge ${u.active ? 'badge-success' : 'badge-red'}">${u.active ? 'Ativo' : 'Inativo'}</span></td>
        <td>${u.id === state.user.id ? '<span class="muted text-xs">Conta atual</span>' : `<button type="button" class="btn btn-secondary btn-sm" data-toggle-user="${e(u.id)}" data-next-active="${!u.active}">${u.active ? 'Desativar' : 'Ativar'}</button>`}</td>
      </tr>`).join('')}
      </tbody></table></div>
    </section>
    <aside class="aside-stack">
      <form class="panel" id="admin-create-user-form"><div class="form-section">
        <h2>Nova conta de equipe</h2>
        <div class="field"><label for="adm-name">Nome completo</label><input id="adm-name" name="name" required minlength="2" maxlength="200"></div>
        <div class="field"><label for="adm-email">E-mail</label><input id="adm-email" name="email" type="email" required></div>
        <div class="field"><label for="adm-phone">Telefone <span class="optional">opcional</span></label><input id="adm-phone" name="phone" type="tel" maxlength="30"></div>
        <div class="field"><label for="adm-role">Perfil</label><select id="adm-role" name="role" required>${option('servidor', 'Servidor')}${option('admin', 'Administrador')}</select></div>
        <div class="field"><label for="adm-password">Senha inicial (mín. 8 caracteres)</label><input id="adm-password" name="password" type="password" required minlength="8"></div>
        <div class="form-error" id="admin-user-error" role="alert"></div>
        <button class="btn btn-wide" type="submit">${icon('plus', 16)}Criar usuário</button>
      </div></form>
    </aside>
  </div>`;
}

function destroySchoolsMap() {
  if (schoolsLeafletMap) {
    schoolsLeafletMap.remove();
    schoolsLeafletMap = null;
    schoolsTileLayer = null;
    schoolsMarkersLayer = null;
  }
}

function setSchoolsTileLayer(style = state.schoolMapStyle) {
  if (!schoolsLeafletMap || !window.L) return;
  state.schoolMapStyle = style;
  if (schoolsTileLayer) schoolsLeafletMap.removeLayer(schoolsTileLayer);
  schoolsTileLayer = window.L.tileLayer(`https://mt{s}.google.com/vt/lyrs=${style}&hl=pt-BR&x={x}&y={y}&z={z}`, {
    subdomains: ['0', '1', '2', '3'],
    maxZoom: 19,
    attribution: '&copy; Google Maps · Dados: Censo Escolar INEP / IBGE',
  }).addTo(schoolsLeafletMap);
  document.querySelectorAll('[data-map-layer]').forEach(btn => {
    const active = btn.dataset.mapLayer === style;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-pressed', String(active));
  });
}

function ensureSchoolsMap() {
  const container = $('#schools-map-canvas');
  if (!container || !window.L) return null;
  if (schoolsLeafletMap && schoolsLeafletMap.getContainer() !== container) destroySchoolsMap();
  if (!schoolsLeafletMap) {
    schoolsLeafletMap = window.L.map(container, { center: [-12.68, -55.92], zoom: 6, scrollWheelZoom: true });
    setSchoolsTileLayer(state.schoolMapStyle || 'm');
    schoolsMarkersLayer = window.L.layerGroup().addTo(schoolsLeafletMap);
    schoolsLeafletMap.on('popupopen', ev => {
      const el = ev.popup?.getElement();
      if (!el) return;
      el.querySelectorAll('[data-filter-city]').forEach(btn => {
        btn.addEventListener('click', clickEvent => {
          clickEvent.stopPropagation();
          const city = btn.dataset.filterCity;
          if (!city) return;
          if (!state.schoolFilters.municipio.includes(city)) state.schoolFilters.municipio.push(city);
          syncSchoolFilterControls();
          fetchFilteredSchools();
        });
      });
    });
  }
  return schoolsLeafletMap;
}

function schoolMapsUrl(school) {
  const query = school.address
    ? `${school.name}, ${school.address}`
    : `${school.name}, ${school.city}, Mato Grosso, Brasil`;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
}

const idebLabels = {
  anos_iniciais: 'Anos iniciais',
  anos_finais: 'Anos finais',
  ensino_medio: 'Ensino médio',
};
const idebFormat = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 2 });

function schoolIdeb(ideb) {
  if (!ideb) return '';
  const entries = Object.entries(idebLabels).filter(([key]) => key in ideb.notas);
  const hasScore = entries.some(([key]) => ideb.notas[key] != null);
  const scores = hasScore ? entries.map(([key, label]) => {
    const score = ideb.notas[key];
    return `<div><dt>${label}</dt><dd>${score == null ? '<span class="ideb-missing">Sem nota</span>' : idebFormat.format(score)}</dd></div>`;
  }).join('') : '';
  return `<section class="school-ideb" aria-label="IDEB ${e(ideb.ano)}">
    <strong>IDEB ${e(ideb.ano)}</strong>
    ${scores ? `<dl>${scores}</dl>` : '<span class="ideb-missing">Sem nota publicada</span>'}
  </section>`;
}

function schoolPopupHtml(school, showFilterCity = false) {
  const href = schoolMapsUrl(school);
  const approxNote = school.geo_precision !== 'exact'
    ? '<p class="map-popup-note">Localização aproximada na sede do município. O Censo Escolar do Inep não informa as coordenadas exatas.</p>'
    : '';
  return `<div class="map-popup">
    <h3>${e(school.name)}</h3>
    <p class="map-popup-sub">${e(school.city)} · Código Inep ${e(school.id)}</p>
    ${schoolIdeb(school.ideb)}
    ${school.address ? `<p class="map-popup-meta">${e(school.address)}</p>` : ''}
    ${school.phone ? `<p class="map-popup-meta">Tel.: ${e(school.phone)}</p>` : ''}
    ${approxNote}
    <div class="map-school-tags school-tags">${(school.stages || []).map(st => `<span class="badge badge-green">${e(st)}</span>`).join('')}${school.full_time ? '<span class="badge badge-blue">Tempo integral</span>' : ''}${school.eja_certifier ? '<span class="badge badge-purple">Certificadora da EJA</span>' : ''}</div>
    <div class="map-popup-actions">
      <a class="btn btn-sm" href="${e(href)}" target="_blank" rel="noopener noreferrer">Abrir no Google Maps</a>
      ${showFilterCity ? `<button type="button" class="btn btn-secondary btn-sm" data-filter-city="${e(school.city)}">Ver escolas de ${e(school.city)}</button>` : ''}
    </div>
  </div>`;
}

function clusterPopupHtml(cluster) {
  const cityMaps = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`Escolas Estaduais em ${cluster.city}, Mato Grosso, Brasil`)}`;
  const preview = cluster.schools.slice(0, 12);
  const rest = cluster.schools.length - preview.length;
  return `<div class="map-popup">
    <h3>${e(cluster.city)}</h3>
    <p class="map-popup-sub">${cluster.count} escola${cluster.count === 1 ? '' : 's'} estadual${cluster.count === 1 ? '' : 'is'}${cluster.full_time ? ` · ${cluster.full_time} integral` : ''}${cluster.eja_certifier ? ` · ${cluster.eja_certifier} EJA` : ''}</p>
    <ul class="map-popup-list">${preview.map(s => {
      const href = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${s.name}, ${cluster.city}, Mato Grosso, Brasil`)}`;
      return `<li><a href="${e(href)}" target="_blank" rel="noopener noreferrer">${e(s.name)}</a><br><span class="muted">INEP ${e(s.id)}${s.full_time ? ' · Integral' : ''}${s.eja_certifier ? ' · EJA' : ''}</span></li>`;
    }).join('')}${rest > 0 ? `<li class="muted">+ ${rest} escola${rest === 1 ? '' : 's'} neste município</li>` : ''}</ul>
    <div class="map-popup-actions">
      <button type="button" class="btn btn-sm" data-filter-city="${e(cluster.city)}">Ver escolas no mapa</button>
      <a class="btn btn-secondary btn-sm" href="${e(cityMaps)}" target="_blank" rel="noopener noreferrer">Google Maps</a>
    </div>
  </div>`;
}

function renderSchoolsMapMarkers(focusedSchool = null) {
  const map = ensureSchoolsMap();
  if (!map || !schoolsMarkersLayer) return;
  schoolsMarkersLayer.clearLayers();

  const clusters = state.schoolClusters || [];
  const schoolsList = state.schools || [];
  const f = state.schoolFilters;
  const openBtn = $('#schools-map-open');
  const resetBtn = $('#schools-map-reset');
  const mapFootHint = $('#schools-map-foot-hint');
  const mapSum = $('#schools-map-summary');

  const hasCities = f.municipio.length > 0;
  const showIndividualPins = Boolean(
    focusedSchool || hasCities || clusters.length === 1 || (schoolsList.length > 0 && schoolsList.length <= 25)
  );

  if (focusedSchool) {
    $('#schools-map-title').textContent = focusedSchool.name;
    $('#schools-map-subtitle').textContent = `${focusedSchool.city} · Código Inep ${focusedSchool.id}${focusedSchool.address ? ` · ${focusedSchool.address}` : ''}`;
    if (openBtn) openBtn.href = schoolMapsUrl(focusedSchool);
  } else {
    const local = f.municipio.length === 1
      ? `em ${f.municipio[0]}`
      : f.municipio.length > 1
        ? `em ${f.municipio.length} municípios (${f.municipio.slice(0, 2).join(', ')}${f.municipio.length > 2 ? '…' : ''})`
        : 'em todo o estado de Mato Grosso';
    $('#schools-map-title').textContent = `Escolas estaduais ${local}`;
    $('#schools-map-subtitle').textContent = showIndividualPins
      ? `${state.schoolTotal} escola${state.schoolTotal === 1 ? '' : 's'} marcada${state.schoolTotal === 1 ? '' : 's'} individualmente · Clique em qualquer pin para ver endereço e rota`
      : `${state.schoolTotal} escola${state.schoolTotal === 1 ? '' : 's'} em ${clusters.length} município${clusters.length === 1 ? '' : 's'} · Clique em uma cidade ou use o filtro de município para ver cada escola`;
    if (openBtn) openBtn.href = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(f.municipio.length === 1 ? `Escolas Estaduais em ${f.municipio[0]}, Mato Grosso, Brasil` : 'Escolas estaduais de Mato Grosso, Brasil')}`;
  }
  if (resetBtn) resetBtn.classList.toggle('hidden', !focusedSchool);
  state.selectedSchoolId = focusedSchool?.id || null;
  document.querySelectorAll('.school-card').forEach(card => {
    card.classList.toggle('is-selected', Boolean(focusedSchool && card.dataset.schoolId === focusedSchool.id));
  });

  if (!schoolsList.length) {
    if (mapSum) mapSum.textContent = '0 escolas no mapa';
    map.setView([-12.68, -55.92], 6);
    return;
  }

  const bounds = [];
  let focusedMarker = null;

  if (showIndividualPins) {
    const targetSchools = focusedSchool && !hasCities && clusters.length > 1 && schoolsList.length > 25
      ? schoolsList.filter(s => s.city_code === focusedSchool.city_code || s.city === focusedSchool.city)
      : schoolsList;

    const seenCoords = new Map();
    let exactCount = 0;
    let approxCount = 0;

    for (const school of targetSchools) {
      if (school.lat == null || school.lng == null) continue;
      const isExact = school.geo_precision === 'exact';
      if (isExact) exactCount += 1; else approxCount += 1;

      const key = `${school.lat.toFixed(5)},${school.lng.toFixed(5)}`;
      const dupIndex = seenCoords.get(key) || 0;
      seenCoords.set(key, dupIndex + 1);

      let plotLat = school.lat;
      let plotLng = school.lng;
      if (dupIndex > 0) {
        const angle = dupIndex * 2.399963; // ângulo áureo para distribuir sem sobrepor
        const step = isExact ? 0.00035 : 0.0014;
        const radius = step * Math.sqrt(dupIndex);
        plotLat += Math.cos(angle) * radius;
        plotLng += Math.sin(angle) * radius;
      }

      const isFocused = Boolean(focusedSchool && school.id === focusedSchool.id);
      const pinSize = isFocused ? 30 : isExact ? 22 : 18;
      const pinIcon = window.L.divIcon({
        className: '',
        html: `<div class="schools-map-school-pin${isFocused ? ' is-active' : ''}${isExact ? '' : ' is-approx'}" aria-hidden="true"><span></span></div>`,
        iconSize: [pinSize, pinSize],
        iconAnchor: [pinSize / 2, pinSize / 2],
      });
      const marker = window.L.marker([plotLat, plotLng], { icon: pinIcon, zIndexOffset: isFocused ? 1000 : isExact ? 200 : 0 })
        .bindTooltip(`${e(school.name)}${isExact ? '' : ' (aprox.)'}`, { direction: 'top', offset: [0, -pinSize / 2] })
        .bindPopup(schoolPopupHtml(school, !hasCities && clusters.length > 1), {
          maxWidth: Math.min(320, map.getSize().x - 54),
          maxHeight: map.getSize().y - 140,
          autoPanPaddingTopLeft: [6, map.getSize().x < 440 ? 80 : 52],
        });
      marker.addTo(schoolsMarkersLayer);
      if (isExact || exactCount === 0) bounds.push([plotLat, plotLng]);
      if (isFocused) focusedMarker = { marker, lat: plotLat, lng: plotLng, isExact };
    }

    if (mapFootHint) {
      mapFootHint.textContent = approxCount > 0
        ? `Pins azuis sólidos indicam localização exata (${exactCount}); pins tracejados indicam posição aproximada no município (${approxCount}).`
        : 'Cada marcador azul indica a localização exata de uma escola estadual com base no cadastro do Inep ou no endereço oficial.';
    }
    if (mapSum) mapSum.textContent = `${exactCount + approxCount} escola${exactCount + approxCount === 1 ? '' : 's'} no mapa`;

    if (focusedMarker) {
      map.once('moveend', () => {
        if (map.hasLayer(focusedMarker.marker)) focusedMarker.marker.openPopup();
      });
      map.flyTo([focusedMarker.lat, focusedMarker.lng], focusedMarker.isExact ? 16 : 13, { duration: 0.6 });
    } else if (bounds.length === 1) {
      map.setView(bounds[0], 15);
    } else if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 14 });
    }
  } else {
    for (const cluster of clusters) {
      const size = cluster.count >= 30 ? 38 : cluster.count >= 10 ? 32 : cluster.count >= 3 ? 28 : 24;
      const pinIcon = window.L.divIcon({
        className: '',
        html: `<div class="schools-map-pin">${cluster.count}</div>`,
        iconSize: [size, size],
        iconAnchor: [size / 2, size / 2],
      });
      const marker = window.L.marker([cluster.lat, cluster.lng], { icon: pinIcon })
        .bindTooltip(`${e(cluster.city)} · ${cluster.count} escola${cluster.count === 1 ? '' : 's'}`, { direction: 'top', offset: [0, -size / 2] })
        .bindPopup(clusterPopupHtml(cluster), { maxWidth: 320 });
      marker.addTo(schoolsMarkersLayer);
      bounds.push([cluster.lat, cluster.lng]);
    }
    if (mapFootHint) mapFootHint.textContent = 'Cada círculo mostra o total de escolas no município. Selecione um município (ou clique em um círculo) para ver cada escola no mapa.';
    if (mapSum) mapSum.textContent = `${clusters.length} município${clusters.length === 1 ? '' : 's'} no mapa`;
    if (bounds.length === 1) map.setView(bounds[0], 11);
    else map.fitBounds(bounds, { padding: [36, 36], maxZoom: 11 });
  }
  requestAnimationFrame(() => schoolsLeafletMap?.invalidateSize());
}

function multiFilterSummary(allLabel, selected) {
  if (!selected?.length) return allLabel;
  return selected.length === 1 ? selected[0] : `${selected.length} selecionados`;
}

function multiFilterControl(id, name, allLabel, options, selected = [], disabled = false) {
  const list = options || [];
  const label = multiFilterSummary(allLabel, selected);
  const showSearch = list.length > 6;
  return `<details class="multi-filter" id="${e(id)}" data-multi-filter="${e(name)}" data-all-label="${e(allLabel)}">
    <summary class="multi-filter-trigger"${disabled ? ' aria-disabled="true"' : ''}><span>${e(label)}</span></summary>
    <div class="multi-filter-menu" role="group" aria-label="${e(allLabel)}">
      ${showSearch ? `<input type="search" class="multi-filter-search" data-multi-search placeholder="Pesquisar…" aria-label="Pesquisar em ${e(allLabel)}" autocomplete="off"${disabled ? ' disabled' : ''}>` : ''}
      <div class="multi-filter-menu-list">
        ${list.map(opt => `<label class="multi-filter-option"><input type="checkbox" name="${e(name)}" value="${e(opt)}"${selected.includes(opt) ? ' checked' : ''}${disabled ? ' disabled' : ''}><span>${e(opt)}</span></label>`).join('') || '<span class="muted text-xs" style="padding:6px">Nenhuma opção disponível</span>'}
      </div>
    </div>
  </details>`;
}

function idebControls(years, f) {
  if (!years.length) return '<p class="field-hint">Dados do IDEB indisponíveis no momento.</p>';
  const limit = (key, label, placeholder) => `<div class="field">
    <label for="school-${key}">${label}</label>
    <input id="school-${key}" name="${key}" type="text" inputmode="decimal" data-ideb-limit
      aria-describedby="ideb-error" placeholder="${placeholder}" value="${e(f[key].replace('.', ','))}">
  </div>`;
  return `<div class="school-filter-row ideb-filters" role="group" aria-label="Filtros do IDEB">
    <div class="ideb-intro"><strong>${icon('chart', 17)} IDEB</strong><span>Notas por etapa de ensino</span></div>
    <div class="field"><label for="school-ideb-year">Edição</label>
      <select id="school-ideb-year" name="ideb_ano">${years.map((year, i) => option(i ? year : '', year, f.ideb_ano)).join('')}</select></div>
    <div class="field"><label for="school-ideb-status">Disponibilidade</label>
      <select id="school-ideb-status" name="ideb_status">${option('', 'Todas', f.ideb_status)}${option('com_nota', 'Com nota', f.ideb_status)}${option('sem_nota', 'Sem nota', f.ideb_status)}</select></div>
    ${limit('ideb_min', 'Nota mínima', '0,0')}
    ${limit('ideb_max', 'Nota máxima', '10,0')}
  </div><div id="ideb-error" class="form-error" role="alert"></div>`;
}

function syncIdebControls() {
  const form = $('#school-filters');
  if (!form?.elements.ideb_ano) return;
  const f = state.schoolFilters;
  for (const key of ['ideb_ano', 'ideb_status', 'ideb_min', 'ideb_max']) {
    const control = form.elements[key];
    if (control.matches('[data-ideb-limit]')) {
      control.disabled = f.ideb_status === 'sem_nota';
      control.value = f[key].replace('.', ',');
    } else control.value = f[key];
  }
  validateIdebRange();
}

function validateIdebRange() {
  const error = $('#ideb-error');
  if (!error) return true;
  const { ideb_min: min, ideb_max: max } = state.schoolFilters;
  const invalid = [min, max].some(value => value && (!/^\d{1,2}(?:\.\d{0,2})?$/.test(value) || Number(value) > 10));
  error.textContent = invalid ? 'Informe notas de 0 a 10, com até duas casas decimais.'
    : min && max && Number(min) > Number(max) ? 'A nota mínima deve ser menor ou igual à máxima.' : '';
  for (const el of document.querySelectorAll('[data-ideb-limit]')) el.setAttribute('aria-invalid', String(Boolean(error.textContent)));
  return !error.textContent;
}

function syncSchoolFilterControls() {
  const f = state.schoolFilters;
  document.querySelectorAll('[data-multi-filter]').forEach(details => {
    const name = details.dataset.multiFilter;
    const selected = f[name] || [];
    const span = details.querySelector('summary span');
    if (span) span.textContent = multiFilterSummary(details.dataset.allLabel || 'Todos', selected);
    details.querySelectorAll('input[type="checkbox"]').forEach(cb => {
      cb.checked = selected.includes(cb.value);
    });
  });
  renderActiveSchoolFilterChips();
}

function renderActiveSchoolFilterChips() {
  const box = $('#school-active-chips');
  if (!box) return;
  const f = state.schoolFilters;
  const pills = [];
  if (f.q.trim()) pills.push({ type: 'q', value: '', label: `Busca: ${f.q.trim()}` });
  for (const m of f.municipio) pills.push({ type: 'municipio', value: m, label: `Município: ${m}` });
  for (const st of f.etapa) pills.push({ type: 'etapa', value: st, label: `Etapa: ${st}` });
  for (const sit of f.situacao) pills.push({ type: 'situacao', value: sit, label: `Situação: ${sit}` });
  if (f.ideb_ano) pills.push({ type: 'ideb_ano', label: `IDEB: ${f.ideb_ano}` });
  if (f.ideb_status) pills.push({ type: 'ideb_status', label: f.ideb_status === 'com_nota' ? 'Com nota do IDEB' : 'Sem nota do IDEB' });
  if (f.ideb_min) pills.push({ type: 'ideb_min', label: `IDEB ≥ ${idebFormat.format(f.ideb_min)}` });
  if (f.ideb_max) pills.push({ type: 'ideb_max', label: `IDEB ≤ ${idebFormat.format(f.ideb_max)}` });
  if (f.tempo_integral) pills.push({ type: 'tempo_integral', value: '', label: 'Tempo Integral' });
  if (f.eja_certificadora) pills.push({ type: 'eja_certificadora', value: '', label: 'Certificadora EJA' });
  box.innerHTML = pills.map(p => `<button type="button" class="active-filter-pill" data-remove-school-filter="${e(p.type)}" data-filter-value="${e(p.value)}" aria-label="Remover filtro ${e(p.label)}"><span>${e(p.label)}</span><span aria-hidden="true">×</span></button>`).join('');
}

function buildSchoolQueryParams() {
  const f = state.schoolFilters;
  const qs = new URLSearchParams();
  if (f.q.trim()) qs.set('q', f.q.trim());
  for (const m of f.municipio) qs.append('municipio', m);
  for (const st of f.etapa) qs.append('etapa', st);
  if (f.tempo_integral) qs.set('tempo_integral', 'true');
  if (f.eja_certificadora) qs.set('eja_certificadora', 'true');
  for (const sit of f.situacao) qs.append('situacao', sit);
  for (const key of ['ideb_ano', 'ideb_status', 'ideb_min', 'ideb_max']) {
    if (f[key]) qs.set(key, f[key]);
  }
  if (f.ordenar && f.ordenar !== 'municipio') qs.set('ordenar', f.ordenar);
  qs.set('limite', '1000');
  return qs;
}

function hasActiveSchoolFilters() {
  const f = state.schoolFilters;
  return Boolean(f.q.trim() || f.municipio.length || f.etapa.length || f.tempo_integral ||
    f.eja_certificadora || f.situacao.length || f.ideb_ano || f.ideb_status || f.ideb_min ||
    f.ideb_max || f.ordenar !== 'municipio');
}

async function fetchFilteredSchools() {
  clearTimeout(schoolSearchTimer);
  schoolFilterRequest?.abort();
  if (!svcOk('database') || !$('#school-results')) return;
  const clearBtn = $('[data-action="clear-school-filters"]');
  if (clearBtn) clearBtn.disabled = !hasActiveSchoolFilters();
  if (!validateIdebRange()) return;
  const request = new AbortController();
  schoolFilterRequest = request;
  try {
    renderActiveSchoolFilterChips();
    const result = await api(`/escolas?${buildSchoolQueryParams()}`, { signal: request.signal });
    if (request.signal.aborted || !$('#school-results')) return;
    state.schoolPage = 1;
    schoolResults(result.items, result.total, result.counts, result.map_clusters);
  } catch (error) {
    if (error.name !== 'AbortError') toast(error.message, true);
  }
}

function schoolFiltersFromParams(params = new URLSearchParams()) {
  const multiParam = name => params.getAll(name).flatMap(v => v.split(',')).map(v => v.trim()).filter(Boolean);
  return {
    q: params.get('q') || '',
    ideb_ano: params.get('ideb_ano') || '',
    ideb_status: params.get('ideb_status') || '',
    ideb_min: (params.get('ideb_min') || '').replace(',', '.'),
    ideb_max: (params.get('ideb_max') || '').replace(',', '.'),
    municipio: multiParam('municipio'),
    etapa: params.getAll('etapa').map(v => v.trim()).filter(Boolean),
    tempo_integral: params.get('tempo_integral') === 'true',
    eja_certificadora: params.get('eja_certificadora') === 'true',
    situacao: multiParam('situacao'),
    ordenar: params.get('ordenar') || 'municipio',
  };
}

async function schools(token, params) {
  destroySchoolsMap();
  state.schoolFilters = schoolFiltersFromParams(params);
  state.schoolPage = 1;
  state.selectedSchoolId = null;
  const result = svcOk('database')
    ? await api(`/escolas?${buildSchoolQueryParams()}`, { signal: pageController.signal })
    : { items: [], map_clusters: [], total: 0, municipios: [], etapas: [], situacoes: [], counts: { total: 0, full_time: 0, eja_certifier: 0, cities: 0 } };
  if (token !== routeVersion) return;
  const f = state.schoolFilters;
  const dbDown = !svcOk('database');
  const years = result.ideb_anos || [];
  if (f.ideb_ano === String(years[0])) f.ideb_ano = '';
  $('#main').innerHTML = heading('Localização de escolas', 'Encontre escolas estaduais no mapa e consulte as notas do IDEB por etapa de ensino.', `<span class="badge badge-green" id="schools-total-badge">${result.total} ESCOLAS</span>`)
    + `<form id="school-filters" class="school-filter-card">
      <div class="school-filter-row">
        <div class="field search-field"><label for="school-search">Buscar por nome, bairro, município ou código Inep</label><div class="search-inline">${icon('search', 17)}<input id="school-search" name="q" value="${e(f.q)}" placeholder="Ex.: Liceu Cuiabano, CPA, Sinop ou 5100…" type="search"${dbDown ? ' disabled' : ''}></div></div>
        <div class="field"><label for="school-city">Municípios (${(result.municipios || []).length})</label>${multiFilterControl('school-city', 'municipio', 'Todos os municípios', result.municipios, f.municipio, dbDown)}</div>
        <div class="field"><label for="school-stage">Etapas ou modalidades</label>${multiFilterControl('school-stage', 'etapa', 'Todas as etapas', result.etapas, f.etapa, dbDown)}</div>
        <div class="field"><label for="school-status">Situações</label>${multiFilterControl('school-status', 'situacao', 'Todas as situações', result.situacoes, f.situacao, dbDown)}</div>
        <div class="field"><label for="school-sort">Ordenar por</label><select name="ordenar" id="school-sort"${dbDown ? ' disabled' : ''}>${option('municipio', 'Município e nome', f.ordenar)}${option('nome', 'Nome (A–Z)', f.ordenar)}${option('inep', 'Código INEP', f.ordenar)}${years.length ? option('ideb_desc', 'Maior IDEB', f.ordenar) + option('ideb_asc', 'Menor IDEB', f.ordenar) : ''}</select></div>
      </div>
      ${idebControls(years, f)}
      <div class="active-filter-chips" id="school-active-chips"></div>
      <div class="school-filter-toggles">
        <div class="filter-chips" role="group" aria-label="Filtros rápidos">
          <button type="button" class="filter-chip ${f.tempo_integral ? 'active' : ''}" data-school-toggle="tempo_integral" aria-pressed="${f.tempo_integral}"${dbDown ? ' disabled' : ''}>Tempo Integral</button>
          <button type="button" class="filter-chip ${f.eja_certificadora ? 'active' : ''}" data-school-toggle="eja_certificadora" aria-pressed="${f.eja_certificadora}"${dbDown ? ' disabled' : ''}>Certificadora EJA</button>
        </div>
        <div class="button-row">
          <button type="button" class="btn btn-secondary btn-sm" data-action="clear-school-filters"${!hasActiveSchoolFilters() || dbDown ? ' disabled' : ''}>${icon('renew', 14)}Limpar filtros</button>
          <button class="btn btn-sm" type="submit"${dbDown ? ' disabled' : ''}>${icon('search', 14)}Aplicar</button>
        </div>
      </div>
    </form>`
    + `<section class="schools-map-panel" id="schools-map-section" aria-label="Mapa interativo de escolas estaduais de Mato Grosso">
      <div class="schools-map-head">
        <div><h2 id="schools-map-title">Escolas estaduais em todo o estado de Mato Grosso</h2><p id="schools-map-subtitle">Carregando marcadores…</p></div>
        <div class="button-row">
          <div class="filter-chips" role="group" aria-label="Tipo de mapa">
            <button type="button" class="filter-chip ${state.schoolMapStyle === 'm' ? 'active' : ''}" data-map-layer="m" aria-pressed="${state.schoolMapStyle === 'm'}">Mapa</button>
            <button type="button" class="filter-chip ${state.schoolMapStyle === 'y' ? 'active' : ''}" data-map-layer="y" aria-pressed="${state.schoolMapStyle === 'y'}">Satélite</button>
          </div>
          <button type="button" class="btn btn-secondary btn-sm hidden" id="schools-map-reset" data-action="reset-school-map">${icon('renew', 14)}Ver todo o estado</button>
          <a id="schools-map-open" class="btn btn-secondary btn-sm" href="https://www.google.com/maps/search/?api=1&query=Escolas+Estaduais+Mato+Grosso,+Brasil" target="_blank" rel="noopener noreferrer">${icon('pin', 14)}Abrir no Google Maps</a>
        </div>
      </div>
      <div id="schools-map-canvas" class="schools-map-frame" role="region" aria-label="Mapa de escolas estaduais de Mato Grosso"></div>
      <div class="schools-map-foot"><span id="schools-map-foot-hint">Cada círculo mostra o total de escolas no município. Selecione um município para ver cada escola no mapa.</span><span id="schools-map-summary"></span></div>
    </section>`
    + `<div class="schools-summary-bar"><p id="school-count" class="text-sm muted"></p></div>`
    + `<div id="school-results" class="school-grid"></div><div id="schools-pager"></div>`;
  schoolResults(result.items, result.total, result.counts, result.map_clusters);
  syncIdebControls();
  renderActiveSchoolFilterChips();
}

function renderSchoolCardsPage() {
  const perPage = 12;
  const items = state.schools;
  const totalPages = Math.max(1, Math.ceil(items.length / perPage));
  state.schoolPage = Math.min(state.schoolPage, totalPages);
  const start = (state.schoolPage - 1) * perPage;
  const slice = items.slice(start, start + perPage);
  $('#school-results').innerHTML = slice.length ? slice.map(s => {
    const mapsHref = schoolMapsUrl(s);
    const addressLine = s.address ? `<p class="text-xs muted school-address">${e(s.address)}${s.phone ? ` · Tel.: ${e(s.phone)}` : ''}</p>` : '';
    return `<article class="school-card ${state.selectedSchoolId === s.id ? 'is-selected' : ''}" data-school-id="${e(s.id)}"><div class="school-card-header"><span class="m-0 service-icon">${icon('school', 24)}</span><div><h3>${e(s.name)}</h3><span class="text-xs muted">${e(s.city)} · Código Inep ${e(s.id)}</span></div></div><p class="text-sm muted">${e(s.network)} · ${e(s.status)}${s.census_year ? ` · Censo ${e(s.census_year)}` : ''}</p>${addressLine}<div class="school-tags">${(s.stages || []).map(stage => `<span class="badge badge-green">${e(stage)}</span>`).join('')}${s.full_time ? '<span class="badge badge-blue">Tempo integral</span>' : ''}${s.eja_certifier ? '<span class="badge badge-purple">Certificadora da EJA</span>' : ''}</div>${schoolIdeb(s.ideb)}<div class="detail-buttons"><button type="button" class="btn btn-sm" data-map-school="${e(s.id)}">${icon('pin', 14)}Ver no mapa</button><a class="btn btn-secondary btn-sm" href="${e(mapsHref)}" target="_blank" rel="noopener noreferrer">Abrir no Google Maps</a>${button('Pedir orientação', '#/nova?servico=SED07', 'chat', 'btn-secondary btn-sm')}</div></article>`;
  }).join('') : empty(!svcOk('database') ? 'Banco de dados fora do ar' : 'Nenhuma escola encontrada', !svcOk('database') ? 'A lista de escolas voltará quando a conexão com o banco de dados for restabelecida.' : 'Remova um filtro ou busque por outro município ou outra etapa de ensino.');

  const pager = $('#schools-pager');
  if (pager) {
    pager.innerHTML = items.length > perPage
      ? `<div class="schools-pager"><span>Exibindo ${start + 1}–${Math.min(start + perPage, items.length)} de ${items.length} escolas</span><div class="button-row"><button type="button" class="btn btn-secondary btn-sm" data-action="prev-school-page" ${state.schoolPage === 1 ? 'disabled' : ''}>Anterior</button><span>Página ${state.schoolPage} de ${totalPages}</span><button type="button" class="btn btn-secondary btn-sm" data-action="next-school-page" ${state.schoolPage === totalPages ? 'disabled' : ''}>Próxima</button></div></div>`
      : '';
  }
}

function schoolResults(items, total = items.length, counts = null, clusters = []) {
  state.schools = items;
  state.schoolClusters = clusters || [];
  state.schoolTotal = total;
  const badgeEl = $('#schools-total-badge');
  if (badgeEl) badgeEl.textContent = `${total} ESCOLA${total === 1 ? '' : 'S'}`;
  const resumoPartes = [`${total} unidade${total === 1 ? '' : 's'} encontrada${total === 1 ? '' : 's'}`];
  if (counts?.cities) resumoPartes.push(`${counts.cities} município${counts.cities === 1 ? '' : 's'}`);
  if (counts?.full_time) resumoPartes.push(`${counts.full_time} em tempo integral`);
  if (counts?.eja_certifier) resumoPartes.push(`${counts.eja_certifier} certificadora${counts.eja_certifier === 1 ? '' : 's'} EJA`);
  $('#school-count').textContent = resumoPartes.join(' · ');
  const mapSum = $('#schools-map-summary');
  if (mapSum) mapSum.textContent = `${state.schoolClusters.length} município${state.schoolClusters.length === 1 ? '' : 's'} no mapa`;
  renderSchoolCardsPage();
  renderSchoolsMapMarkers(items.length === 1 ? items[0] : null);
}

function renderAcervoFile() {
  const box = $('#acervo-selected-file');
  if (!box) return;
  if (!state.acervoFile) { box.innerHTML = ''; return; }
  const kb = Math.max(1, Math.round(state.acervoFile.size / 1024));
  box.innerHTML = `<div class="acervo-file-pill"><span>${e(state.acervoFile.name)} <small class="muted">(${kb} KB)</small></span><button type="button" class="btn btn-secondary btn-sm" data-clear-acervo-file aria-label="Remover arquivo">${icon('close', 14)}</button></div>`;
}

async function acervo(token) {
  const [result] = await Promise.all([
    svcOk('database') ? api('/acervo', { signal: pageController.signal }) : Promise.resolve({ items: [] }),
    isStaff() && svcOk('database') ? ensureServices().catch(() => []) : Promise.resolve([]),
  ]);
  if (token !== routeVersion) return;
  state.acervoFile = null;
  const staff = isStaff();
  const maxMb = state.meta.upload?.max_file_mb || 50;
  const tipos = ['Portaria', 'Lei', 'Decreto', 'Instrução Normativa', 'Manual', 'Cartilha', 'Edital', 'FAQ', 'Documento Oficial'];
  const servicosDisponiveis = state.services.length
    ? [...state.services.map(s => ({ id: s.id, label: s.title || s.short || s.id })), { id: 'OUTROS', label: 'Outros assuntos' }]
    : [
      { id: 'SED01', label: 'Matrícula escolar' },
      { id: 'SED02', label: 'Transferência escolar' },
      { id: 'SED03', label: 'Renovação de matrícula' },
      { id: 'SED04', label: 'Histórico escolar' },
      { id: 'SED05', label: 'Certificado de conclusão' },
      { id: 'SED06', label: 'Declaração escolar' },
      { id: 'SED07', label: 'Localização de escolas' },
      { id: 'SED08', label: 'Educação de Jovens e Adultos' },
      { id: 'SED09', label: 'Educação Especial' },
      { id: 'SED10', label: 'Documentação para matrícula' },
      { id: 'OUTROS', label: 'Outros assuntos' },
    ];

  const dbDown = !svcOk('database');
  const storageDown = !svcOk('storage');
  const aiDown = !svcOk('ai');
  const uploadBlocked = dbDown || storageDown;

  const cardsHtml = result.items.length
    ? `<div class="acervo-grid">${result.items.map(s => `<article class="acervo-card"><div class="button-row"><span class="document-icon">${icon('document', 27)}</span><span class="badge badge-gray">${e(s.id)} · ${e(s.kind)}</span>${staff && !s.indexed ? '<span class="badge badge-amber">Indexação pendente</span>' : ''}</div><h3>${e(s.title)}</h3><p>${e(s.note || `${s.orgao} · Versão ${s.version}`)}</p><div class="acervo-card-actions">${s.url ? `<a class="btn btn-secondary btn-sm" href="${e(s.url)}" target="_blank" rel="noopener noreferrer">${icon('eye', 15)}Consultar documento</a>` : ''}${staff && !s.indexed && s.versao_documento_id ? `<button type="button" class="btn btn-secondary btn-sm" data-reindex-acervo="${e(s.id)}"${dbDown || aiDown ? ` disabled title="${e(aiDown ? svcDetail('ai') : 'Banco indisponível')}"` : ''}>${icon('renew', 15)}${aiDown ? 'IA indisponível' : 'Indexar para a IA'}</button>` : ''}</div></article>`).join('')}</div>`
    : `<div class="panel">${empty(dbDown ? 'Banco de dados fora do ar' : 'Acervo ainda não sincronizado', dbDown ? 'Os documentos oficiais aparecerão assim que a conexão com o banco de dados for restabelecida.' : staff ? 'Cadastre um documento oficial no formulário ao lado para disponibilizá-lo no portal e na IA.' : 'Execute a sincronização do catálogo documental para disponibilizar os documentos oficiais.')}</div>`;

  const modalHtml = staff ? `<dialog id="acervo-dialog" class="acervo-dialog" aria-labelledby="acervo-dialog-title">
    <div class="acervo-dialog-head">
      <h2 id="acervo-dialog-title">Cadastrar documento oficial</h2>
      <button type="button" class="icon-button" data-action="close-acervo-modal" aria-label="Fechar janela">${icon('close', 16)}</button>
    </div>
    <form class="acervo-dialog-body" id="acervo-create-form" novalidate>
      ${uploadBlocked ? callout(dbDown ? 'Cadastro bloqueado: banco de dados fora do ar.' : 'Cadastro bloqueado: armazenamento de arquivos (Silo) fora do ar.', 'warning') : '<p class="mb-14 field-hint">O arquivo é salvo no acervo oficial da SEDUC-MT.</p>'}
      <div class="acervo-form-grid">
        <div class="field"><label for="acervo-titulo">Título do documento</label><input id="acervo-titulo" name="titulo" required minlength="3" maxlength="300" placeholder="Ex.: Portaria de Matrícula 2027"${uploadBlocked ? ' disabled' : ''}></div>
        <div class="field"><label for="acervo-codigo">Código <span class="optional">opcional</span></label><input id="acervo-codigo" name="codigo_documento" maxlength="50" placeholder="Ex.: DOC17 (vazio = automático)"${uploadBlocked ? ' disabled' : ''}></div>
        <div class="field"><label for="acervo-tipo">Tipo</label><select id="acervo-tipo" name="tipo" required${uploadBlocked ? ' disabled' : ''}>${tipos.map(t => option(t)).join('')}</select></div>
        <div class="field"><label for="acervo-orgao">Órgão emissor</label><input id="acervo-orgao" name="orgao" value="SEDUC-MT" maxlength="200" required${uploadBlocked ? ' disabled' : ''}></div>
        <div class="field acervo-field-wide"><label>Serviços relacionados <span class="optional">opcional</span></label><div class="acervo-services-grid">${servicosDisponiveis.map(s => `<label class="acervo-service-check"><input type="checkbox" name="servicos" value="${e(s.id)}"${uploadBlocked ? ' disabled' : ''}><span>${e(s.label)}</span></label>`).join('')}</div></div>
        <div class="field acervo-field-wide"><label for="acervo-url">URL oficial de origem <span class="optional">opcional</span></label><input id="acervo-url" name="url_origem" type="url" maxlength="500" placeholder="https://www3.seduc.mt.gov.br/..."${uploadBlocked ? ' disabled' : ''}></div>
        <div class="field acervo-field-wide"><label for="acervo-finalidade">Finalidade ou resumo <span class="optional">opcional</span></label><textarea id="acervo-finalidade" name="finalidade" maxlength="500" placeholder="Descreva brevemente o assunto do documento."${uploadBlocked ? ' disabled' : ''}></textarea></div>
        <div class="field acervo-field-wide"><label>Arquivo do documento</label><label class="dropzone${uploadBlocked ? ' is-disabled' : ''}" id="acervo-dropzone" for="acervo-file">${icon('upload', 22)}<p><strong>${uploadBlocked ? 'Envio de arquivos indisponível no momento' : 'Escolha o arquivo'}</strong>${uploadBlocked ? '' : ' ou arraste aqui'}</p><small>PDF, DOCX, TXT, MD, HTML, JSON, XLSX ou CSV · Até ${maxMb} MB</small><input id="acervo-file" name="file" type="file" accept="${(state.meta.upload?.extensions || ['.pdf', '.docx', '.txt', '.md', '.html', '.htm', '.json', '.xlsx', '.csv']).join(',')}"${uploadBlocked ? ' disabled' : ''}></label><div id="acervo-selected-file"></div></div>
      </div>
      <div class="form-error" id="acervo-error" role="alert"></div>
      <div class="button-row" style="justify-content:flex-end">
        <button type="button" class="btn btn-secondary" data-action="close-acervo-modal">Cancelar</button>
        <button class="btn" type="submit" id="acervo-submit-btn"${uploadBlocked ? ' disabled' : ''}>${icon('upload', 16)}${aiDown ? 'Cadastrar no acervo' : 'Cadastrar e vetorizar'}</button>
      </div>
    </form>
  </dialog>` : '';

  const actionsHtml = staff
    ? `<span class="badge badge-green">${result.items.length} FONTES</span><button type="button" class="btn btn-sm" data-action="open-acervo-modal">${icon('plus', 15)}Cadastrar documento</button>`
    : `<span class="badge badge-green">${result.items.length} FONTES</span>`;
  $('#main').innerHTML = heading('Documentos e fontes oficiais', 'Acervo institucional autorizado e vigente da SEDUC-MT.', actionsHtml) + cardsHtml + modalHtml;
}

function chatWelcomeMessage() {
  const dbDown = !svcOk('database');
  const aiUp = svcOk('ai') && state.meta.chat_ia_externa;
  const nome = state.user?.name?.split(' ')[0] || 'Cidadão';
  return dbDown
    ? 'O banco de dados está fora do ar no momento. O chat será reativado assim que a conexão voltar.'
    : aiUp
      ? `Olá, ${nome}! Como posso ajudar? Você pode perguntar sobre matrícula, buscar escolas ou enviar o número de um protocolo.`
      : `Olá, ${nome}! A IA está temporariamente indisponível (${svcDetail('ai') || 'verifique a chave da OpenAI'}), mas você ainda pode digitar o número de um protocolo (ex.: SEDUC-2026-...) para consultar a situação.`;
}

function renderChatConversations() {
  const list = $('#chat-conv-list');
  const select = $('#chat-conv-select');
  const delMobile = $('[data-action="delete-active-chat"]');
  const convs = state.conversations || [];
  if (list) {
    list.innerHTML = convs.length
      ? convs.map(c => {
          const active = c.id === state.activeConversationId;
          return `<div class="chat-conv-item ${active ? 'active' : ''}">
            <button type="button" class="chat-conv-open" data-open-chat="${e(c.id)}" aria-current="${active ? 'true' : 'false'}">
              <span class="chat-conv-title">${e(c.title)}</span>
              <span class="chat-conv-meta">${c.message_count} msg${c.message_count === 1 ? '' : 's'} · ${e(date(c.updated_at || c.created_at))}</span>
            </button>
            <button type="button" class="chat-conv-del" data-delete-chat="${e(c.id)}" aria-label="Excluir conversa ${e(c.title)}" title="Excluir conversa">${icon('close', 14)}</button>
          </div>`;
        }).join('')
      : '<p class="text-xs muted" style="margin:0">Suas conversas salvas aparecerão aqui.</p>';
  }
  if (select) {
    select.innerHTML = convs.length
      ? convs.map(c => `<option value="${e(c.id)}" ${c.id === state.activeConversationId ? 'selected' : ''}>${e(c.title)} (${c.message_count})</option>`).join('')
      : '<option value="">Nova conversa</option>';
    select.disabled = !convs.length || !svcOk('database');
  }
  if (delMobile) delMobile.disabled = !state.activeConversationId || !svcOk('database');
}

async function refreshChatConversations() {
  if (!svcOk('database')) return;
  try {
    const res = await api('/chat/conversas');
    state.conversations = res.items || [];
    if (!state.activeConversationId && res.active_id) state.activeConversationId = res.active_id;
    renderChatConversations();
  } catch {}
}

async function selectChatConversation(id) {
  if (!svcOk('database') || state.chatBusy) return;
  try {
    const data = await api(`/chat/mensagens?conversa_id=${encodeURIComponent(id)}`);
    state.activeConversationId = data.conversation_id ?? Number(id);
    state.chat = data.items?.length ? data.items : [{ role: 'assistant', text: chatWelcomeMessage(), sources: [] }];
    renderChatConversations();
    renderChat();
    toast('Conversa carregada', 'info', 'Histórico selecionado exibido no chat.');
    $('#chat-input')?.focus();
  } catch (error) {
    toast('Erro ao abrir conversa', 'error', error.message);
  }
}

async function createNewChat() {
  if (!svcOk('database') || state.chatBusy) return;
  try {
    const created = await api('/chat/conversas', { method: 'POST', body: {} });
    state.activeConversationId = created.id;
    state.chat = [{ role: 'assistant', text: chatWelcomeMessage(), sources: [] }];
    await refreshChatConversations();
    toast('Novo chat iniciado', 'info', 'Você pode enviar sua dúvida ou protocolo.');
    renderChat();
    $('#chat-input')?.focus();
  } catch (error) {
    toast('Erro ao criar conversa', 'error', error.message);
  }
}

async function deleteChatConversation(id) {
  if (!svcOk('database') || !id || state.chatBusy) return;
  try {
    await api(`/chat/conversas/${encodeURIComponent(id)}`, { method: 'DELETE', body: {} });
    const res = await api('/chat/conversas');
    state.conversations = res.items || [];
    if (String(state.activeConversationId) === String(id)) {
      state.activeConversationId = res.active_id || null;
      if (state.activeConversationId) {
        const hist = await api(`/chat/mensagens?conversa_id=${encodeURIComponent(state.activeConversationId)}`);
        state.chat = hist.items?.length ? hist.items : [{ role: 'assistant', text: chatWelcomeMessage(), sources: [] }];
      } else {
        state.chat = [{ role: 'assistant', text: chatWelcomeMessage(), sources: [] }];
      }
    }
    renderChatConversations();
    renderChat();
    toast('Conversa excluída', 'warning', 'O chat foi removido do seu histórico ativo.');
  } catch (error) {
    toast('Erro ao excluir conversa', 'error', error.message);
  }
}

async function chat(token) {
  if (!requireRole(['cidadao', 'servidor', 'admin'])) return;
  const dbDown = !svcOk('database');
  const aiUp = svcOk('ai') && state.meta.chat_ia_externa;
  if (!dbDown) {
    try {
      const convRes = await api('/chat/conversas', { signal: pageController.signal });
      if (token !== routeVersion) return;
      state.conversations = convRes.items || [];
      const stillExists = state.conversations.some(c => c.id === state.activeConversationId);
      if (!stillExists) state.activeConversationId = convRes.active_id || null;
      const msgUrl = state.activeConversationId
        ? `/chat/mensagens?conversa_id=${encodeURIComponent(state.activeConversationId)}`
        : '/chat/mensagens';
      const history = await api(msgUrl, { signal: pageController.signal });
      if (token !== routeVersion) return;
      if (history.conversation_id) state.activeConversationId = history.conversation_id;
      state.chat = history.items?.length ? history.items : [];
    } catch (error) {
      if (error.name === 'AbortError') return;
    }
  }
  if (token !== routeVersion) return;
  $('.workspace').classList.add('chat-workspace');
  $('#main').classList.add('chat-page');
  if (!state.chat.length) {
    state.chat.push({ role: 'assistant', text: chatWelcomeMessage(), sources: [] });
  }
  const suggestions = ['Como solicitar uma matrícula?', 'Como pedir meu histórico escolar?', 'Quero saber sobre a EJA.', 'Quais escolas têm vagas?'];
  $('#main').innerHTML = heading('Assistente virtual', 'Tire dúvidas sobre serviços educacionais ou consulte um protocolo.', button('Abrir solicitação', '#/nova', 'plus', 'btn-secondary')) + `<div class="chat-layout"><section class="chat-panel"><div class="chat-head"><span class="bot-avatar">${icon('chat', 22)}</span><div><h2>Assistente SEDUC</h2><p>${dbDown ? 'Bloqueado: banco de dados fora do ar' : aiUp ? 'Orientações com IA e fontes oficiais' : 'Orientações básicas e consulta de protocolo'}</p></div><span class="ml-auto badge ${dbDown ? 'badge-red' : aiUp ? 'badge-green' : 'badge-amber'}">${dbDown ? 'OFFLINE' : aiUp ? 'ONLINE' : 'PROTOCOLO'}</span></div><div class="chat-conv-bar"><label for="chat-conv-select" class="sr-only">Conversa</label><select id="chat-conv-select"></select><button type="button" class="btn btn-secondary btn-sm" data-action="new-chat"${dbDown ? ' disabled' : ''}>${icon('plus', 14)}Novo</button><button type="button" class="icon-button" data-action="delete-active-chat" aria-label="Excluir conversa atual" title="Excluir conversa atual"${dbDown ? ' disabled' : ''}>${icon('close', 14)}</button></div><div class="chat-messages" id="chat-messages" tabindex="0" role="log" aria-label="Conversa com o assistente" aria-live="polite"></div><div class="chat-mobile-suggestions" aria-label="Sugestões rápidas">${suggestions.map(s => `<button type="button" class="filter-chip" data-question="${e(s)}"${dbDown ? ' disabled' : ''}>${e(s)}</button>`).join('')}</div><form class="chat-input-form" id="chat-form"><label for="chat-input" class="sr-only">Sua pergunta</label><input id="chat-input" name="message" maxlength="2000" placeholder="${dbDown ? 'Banco de dados fora do ar…' : aiUp ? 'Dúvida ou protocolo…' : 'Pergunte sobre um serviço ou informe seu protocolo…'}" autocomplete="off" required${dbDown ? ' disabled' : ''}><button class="btn" type="submit" aria-label="Enviar pergunta"${dbDown ? ' disabled' : ''}>${icon('send', 17)}</button></form></section><aside class="aside-stack"><section class="panel"><div class="panel-body"><div class="chat-conv-head"><h3>Conversas</h3><button type="button" class="btn btn-secondary btn-sm" data-action="new-chat"${dbDown ? ' disabled' : ''}>${icon('plus', 14)}Novo chat</button></div><div id="chat-conv-list" class="chat-conv-list" aria-label="Histórico de conversas"></div></div></section><section class="panel"><div class="panel-body"><h3>Sugestões</h3>${suggestions.map(s => `<button class="chat-suggestion" data-question="${e(s)}"${dbDown ? ' disabled' : ''}>${e(s)}</button>`).join('')}<div class="chat-help"><p>Quer abrir um pedido com ajuda passo a passo ou acompanhar os já enviados?</p><div class="button-row">${canFollowLink('#/nova') ? '<a href="#/nova?modo=chat" class="btn btn-wide">Abrir atendimento por chat</a>' : ''}<a href="#/solicitacoes" class="btn btn-secondary btn-wide">Acompanhar pedidos</a></div></div></div></section></aside></div>`;
  renderChatConversations();
  renderChat();
}
function chatSources(sources = []) {
  const documents = new Map();
  for (const source of sources) {
    const url = source.url || '';
    const title = source.title?.trim();
    if (!title) continue;
    const link = isSourceLink(url) ? url : '';
    const key = link || title.toLowerCase();
    if (!documents.has(key)) documents.set(key, { title, link });
  }
  if (!documents.size) return '';
  const items = Array.from(documents.values(), ({ title, link }) => {
    const label = e(title.length > 120 ? title.slice(0, 117) + '…' : title);
    if (!link) return `<li>${label}</li>`;
    const external = link.startsWith('#/') ? '' : ' target="_blank" rel="noopener noreferrer"';
    return `<li><a href="${e(link)}"${external}>${icon('document', 15)}<span>${label}</span></a></li>`;
  });
  return `<div class="chat-sources"><ul aria-label="Fontes da resposta">${items.join('')}</ul></div>`;
}

function chatText(message) {
  if (message.role === 'user') return e(message.text);
  const raw = String(message.text ?? '').replace(/\\\*/g, '*');
  let html = e(raw).replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|#\/[^\s)]+)\)/g, (_m, label, url) => {
    const safeUrl = url.replace(/&amp;/g, '&');
    if (!isSourceLink(safeUrl)) return label;
    const external = safeUrl.startsWith('#/') ? '' : ' target="_blank" rel="noopener noreferrer"';
    return `<a href="${e(safeUrl)}"${external}>${label}</a>`;
  });
  return html;
}

function renderChat() {
  const container = $('#chat-messages'); if (!container) return;
  container.innerHTML = state.chat.map(m => {
    const user = m.role === 'user';
    const review = m.escalated && canFollowLink('#/nova')
      ? button('Pedir análise da equipe', '#/nova', 'plus', 'btn-secondary btn-sm') : '';
    const request = m.request_id
      ? button('Consultar atendimento', `#/solicitacao/${encodeURIComponent(m.request_id)}`, 'folder', 'btn-secondary btn-sm') : '';
    return `<div class="chat-message ${user ? 'user' : ''}">
      <span class="${user ? 'avatar' : 'bot-avatar'}" aria-hidden="true">${user ? e(state.user.initials) : icon('chat', 17)}</span>
      <div class="bubble">
        <span class="sr-only">${user ? 'Você' : 'Assistente virtual'}</span>
        <div class="pre-wrap">${chatText(m)}</div>
        ${chatSources(m.sources)}${review}${request}
      </div>
    </div>`;
  }).join('') + (state.chatBusy ? '<div class="chat-message"><span class="bot-avatar"><span class="spinner"></span></span><div class="bubble">Consultando…</div></div>' : '');
  const last = container.lastElementChild;
  container.scrollTop = container.scrollHeight;
  if (last && last.offsetHeight > container.clientHeight) last.scrollIntoView({ block: 'start' });
  const submit = $('#chat-form button'); if (submit) submit.disabled = state.chatBusy;
}
async function sendChat(message) {
  if (state.chatBusy || !message.trim()) return;
  const sentMessage = { role: 'user', text: 'Mensagem enviada' };
  state.chat.push(sentMessage); state.chatBusy = true; renderChat();
  if ($('#chat-input')) $('#chat-input').value = '';
  const session = state.user?.id;
  const body = state.activeConversationId ? { message, conversation_id: state.activeConversationId } : { message };
  try {
    const result = await api('/chat/mensagens', { method: 'POST', body });
    if (session === state.user?.id) {
      sentMessage.text = result.user_text || 'Mensagem enviada';
      if (result.conversation_id) state.activeConversationId = result.conversation_id;
      state.chat.push({ role: 'assistant', ...result });
      refreshChatConversations();
    }
  }
  catch (error) {
    sentMessage.text = error.payload?.user_text || 'Mensagem enviada';
    if (error.status === 503) refreshServiceStatus(false);
    if (session === state.user?.id) state.chat.push({ role: 'assistant', text: error.message, sources: [], escalated: Boolean(error.payload?.escalated) });
  }
  finally { state.chatBusy = false; renderChat(); $('#chat-input')?.focus(); }
}

function download(content, filename, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement('a'); link.href = url; link.download = filename; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function route() {
  saveRequestDraft();
  releaseAudioPreviews();
  destroySchoolsMap();
  clearTimeout(schoolSearchTimer);
  schoolFilterRequest?.abort();
  clearTimeout(pollTimer); pageController?.abort(); pageController = new AbortController();
  const token = ++routeVersion;
  $('.workspace').classList.remove('chat-workspace');
  $('#main').classList.remove('chat-page');
  shell();
  const [path, search = ''] = (location.hash || '#/inicio').slice(1).split('?');
  const segments = path.split('/').filter(Boolean); const page = segments[0] || 'inicio'; const id = segments[1];
  $('#main').innerHTML = '<div class="initial-loading"><span class="spinner"></span>Carregando…</div>';
  document.title = `${({ inicio: 'Visão geral', notificacoes: 'Notificações', servicos: 'Serviços', nova: 'Nova solicitação', solicitacoes: 'Solicitações', revisoes: 'Fila de revisão', dashboard: 'Indicadores', chat: 'Assistente', escolas: 'Escolas', acervo: 'Documentos', relatorios: 'Relatórios', usuarios: 'Usuários' })[page] || 'Atendimento'} · SEDUC Atende`;
  try {
    switch (page) {
      case 'inicio': await home(token); break;
      case 'notificacoes': await notificationsPage(token); break;
      case 'servicos': await catalogue(token); break;
      case 'nova': await newRequest(new URLSearchParams(search), token); break;
      case 'solicitacoes': await listRequests(token, false, new URLSearchParams(search)); break;
      case 'revisoes': await listRequests(token, true, new URLSearchParams(search)); break;
      case 'solicitacao': await detail(id, token); break;
      case 'revisar': await detail(id, token, true); break;
      case 'dashboard': await dashboard(token); break;
      case 'relatorios': await reports(token); break;
      case 'relatorio': await reportDetail(id, token); break;
      case 'usuarios': await usersPage(token); break;
      case 'chat': await chat(token); break;
      case 'escolas': await schools(token, new URLSearchParams(search)); break;
      case 'acervo': await acervo(token); break;
      default: $('#main').innerHTML = heading('Página não encontrada', 'Volte à visão geral ou consulte os serviços.') + button('Voltar ao início', '#/inicio', 'home');
    }
    if (token === routeVersion) window.scrollTo({ top: 0, behavior: 'instant' });
  } catch (error) {
    if (error.name === 'AbortError' || token !== routeVersion) return;
    if (error.status === 401) {
      state.user = null;
      shell();
      state.afterLogin = location.hash && location.hash !== '#/inicio' ? location.hash : null;
      openLogin('login');
      if (location.hash !== '#/inicio') {
        location.hash = '#/inicio';
      } else {
        await home(token);
      }
      return;
    }
    if (error.status === 503) refreshServiceStatus(false);
    $('#main').innerHTML = heading('Não foi possível abrir esta área.', error.message) + `<div class="panel">${empty('Tente novamente', error.status === 403 ? 'Sua conta não possui permissão para esta área.' : error.status === 503 ? 'Um serviço necessário está indisponível. Selecione “Verificar conexão”.' : 'Verifique a conexão com o servidor.', '<button class="btn btn-secondary" data-action="refresh">Tentar novamente</button>')}</div>`;
  }
}

document.addEventListener('click', async event => {
  if (event.target.id === 'acervo-dialog') { $('#acervo-dialog')?.close(); return; }
  if (state.notifOpen && !event.target.closest('#notif-wrap')) closeNotificationsPopover();
  document.querySelectorAll('.multi-filter[open]').forEach(el => {
    if (!el.contains(event.target)) el.removeAttribute('open');
  });
  const target = event.target.closest('button, a'); if (!target) return;
  if (target.matches('#sidebar a') && $('#sidebar').classList.contains('open')) closeMenu();
  if (target.classList.contains('skip-link')) { event.preventDefault(); $('#main').focus(); return; }
  if (target.dataset.scrollTo) { event.preventDefault(); scrollToSection(target.dataset.scrollTo); return; }
  try {
    if (target.dataset.authTab) { openLogin(target.dataset.authTab); return; }
    if (target.dataset.demo) {
      target.disabled = true;
      try { await loginDemo(target.dataset.demo); } finally { target.disabled = false; }
      return;
    }
    if (target.dataset.toggleUser) {
      target.disabled = true;
      const activating = target.dataset.nextActive === 'true';
      try {
        await api(`/admin/usuarios/${encodeURIComponent(target.dataset.toggleUser)}`, {
          method: 'PATCH',
          body: { active: activating },
        });
        toast(
          activating ? 'Conta ativada' : 'Conta desativada',
          activating ? 'success' : 'warning',
          activating ? 'O usuário voltou a ter acesso ao portal.' : 'O acesso e as sessões do usuário foram encerrados.'
        );
        route();
      } finally { target.disabled = false; }
      return;
    }
    if (target.dataset.reindexAcervo) {
      target.disabled = true;
      const originalHtml = target.innerHTML;
      target.innerHTML = '<span class="spinner"></span>Vetorizando…';
      try {
        const res = await api(`/acervo/${encodeURIComponent(target.dataset.reindexAcervo)}/reindexar`, { method: 'POST', body: {} });
        const total = (res.indexacao?.embeddings_inseridos || 0) + (res.indexacao?.embeddings_ja_persistidos || 0);
        toast('Documento vetorizado', 'success', `${total} vetores disponíveis para a IA.`);
        route();
      } catch (error) {
        if (target.isConnected) { target.disabled = false; target.innerHTML = originalHtml; }
        throw error;
      }
      return;
    }
    if (target.dataset.mapSchool) {
      const found = state.schools.find(s => s.id === target.dataset.mapSchool);
      if (found) {
        renderSchoolsMapMarkers(found);
        $('#schools-map-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        toast('Escola localizada no mapa', 'info', `${found.name} — ${found.city}.`);
      }
      return;
    }
    if (target.dataset.mapLayer) {
      setSchoolsTileLayer(target.dataset.mapLayer);
      toast('Camada do mapa alterada', 'info', target.dataset.mapLayer === 'y' ? 'Modo satélite ativado.' : 'Modo mapa padrão ativado.');
      return;
    }
    if (target.dataset.filterCity) {
      const city = target.dataset.filterCity;
      if (!state.schoolFilters.municipio.includes(city)) state.schoolFilters.municipio.push(city);
      syncSchoolFilterControls();
      await fetchFilteredSchools();
      toast('Município adicionado ao filtro', 'info', `Exibindo escolas de ${state.schoolFilters.municipio.join(', ')}.`);
      return;
    }
    if (target.dataset.removeSchoolFilter) {
      const kind = target.dataset.removeSchoolFilter;
      const val = target.dataset.filterValue || '';
      if (Array.isArray(state.schoolFilters[kind])) {
        state.schoolFilters[kind] = state.schoolFilters[kind].filter(item => item !== val);
      } else if (kind.startsWith('ideb_')) {
        state.schoolFilters[kind] = '';
        syncIdebControls();
      } else if (kind === 'q') {
        state.schoolFilters.q = '';
        if ($('#school-search')) $('#school-search').value = '';
      } else {
        state.schoolFilters[kind] = false;
        const toggleBtn = document.querySelector(`[data-school-toggle="${kind}"]`);
        if (toggleBtn) { toggleBtn.classList.remove('active'); toggleBtn.setAttribute('aria-pressed', 'false'); }
      }
      syncSchoolFilterControls();
      await fetchFilteredSchools();
      return;
    }
    if (target.dataset.schoolToggle) {
      const key = target.dataset.schoolToggle;
      state.schoolFilters[key] = !state.schoolFilters[key];
      target.classList.toggle('active', state.schoolFilters[key]);
      target.setAttribute('aria-pressed', String(state.schoolFilters[key]));
      await fetchFilteredSchools();
      return;
    }
    if (target.dataset.openNotif) {
      const notifId = target.dataset.openNotif;
      const dest = target.dataset.notifLink || '';
      closeNotificationsPopover();
      try {
        const res = await api(`/notificacoes/${encodeURIComponent(notifId)}/lida`, { method: 'POST', body: {} });
        state.unreadNotifications = Number(res.unread_count || 0);
        const found = state.notifications.find(n => String(n.id) === String(notifId));
        if (found) found.read = true;
        updateNotificationIndicators();
      } catch {}
      if (dest && canFollowLink(dest)) {
        if (location.hash === dest) route(); else location.hash = dest;
      } else if (location.hash.startsWith('#/notificacoes')) {
        route();
      }
      return;
    }
    if (target.dataset.markNotif) {
      target.disabled = true;
      try {
        const res = await api(`/notificacoes/${encodeURIComponent(target.dataset.markNotif)}/lida`, { method: 'POST', body: {} });
        state.unreadNotifications = Number(res.unread_count || 0);
        updateNotificationIndicators();
        toast('Notificação marcada como lida.', 'success');
        route();
      } finally { if (target.isConnected) target.disabled = false; }
      return;
    }
    if (target.dataset.notifFilter) {
      state.notifFilter = target.dataset.notifFilter;
      route();
      return;
    }
    if (target.dataset.clearAcervoFile !== undefined) { state.acervoFile = null; renderAcervoFile(); toast('Arquivo removido', 'info', 'Seleção de documento limpa.'); return; }
    if (target.dataset.category) { state.category = target.dataset.category; document.querySelectorAll('[data-category]').forEach(el => { el.classList.toggle('active', el === target); el.setAttribute('aria-pressed', el === target ? 'true' : 'false'); }); filterCatalogue(); }
    if (target.dataset.removeFile !== undefined) { state.files.splice(Number(target.dataset.removeFile), 1); addFiles([]); toast('Anexo removido', 'info', 'O arquivo foi retirado da lista.'); return; }
    if (target.dataset.deleteAttachment) {
      if (!svcOk('database') || !state.current?.id) return;
      target.disabled = true;
      const attName = target.dataset.attachmentName || 'documento';
      try {
        await api(`/solicitacoes/${encodeURIComponent(state.current.id)}/anexos/${encodeURIComponent(target.dataset.deleteAttachment)}`, { method: 'DELETE', body: {} });
        toast('Documento excluído', 'warning', `${attName} foi removido da solicitação.`);
        await route();
      } catch (error) {
        if (target.isConnected) target.disabled = false;
        toast('Erro ao excluir documento', 'error', error.message || 'Não foi possível remover o anexo.');
      }
      return;
    }
    if (target.dataset.openChat) { await selectChatConversation(target.dataset.openChat); return; }
    if (target.dataset.deleteChat) { await deleteChatConversation(target.dataset.deleteChat); return; }
    if (target.dataset.question) await sendChat(target.dataset.question);
    if (target.dataset.intakeQuestion) await sendIntakeChat(target.dataset.intakeQuestion);
    if (target.dataset.rating) { await api(`/solicitacoes/${target.dataset.id}/avaliacao`, { method: 'POST', body: { rating: Number(target.dataset.rating) } }); document.querySelectorAll('[data-rating]').forEach(el => { el.classList.toggle('selected', el === target); el.setAttribute('aria-pressed', el === target ? 'true' : 'false'); }); toast('Avaliação registrada', 'success', `Obrigado! Nota ${target.dataset.rating} de 5 salva.`); }
    switch (target.dataset.action) {
      case 'menu': setMenu(!$('#sidebar').classList.contains('open')); if ($('#sidebar').classList.contains('open')) $('#sidebar a')?.focus(); break;
      case 'close-menu': closeMenu(); break;
      case 'new-chat': await createNewChat(); break;
      case 'delete-active-chat': await deleteChatConversation(state.activeConversationId); break;
      case 'open-acervo-modal': $('#acervo-dialog')?.showModal(); $('#acervo-titulo')?.focus(); break;
      case 'close-acervo-modal': $('#acervo-dialog')?.close(); break;
      case 'login': if (!state.user) state.afterLogin = target.dataset.loginTarget || (!location.hash.startsWith('#/inicio') ? location.hash : null); openLogin('login'); break;
      case 'register': if (!state.user && !location.hash.startsWith('#/inicio')) state.afterLogin = location.hash; openLogin('register'); break;
      case 'profile': openLogin('login'); break;
      case 'close-login': $('#login-dialog').close(); break;
      case 'close-toast': clearTimeout(toastTimer); $('#toast-region').textContent = ''; break;
      case 'logout': await api('/auth/logout', { method: 'POST', body: {} }); state.user = null; resetSessionState(); $('#login-dialog').close(); if (location.hash === '#/inicio') route(); else location.hash = '#/inicio'; toast('Sessão encerrada', 'info', 'Você saiu da sua conta com segurança.'); break;
      case 'notifications':
        state.notifOpen = !state.notifOpen;
        renderNotificationPopover();
        updateNotificationIndicators();
        if (state.notifOpen) await loadNotifications(30);
        break;
      case 'close-notifs': closeNotificationsPopover(); break;
      case 'mark-all-notifs':
        target.disabled = true;
        try {
          await api('/notificacoes/lidas', { method: 'POST', body: {} });
          state.unreadNotifications = 0;
          state.notifications.forEach(n => { n.read = true; });
          updateNotificationIndicators();
          if (state.notifOpen) renderNotificationPopover();
          if (location.hash.startsWith('#/notificacoes')) route();
          toast('Notificações lidas', 'success', 'Todas as notificações foram marcadas como lidas.');
        } finally { if (target.isConnected) target.disabled = false; }
        break;
      case 'recheck-services':
        target.disabled = true;
        try {
          await refreshServiceStatus(true);
          const allOk = svcOk('database') && svcOk('storage') && svcOk('ai');
          toast(allOk ? 'Serviços operacionais' : 'Infraestrutura degradada', allOk ? 'success' : 'warning', allOk ? 'Banco de dados, Silo e IA estão conectados.' : 'Um ou mais serviços estão indisponíveis no momento.');
        } finally { if (target.isConnected) target.disabled = false; }
        break;
      case 'refresh': if (!state.services.length) state.servicesLoaded = false; if (state.meta.status) await refreshServiceStatus(true); else boot(); break;
      case 'previous-page': state.page = Math.max(1, state.page - 1); filterRequests(); break;
      case 'next-page': state.page += 1; filterRequests(); break;
      case 'prev-school-page': state.schoolPage = Math.max(1, state.schoolPage - 1); renderSchoolCardsPage(); $('#school-results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); break;
      case 'next-school-page': state.schoolPage += 1; renderSchoolCardsPage(); $('#school-results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); break;
      case 'reset-school-map': renderSchoolsMapMarkers(null); break;
      case 'clear-school-filters':
        state.schoolFilters = schoolFiltersFromParams();
        syncIdebControls();
        if ($('#school-search')) $('#school-search').value = '';
        if ($('#school-sort')) $('#school-sort').value = 'municipio';
        document.querySelectorAll('[data-school-toggle]').forEach(el => { el.classList.remove('active'); el.setAttribute('aria-pressed', 'false'); });
        syncSchoolFilterControls();
        await fetchFilteredSchools();
        toast('Filtros limpos', 'info', 'Exibindo todas as escolas estaduais de Mato Grosso.');
        break;
      case 'generate-report': target.disabled = true; try { const report = await api('/relatorios', { method: 'POST', body: {} }); location.hash = `#/relatorio/${report.id}`; toast('Relatório gerado', 'success', 'O relatório foi criado com os indicadores atuais.'); } finally { target.disabled = false; } break;
      case 'reprocess-report': target.disabled = true; try { await api(`/relatorios/${encodeURIComponent(target.dataset.id)}/reprocessar`, { method: 'POST', body: {} }); toast('Relatório atualizado', 'info', 'Nova versão gerada com os indicadores atuais.'); route(); } finally { target.disabled = false; } break;
      case 'download-report': if (state.currentReport?.status === 'aprovado') { download(`${state.currentReport.title}\nVersão ${state.currentReport.version}\n\n${state.currentReport.text}\n`, 'relatorio-aprovado.txt', 'text/plain;charset=utf-8'); toast('Download iniciado', 'info', 'Relatório aprovado salvo no seu dispositivo.'); } break;
      case 'retry-processing': {
        const id = state.current.id;
        const token = routeVersion;
        const reviewing = location.hash.startsWith('#/revisar/');
        target.disabled = true;
        try {
          await api(`/solicitacoes/${id}/retomar`, { method: 'POST', body: {} });
          toast('Processamento retomado', 'info', 'Os dados e documentos estão sendo reprocessados.');
        } finally {
          try {
            if (token === routeVersion) await detail(id, token, reviewing);
          } catch (error) {
            if (error.name !== 'AbortError' && token === routeVersion) toast('Erro ao atualizar pedido', 'error', error.message);
          } finally {
            target.disabled = false;
          }
        }
        break;
      }
      case 'finalize-request': {
        const finalized = await api(`/solicitacoes/${state.current.id}/envio`, { method: 'POST', body: {} });
        route();
        if (finalized?.status === 'aguardando_complementacao') {
          toast('Etapa ainda incompleta', 'warning', finalized.pending?.length ? `Ainda faltam informações obrigatórias: ${finalized.pending.join(' · ')}` : 'Preencha os dados pendentes para avançar para revisão.');
        } else {
          toast('Envio concluído', 'success', 'Solicitação encaminhada para análise da equipe.');
        }
        break;
      }
      case 'submit-intake-request':
        await submitIntakeRequest(target);
        break;
      case 'reset-intake-chat':
        state.intakeChat = [];
        state.intakeDraft = null;
        state.submission = null;
        state.files = [];
        await route();
        toast('Triagem reiniciada', 'info', 'Você pode iniciar uma nova abertura guiada por chat.');
        break;
      case 'intake-to-form': {
        const d = state.intakeDraft;
        if (!d?.service_id) break;
        state.requestDraft = {
          owner: state.user.id,
          values: {
            service_id: d.service_id,
            purpose: d.purpose || 'Orientação',
            beneficiary: d.beneficiary || 'self',
            student: d.student || '',
            relationship: d.relationship || '',
            description: d.description || '',
            ...(d.fields || {}),
          },
          files: [...state.files],
          submission: null,
        };
        location.hash = `#/nova?servico=${encodeURIComponent(d.service_id)}`;
        toast('Dados transferidos', 'info', 'Os campos da triagem foram preenchidos no formulário manual.');
        break;
      }
    }
  } catch (error) {
    if (error.status === 503) refreshServiceStatus(false);
    toast(error.message, true);
  }
});

document.addEventListener('change', event => {
  if (event.target.id === 'service-select') {
    if (state.submission?.record) { toast('Este pedido já foi salvo.', true); event.target.value = state.submission.record.service_id; return; }
    updateService(event.target.value);
  }
  if (event.target.id === 'beneficiary') { const other = event.target.value === 'other'; $('#student-fields').classList.toggle('hidden', !other); $('#student-name').required = other; $('#relationship').required = other; }
  if (event.target.id === 'request-files') { addFiles(event.target.files); event.target.value = ''; }
  if (event.target.id === 'acervo-file') { state.acervoFile = event.target.files?.[0] || null; renderAcervoFile(); event.target.value = ''; }
  if (event.target.matches('#request-service, #request-status')) { state.page = 1; filterRequests(); }
  if (event.target.id === 'chat-conv-select' && event.target.value) {
    selectChatConversation(event.target.value);
  }
  if (event.target.matches('[data-multi-filter] input[type="checkbox"]')) {
    const name = event.target.name;
    const container = event.target.closest('[data-multi-filter]');
    state.schoolFilters[name] = Array.from(container.querySelectorAll('input[type="checkbox"]:checked')).map(cb => cb.value);
    syncSchoolFilterControls();
    fetchFilteredSchools();
  }
  if (event.target.matches('#school-ideb-year, #school-ideb-status')) {
    const f = state.schoolFilters;
    f[event.target.name] = event.target.value;
    if (f.ideb_status === 'sem_nota') f.ideb_min = f.ideb_max = '';
    syncIdebControls();
    fetchFilteredSchools();
  }
  if (event.target.id === 'school-sort') {
    state.schoolFilters.ordenar = event.target.value;
    fetchFilteredSchools();
  }
});
document.addEventListener('input', event => {
  if (event.target.id === 'service-search') filterCatalogue();
  if (event.target.id === 'request-search') { state.page = 1; filterRequests(); }
  if (event.target.matches('#school-search, [data-ideb-limit]')) {
    const field = event.target;
    state.schoolFilters[field.name] = field.id === 'school-search' ? field.value : field.value.trim().replace(',', '.');
    schoolFilterRequest?.abort();
    clearTimeout(schoolSearchTimer);
    schoolSearchTimer = setTimeout(() => fetchFilteredSchools(), 250);
  }
  if (event.target.matches('[data-multi-search]')) {
    const term = event.target.value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
    const menu = event.target.closest('.multi-filter-menu');
    menu?.querySelectorAll('.multi-filter-option').forEach(opt => {
      const text = opt.textContent.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
      opt.classList.toggle('hidden', Boolean(term) && !text.includes(term));
    });
  }
  if (event.target.getAttribute('aria-invalid')) event.target.removeAttribute('aria-invalid');
});
document.addEventListener('dragover', event => { if (event.target.closest('#dropzone, #acervo-dropzone')) event.preventDefault(); });
document.addEventListener('drop', event => {
  if (event.target.closest('#dropzone')) { event.preventDefault(); if (!$('#request-files').disabled) addFiles(event.dataTransfer.files); }
  if (event.target.closest('#acervo-dropzone')) {
    event.preventDefault();
    if (!svcOk('storage') || !svcOk('database')) { toast('Envio de arquivo bloqueado: serviço indisponível.', true); return; }
    state.acervoFile = event.dataTransfer.files?.[0] || null;
    renderAcervoFile();
  }
});
$('#mobile-backdrop').addEventListener('click', closeMenu);
$('#login-dialog').addEventListener('click', event => { if (event.target === $('#login-dialog')) $('#login-dialog').close(); });

document.addEventListener('submit', async event => {
  const form = event.target; if (!(form instanceof HTMLFormElement)) return;
  event.preventDefault();
  const submit = event.submitter;
  try {
    if (form.id === 'request-form') return await submitRequest(form);
    if (form.id === 'request-filters') return filterRequests();
    if (form.id === 'login-form') { submit.disabled = true; try { await login(form.elements.email.value, form.elements.password.value); } catch (error) { $('#login-error').textContent = error.message; } finally { submit.disabled = false; } return; }
    if (form.id === 'register-form') { submit.disabled = true; try { await registerCitizen(Object.fromEntries(new FormData(form))); } catch (error) { $('#register-error').textContent = error.message; } finally { submit.disabled = false; } return; }
    if (form.id === 'admin-create-user-form') {
      submit.disabled = true;
      try {
        const vals = Object.fromEntries(new FormData(form));
        await api('/admin/usuarios', { method: 'POST', body: { name: vals.name, email: vals.email, phone: vals.phone || null, role: vals.role, password: vals.password } });
        toast('Conta de equipe criada', 'success', 'O novo usuário já pode acessar o portal.');
        route();
      } catch (error) { $('#admin-user-error').textContent = error.message; }
      finally { submit.disabled = false; }
      return;
    }
    if (form.id === 'acervo-create-form') {
      const errBox = $('#acervo-error');
      errBox.textContent = '';
      const titulo = (form.elements.titulo.value || '').trim();
      if (titulo.length < 3) { errBox.textContent = 'Informe um título com pelo menos 3 caracteres.'; form.elements.titulo.focus(); return; }
      if (!state.acervoFile) { errBox.textContent = 'Selecione um arquivo para cadastrar no acervo.'; return; }
      const btn = $('#acervo-submit-btn') || submit;
      const originalHtml = btn?.innerHTML || '';
      if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>Processando e vetorizando…'; }
      try {
        const fd = new FormData();
        fd.append('file', state.acervoFile);
        fd.append('titulo', titulo);
        fd.append('codigo_documento', (form.elements.codigo_documento.value || '').trim());
        fd.append('tipo', form.elements.tipo.value || 'Documento Oficial');
        fd.append('orgao', (form.elements.orgao.value || '').trim() || 'SEDUC-MT');
        fd.append('finalidade', (form.elements.finalidade.value || '').trim());
        fd.append('url_origem', (form.elements.url_origem.value || '').trim());
        const checkedServicos = [...form.querySelectorAll('input[name="servicos"]:checked')].map(el => el.value);
        fd.append('servicos', checkedServicos.join(','));
        const res = await api('/acervo', { method: 'POST', body: fd });
        state.acervoFile = null;
        if (res.indexacao?.status === 'indexado') {
          const total = (res.indexacao.embeddings_inseridos || 0) + (res.indexacao.embeddings_ja_persistidos || 0);
          toast('Documento cadastrado e vetorizado', 'success', `${total} vetores disponíveis para a IA.`);
        } else {
          toast('Documento salvo no acervo', 'warning', `Vetorização pendente: ${res.indexacao?.motivo || 'verifique a configuração da IA.'}`);
        }
        $('#acervo-dialog')?.close();
        route();
      } catch (error) {
        errBox.textContent = error.message;
      } finally {
        if (btn?.isConnected) { btn.disabled = false; btn.innerHTML = originalHtml; }
      }
      return;
    }
    if (form.id === 'chat-form') return await sendChat(form.elements.message.value);
    if (form.id === 'intake-chat-form') {
      const msg = form.elements.message.value;
      form.elements.message.value = '';
      return await sendIntakeChat(msg);
    }
    if (form.id === 'report-generate-form') {
      const reportValues = Object.fromEntries(new FormData(form));
      if (reportValues.inicio && reportValues.fim && reportValues.inicio > reportValues.fim) {
        toast('Período inválido', 'warning', 'A data inicial deve ser menor ou igual à data final.');
        return;
      }
      const filters = {};
      for (const k of ['inicio', 'fim', 'categoria', 'situacao']) {
        if (reportValues[k]) filters[k] = reportValues[k];
      }
      const report = await api('/relatorios', { method: 'POST', body: { filters } });
      location.hash = `#/relatorio/${report.id}`;
      toast('Relatório gerado', 'success', 'O relatório foi criado com o recorte selecionado.');
      return;
    }
    if (form.id === 'school-filters') {
      state.schoolFilters.q = form.elements.q?.value || '';
      state.schoolFilters.ordenar = form.elements.ordenar?.value || 'municipio';
      await fetchFilteredSchools();
      return;
    }
    if (submit) submit.disabled = true;
    const values = Object.fromEntries(new FormData(form));
    if (form.id === 'complement-form') {
      const original = await api(`/solicitacoes/${form.dataset.id}`);
      const pending = state.files.filter(f => !original.attachments.some(a => a.name === f.name && a.size === f.size));
      if (pending.length) { const files = new FormData(); pending.forEach(f => files.append('files', f)); await api(`/solicitacoes/${form.dataset.id}/anexos`, { method: 'POST', body: files }); }
      let updated = null;
      try {
        updated = await api(`/solicitacoes/${form.dataset.id}/complementacoes`, { method: 'POST', body: { text: values.text } });
      } catch (error) {
        if (error.status !== 503 || !error.payload?.retryable) throw error;
        await new Promise(resolve => setTimeout(resolve, 400));
        try {
          updated = await api(`/solicitacoes/${form.dataset.id}/retomar`, { method: 'POST', body: {} });
        } catch (retryError) {
          if (retryError.status !== 503 || typeof retryError.payload?.retryable !== 'boolean') throw retryError;
          toast('Complementação salva com ressalva', 'warning', retryError.message);
          route();
          return;
        }
      }
      if (updated?.status === 'aguardando_complementacao' || updated?.pending?.length) {
        toast(
          'Complementação incompleta',
          'warning',
          updated?.pending?.length
            ? `A informação enviada não atendeu todas as pendências. Ainda falta: ${updated.pending.join(' · ')}`
            : 'A etapa ainda não foi concluída. Envie os dados solicitados para seguir para revisão.',
        );
      } else if (updated?.status === 'erro_processamento') {
        toast('Complementação salva com pendência', 'warning', 'Não foi possível concluir a análise desta complementação. Tente novamente.');
      } else {
        toast('Complementação concluída', 'success', 'Informações validadas e encaminhadas para análise da equipe.');
      }
      route();
    }
    if (form.id === 'review-form') {
      if (!submit?.value) throw new Error('Escolha uma das ações de revisão.');
      await api(`/solicitacoes/${form.dataset.id}/revisoes`, { method: 'POST', body: { ...values, decision: submit.value, version: Number(form.dataset.version) } });
      const reviewFeedback = {
        aprovar: ['Resposta aprovada', 'success', 'A resposta oficial já está disponível ao cidadão.'],
        complementar: ['Complementação solicitada', 'warning', 'O cidadão foi notificado para enviar mais informações.'],
        corrigir: ['Devolvido para correção', 'warning', 'O atendimento retornou para ajustes antes da aprovação.'],
        reprovar: ['Atendimento reprovado', 'error', 'A minuta anterior foi bloqueada e aguarda nova revisão.'],
      }[submit.value] || ['Decisão registrada', 'info', 'A revisão foi salva no histórico.'];
      toast(reviewFeedback[0], reviewFeedback[1], reviewFeedback[2]);
      route();
    }
    if (form.id === 'reopen-form') {
      const prevHtml = submit ? submit.innerHTML : '';
      if (submit) submit.textContent = 'Reabrindo e reanalisando…';
      try {
        await api(`/solicitacoes/${form.dataset.id}/correcoes`, { method: 'POST', body: { reason: values.reason, version: Number(form.dataset.version) } });
        toast('Nova revisão aberta', 'warning', 'A resposta anterior foi ocultada até nova aprovação.');
        route();
      } finally {
        if (submit?.isConnected) submit.innerHTML = prevHtml;
      }
    }

    if (form.id === 'report-review-form') {
      if (!submit?.value) throw new Error('Escolha uma das ações de revisão.');
      await api(`/relatorios/${form.dataset.id}/revisoes`, { method: 'POST', body: { ...values, decision: submit.value, version: Number(form.dataset.version) } });
      const reportFeedback = {
        aprovar: ['Relatório aprovado', 'success', 'Versão gerencial aprovada com sucesso.'],
        corrigir: ['Correção solicitada', 'warning', 'O relatório foi devolvido para ajustes.'],
        reprovar: ['Relatório reprovado', 'error', 'A publicação deste relatório foi impedida.'],
      }[submit.value] || ['Decisão gerencial registrada', 'info', 'A revisão foi salva no histórico.'];
      toast(reportFeedback[0], reportFeedback[1], reportFeedback[2]);
      route();
    }
  } catch (error) {
    if (error.status === 503) refreshServiceStatus(false);
    const errors = { 'complement-form': '#complement-error', 'review-form': '#review-error', 'report-review-form': '#report-error' };
    if (errors[form.id] && $(errors[form.id])) $(errors[form.id]).textContent = error.message; else toast(error.message, true);
  } finally { if (submit?.isConnected) submit.disabled = false; }
});

matchMedia(DRAWER_BREAKPOINT).addEventListener('change', () => {
  closeMenu();
  if (schoolsLeafletMap) requestAnimationFrame(() => schoolsLeafletMap?.invalidateSize());
});
let resizeTimer = null;
window.addEventListener('resize', () => {
  if (!schoolsLeafletMap) return;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => schoolsLeafletMap?.invalidateSize(), 150);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && state.notifOpen) { closeNotificationsPopover(); $('[data-action="notifications"]')?.focus(); return; }
  if (!$('#sidebar').classList.contains('open')) return;
  if (event.key === 'Escape') {
    event.preventDefault(); closeMenu(); $('[data-action="menu"]')?.focus();
  }
  if (event.key === 'Tab') {
    const links = [...$('#sidebar').querySelectorAll('a[href], button')].filter(el => el.getClientRects().length && !el.disabled);
    const first = links[0], last = links.at(-1);
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
  }
});
window.addEventListener('hashchange', route);
async function boot() {
  try {
    const currentUser = api('/auth/me').catch(error => {
      if (error.status === 401 || error.status === 503) return { user: null };
      throw error;
    });
    const [meta, session] = await Promise.all([api('/meta'), currentUser]);
    state.meta = meta; state.user = session.user;
    if (state.user && svcOk('database')) await loadNotifications();
    renderServiceBanner();
    await route();
  } catch (error) { $('#main').innerHTML = heading('Não foi possível conectar ao servidor.', error.message) + '<button class="btn" data-action="refresh">Tentar novamente</button>'; }
}
boot();
