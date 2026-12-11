import { api } from './api.js';
import { requestExamples } from './request-examples.js';

const paths = {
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
  logout: '<path d="M9 5H4v14h5M10 12h11m-4-4 4 4-4 4"/>',
};
const icon = (name, size = 20) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.file}</svg>`;
const e = value => String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
const $ = (selector, root = document) => root.querySelector(selector);
const state = { user: null, services: [], meta: {}, records: [], category: 'Todos', page: 1, files: [], chat: [], chatBusy: false, lastFilters: {}, lastDashboard: null, submission: null, afterLogin: null };
let routeVersion = 0;
let pollTimer;
let toastTimer;
let pageController;
const service = id => state.services.find(s => s.id === id);
const date = value => value ? new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'America/Cuiaba' }).format(new Date(value.length === 10 ? `${value}T12:00:00-04:00` : value)).replace(' de ', ' ').replace(' de ', ' ') : 'Não informado';
const datetime = value => value ? `${date(value)} às ${new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Cuiaba' }).format(new Date(value))}` : '';
const number = value => value === null || value === undefined ? '—' : new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 }).format(value);
const option = (value, label = value, selected = '') => `<option value="${e(value)}"${String(value) === String(selected) ? ' selected' : ''}>${e(label)}</option>`;
const sourceList = sources => `<div class="source-list">${sources.map(s => `<a class="source-item" href="${e(s.url)}" target="_blank" rel="noopener noreferrer">${icon('document', 17)}<span>${e(s.title)}<small>${e(s.id)} · Referência do acervo</small></span></a>`).join('')}</div>`;
const colors = ['green', 'blue', 'amber', 'purple'];
const statusClass = value => ({ respondida: 'success', aprovada: 'success', reprovada: 'red', aguardando_revisao: 'blue', aguardando_complementacao: 'amber', em_correcao: 'red', erro_processamento: 'red', em_processamento: 'purple', aprovado: 'success', reprovado: 'red' })[value] || 'gray';
const statusLabel = value => state.meta.status?.[value] || ({ aprovado: 'Aprovado', reprovado: 'Reprovado' })[value] || value;
const badge = value => `<span class="badge badge-${statusClass(value)} badge-dot">${e(statusLabel(value))}</span>`;
const heading = (title, description, actions = '', eyebrow = '') => `<div class="page-heading"><div>${eyebrow ? `<div class="eyebrow">${e(eyebrow)}</div>` : ''}<h1>${e(title)}</h1><p>${e(description)}</p></div>${actions ? `<div class="heading-actions">${actions}</div>` : ''}</div>`;
const button = (label, href, symbol = 'plus', cls = '') => `<a class="btn ${cls}" href="${href}">${icon(symbol, 16)}${e(label)}</a>`;
const empty = (title, description, action = '') => `<div class="empty-state">${icon('folder', 37)}<h3>${e(title)}</h3><p>${e(description)}</p>${action}</div>`;
const callout = (text, kind = '') => `<div class="callout ${kind}">${icon('info', 18)}<div>${e(text)}</div></div>`;
const stat = (label, value, caption, symbol, color = '', href = '') => `<${href ? 'a' : 'div'} class="stat-card"${href ? ` href="${e(href)}"` : ''}><div class="stat-top"><span>${e(label)}</span><span class="stat-icon ${color}">${icon(symbol, 18)}</span></div><div class="stat-number">${e(value)}</div><div class="stat-caption">${caption}</div></${href ? 'a' : 'div'}>`;
const demoButtons = () => `<div class="demo-buttons"><button class="btn btn-secondary btn-sm" data-demo="ana">${icon('user', 14)}Cidadão</button><button class="btn btn-secondary btn-sm" data-demo="clara">${icon('checklist', 14)}Servidor</button></div>`;

function breadcrumbs(current, labels) {
  const parents = {
    nova: ['solicitacoes', 'Minhas solicitações'],
    solicitacao: ['solicitacoes', state.user?.role === 'servidor' ? 'Solicitações' : 'Minhas solicitações'],
    revisar: ['revisoes', 'Fila de revisão'],
    relatorio: ['relatorios', 'Relatórios'],
  };
  const parent = parents[current];
  return `<nav class="breadcrumb" aria-label="Caminho da página"><a class="breadcrumb-home" href="#/inicio">${icon('home', 15)}<span>Portal de atendimento</span></a>${parent ? `${icon('chevron', 11)}<a href="#/${parent[0]}">${e(parent[1])}</a>` : ''}${icon('chevron', 11)}<span class="breadcrumb-current" aria-current="page">${e(labels[current] || 'Início')}</span></nav>`;
}

function requestNavigation(record = null, reviewing = false) {
  const link = (label, symbol, href, section = '', active = false) => `<a href="${e(href)}"${section ? ` data-scroll-to="${e(section)}"` : ''}${active ? ' class="current" aria-current="step"' : ''}>${icon(symbol, 15)}${label}</a>`;
  if (!record) return `<nav class="form-progress" aria-label="Etapas do atendimento">${link('Preencha o pedido', 'checklist', '#request-form', 'request-form', true)}<i aria-hidden="true"></i>${link('Revisão da equipe', 'users', '#/solicitacoes?status=aguardando_revisao')}<i aria-hidden="true"></i>${link('Resposta no portal', 'chat', '#/solicitacoes?status=respondida')}</nav>`;
  return `<nav class="form-progress" aria-label="Navegar pelo atendimento">${link('Dados do pedido', 'checklist', '#pedido-informacoes', 'pedido-informacoes')}<i aria-hidden="true"></i>${link('Revisão da equipe', 'users', reviewing ? '#pedido-analise' : '#pedido-historico', reviewing ? 'pedido-analise' : 'pedido-historico')}<i aria-hidden="true"></i>${link('Resposta no portal', 'chat', '#pedido-resposta', 'pedido-resposta', Boolean(record.response))}${link('Documentos', 'file', '#pedido-anexos', 'pedido-anexos')}${link('Histórico', 'clock', '#pedido-historico', 'pedido-historico')}</nav>`;
}

function saveRequestDraft() {
  const form = $('#request-form');
  if (!form || form.dataset.submitted || form.dataset.owner !== state.user?.id) return;
  state.requestDraft = { owner: state.user.id, values: Object.fromEntries(new FormData(form)),
    files: [...state.files], submission: state.submission,
    example: $('#request-example').value, appliedExample: $('#request-example').dataset.appliedExample || '' };
}

function scrollToSection(id) {
  const target = document.getElementById(id);
  if (!target) return;
  target.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth', block: 'start' });
  const focus = target.matches('form') ? target.querySelector('select, input, textarea, button') : target;
  if (!focus.hasAttribute('tabindex') && !focus.matches('input, select, textarea, button, a')) focus.setAttribute('tabindex', '-1');
  focus.focus({ preventScroll: true });
}

function toast(message, error = false) {
  clearTimeout(toastTimer);
  $('#toast-region').innerHTML = `<div class="toast ${error ? 'error' : ''}">${icon(error ? 'info' : 'check', 19)}<span>${e(message)}</span></div>`;
  toastTimer = setTimeout(() => { $('#toast-region').textContent = ''; }, 6000);
}

function shell() {
  const current = (location.hash.split('?')[0].split('/')[1] || 'inicio');
  const nav = (id, label, symbol) => `<a class="nav-item ${current === id || (id === 'solicitacoes' && current === 'solicitacao') || (id === 'revisoes' && current === 'revisar') || (id === 'relatorios' && current === 'relatorio') ? 'active' : ''}" href="#/${id}" ${current === id ? 'aria-current="page"' : ''}>${icon(symbol, 18)}<span>${label}</span></a>`;
  const citizen = !state.user || state.user.role === 'cidadao';
  $('#sidebar').innerHTML = `<a class="brand" href="#/inicio"><span class="brand-icon">${icon('book', 25)}</span><span><span class="brand-name">SEDUC<span style="font-weight:400"> atende</span></span><span class="brand-subtitle">Atendimento educacional</span></span></a>
    <div class="nav-section-label">${citizen ? 'SEU ATENDIMENTO' : 'ÁREA DE TRABALHO'}</div><nav>${nav('inicio', 'Visão geral', 'grid')}${citizen ? nav('solicitacoes', 'Minhas solicitações', 'folder') : ''}${state.user?.role === 'servidor' ? nav('revisoes', 'Fila de revisão', 'checklist') : ''}${state.user?.role === 'servidor' ? nav('dashboard', 'Indicadores', 'chart') + nav('relatorios', 'Relatórios', 'document') : ''}${nav('servicos', 'Serviços disponíveis', 'school')}${nav('chat', 'Assistente virtual', 'chat')}</nav>
    <div class="nav-section-label">INFORMAÇÕES ÚTEIS</div><nav>${nav('escolas', 'Encontre uma escola', 'pin')}${nav('acervo', 'Documentos e fontes', 'book')}</nav><div class="sidebar-bottom"><div class="sidebar-help">${icon('help', 22)}<h3>Precisa de uma orientação?</h3><p>Conte com o assistente para encontrar o próximo passo.</p><a href="#/chat">Conversar com o assistente</a></div><div class="sidebar-meta"><span class="demo-light"></span>Ambiente de demonstração</div></div>`;
  const labels = { inicio: 'Visão geral', servicos: 'Serviços', solicitacoes: 'Solicitações', solicitacao: 'Detalhes do pedido', nova: 'Nova solicitação', revisar: 'Revisão individual', revisoes: 'Fila de revisão', chat: 'Assistente virtual', dashboard: 'Indicadores', relatorios: 'Relatórios', relatorio: 'Revisão gerencial', escolas: 'Escolas', acervo: 'Documentos e fontes' };
  $('#topbar').innerHTML = `<button class="icon-button menu-toggle" data-action="menu" aria-label="Abrir navegação">${icon('menu')}</button>${breadcrumbs(current, labels)}<div class="top-actions"><span class="top-date">${date(state.meta.reference_date || '2026-12-09')}</span>${state.user ? `<button class="icon-button notification-button" data-action="notifications" aria-label="Consultar atualizações">${icon('bell', 18)}</button><span class="header-divider"></span><button class="user-button" data-action="profile" aria-label="Gerenciar perfil de ${e(state.user.name)}"><span class="avatar">${e(state.user.initials)}</span><span class="user-info"><span class="user-name">${e(state.user.name)}</span><span class="user-role">${e(state.user.label)}</span></span>${icon('down', 14)}</button>` : `<button class="btn btn-secondary btn-sm" data-action="login">${icon('user', 15)}Entrar</button>`}</div>`;
  closeMenu();
}

function closeMenu() { $('#sidebar').classList.remove('open'); $('#mobile-backdrop').classList.remove('open'); }
function openLogin() {
  const dialog = $('#login-dialog');
  dialog.innerHTML = `<div class="dialog-top"><div class="dialog-logo"><span class="brand-icon">${icon('book', 21)}</span>SEDUC atende</div><button class="icon-button" data-action="close-login" aria-label="Fechar">${icon('close', 17)}</button></div><h2 id="login-title">Seu atendimento começa aqui.</h2><p>Entre com uma conta fictícia para explorar o portal.</p><form id="login-form"><div class="field"><label for="login-email">E-mail</label><input id="login-email" name="email" type="email" required autocomplete="username" placeholder="ana@demo.local"></div><div class="field"><label for="login-password">Senha de demonstração</label><input id="login-password" name="password" type="password" required autocomplete="current-password" placeholder="demo123"></div><div class="form-error" id="login-error" role="alert"></div><button class="btn btn-wide" type="submit">Entrar no portal</button></form><div class="login-divider">ou escolha um perfil de demonstração</div><div class="login-personas"><button class="persona-btn" data-demo="ana">${icon('user', 21)}Cidadão</button><button class="persona-btn" data-demo="clara">${icon('checklist', 21)}Servidor</button></div><p class="login-note">Todas as contas usam a senha demo123.</p>${state.user ? `<button class="btn btn-ghost btn-wide" data-action="logout">${icon('logout', 16)}Sair da conta atual</button>` : ''}`;
  dialog.showModal();
}

async function login(email, password) {
  const result = await api('/auth/login', { method: 'POST', body: { email, password } });
  state.user = result.user; state.chat = []; state.submission = null; state.files = []; state.requestDraft = null;
  $('#login-dialog').close();
  const target = (state.user.role === 'cidadao' ? state.afterLogin : null) || ({ servidor: '#/revisoes' }[state.user.role] || '#/inicio');
  state.afterLogin = null;
  if (location.hash === target) route(); else location.hash = target;
  toast(`Bem-vindo, ${state.user.name.split(' ')[0]}!`);
}

function requireRole(roles) {
  if (state.user && roles.includes(state.user.role)) return true;
  $('#main').innerHTML = heading(state.user ? 'Área de outro perfil' : 'Vamos identificar seu atendimento?', state.user ? 'Esta função está disponível para os perfis autorizados.' : 'Entre para acompanhar seus pedidos com privacidade.') + `<div class="panel">${empty(state.user ? 'Acesso por perfil' : 'Seu espaço no portal', 'Use uma das contas fictícias para conhecer esta área.', `<button class="btn" data-action="login">${icon('user', 16)}${state.user ? 'Trocar perfil' : 'Entrar no portal'}</button>`)}</div>`;
  return false;
}

function hero() {
  return `<section class="hero"><div class="hero-copy"><div class="hero-eyebrow">${icon('shield', 13)}INFORMAÇÃO CLARA. ATENDIMENTO MAIS PRÓXIMO.</div><h2>A educação abre caminhos.<br>Estamos aqui para ajudar.</h2><p>Informações, orientações e serviços educacionais em um só lugar. Acompanhe cada etapa do seu atendimento.</p><div class="button-row">${button('Nova solicitação', '#/nova', 'plus', 'btn-highlight')}${button('Conhecer os serviços', '#/servicos', 'book', 'btn-secondary')}</div></div><svg class="hero-art" viewBox="0 0 260 230" fill="none" aria-hidden="true"><circle cx="137" cy="117" r="83" fill="#2b438b"/><path d="M29 184c-1-35 23-63 46-72-1 24-12 54-46 72Z" fill="#80b9de"/><path d="M40 186c8-18 20-29 32-36M47 167c-20-2-28-15-26-31 18 3 27 15 26 31Z" stroke="#d2e8f7" stroke-width="2"/><rect x="85" y="47" width="105" height="139" rx="9" transform="rotate(9 85 47)" fill="#aab9da"/><rect x="75" y="39" width="105" height="139" rx="9" transform="rotate(-7 75 39)" fill="#f8faff"/><path d="m93 65 59-7M96 82l59-7M98 99l48-6" stroke="#a9bad9" stroke-width="5" stroke-linecap="round"/><circle cx="125" cy="139" r="18" fill="#dce9f8"/><path d="m116 139 6 6 12-14" stroke="#1b327b" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><path d="m167 185 35-83 11 5-35 82-12 10Z" fill="#67b5df"/><path d="m202 102 4-9c3-7 14-3 11 4l-4 10" fill="#354987"/><path d="m166 199 3-14 9 4Z" fill="#e9eef8"/><path d="m42 62 4-10 4 10 10 4-10 4-4 10-4-10-10-4ZM211 49l3-7 3 7 7 3-7 3-3 7-3-7-7-3Z" fill="#b5d9ef"/></svg></section>`;
}

function serviceCard(s, index = 0) {
  return `<a class="service-card" href="${s.id === 'SED07' ? '#/escolas' : `#/nova?servico=${s.id}`}"><span class="service-icon ${colors[index % 4] === 'green' ? '' : colors[index % 4]}">${icon(s.icon, 23)}</span><span class="card-code">${e(s.id)}</span><h3>${e(s.title)}</h3><p>${e(s.description)}</p><span class="service-link">${s.id === 'SED07' ? 'Buscar escolas' : 'Iniciar atendimento'}</span></a>`;
}

async function home(token) {
  if (state.user?.role === 'servidor') return dashboard(token);
  const isCitizen = state.user?.role === 'cidadao';
  let records = [];
  if (state.user && ['cidadao', 'servidor'].includes(state.user.role)) records = (await api('/solicitacoes', { signal: pageController.signal })).items;
  if (token !== routeVersion) return;
  state.records = records;
  const first = state.user?.name.split(' ')[0];
  $('#main').innerHTML = heading(first ? `Olá, ${first}. Que bom ter você aqui!` : 'Seu atendimento, mais simples.', 'Um espaço para cuidar de cada etapa da sua jornada educacional.', '<span class="badge badge-green">PRÉVIA DO PROJETO</span>') + hero() + (state.user && records.length ? `<div class="stat-grid">${stat(isCitizen ? 'Meus atendimentos' : 'Atendimentos', records.length, 'Pedidos registrados no portal', 'folder', '', '#/solicitacoes')}${stat('Em acompanhamento', records.filter(r => r.status !== 'respondida').length, 'Cada etapa pode ser consultada', 'clock', 'blue', '#/solicitacoes?status=em_acompanhamento')}${stat('Aguardando informações', records.filter(r => r.status === 'aguardando_complementacao').length, 'Confira as pendências do pedido', 'info', 'amber', '#/solicitacoes?status=aguardando_complementacao')}${stat('Respostas disponíveis', records.filter(r => r.status === 'respondida').length, '<span>Revisadas pela equipe humana</span>', 'check', 'purple', '#/solicitacoes?status=respondida')}</div>` : `<div class="demo-strip"><div><h3>Conheça o portal por dentro</h3><p>Explore os fluxos com contas e atendimentos fictícios.</p></div>${demoButtons()}</div>`) + `<div class="section-head"><div><h2>O que você precisa hoje?</h2><p>Encontre os serviços mais procurados.</p></div><a href="#/servicos">Ver todos os serviços</a></div><div class="service-grid">${['SED01', 'SED02', 'SED04', 'SED06'].map((id, i) => serviceCard(service(id), i)).join('')}</div><div class="section-head"><div><h2>${isCitizen ? 'Suas solicitações recentes' : state.user?.role === 'servidor' ? 'Atendimentos recentes' : 'Atendimento com mais clareza'}</h2><p>${isCitizen ? 'Acompanhe o andamento e as respostas da equipe.' : 'Informação organizada, com acompanhamento e revisão humana.'}</p></div>${state.user && records.length ? '<a href="#/solicitacoes">Ver solicitações</a>' : ''}</div><div class="two-columns"><section class="panel">${records.length ? requestTable(records.slice(0, 4), state.user.role === 'servidor') + `<div class="table-footer"><span>Mostrando os ${Math.min(4, records.length)} atendimentos mais recentes</span><span class="badge badge-gray">Dados fictícios</span></div>` : `<div class="panel-body"><h3>Do primeiro contato à resposta</h3><ul class="checklist"><li>${icon('check', 17)}Escolha o serviço e conte o que precisa.</li><li>${icon('check', 17)}Acompanhe seu protocolo e envie complementações.</li><li>${icon('check', 17)}Consulte a resposta revisada pela equipe.</li></ul>${button('Consultar serviços', '#/servicos', 'book', 'btn-secondary')}</div>`}</section><aside class="support-card"><div class="support-illustration">${icon('chat', 33)}<span class="support-pill">Orientação inicial</span></div><h3>Uma ajuda para o próximo passo</h3><p>Tire dúvidas sobre os serviços e encontre as referências do seu atendimento.</p>${button('Conversar com o assistente', '#/chat', 'chat', 'btn-secondary btn-wide')}</aside></div>`;
}

function requestTable(records, review = false) {
  if (!records.length) return empty('Nenhuma solicitação encontrada', 'Tente outros filtros ou registre seu primeiro atendimento.', review ? '' : button('Nova solicitação', '#/nova'));
  return `<div class="table-wrap"><table><thead><tr><th>PROTOCOLO / SERVIÇO</th><th>${review ? 'SOLICITANTE' : 'DATA DO PEDIDO'}</th><th>SITUAÇÃO</th><th><span class="sr-only">Ações</span></th></tr></thead><tbody>${records.map(r => `<tr><td><a class="protocol" href="#/${review ? 'revisar' : 'solicitacao'}/${e(r.id)}">${e(r.protocol)}</a><span class="table-subtext">${e(service(r.service_id)?.title)}</span></td><td>${review ? e(r.requester_name) : e(date(r.created_at))}${review ? `<span class="table-subtext">${e(date(r.created_at))}</span>` : ''}</td><td>${badge(r.status)}</td><td><a class="table-action" href="#/${review ? 'revisar' : 'solicitacao'}/${e(r.id)}" aria-label="Abrir ${e(r.protocol)}">${icon('eye', 16)}</a></td></tr>`).join('')}</tbody></table></div>`;
}

function catalogue() {
  $('#main').innerHTML = heading('Como podemos ajudar?', 'Encontre o serviço e veja quais informações são necessárias.', '<span class="badge badge-green">10 SERVIÇOS</span>', 'SERVIÇOS EDUCACIONAIS') + `<div class="filterbar"><div class="field search-field"><label for="service-search">Buscar serviço</label><div class="search-inline">${icon('search', 17)}<input id="service-search" type="search" placeholder="Matrícula, histórico, EJA…"></div></div></div><div class="tabs" role="group" aria-label="Categorias de serviços">${['Todos', 'Matrículas', 'Documentos', 'Orientações'].map(c => `<button class="tab ${c === state.category ? 'active' : ''}" data-category="${e(c)}" aria-pressed="${c === state.category}">${e(c)}</button>`).join('')}</div><div id="catalogue-results" class="service-grid catalog-grid"></div>`;
  filterCatalogue();
}
function filterCatalogue() {
  const search = $('#service-search')?.value.toLocaleLowerCase('pt-BR') || '';
  const items = state.services.filter(s => (state.category === 'Todos' || s.group === state.category) && `${s.title} ${s.description}`.toLocaleLowerCase('pt-BR').includes(search));
  $('#catalogue-results').innerHTML = items.length ? items.map(serviceCard).join('') : empty('Nenhum serviço encontrado', 'Experimente uma palavra diferente ou outra categoria.');
}

async function listRequests(token, review = false, query = new URLSearchParams()) {
  if (!requireRole(review ? ['servidor'] : ['cidadao', 'servidor'])) return;
  const result = await api(review ? '/revisoes' : '/solicitacoes', { signal: pageController.signal });
  if (token !== routeVersion) return;
  state.records = result.items; state.page = 1;
  $('#main').innerHTML = heading(review ? 'Cada resposta merece um olhar humano.' : state.user.role === 'servidor' ? 'Solicitações' : 'Minhas solicitações', review ? 'Confira as informações, as fontes e a minuta antes de decidir.' : 'Acompanhe seus protocolos, pendências e respostas em um só lugar.', review ? `<span class="badge badge-blue">${result.items.length} NA FILA</span>` : state.user.role === 'cidadao' ? button('Nova solicitação', '#/nova') : button('Fila de revisão', '#/revisoes', 'checklist', 'btn-secondary')) + `<form class="filterbar" id="request-filters"><div class="field search-field"><label for="request-search">Buscar atendimento</label><div class="search-inline">${icon('search', 17)}<input id="request-search" name="q" type="search" placeholder="Protocolo, serviço ou estudante"></div></div><div class="field"><label for="request-service">Serviço</label><select id="request-service" name="service">${option('', 'Todos os serviços')}${state.services.map(s => option(s.id, s.title)).join('')}</select></div><div class="field"><label for="request-status">Situação</label><select id="request-status" name="status">${option('', 'Todas as situações')}${option('em_acompanhamento', 'Em acompanhamento (não respondidos)')}${Object.entries(state.meta.status).map(([k, v]) => option(k, v)).join('')}</select></div></form><div class="panel" id="request-results"></div>`;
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
  const records = state.records.filter(r => (!values.service || values.service === r.service_id) && (!values.status || values.status === r.status) && `${r.protocol} ${service(r.service_id)?.title} ${r.student}`.toLocaleLowerCase('pt-BR').includes(q));
  const maxPage = Math.max(1, Math.ceil(records.length / 8)); state.page = Math.min(state.page, maxPage);
  $('#request-results').innerHTML = requestTable(records.slice((state.page - 1) * 8, state.page * 8), review) + (records.length ? `<div class="table-footer"><span>${records.length} atendimento${records.length === 1 ? '' : 's'} encontrado${records.length === 1 ? '' : 's'}</span><div class="button-row"><button class="btn btn-secondary btn-sm" data-action="previous-page" ${state.page === 1 ? 'disabled' : ''}>Anterior</button><span>${state.page} de ${maxPage}</span><button class="btn btn-secondary btn-sm" data-action="next-page" ${state.page === maxPage ? 'disabled' : ''}>Próxima</button></div></div>` : '');
}

function renderField(f) {
  return `<div class="field"><label for="field-${e(f.key)}">${e(f.label)}${!f.required ? '<span class="optional">opcional</span>' : ''}</label>${f.type === 'select' ? `<select id="field-${e(f.key)}" name="${e(f.key)}" ${f.required ? 'required' : ''}>${option('', 'Selecione')}${f.options.map(v => option(v)).join('')}</select>` : `<input id="field-${e(f.key)}" name="${e(f.key)}" type="${e(f.type)}" maxlength="1000" ${f.required ? 'required' : ''} placeholder="${f.required ? 'Informe ou indique se não souber' : 'Preencha se souber'}">`}<span class="field-error" data-error="${e(f.key)}"></span></div>`;
}

function requestExamplePicker() {
  return `<section class="form-section request-examples" aria-labelledby="request-examples-title">
    <h2 id="request-examples-title">Preencher com um exemplo de teste</h2>
    <p>Escolha um dos 10 pedidos fictícios. O exemplo preenche o serviço, o estudante, os campos e a descrição, incluindo anexos quando houver.</p>
    <div class="field"><label for="request-example">Exemplo de solicitação</label>
      <select id="request-example" aria-describedby="request-example-hint">${option('', 'Selecione um exemplo…')}${requestExamples.map((example, i) => option(example.id, `${i + 1}. ${example.title}`)).join('')}</select>
      <p id="request-example-hint" class="field-hint" role="status">Você pode editar tudo antes de clicar em Enviar solicitação.</p>
    </div>
    <div class="button-row"><button type="button" class="btn btn-secondary btn-sm" data-action="reapply-request-example" disabled>${icon('renew', 15)}Preencher novamente</button><button type="button" class="btn btn-secondary btn-sm" data-action="clear-request-form">Limpar formulário</button></div>
  </section>`;
}

function resetRequestForm(serviceId) {
  const form = $('#request-form');
  form.reset();
  $('#service-select').value = serviceId;
  updateService(serviceId);
  $('#beneficiary').dispatchEvent(new Event('change', { bubbles: true }));
  form.querySelectorAll('[aria-invalid]').forEach(input => input.removeAttribute('aria-invalid'));
  form.querySelectorAll('.field-error').forEach(label => { label.textContent = ''; });
  $('#request-error').textContent = '';
  state.files = []; addFiles([]);
  $('#request-example').dataset.appliedExample = '';
  $('[data-action="reapply-request-example"]').disabled = true;
  $('#request-example-hint').textContent = 'Você pode editar tudo antes de clicar em Enviar solicitação.';
}

function applyRequestExample(id) {
  const example = requestExamples.find(item => item.id === id);
  if (!example || !$('#request-form')) return;
  if (state.submission?.record) {
    $('#request-example').value = $('#request-example').dataset.appliedExample || '';
    toast('Este pedido já foi salvo. Conclua o envio ou abra uma nova solicitação.', true);
    return;
  }
  resetRequestForm(example.id);
  $('#request-example').value = example.id;
  $('#request-example').dataset.appliedExample = example.id;
  $('#request-purpose').value = example.purpose;
  $('#beneficiary').value = example.beneficiary;
  $('#beneficiary').dispatchEvent(new Event('change', { bubbles: true }));
  $('#student-name').value = example.student;
  $('#relationship').value = example.relationship;
  for (const [key, value] of Object.entries(example.fields)) {
    const input = $('#request-form').elements.namedItem(key);
    if (input) input.value = value;
  }
  $('#request-description').value = example.description;
  addFiles((example.files || []).map(file => new File([file.content], file.name, { type: file.type })));
  $('[data-action="reapply-request-example"]').disabled = false;
  const count = example.files?.length || 0;
  $('#request-example-hint').textContent = `${example.title}: formulário preenchido${count ? ` com ${count} anexo${count > 1 ? 's' : ''} fictício${count > 1 ? 's' : ''}` : ', sem anexos'}. Edite se quiser e clique em Enviar solicitação para registrar.`;
  toast('Exemplo preenchido. Confira e envie quando quiser.');
}

function newRequest(query) {
  if (!requireRole(['cidadao'])) return;
  const draft = state.requestDraft?.owner === state.user.id ? state.requestDraft : null;
  state.files = []; state.submission = null;
  const selected = service(query.get('servico')) || service(draft?.values.service_id) || service('SED01');
  $('#main').innerHTML = heading('Vamos cuidar do seu pedido.', 'Conte o que precisa. Você poderá acompanhar todas as etapas pelo protocolo.', button('Meus pedidos', '#/solicitacoes', 'folder', 'btn-secondary'), 'NOVA SOLICITAÇÃO') + `${requestNavigation()}<div class="two-columns"><form class="panel" id="request-form" novalidate>${requestExamplePicker()}<div class="form-section"><div class="form-section-title"><span class="step-number">1</span><h2>Sobre o atendimento</h2></div><div class="form-grid"><div class="field"><label for="service-select">Serviço</label><select id="service-select" name="service_id">${state.services.map(s => option(s.id, s.title, selected.id)).join('')}</select></div><div class="field"><label for="request-purpose">O que você precisa?</label><select name="purpose" id="request-purpose">${['Orientação', 'Registro de pedido', 'Conferência de documentos'].map(v => option(v)).join('')}</select></div></div><div id="service-note"></div></div><div class="form-section"><div class="form-section-title"><span class="step-number">2</span><h2>Quem será atendido?</h2></div><div class="form-grid"><div class="field"><label for="requester-name">Solicitante</label><input id="requester-name" value="${e(state.user.name)}" readonly></div><div class="field"><label for="beneficiary">Para quem é o pedido?</label><select id="beneficiary" name="beneficiary">${option('self', 'Para mim')}${option('other', 'Para outro estudante')}</select></div></div><div class="form-grid hidden" id="student-fields"><div class="field"><label for="student-name">Nome do estudante</label><input id="student-name" name="student" maxlength="150" placeholder="Nome fictício do estudante"><span class="field-error" data-error="student"></span></div><div class="field"><label for="relationship">Seu vínculo com o estudante</label><select id="relationship" name="relationship">${option('', 'Selecione')}${['Mãe / pai', 'Responsável legal', 'Representante', 'Outro'].map(v => option(v)).join('')}</select><span class="field-error" data-error="relationship"></span></div></div></div><div class="form-section"><div class="form-section-title"><span class="step-number">3</span><h2>Informações do serviço</h2></div><div class="form-grid" id="dynamic-fields"></div><div class="field"><label for="request-description">Conte um pouco mais sobre seu pedido</label><textarea id="request-description" name="description" maxlength="5000" required placeholder="Descreva o que precisa e o que gostaria de esclarecer."></textarea><span class="field-error" data-error="description"></span></div></div><div class="form-section"><div class="form-section-title"><span class="step-number">4</span><h2>Documentos e anexos</h2></div><label class="dropzone" id="dropzone" for="request-files">${icon('upload', 29)}<p><strong>Escolha os arquivos</strong> ou arraste para esta área</p><small>PDF, DOCX, JSON, XLSX, CSV, texto ou áudio · Até 10 MB por arquivo</small><input id="request-files" type="file" multiple accept="${state.meta.upload.extensions.join(',')}"></label><ul class="file-list" id="selected-files"></ul><p class="field-hint">Até 10 arquivos e 25 MB por envio. Utilize somente documentos fictícios.</p><div class="form-error" id="request-error" role="alert"></div></div><div class="form-actions"><p>${icon('shield', 13)}Seu pedido será acompanhado pela equipe.</p><div class="button-row">${button('Cancelar', '#/solicitacoes', 'close', 'btn-secondary')}<button type="submit" class="btn" id="submit-request">${icon('plus', 16)}Enviar solicitação</button></div></div></form><aside class="aside-stack sticky-aside" id="service-aside"></aside></div>`;
  updateService(selected.id);
  $('#request-form').dataset.owner = state.user.id;
  if (draft && draft.values.service_id === selected.id) {
    for (const [name, value] of Object.entries(draft.values)) {
      const input = $('#request-form').elements.namedItem(name);
      if (input && input.type !== 'file') input.value = value;
    }
    $('#beneficiary').dispatchEvent(new Event('change', { bubbles: true }));
    state.files = [...draft.files]; state.submission = draft.submission;
    addFiles([]);
    $('#request-example').value = draft.example;
    $('#request-example').dataset.appliedExample = draft.appliedExample;
    $('[data-action="reapply-request-example"]').disabled = !draft.example;
  }
}

function updateService(id) {
  const selected = service(id);
  $('#dynamic-fields').innerHTML = selected.fields.map(renderField).join('');
  $('#service-note').innerHTML = callout(selected.note);
  $('#service-aside').innerHTML = `<section class="panel"><div class="panel-body"><span class="service-icon">${icon(selected.icon, 25)}</span><h3>${e(selected.title)}</h3><p class="text-sm muted">${e(selected.description)}</p><ul class="checklist">${(selected.documents.length ? selected.documents : ['Nenhum documento pessoal para buscar escolas.']).map(d => `<li>${icon('check', 15)}<span>${e(d)}</span></li>`).join('')}</ul><p class="field-hint">Lista de orientação. A equipe confere a aplicabilidade de cada item ao seu caso.</p></div></section><section class="panel"><div class="panel-body"><h3>Referências do serviço</h3>${sourceList(selected.sources)}</div></section>`;
}

function addFiles(files) {
  const errors = [];
  for (const file of files) {
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    if (!state.meta.upload.extensions.includes(extension)) errors.push(`Formato não aceito: ${file.name}.`);
    else if (file.size === 0 || file.size > 10 * 1024 * 1024) errors.push(`${file.name}: o arquivo deve ter conteúdo e até 10 MB.`);
    else if (!state.files.some(f => f.name === file.name && f.size === file.size)) state.files.push(file);
  }
  if (state.files.length > 10) { state.files = state.files.slice(0, 10); errors.push('O limite é de 10 arquivos por pedido.'); }
  if (state.files.reduce((sum, f) => sum + f.size, 0) > 24 * 1024 * 1024) errors.push('Os arquivos ultrapassam o limite total. Remova algum anexo antes de enviar.');
  $('#selected-files').innerHTML = state.files.map((f, i) => `<li class="file-item">${icon('file', 20)}<div class="file-name">${e(f.name)}<div class="file-size">${number(f.size / 1024)} KB</div></div><button class="icon-button" type="button" data-remove-file="${i}" aria-label="Remover ${e(f.name)}">${icon('close', 14)}</button></li>`).join('');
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

async function submitRequest(form) {
  const submit = $('#submit-request');
  form.querySelectorAll('[aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
  form.querySelectorAll('.field-error').forEach(el => { el.textContent = ''; });
  $('#request-error').textContent = '';
  if (!form.reportValidity()) return;
  const values = Object.fromEntries(new FormData(form));
  if (values.beneficiary === 'other' && (!values.student.trim() || !values.relationship)) {
    showFormError(form, { message: 'Informe o estudante e seu vínculo com ele.', fields: { student: 'Preencha o nome do estudante.', relationship: 'Selecione seu vínculo.' } }, '#request-error'); return;
  }
  if (state.files.reduce((sum, f) => sum + f.size, 0) > 24 * 1024 * 1024) { $('#request-error').textContent = 'Remova arquivos para respeitar o limite total de envio.'; return; }
  submit.disabled = true; submit.textContent = 'Enviando seu pedido…';
  try {
    const selected = service(values.service_id);
    if (!state.submission) state.submission = { token: crypto.randomUUID(), record: null };
    if (!state.submission.record) state.submission.record = await api('/solicitacoes', { method: 'POST', body: { service_id: selected.id, purpose: values.purpose, description: values.description, student: values.beneficiary === 'other' ? values.student : state.user.name, relationship: values.beneficiary === 'other' ? values.relationship : 'Próprio estudante', fields: Object.fromEntries(selected.fields.map(f => [f.key, values[f.key] || ''])), client_token: state.submission.token } });
    const record = await api(`/solicitacoes/${state.submission.record.id}`);
    if (!['recebida', 'aguardando_complementacao', 'erro_processamento'].includes(record.status)) {
      state.submission = null; state.files = []; state.requestDraft = null; form.dataset.submitted = 'true'; location.hash = `#/solicitacao/${record.id}`; toast(`Seu pedido ${record.protocol} já foi recebido.`); return;
    }
    const pendingFiles = state.files.filter(f => !record.attachments.some(a => a.name === f.name && a.size === f.size));
    if (pendingFiles.length) { const files = new FormData(); pendingFiles.forEach(f => files.append('files', f)); await api(`/solicitacoes/${record.id}/anexos`, { method: 'POST', body: files }); }
    await api(`/solicitacoes/${record.id}/envio`, { method: 'POST', body: {} });
    state.submission = null; state.files = []; state.requestDraft = null; form.dataset.submitted = 'true'; location.hash = `#/solicitacao/${record.id}`; toast(`Pedido registrado. Protocolo ${record.protocol}.`);
  } catch (error) { showFormError(form, error, '#request-error'); if (state.submission?.record) $('#request-error').textContent += ` Seu pedido já foi salvo como ${state.submission.record.protocol}. Corrija o envio ou consulte-o em Minhas solicitações.`; }
  finally { if (submit.isConnected) { submit.disabled = false; submit.innerHTML = `${icon('plus', 16)}${state.submission?.record ? 'Concluir envio' : 'Enviar solicitação'}`; } }
}

async function detail(id, token, reviewing = false) {
  if (!requireRole(reviewing ? ['servidor'] : ['cidadao', 'servidor'])) return;
  const record = await api(`/solicitacoes/${encodeURIComponent(id)}`, { signal: pageController.signal });
  if (token !== routeVersion) return;
  state.current = record; state.files = [];
  const selected = service(record.service_id);
  const canReview = reviewing && ['aguardando_revisao', 'em_correcao'].includes(record.status);
  const canComplement = !reviewing && state.user.role === 'cidadao' && ['aguardando_complementacao', 'erro_processamento', 'recebida'].includes(record.status);
  const fields = Object.entries(record.fields).filter(([, value]) => value);
  const pending = record.pending.length ? callout(record.pending.join(' '), 'warning') : '';
  const response = record.response ? `<section class="detail-section" id="pedido-resposta"><div class="section-head" style="margin:0 0 17px"><h2>Sua resposta está disponível</h2><span class="badge badge-green">REVISADA</span></div><div class="response-box"><p class="pre-wrap">${e(record.response.text)}</p><p class="field-hint" style="margin-top:15px">Revisada por ${e(record.response.approved_by)} · ${e(datetime(record.response.approved_at))} · Versão ${record.response.version}</p></div><div style="margin-top:17px">${sourceList(record.response.sources)}</div>${state.user.role === 'cidadao' ? `<div style="margin-top:25px"><h3>Essa orientação foi útil?</h3><p class="field-hint">Sua avaliação ajuda a melhorar o atendimento.</p><div class="rating-buttons" aria-label="Avaliar atendimento">${[1, 2, 3, 4, 5].map(n => `<button class="rating-btn ${record.rating === n ? 'selected' : ''}" data-rating="${n}" data-id="${e(id)}" aria-label="Avaliar com ${n} de 5" aria-pressed="${record.rating === n}">${n}</button>`).join('')}</div></div>` : ''}</section>` : '';
  $('#main').innerHTML = heading(record.protocol, selected.title, button(reviewing ? 'Fila de revisão' : 'Meus pedidos', reviewing ? '#/revisoes' : '#/solicitacoes', 'folder', 'btn-secondary'), reviewing ? 'REVISÃO INDIVIDUAL' : 'ACOMPANHAMENTO') + requestNavigation(record, reviewing) + pending + `<div class="two-columns"><div class="panel"><section class="detail-section" id="pedido-informacoes"><div class="status-title"><h2>Informações do pedido</h2>${badge(record.status)}</div><p class="field-hint" style="margin:10px 0 22px">Registrado em ${e(datetime(record.created_at))}</p><dl class="definition-grid"><div><dt>Solicitante</dt><dd>${e(record.requester_name)}</dd></div><div><dt>Estudante</dt><dd>${e(record.student || 'Não informado')}</dd></div><div><dt>Finalidade</dt><dd>${e(record.purpose)}</dd></div><div><dt>Vínculo</dt><dd>${e(record.relationship || 'Não informado')}</dd></div>${fields.map(([key, value]) => `<div><dt>${e(selected.fields.find(f => f.key === key)?.label || key)}</dt><dd>${e(value)}</dd></div>`).join('')}</dl></section><section class="detail-section"><h2>Descrição do atendimento</h2><p class="pre-wrap">${e(record.description)}</p></section><section class="detail-section" id="pedido-anexos"><h2>Documentos enviados <span class="count-pill">${record.attachments.length}</span></h2>${record.attachments.length ? `<ul class="file-list">${record.attachments.map(a => `<li class="file-item">${icon('file', 21)}<div class="file-name"><a href="${e(a.url)}">${e(a.name)}</a><div class="file-size">${number(a.size / 1024)} KB · ${e(a.status)}</div></div><a class="icon-button" href="${e(a.url)}" aria-label="Baixar ${e(a.name)}">${icon('download', 16)}</a></li>`).join('')}</ul>` : '<p class="text-sm muted">Nenhum anexo foi enviado neste atendimento.</p>'}</section>${response}${!record.response ? `<section class="detail-section" id="pedido-resposta">${callout('A resposta individual será disponibilizada aqui após a revisão da equipe humana.', 'blue')}</section>` : ''}${canComplement ? `<section class="detail-section"><h2>${record.status === 'recebida' ? 'Concluir o envio' : 'Complementar informações'}</h2><form id="complement-form" data-id="${e(id)}"><div class="field"><label for="complement-text">Informações adicionais</label><textarea id="complement-text" name="text" required maxlength="5000" placeholder="Esclareça as informações solicitadas pela equipe."></textarea></div><label class="dropzone" for="request-files">${icon('upload', 25)}<p><strong>Adicionar documentos fictícios</strong></p><small>Até 10 MB por arquivo</small><input id="request-files" type="file" multiple accept="${state.meta.upload.extensions.join(',')}"></label><ul class="file-list" id="selected-files"></ul><div class="form-error" id="complement-error" role="alert"></div><button class="btn" type="submit" style="margin-top:17px">Enviar complementação</button>${record.status === 'recebida' ? '<button class="btn btn-secondary" type="button" data-action="finalize-request">Concluir sem complementar</button>' : ''}</form></section>` : ''}${reviewing ? `<section class="detail-section" id="pedido-analise"><h2>Análise e minuta</h2><div class="review-note">Prévia de análise: dados do formulário e orientações das fichas. OCR, transcrição, extração e geração por IA ainda serão integrados. Os anexos recebidos precisam de conferência.</div><dl class="definition-grid"><div><dt>Versão em análise</dt><dd>${record.version}</dd></div><div><dt>Resultado proposto</dt><dd>${e(record.analysis?.resultado_proposto || 'Aguardando processamento')}</dd></div></dl><div style="margin-top:20px">${sourceList(record.analysis?.fontes || selected.sources)}</div>${canReview ? `<form id="review-form" data-id="${e(id)}" data-version="${record.version}" style="margin-top:23px"><div class="field"><label for="review-draft">Minuta da resposta individual</label><textarea id="review-draft" class="report-editor" name="text" maxlength="20000">${e(record.analysis?.minuta_resposta || '')}</textarea></div><div class="field"><label for="review-reason">Justificativa ou informações a complementar</label><textarea id="review-reason" name="reason" required placeholder="Registre a justificativa. Se pedir complementação, escreva o que o cidadão deve informar."></textarea></div><div class="form-error" id="review-error" role="alert"></div><div class="button-row"><button class="btn" type="submit" name="decision" value="aprovar">${icon('check', 16)}Aprovar e disponibilizar</button><button class="btn btn-secondary" type="submit" name="decision" value="complementar">Solicitar complementação</button><button class="btn btn-danger" type="submit" name="decision" value="corrigir">Devolver para correção</button></div></form>` : ['respondida', 'erro_processamento'].includes(record.status) ? `<form id="reopen-form" data-id="${e(id)}" data-version="${record.version}" style="margin-top:23px"><div class="field"><label for="reopen-reason">Motivo para abrir nova revisão</label><input id="reopen-reason" name="reason" required maxlength="1000"></div><button class="btn btn-secondary" type="submit">${icon('renew', 16)}Abrir nova revisão</button><p class="field-hint">Uma resposta anterior ficará indisponível enquanto a nova versão aguarda aprovação.</p></form>` : ''}</section>${record.reviews?.length ? `<section class="detail-section"><h2>Decisões registradas</h2><ul class="audit-list">${record.reviews.slice().reverse().map(r => `<li><strong>${e(r.by)}</strong> · ${e(datetime(r.at))}<br>${e(r.reason)}<br><span class="muted">Versão ${r.version} · ${e(r.decision)}</span></li>`).join('')}</ul></section>` : ''}` : ''}</div><aside class="aside-stack sticky-aside"><section class="panel" id="pedido-historico"><div class="panel-body"><h3>Seu pedido, passo a passo</h3><ol class="timeline">${record.history.slice().reverse().map(h => `<li><strong>${e(h.label)}</strong><small>${e(datetime(h.at))}</small></li>`).join('')}</ol></div></section><section class="support-card">${icon('shield', 27)}<h3>Uma resposta com responsabilidade</h3><p>As orientações individuais passam por revisão humana antes de chegar até você.</p><p class="field-hint">Este protocolo acompanha o atendimento do projeto e não representa matrícula ou emissão oficial.</p></section></aside></div>`;
  if (['em_processamento', 'recebida'].includes(record.status)) pollTimer = setTimeout(async () => { try { const next = await api(`/solicitacoes/${id}`); if (token === routeVersion && next.status !== record.status) detail(id, token, reviewing); } catch { /* A próxima consulta pode ser feita ao reabrir o pedido. */ } }, 12000);
}

function dashboardFilters(filters = {}) {
  return `<form class="filterbar" id="dashboard-filters"><div class="field"><label for="filter-start">A partir de</label><input id="filter-start" name="inicio" type="date" value="${e(filters.inicio || '')}"></div><div class="field"><label for="filter-end">Até</label><input id="filter-end" name="fim" type="date" value="${e(filters.fim || '')}"></div><div class="field"><label for="filter-category">Serviço</label><select id="filter-category" name="categoria">${option('', 'Todos', filters.categoria)}${state.services.map(s => option(s.id, s.short, filters.categoria)).join('')}</select></div><div class="field"><label for="filter-status">Situação</label><select id="filter-status" name="situacao">${option('', 'Todas', filters.situacao)}${Object.entries(state.meta.status).map(([k, v]) => option(k, v, filters.situacao)).join('')}</select></div><button class="btn" type="submit">${icon('search', 15)}Aplicar</button><button class="icon-button" type="button" data-action="clear-dashboard" aria-label="Limpar filtros">${icon('renew', 17)}</button></form>`;
}

function barChart(rows, key, unit = '') {
  const maximum = Math.max(1, ...rows.map(r => Number(r[key]) || 0));
  return `<div role="img" aria-label="Gráfico de barras. Consulte os valores na tabela disponível abaixo.">${rows.map(r => `<div class="bar-row"><span class="bar-label" title="${e(r.label)}">${e(r.label)}</span><div class="bar-track"><div class="bar-fill" style="width:${r[key] == null ? 0 : Math.max(0, Number(r[key])) / maximum * 100}%"></div></div><span class="bar-value">${number(r[key])}${r[key] == null ? '' : unit}</span></div>`).join('')}</div>`;
}

function lineChart(rows) {
  if (!rows.length) return empty('Sem dados no período', 'Escolha outro período para consultar os atendimentos.');
  const max = Math.max(1, ...rows.map(r => r.count));
  const points = rows.map((r, i) => [42 + i * (610 / Math.max(1, rows.length - 1)), 150 - (r.count / max) * 120]);
  const path = points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const ticks = [0, .5, 1].map(f => `<line x1="42" x2="652" y1="${150 - f * 120}" y2="${150 - f * 120}" stroke="#e0e6f0" stroke-dasharray="3 5"/><text x="25" y="${154 - f * 120}" fill="#5e6b83" font-size="11" text-anchor="end">${number(max * f)}</text>`).join('');
  const labels = rows.filter((r, i) => i === 0 || i === rows.length - 1 || i % Math.max(1, Math.ceil(rows.length / 6)) === 0).map(r => { const i = rows.indexOf(r); return `<text x="${points[i][0]}" y="177" fill="#5e6b83" font-size="11" text-anchor="middle">${e(r.label.slice(8) + '/' + r.label.slice(5, 7))}</text>`; }).join('');
  return `<svg class="line-chart" viewBox="0 0 690 190" role="img" aria-label="Evolução das solicitações. Os valores estão na tabela disponível abaixo."><defs><linearGradient id="chart-area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#b9ccef" stop-opacity=".6"/><stop offset="1" stop-color="#eff4fb" stop-opacity=".15"/></linearGradient></defs>${ticks}<polygon points="42,150 ${path} ${points.at(-1)[0]},150" fill="url(#chart-area)"/><polyline points="${path}" fill="none" stroke="#354987" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>${points.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="3" fill="#354987" stroke="white" stroke-width="1.5"/>`).join('')}${labels}</svg>`;
}

function chartPanel(title, description, rows, headers, cells, chart, wide = false) {
  return `<section class="chart-panel ${wide ? 'wide' : ''}"><div class="panel-head"><div><h2>${e(title)}</h2><p>${e(description)}</p></div>${icon('chart', 18)}</div><div class="chart">${chart}</div><details><summary>Consultar tabela · ${rows.length} registro${rows.length === 1 ? '' : 's'}</summary><div class="table-wrap"><table><thead><tr>${headers.map(h => `<th>${e(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${cells(r).map(c => `<td>${e(c)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${headers.length}">Sem dados neste recorte.</td></tr>`}</tbody></table></div></details></section>`;
}

function charts(data) {
  return `<div class="chart-grid">${chartPanel('Evolução dos atendimentos', 'Solicitações por data de abertura', data.volume, ['Data', 'Solicitações'], r => [date(r.label), r.count], lineChart(data.volume), true)}${chartPanel('Distribuição por serviço', 'Quantidade e participação no recorte', data.categories, ['Serviço', 'Quantidade', 'Participação'], r => [r.label, r.count, r.rate == null ? 'Sem base' : number(r.rate) + '%'], barChart(data.categories, 'count'))}${chartPanel('Situação dos pedidos', 'Uma contagem por protocolo, no estado atual', data.statuses, ['Situação', 'Quantidade'], r => [r.label, r.count], barChart(data.statuses, 'count'))}${chartPanel('Tempo até a resposta', 'Média em horas, apenas entre respondidos', data.times, ['Serviço', 'Média (h)', 'Pedidos usados'], r => [r.label, r.value == null ? 'Sem dados' : number(r.value), r.count], barChart(data.times, 'value', 'h'))}${chartPanel('Encaminhamento especializado', 'Casos excepcionais, além da revisão obrigatória', data.escalations, ['Serviço', 'Encaminhados', 'Total', 'Taxa'], r => [r.label, r.count, r.total, r.rate == null ? 'Sem base' : number(r.rate) + '%'], barChart(data.escalations, 'rate', '%'))}</div>`;
}

async function dashboard(token, filters = state.lastFilters) {
  if (!requireRole(['servidor'])) return;
  const data = await api(`/indicadores?${new URLSearchParams(filters)}`, { signal: pageController.signal });
  if (token !== routeVersion) return;
  state.lastFilters = data.filters; state.lastDashboard = data;
  $('#main').innerHTML = heading('Um olhar sobre o atendimento.', 'Indicadores para acompanhar a jornada e apoiar a gestão.', `<button class="btn btn-secondary" data-action="export-dashboard">${icon('download', 16)}Exportar dados</button><button class="btn" data-action="generate-report">${icon('document', 16)}Gerar relatório</button>`, 'PAINEL DE INDICADORES') + dashboardFilters(data.filters) + `<div class="stat-grid">${stat('Solicitações recebidas', data.total, 'Protocolos únicos no recorte', 'folder', '', '#/solicitacoes')}${stat('Atendimentos concluídos', `${number(data.completion_rate)}${data.completion_rate == null ? '' : '%'}`, `${data.completed} respostas disponibilizadas`, 'check', 'blue', '#/solicitacoes?status=respondida')}${stat('Tempo médio de resposta', data.average_hours == null ? '—' : number(data.average_hours) + ' h', `${data.average_hours_count} pedidos respondidos na base`, 'clock', 'amber', '#/solicitacoes?status=respondida')}${stat('Satisfação do cidadão', data.satisfaction == null ? '—' : number(data.satisfaction) + ' / 5', `${data.rating_count} avaliações recebidas`, 'star', 'purple', '#/solicitacoes?status=respondida')}</div><div class="button-row" style="margin:0 0 22px"><a class="badge badge-amber" href="#/solicitacoes?status=aguardando_complementacao">${data.pending} aguardando complementação</a><a class="badge badge-blue" href="#/revisoes?status=aguardando_revisao">${data.review} aguardando revisão</a><a class="badge badge-green" href="#/solicitacoes?status=respondida">${data.approved} com resposta aprovada</a><a class="badge badge-red" href="#/revisoes?status=em_correcao">${data.rejected} em correção</a></div>${charts(data)}<p class="method-note">${e(data.method)} Base atualizada em ${e(datetime(data.generated_at))}. Versão dos dados: ${data.data_version}.</p>`;
}

async function reports(token) {
  if (!requireRole(['servidor'])) return;
  const data = await api('/relatorios', { signal: pageController.signal });
  if (token !== routeVersion) return;
  $('#main').innerHTML = heading('Relatórios com contexto.', 'Gere uma minuta a partir dos indicadores e registre a revisão gerencial.', `<button class="btn" data-action="generate-report">${icon('plus', 16)}Novo relatório</button>`, 'GESTÃO DO ATENDIMENTO') + callout('Cada relatório guarda uma fotografia dos indicadores. A aprovação gerencial é independente da revisão das solicitações individuais.') + `<div class="panel">${data.items.length ? data.items.map(r => `<article class="report-card"><div><h3><a href="#/relatorio/${e(r.id)}">${e(r.title)}</a></h3><p>${e(datetime(r.created_at))} · ${r.snapshot.total} solicitações · Versão ${r.version}</p></div><div class="button-row">${badge(r.status)}${button('Abrir relatório', `#/relatorio/${r.id}`, 'eye', 'btn-secondary btn-sm')}</div></article>`).join('') : empty('Seu primeiro relatório começa pelos dados.', 'Gere uma minuta com o recorte atual do painel para conferir e revisar.', '<button class="btn" data-action="generate-report">Gerar primeiro relatório</button>')}</div>`;
}

async function reportDetail(id, token) {
  if (!requireRole(['servidor'])) return;
  const report = await api(`/relatorios/${encodeURIComponent(id)}`, { signal: pageController.signal });
  if (token !== routeVersion) return;
  state.currentReport = report;
  const filters = report.snapshot.filters;
  $('#main').innerHTML = heading(report.title, `Criado em ${datetime(report.created_at)} · Versão ${report.version}`, button('Meus relatórios', '#/relatorios', 'folder', 'btn-secondary'), 'REVISÃO GERENCIAL') + callout('Minuta demonstrativa produzida por código com os indicadores calculados. A redação por IA ainda será integrada.', 'blue') + `<div class="two-columns"><form class="panel" id="report-review-form" data-id="${e(id)}" data-version="${report.version}"><div class="form-section"><div class="section-head" style="margin:0 0 20px"><h2>Minuta do relatório</h2>${badge(report.status)}</div><div class="field"><label for="report-text">Texto para revisão</label><textarea id="report-text" name="text" class="report-editor" maxlength="30000" required>${e(report.text)}</textarea></div><div class="field"><label for="report-reason">Justificativa da decisão</label><textarea id="report-reason" name="reason" required placeholder="Registre a conferência dos dados e os ajustes realizados."></textarea></div><div class="form-error" id="report-error" role="alert"></div><div class="button-row"><button class="btn" type="submit" value="aprovar" name="decision">${icon('check', 16)}Aprovar versão</button><button class="btn btn-secondary" type="submit" value="corrigir" name="decision">Solicitar correção</button><button class="btn btn-danger" type="submit" value="reprovar" name="decision">Reprovar</button></div>${report.status === 'aprovado' ? '<button class="btn btn-secondary" type="button" data-action="download-report" style="margin-top:18px">Baixar versão aprovada</button>' : ''}</div></form><aside class="aside-stack"><section class="panel"><div class="panel-body"><h3>Recorte preservado</h3><dl class="definition-grid" style="margin-top:17px"><div><dt>Início</dt><dd>${filters.inicio ? e(date(filters.inicio)) : 'Sem limite'}</dd></div><div><dt>Fim</dt><dd>${filters.fim ? e(date(filters.fim)) : 'Sem limite'}</dd></div><div><dt>Serviço</dt><dd>${e(service(filters.categoria)?.short || 'Todos')}</dd></div><div><dt>Situação</dt><dd>${filters.situacao ? e(statusLabel(filters.situacao)) : 'Todas'}</dd></div><div><dt>Protocolos únicos</dt><dd>${report.snapshot.total}</dd></div><div><dt>Versão dos dados</dt><dd>${report.snapshot.data_version}</dd></div></dl></div></section>${report.reviews.length ? `<section class="panel"><div class="panel-body"><h3>Decisões registradas</h3><ul class="audit-list">${report.reviews.slice().reverse().map(r => `<li><strong>${e(r.by)}</strong> · ${e(r.decision)}<br>${e(r.reason)}<br><span class="muted">${e(datetime(r.at))} · versão ${r.version}</span></li>`).join('')}</ul></div></section>` : ''}</aside></div><section class="report-snapshot"><h2>Indicadores utilizados nesta minuta</h2>${charts(report.snapshot)}</section>`;
}

async function schools(token) {
  const result = await api('/escolas', { signal: pageController.signal });
  if (token !== routeVersion) return;
  state.schools = result.items;
  $('#main').innerHTML = heading('Uma escola no seu caminho.', 'Explore os filtros por município e etapa de ensino.', '<span class="badge badge-amber">BASE DEMONSTRATIVA</span>', 'LOCALIZAÇÃO DE ESCOLAS') + callout('As unidades abaixo são fictícias e demonstram o funcionamento da busca. O cadastro real de escolas ainda será integrado. A busca não consulta vagas.', 'warning') + `<form id="school-filters" class="filterbar"><div class="field search-field"><label for="school-search">Nome ou bairro</label><div class="search-inline">${icon('search', 17)}<input id="school-search" name="q" placeholder="Busque por nome ou bairro" type="search"></div></div><div class="field"><label for="school-city">Município</label><select name="municipio" id="school-city">${option('', 'Todos os municípios')}${[...new Set(result.items.map(s => s.city))].sort().map(c => option(c)).join('')}</select></div><div class="field"><label for="school-stage">Etapa / modalidade</label><select name="etapa" id="school-stage">${option('', 'Todas as etapas')}${[...new Set(result.items.flatMap(s => s.stages))].map(s => option(s)).join('')}</select></div><button class="btn" type="submit">${icon('search', 16)}Buscar</button></form><p id="school-count" class="text-sm muted" style="margin-bottom:17px"></p><div id="school-results" class="school-grid"></div>`;
  schoolResults(result.items);
}
function schoolResults(items) {
  $('#school-count').textContent = `${items.length} unidade${items.length === 1 ? '' : 's'} fictícia${items.length === 1 ? '' : 's'} encontrada${items.length === 1 ? '' : 's'}`;
  $('#school-results').innerHTML = items.length ? items.map(s => `<article class="school-card"><div class="school-card-header"><span class="service-icon" style="margin:0">${icon('school', 24)}</span><div><h3>${e(s.name)}</h3><span class="text-xs muted">${e(s.city)} · ${e(s.district)}</span></div></div><p>${e(s.address)}</p><div class="school-tags">${s.stages.map(stage => `<span class="badge badge-green">${e(stage)}</span>`).join('')}</div><p class="field-hint" style="margin:14px 0 0">Turnos: ${e(s.shifts.join(' · '))}</p><div class="detail-buttons">${button('Pedir orientação', '#/nova?servico=SED07', 'chat', 'btn-secondary btn-sm')}<span class="text-xs muted">Vagas não consultadas</span></div></article>`).join('') : empty('Nenhuma unidade neste filtro', 'Tente outro município, etapa ou palavra. A base de demonstração tem apenas seis unidades.');
}

async function acervo(token) {
  const result = await api('/acervo', { signal: pageController.signal });
  if (token !== routeVersion) return;
  $('#main').innerHTML = heading('Informação com referência.', 'Consulte os documentos utilizados nas fichas de atendimento.', `<span class="badge badge-green">${result.items.length} REFERÊNCIAS</span>`, 'DOCUMENTOS E FONTES') + callout('As referências abaixo estão disponíveis para consulta. A busca vetorial ainda será integrada; documentos de períodos diferentes precisam de conferência antes de orientar um caso atual.') + `<div class="acervo-grid">${result.items.map(s => `<article class="acervo-card"><div class="button-row"><span class="document-icon">${icon('document', 27)}</span><span class="badge badge-gray">${e(s.id)} · ${e(s.kind)}</span></div><h3>${e(s.title)}</h3><p>${e(s.note)}</p><a class="btn btn-secondary btn-sm" href="${e(s.url)}" target="_blank" rel="noopener noreferrer">${icon('eye', 15)}Consultar documento</a></article>`).join('')}</div>`;
}

function chat() {
  if (!requireRole(['cidadao', 'servidor'])) return;
  if (!state.chat.length) state.chat.push({ role: 'assistant', text: `Olá, ${state.user.name.split(' ')[0]}! Sou o assistente virtual desta prévia. Posso ajudar a encontrar orientações sobre serviços educacionais e consultar a situação de protocolos autorizados. Como posso ajudar?`, sources: [] });
  $('#main').innerHTML = heading('Uma conversa para orientar.', 'Encontre informações e o próximo passo para seu atendimento.', button('Abrir solicitação', '#/nova', 'plus', 'btn-secondary')) + `<div class="chat-layout"><section class="chat-panel"><div class="chat-head"><span class="bot-avatar">${icon('chat', 22)}</span><div><h2>Assistente SEDUC</h2><p>Prévia com orientações preparadas · IA será integrada</p></div><span class="badge badge-green" style="margin-left:auto">VIRTUAL</span></div><div class="chat-messages" id="chat-messages" role="log" aria-label="Conversa com o assistente" aria-live="polite"></div><form class="chat-input-form" id="chat-form"><label for="chat-input" class="hidden">Sua pergunta</label><input id="chat-input" name="message" maxlength="2000" placeholder="Escreva sua dúvida…" autocomplete="off" required><button class="btn" type="submit" aria-label="Enviar pergunta">${icon('send', 17)}</button></form></section><aside class="aside-stack"><section class="panel"><div class="panel-body"><h3>Por onde começar?</h3><p class="text-xs muted">Você pode perguntar, por exemplo:</p>${['Como solicitar uma matrícula?', 'Como pedir meu histórico escolar?', 'Quero saber sobre a EJA.', 'Quais documentos devo apresentar?'].map(s => `<button class="chat-suggestion" data-question="${e(s)}">${e(s)}</button>`).join('')}</div></section><section class="support-card">${icon('users', 26)}<h3>A equipe está no caminho</h3><p>Quando seu caso precisar de análise, registre uma solicitação para a revisão humana.</p><a href="#/solicitacoes" class="btn btn-secondary btn-wide">Acompanhar pedidos</a></section></aside></div>`;
  renderChat();
}
function renderChat() {
  const container = $('#chat-messages'); if (!container) return;
  container.innerHTML = state.chat.map(m => `<div class="chat-message ${m.role === 'user' ? 'user' : ''}"><span class="${m.role === 'user' ? 'avatar' : 'bot-avatar'}">${m.role === 'user' ? e(state.user.initials) : icon('chat', 17)}</span><div><div class="bubble"><div class="pre-wrap">${e(m.text)}</div>${m.sources?.length ? sourceList(m.sources) : ''}${m.request_id ? `<a class="btn btn-secondary btn-sm" href="#/solicitacao/${e(m.request_id)}" style="margin-top:12px">Consultar atendimento</a>` : ''}</div><div class="chat-time">${m.role === 'user' ? 'Você' : 'Assistente virtual'}</div></div></div>`).join('') + (state.chatBusy ? '<div class="chat-message"><span class="bot-avatar"><span class="spinner"></span></span><div class="bubble">Consultando as orientações da prévia…</div></div>' : '');
  container.scrollTop = container.scrollHeight;
  const submit = $('#chat-form button'); if (submit) submit.disabled = state.chatBusy;
}
async function sendChat(message) {
  if (state.chatBusy || !message.trim()) return;
  state.chat.push({ role: 'user', text: message.trim() }); state.chatBusy = true; renderChat();
  if ($('#chat-input')) $('#chat-input').value = '';
  const session = state.user?.id;
  try { const result = await api('/chat/mensagens', { method: 'POST', body: { message } }); if (session === state.user?.id) state.chat.push({ role: 'assistant', ...result }); }
  catch (error) { if (session === state.user?.id) state.chat.push({ role: 'assistant', text: error.message, sources: [] }); }
  finally { state.chatBusy = false; renderChat(); $('#chat-input')?.focus(); }
}

function download(content, filename, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement('a'); link.href = url; link.download = filename; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function route() {
  saveRequestDraft();
  clearTimeout(pollTimer); pageController?.abort(); pageController = new AbortController();
  const token = ++routeVersion;
  shell();
  const [path, search = ''] = (location.hash || '#/inicio').slice(1).split('?');
  const segments = path.split('/').filter(Boolean); const page = segments[0] || 'inicio'; const id = segments[1];
  $('#main').innerHTML = '<div class="initial-loading"><span class="spinner"></span>Carregando seu espaço…</div>';
  document.title = `${({ inicio: 'Visão geral', servicos: 'Serviços', nova: 'Nova solicitação', solicitacoes: 'Meus pedidos', revisoes: 'Fila de revisão', dashboard: 'Indicadores', chat: 'Assistente', escolas: 'Escolas', acervo: 'Documentos', relatorios: 'Relatórios' })[page] || 'Atendimento'} · SEDUC Atende`;
  try {
    switch (page) {
      case 'inicio': await home(token); break;
      case 'servicos': catalogue(); break;
      case 'nova': newRequest(new URLSearchParams(search)); break;
      case 'solicitacoes': await listRequests(token, false, new URLSearchParams(search)); break;
      case 'revisoes': await listRequests(token, true, new URLSearchParams(search)); break;
      case 'solicitacao': await detail(id, token); break;
      case 'revisar': await detail(id, token, true); break;
      case 'dashboard': await dashboard(token); break;
      case 'relatorios': await reports(token); break;
      case 'relatorio': await reportDetail(id, token); break;
      case 'chat': chat(); break;
      case 'escolas': await schools(token); break;
      case 'acervo': await acervo(token); break;
      default: $('#main').innerHTML = heading('Esse caminho não foi encontrado.', 'Você pode voltar à visão geral ou consultar os serviços.') + button('Voltar ao início', '#/inicio', 'home');
    }
    if (token === routeVersion) window.scrollTo({ top: 0, behavior: 'instant' });
  } catch (error) {
    if (error.name === 'AbortError' || token !== routeVersion) return;
    if (error.status === 401) { state.user = null; shell(); }
    $('#main').innerHTML = heading('Não foi possível abrir esta área.', error.message) + `<div class="panel">${empty('Podemos tentar novamente.', error.status === 403 ? 'Escolha um perfil autorizado ou volte à visão geral.' : 'Confira a conexão com o servidor e tente de novo.', '<button class="btn btn-secondary" data-action="refresh">Tentar novamente</button>')}</div>`;
  }
}

document.addEventListener('click', async event => {
  const target = event.target.closest('button, a'); if (!target) return;
  if (target.classList.contains('skip-link')) { event.preventDefault(); $('#main').focus(); return; }
  if (target.dataset.scrollTo) { event.preventDefault(); scrollToSection(target.dataset.scrollTo); return; }
  try {
    if (target.dataset.demo) {
      target.disabled = true; const user = state.meta.users.find(u => u.id === target.dataset.demo);
      try { await login(user.email, 'demo123'); } finally { target.disabled = false; }
    }
    if (target.dataset.category) { state.category = target.dataset.category; document.querySelectorAll('[data-category]').forEach(el => { el.classList.toggle('active', el === target); el.setAttribute('aria-pressed', el === target ? 'true' : 'false'); }); filterCatalogue(); }
    if (target.dataset.removeFile !== undefined) { state.files.splice(Number(target.dataset.removeFile), 1); addFiles([]); }
    if (target.dataset.question) await sendChat(target.dataset.question);
    if (target.dataset.rating) { await api(`/solicitacoes/${target.dataset.id}/avaliacao`, { method: 'POST', body: { rating: Number(target.dataset.rating) } }); document.querySelectorAll('[data-rating]').forEach(el => { el.classList.toggle('selected', el === target); el.setAttribute('aria-pressed', el === target ? 'true' : 'false'); }); toast('Obrigado! Sua avaliação foi registrada.'); }
    switch (target.dataset.action) {
      case 'menu': $('#sidebar').classList.toggle('open'); $('#mobile-backdrop').classList.toggle('open'); break;
      case 'login': if (!state.user && !location.hash.startsWith('#/inicio')) state.afterLogin = location.hash; openLogin(); break;
      case 'profile': openLogin(); break;
      case 'close-login': $('#login-dialog').close(); break;
      case 'logout': await api('/auth/logout', { method: 'POST', body: {} }); state.user = null; state.chat = []; state.requestDraft = null; state.lastDashboard = null; state.lastFilters = {}; $('#login-dialog').close(); if (location.hash === '#/inicio') route(); else location.hash = '#/inicio'; toast('Você saiu da conta.'); break;
      case 'notifications': if (state.user.role === 'servidor') location.hash = '#/revisoes'; else if (state.user.role === 'cidadao') location.hash = '#/solicitacoes'; else toast('Consulte os documentos e fontes na navegação.'); break;
      case 'refresh': if (state.services.length) route(); else boot(); break;
      case 'previous-page': state.page = Math.max(1, state.page - 1); filterRequests(); break;
      case 'next-page': state.page += 1; filterRequests(); break;
      case 'clear-dashboard': await dashboard(routeVersion, {}); break;
      case 'generate-report': target.disabled = true; try { const report = await api('/relatorios', { method: 'POST', body: { filters: state.lastFilters } }); location.hash = `#/relatorio/${report.id}`; toast('Minuta gerada. Confira os indicadores e registre a revisão.'); } finally { target.disabled = false; } break;
      case 'export-dashboard': { const data = state.lastDashboard; if (!data) break; const rows = [['Serviço', 'Quantidade', 'Participação (%)'], ...data.categories.map(r => [r.label, r.count, r.rate ?? ''])]; download('\uFEFF' + rows.map(row => row.map(c => '"' + String(c).replaceAll('"', '""') + '"').join(';')).join('\r\n'), 'atendimentos-por-servico.csv', 'text/csv;charset=utf-8'); toast('Dados do recorte exportados.'); break; }
      case 'download-report': if (state.currentReport?.status === 'aprovado') download(`${state.currentReport.title}\nVersão ${state.currentReport.version}\n\n${state.currentReport.text}\n\nDemonstração acadêmica com dados fictícios.`, 'relatorio-aprovado.txt', 'text/plain;charset=utf-8'); break;
      case 'finalize-request': await api(`/solicitacoes/${state.current.id}/envio`, { method: 'POST', body: {} }); route(); toast('Envio concluído.'); break;
      case 'reapply-request-example': applyRequestExample($('#request-example').value); break;
      case 'clear-request-form':
        if (state.submission?.record) { toast('Este pedido já foi salvo. Conclua o envio ou abra uma nova solicitação.', true); break; }
        resetRequestForm($('#service-select').value); toast('Formulário limpo.'); break;
    }
  } catch (error) { toast(error.message, true); }
});

document.addEventListener('change', event => {
  if (event.target.id === 'request-example') applyRequestExample(event.target.value);
  if (event.target.id === 'service-select') { if (state.submission?.record) { toast('Este pedido já foi salvo. Conclua o envio ou consulte seu protocolo.', true); event.target.value = state.submission.record.service_id; return; } updateService(event.target.value); $('#request-example').value = ''; $('#request-example').dataset.appliedExample = ''; $('[data-action="reapply-request-example"]').disabled = true; $('#request-example-hint').textContent = 'Escolha outro exemplo para preencher este pedido ou informe os dados manualmente.'; }
  if (event.target.id === 'beneficiary') { const other = event.target.value === 'other'; $('#student-fields').classList.toggle('hidden', !other); $('#student-name').required = other; $('#relationship').required = other; }
  if (event.target.id === 'request-files') { addFiles(event.target.files); event.target.value = ''; }
  if (event.target.matches('#request-service, #request-status')) { state.page = 1; filterRequests(); }
});
document.addEventListener('input', event => {
  if (event.target.id === 'service-search') filterCatalogue();
  if (event.target.id === 'request-search') { state.page = 1; filterRequests(); }
  if (event.target.getAttribute('aria-invalid')) event.target.removeAttribute('aria-invalid');
});
document.addEventListener('dragover', event => { if (event.target.closest('#dropzone')) event.preventDefault(); });
document.addEventListener('drop', event => { if (event.target.closest('#dropzone')) { event.preventDefault(); addFiles(event.dataTransfer.files); } });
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
    if (form.id === 'chat-form') return await sendChat(form.elements.message.value);
    if (form.id === 'dashboard-filters') return await dashboard(routeVersion, Object.fromEntries(new FormData(form)));
    if (form.id === 'school-filters') { const result = await api(`/escolas?${new URLSearchParams(new FormData(form))}`); if ($('#school-results')) schoolResults(result.items); return; }
    if (submit) submit.disabled = true;
    const values = Object.fromEntries(new FormData(form));
    if (form.id === 'complement-form') {
      const original = await api(`/solicitacoes/${form.dataset.id}`);
      const pending = state.files.filter(f => !original.attachments.some(a => a.name === f.name && a.size === f.size));
      if (pending.length) { const files = new FormData(); pending.forEach(f => files.append('files', f)); await api(`/solicitacoes/${form.dataset.id}/anexos`, { method: 'POST', body: files }); }
      await api(`/solicitacoes/${form.dataset.id}/complementacoes`, { method: 'POST', body: { text: values.text } }); toast('Informações recebidas. Seu pedido voltou para análise.'); route();
    }
    if (form.id === 'review-form') {
      if (!submit?.value) throw new Error('Escolha uma das ações de revisão.');
      await api(`/solicitacoes/${form.dataset.id}/revisoes`, { method: 'POST', body: { ...values, decision: submit.value, version: Number(form.dataset.version) } });
      toast(submit.value === 'aprovar' ? 'Resposta aprovada e disponibilizada ao cidadão.' : 'Decisão registrada.'); route();
    }
    if (form.id === 'reopen-form') { await api(`/solicitacoes/${form.dataset.id}/correcoes`, { method: 'POST', body: { reason: values.reason, version: Number(form.dataset.version) } }); toast('Nova revisão aberta.'); route(); }
    if (form.id === 'report-review-form') {
      if (!submit?.value) throw new Error('Escolha uma das ações de revisão.');
      await api(`/relatorios/${form.dataset.id}/revisoes`, { method: 'POST', body: { ...values, decision: submit.value, version: Number(form.dataset.version) } }); toast('Decisão gerencial registrada.'); route();
    }
  } catch (error) {
    const errors = { 'complement-form': '#complement-error', 'review-form': '#review-error', 'report-review-form': '#report-error' };
    if (errors[form.id] && $(errors[form.id])) $(errors[form.id]).textContent = error.message; else toast(error.message, true);
  } finally { if (submit?.isConnected) submit.disabled = false; }
});

window.addEventListener('hashchange', route);
async function boot() {
  try {
    const [meta, catalogue] = await Promise.all([api('/meta'), api('/servicos')]);
    state.meta = meta; state.services = catalogue.items;
    try { state.user = (await api('/auth/me')).user; } catch (error) { if (error.status !== 401) throw error; }
    await route();
  } catch (error) { $('#main').innerHTML = heading('Vamos reconectar o portal.', error.message) + '<button class="btn" data-action="refresh">Tentar novamente</button>'; }
}
boot();
