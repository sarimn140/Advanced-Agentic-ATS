/* Advanced Agentic ATS - recruiter workspace. Vanilla JS, no build step, no CDN:
   it works offline. All data is inserted with textContent (never innerHTML). */
(() => {
'use strict';

/* ------------------------------------------------------------------ helpers */
const h = (tag, props = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  const add = (kid) => {
    if (kid == null || kid === false) return;
    if (Array.isArray(kid)) return kid.forEach(add);
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  };
  kids.forEach(add);
  return el;
};
const svgNS = 'http://www.w3.org/2000/svg';
const ICONS = {
  home: 'M3 11l9-8 9 8M5 10v10h14V10M10 20v-6h4v6',
  brief: 'M3 8h18v12H3zM8 8V5h8v3M3 13h18',
  users: 'M16 20v-2a4 4 0 00-4-4H7a4 4 0 00-4 4v2M9.5 10a3.5 3.5 0 100-7 3.5 3.5 0 000 7M21 20v-2a4 4 0 00-3-3.9M16 3.1a3.5 3.5 0 010 6.8',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
  chip: 'M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3M7 6h10v12H7zM10 10h4v4h-4z',
  chart: 'M4 20V10M10 20V4M16 20v-8M22 20H2',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  out: 'M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9',
  up: 'M12 16V4M7 9l5-5 5 5M4 20h16',
  search: 'M11 19a8 8 0 100-16 8 8 0 000 16zM21 21l-4.3-4.3',
  plus: 'M12 5v14M5 12h14',
  play: 'M6 4l14 8-14 8z',
  check: 'M5 12l5 5L20 7',
  x: 'M6 6l12 12M18 6L6 18',
  doc: 'M14 3H6a2 2 0 00-2 2v14a2 2 0 002 2h12a2 2 0 002-2V9zM14 3v6h6M8 13h8M8 17h8',
  bolt: 'M13 2L4 14h7l-1 8 9-12h-7z',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6',
  scale: 'M12 3v18M5 7h14M5 7l-3 7a4 4 0 006 0zM19 7l-3 7a4 4 0 006 0z',
  user: 'M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2M12 11a4 4 0 100-8 4 4 0 000 8',
  trash: 'M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14',
  empty: 'M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10',
};
const icon = (name) => {
  const s = document.createElementNS(svgNS, 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('fill', 'none'); s.setAttribute('stroke', 'currentColor');
  s.setAttribute('stroke-width', '1.9'); s.setAttribute('stroke-linecap', 'round'); s.setAttribute('stroke-linejoin', 'round');
  s.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS(svgNS, 'path'); p.setAttribute('d', ICONS[name] || ICONS.doc); s.append(p);
  return s;
};
const $ = (sel, root = document) => root.querySelector(sel);
const pct = (v, d = 0) => (v == null ? '—' : `${(v * 100).toFixed(d)}%`);
const fmtDate = (s) => { if (!s) return '—'; const d = new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : s + 'Z'); return isNaN(d) ? s : d.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }); };
const titleCase = (s) => String(s || '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
const scoreTone = (v) => (v == null ? '' : v >= 0.7 ? 'ok' : v >= 0.45 ? 'warn' : 'bad');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const toast = (msg, kind = '') => {
  const t = h('div', { class: `toast ${kind}`, role: 'status' }, msg);
  $('#toasts').append(t);
  setTimeout(() => t.remove(), 4800);
};

/* -------------------------------------------------------------------- state */
const S = {
  token: sessionStorage.getItem('ats_token') || '',
  user: JSON.parse(sessionStorage.getItem('ats_user') || 'null'),
  jobs: [],
  rank: { jobId: null, mode: 'hybrid', rerank: true, run: null, runs: [], sel: 0, filter: '' },
};
const isAdmin = () => S.user && S.user.role === 'admin';

async function api(path, { method = 'GET', json, form, signal } = {}) {
  const headers = {};
  if (S.token) headers.Authorization = `Bearer ${S.token}`;
  let body;
  if (json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(json); }
  if (form) body = form;
  let res;
  try { res = await fetch(path, { method, headers, body, signal }); }
  catch { throw new Error('Cannot reach the API. Is the server running?'); }
  if (res.status === 401 && S.token) { signOut('Your session expired. Please sign in again.'); throw new Error('Session expired.'); }
  const text = await res.text();
  let data = null; try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) {
    let detail = data && data.detail !== undefined ? data.detail : res.statusText;
    if (Array.isArray(detail)) detail = detail.map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ');
    const err = new Error(typeof detail === 'string' ? detail : JSON.stringify(detail)); err.status = res.status; throw err;
  }
  return data;
}

function signOut(message) {
  S.token = ''; S.user = null; sessionStorage.clear();
  if (message) sessionStorage.setItem('ats_flash', message);
  location.hash = '';
  boot();
}

/* ------------------------------------------------------------------- pieces */
const badge = (text, tone = '') => h('span', { class: `badge ${tone}` }, text);
const spinner = () => h('span', { class: 'spin', 'aria-hidden': 'true' });
const bar = (v, tone) => h('div', { class: `bar ${tone ?? scoreTone(v)}`, role: 'img', 'aria-label': pct(v) }, h('i', { style: `width:${Math.max(0, Math.min(1, v || 0)) * 100}%` }));
const ring = (v, size = 56) => {
  const r = size / 2 - 5, c = 2 * Math.PI * r, tone = { ok: '#0f9d6b', warn: '#e0a526', bad: '#d1344b', '': '#94a3b8' }[scoreTone(v)];
  const s = document.createElementNS(svgNS, 'svg'); s.setAttribute('width', size); s.setAttribute('height', size);
  s.innerHTML = `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="#e8ebf3" stroke-width="5"/><circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${tone}" stroke-width="5" stroke-linecap="round" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - (v || 0))}"/>`;
  return h('div', { class: 'ring', style: `width:${size}px;height:${size}px`, role: 'img', 'aria-label': `Score ${pct(v)}` }, s, h('div', { class: 'v' }, v == null ? '—' : Math.round(v * 100)));
};
const empty = (ic, title, text, ...actions) => h('div', { class: 'empty' }, icon(ic), h('h3', {}, title), h('p', {}, text), actions);
const banner = (kind, title, text) => h('div', { class: `banner ${kind}`, role: kind === 'bad' ? 'alert' : 'status' }, h('div', {}, h('b', {}, title), text));
const skeletons = (n = 4) => h('div', { class: 'card pad' }, Array.from({ length: n }, () => h('div', { class: 'skeleton', style: 'height:18px;margin:14px 0' })));
const decisionBadge = (d) => ({ pending: badge('Awaiting review', ''), needs_review: badge('Needs review', 'warn'), shortlisted: badge('Shortlisted', 'info'), approved: badge('Approved', 'ok'), rejected: badge('Rejected', 'bad'), offer: badge('Offer', 'brand') }[d] || badge(titleCase(d)));
const skillChips = (list, miss) => (list || []).map((s) => h('span', { class: `chip ${miss ? 'miss' : ''}` }, miss ? `missing: ${s}` : s));

function trapFocus(container, onEsc) {
  const handler = (e) => {
    if (e.key === 'Escape') { e.preventDefault(); onEsc(); }
    if (e.key !== 'Tab') return;
    const f = [...container.querySelectorAll('button,[href],input,select,textarea,[tabindex]:not([tabindex="-1"])')].filter((x) => !x.disabled && x.offsetParent !== null);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  container.addEventListener('keydown', handler);
}

function openOverlay(kind, labelId, build) {
  const opener = document.activeElement;
  const scrim = h('div', { class: 'scrim' });
  const box = h('div', { class: kind, role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': labelId });
  const close = () => { scrim.remove(); box.remove(); if (opener && opener.focus) opener.focus(); };
  scrim.addEventListener('click', close);
  build(box, close);
  document.body.append(scrim, box);
  trapFocus(box, close);
  (box.querySelector('[data-autofocus]') || box.querySelector('button, input, textarea, select'))?.focus();
  return close;
}
const openDrawer = (labelId, build) => openOverlay('drawer', labelId, build);
const openModal = (labelId, build) => openOverlay('modal', labelId, build);

function confirmDialog({ title, body, confirmText, danger }) {
  return new Promise((resolve) => {
    let closer;
    closer = openModal('cf-title', (box, close) => {
      box.append(
        h('div', { class: 'mh' }, h('h3', { id: 'cf-title' }, title)),
        h('div', { class: 'mb' }, body),
        h('div', { class: 'mf' },
          h('button', { class: 'btn ghost', onclick: () => { close(); resolve(false); }, 'data-autofocus': '' }, 'Cancel'),
          h('button', { class: `btn ${danger ? 'solid-danger' : 'primary'}`, onclick: () => { close(); resolve(true); } }, confirmText)),
      );
    });
  });
}

/* --------------------------------------------------------------- login view */
function renderLogin() {
  const app = $('#app'); app.replaceChildren();
  const flash = sessionStorage.getItem('ats_flash'); sessionStorage.removeItem('ats_flash');
  const err = h('div', { 'aria-live': 'polite' });
  if (flash) err.append(banner('info', 'Signed out', flash));
  const email = h('input', { type: 'email', id: 'em', autocomplete: 'username', required: true, placeholder: 'you@company.com' });
  const pass = h('input', { type: 'password', id: 'pw', autocomplete: 'current-password', required: true, placeholder: '••••••••••••' });
  const btn = h('button', { class: 'btn primary block', type: 'submit' }, 'Sign in');
  const demo = (label, e) => h('button', { class: 'btn ghost sm', type: 'button', onclick: () => { email.value = e; pass.value = 'DemoPassw0rd!2026'; pass.focus(); } }, label);
  const form = h('form', { onsubmit: async (ev) => {
    ev.preventDefault(); err.replaceChildren(); btn.disabled = true; btn.replaceChildren(spinner(), 'Signing in…');
    try {
      const body = new URLSearchParams({ username: email.value.trim(), password: pass.value });
      const res = await fetch('/api/v1/auth/token', { method: 'POST', body });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Sign-in failed.');
      S.token = data.access_token;
      S.user = await api('/api/v1/auth/me');
      sessionStorage.setItem('ats_token', S.token); sessionStorage.setItem('ats_user', JSON.stringify(S.user));
      location.hash = '#/overview'; boot();
    } catch (e) {
      err.replaceChildren(banner('bad', 'Could not sign in', e.message === 'Failed to fetch' ? 'Cannot reach the API.' : e.message));
      btn.disabled = false; btn.replaceChildren('Sign in');
    }
  } },
    h('div', { class: 'field' }, h('label', { for: 'em' }, 'Email'), email),
    h('div', { class: 'field' }, h('label', { for: 'pw' }, 'Password'), pass),
    err, btn);
  app.append(h('div', { class: 'login' },
    h('section', { class: 'login-art', 'aria-label': 'About' },
      h('div', { class: 'brand' }, h('span', { class: 'logo' }, icon('bolt')), 'Advanced Agentic ATS'),
      h('div', {}, h('h1', {}, 'Shortlists a recruiter can defend.'),
        h('p', { class: 'lead' }, 'Retrieve broadly, rank carefully, explain every score with evidence, and keep a person in charge of every consequential decision.'),
        h('div', { class: 'steps' },
          [['1', 'Hybrid retrieval', 'BM25 and dense vectors, fused with reciprocal rank fusion.'],
           ['2', 'Rerank and score', 'A second-stage model plus a transparent weighted rubric.'],
           ['3', 'Evidence, not decoration', 'Every claim links to a resume span and names its model ids.'],
           ['4', 'Human in the loop', 'Rejection and offers need a signed rationale. Nothing adverse is automatic.']]
            .map(([n, t, d]) => h('div', { class: 'step' }, h('span', { class: 'n' }, n), h('div', {}, h('b', {}, t), h('span', {}, d)))))),
      h('div', { class: 'login-foot' }, 'Decision support only. Not an automated hiring system.')),
    h('main', { class: 'login-form', id: 'main' }, h('div', { class: 'login-card' },
      h('h2', {}, 'Welcome back'), h('p', { class: 'sub' }, 'Sign in to your recruiter workspace.'), form,
      h('div', { class: 'demo' }, h('small', {}, 'Demo accounts (after running the seed command):'),
        demo('Recruiter', 'recruiter@ats.demo'), demo('Admin', 'admin@ats.demo'))))));
  email.focus();
}

/* -------------------------------------------------------------------- shell */
const NAV = [
  ['Workspace', [['overview', 'Overview', 'home'], ['jobs', 'Roles', 'brief'], ['candidates', 'Candidates', 'users'], ['shortlist', 'Shortlist', 'list']]],
  ['Trust', [['models', 'Model registry', 'chip'], ['evaluation', 'Evaluation', 'chart'], ['audit', 'Audit and privacy', 'shield']]],
];
let headerEls = {};
function renderShell() {
  const app = $('#app'); app.replaceChildren();
  const route = currentRoute();
  const nav = h('nav', { class: 'nav', 'aria-label': 'Main' }, NAV.map(([group, items]) => [
    h('div', { class: 'group' }, group),
    items.map(([id, label, ic]) => h('a', { href: `#/${id}`, 'aria-current': id === route ? 'page' : null }, icon(ic), h('span', {}, label))),
  ]));
  const initials = (S.user.full_name || S.user.email || '?').split(/\s+/).map((p) => p[0]).slice(0, 2).join('').toUpperCase();
  const side = h('aside', { class: 'side' },
    h('div', { class: 'brand' }, h('span', { class: 'logo' }, icon('bolt')), 'Agentic ATS'), nav,
    h('div', { class: 'me' }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, initials),
      h('div', { class: 'who' }, h('b', {}, S.user.full_name || S.user.email), h('span', {}, S.user.role)),
      h('button', { 'aria-label': 'Sign out', title: 'Sign out', onclick: () => signOut('You have been signed out.') }, icon('out'))));
  headerEls = { title: h('h1', { id: 'page-title' }), crumb: h('div', { class: 'crumb' }), actions: h('div', { class: 'actions' }), content: h('div', { class: 'content' }) };
  app.append(h('div', { class: 'shell' }, side,
    h('main', { class: 'main', id: 'main', tabindex: '-1' },
      h('div', { class: 'top' }, h('div', {}, headerEls.title, headerEls.crumb), headerEls.actions), headerEls.content)));
}
function setHeader(title, crumb, ...actions) {
  headerEls.title.textContent = title; headerEls.crumb.textContent = crumb || ''; headerEls.actions.replaceChildren(...actions);
  document.title = `${title} · Advanced Agentic ATS`;
}
const currentRoute = () => (location.hash.replace(/^#\//, '').split('?')[0] || 'overview');

const SCREENS = {};
let routeToken = 0;
async function route() {
  if (!S.token) return renderLogin();
  if (!$('.shell')) renderShell();
  const id = SCREENS[currentRoute()] ? currentRoute() : 'overview';
  document.querySelectorAll('.nav a').forEach((a) => a.toggleAttribute('aria-current', a.getAttribute('href') === `#/${id}`));
  document.querySelectorAll('.nav a[aria-current]').forEach((a) => a.setAttribute('aria-current', 'page'));
  const token = ++routeToken;
  headerEls.content.replaceChildren(skeletons());
  try { await SCREENS[id](token); }
  catch (e) { if (token === routeToken) headerEls.content.replaceChildren(banner('bad', 'Something went wrong', e.message)); }
}
const stale = (t) => t !== routeToken;
const mount = (t, ...nodes) => { if (!stale(t)) headerEls.content.replaceChildren(...nodes.filter((n) => n != null && n !== false)); };

/* ----------------------------------------------------------------- overview */
SCREENS.overview = async (t) => {
  setHeader('Overview', `Good to see you, ${(S.user.full_name || '').split(' ')[0] || 'recruiter'}. Here is where things stand.`,
    h('a', { class: 'btn primary', href: '#/shortlist' }, icon('play'), 'Rank candidates'));
  const st = await api('/api/v1/stats');
  const pend = st.decisions.pending || 0;
  const kpi = (lab, val, ic) => h('div', { class: 'card kpi' }, h('div', { class: 'lab' }, h('span', { class: 'ico' }, icon(ic)), lab), h('div', { class: 'val' }, val));
  const steps = [['Planner', 'Plans the run', 'list'], ['JD Extractor', 'Structures the role', 'doc'], ['Retriever', 'BM25 + dense + RRF', 'search'],
    ['Ranker', 'Rerank + rubric', 'scale'], ['Critic', 'Checks must-haves', 'eye'], ['Compliance', 'Flags sensitive use', 'shield'], ['Recruiter', 'Signs the decision', 'user']];
  const pipe = h('div', { class: 'card' },
    h('div', { class: 'head' }, h('h3', {}, 'How a shortlist is made'), badge('Explicit state machine · max 6 steps', 'brand')),
    h('div', { class: 'pipe' }, steps.map(([n, d, ic], i) => h('div', { class: `pstep ${i === 6 ? 'human' : ''}` }, h('div', { class: 'dot' }, icon(ic)), h('b', {}, n), h('span', {}, d)))));
  const runs = h('div', { class: 'card' }, h('div', { class: 'head' }, h('h3', {}, 'Recent ranking runs')),
    st.recent_runs.length
      ? h('div', {}, st.recent_runs.map((r) => h('a', { href: '#/shortlist', onclick: () => { S.rank.jobId = r.job_id; S.rank.openRun = r.run_id; }, class: 'cand', style: 'grid-template-columns:1fr auto auto;text-decoration:none;color:inherit' },
        h('div', {}, h('div', { class: 'name' }, r.job_title), h('div', { class: 'muted' }, `Run #${r.run_id} · ${fmtDate(r.started_at)}`)),
        badge(r.status, r.status === 'completed' ? 'ok' : r.status === 'failed' ? 'bad' : 'info'), h('span', { class: 'muted' }, 'Open →'))))
      : empty('list', 'No ranking runs yet', 'Pick a role and run your first shortlist to see it here.', h('a', { class: 'btn primary', href: '#/shortlist' }, 'Start a ranking')));
  const todo = h('div', { class: 'card pad' }, h('h3', { style: 'margin-bottom:12px' }, 'Needs a person'),
    h('div', { style: 'font-size:34px;font-weight:750' }, pend), h('div', { class: 'muted', style: 'margin-bottom:14px' }, 'candidates awaiting a recruiter decision'),
    ['needs_review', 'shortlisted', 'approved', 'rejected', 'offer'].map((k) => h('div', { style: 'display:flex;justify-content:space-between;padding:7px 0;border-top:1px solid var(--line-2)' }, decisionBadge(k), h('b', {}, st.decisions[k] || 0))));
  const note = (st.jobs === 0 || st.resumes === 0)
    ? banner('info', 'Starting from empty?', h('span', {}, 'Load the offline demo (12 roles, 64 fictional resumes) with ', h('span', { class: 'mono' }, 'python -m backend.app.seed'), ', then refresh.')) : null;
  mount(t, note, h('div', { class: 'grid kpis' }, kpi('Open roles', st.jobs, 'brief'), kpi('Candidates parsed', `${st.resumes_parsed}`, 'users'), kpi('Ranking runs', st.runs, 'list'), kpi('Registered models', st.models, 'chip')),
    pipe, h('div', { class: 'grid two', style: 'margin-top:16px' }, runs, todo));
};

/* --------------------------------------------------------------------- jobs */
async function loadJobs() { S.jobs = await api('/api/v1/jobs'); return S.jobs; }
SCREENS.jobs = async (t) => {
  const newBtn = h('button', { class: 'btn primary', onclick: () => jobDrawer() }, icon('plus'), 'New role');
  setHeader('Roles', 'Job descriptions the agents extract requirements from. You can always override the extraction.', newBtn);
  const render = async () => {
    await loadJobs();
    if (!S.jobs.length) return mount(t, h('div', { class: 'card' }, empty('brief', 'No roles yet', 'Paste a job description and the extractor will propose required skills, experience and education for you to confirm.', h('button', { class: 'btn primary', onclick: () => jobDrawer() }, 'Create your first role'))));
    mount(t, h('div', { class: 'card' }, h('div', { class: 'table-wrap' }, h('table', {},
      h('thead', {}, h('tr', {}, ['Role', 'Required skills', 'Experience', 'Status', ''].map((c) => h('th', {}, c)))),
      h('tbody', {}, S.jobs.map((j) => h('tr', {},
        h('td', {}, h('div', { class: 'name' }, j.title), h('div', { class: 'muted' }, `#${j.id} · ${fmtDate(j.created_at)}`)),
        h('td', { style: 'max-width:340px' }, skillChips(j.required_skills), j.required_skills.length ? null : h('span', { class: 'muted' }, 'none: edit before ranking')),
        h('td', {}, j.min_experience_years != null ? `${j.min_experience_years}+ yrs` : h('span', { class: 'muted' }, '—')),
        h('td', {}, badge(j.status, j.status === 'open' ? 'ok' : '')),
        h('td', { style: 'text-align:right;white-space:nowrap' },
          h('button', { class: 'btn ghost sm', onclick: () => jobDrawer(j) }, 'Edit skills'), ' ',
          h('a', { class: 'btn primary sm', href: '#/shortlist', onclick: () => { S.rank.jobId = j.id; } }, 'Rank'))))))))); 
  };
  const jobDrawer = (job) => openDrawer('jd-title', (box, close) => {
    const title = h('input', { type: 'text', id: 'jt', value: job ? job.title : '', disabled: !!job, placeholder: 'Optional: extracted from the description if blank' });
    const desc = h('textarea', { id: 'jdsc', disabled: !!job, minlength: 30, style: 'min-height:170px', placeholder: 'Paste the full job description (30+ characters)…' }, job ? job.description : '');
    const req = h('input', { type: 'text', id: 'jr', value: job ? job.required_skills.join(', ') : '', placeholder: 'Python, FastAPI, SQL' });
    const pref = h('input', { type: 'text', id: 'jp', placeholder: 'Docker, REST API', disabled: !!job });
    const err = h('div', { 'aria-live': 'polite' }); const save = h('button', { class: 'btn primary', type: 'submit' }, job ? 'Save skills' : 'Create role');
    const split = (v) => v.split(',').map((x) => x.trim()).filter(Boolean);
    box.append(
      h('header', {}, h('div', { class: 'dtop' }, h('h2', { id: 'jd-title' }, job ? `Edit required skills · ${job.title}` : 'New role'), h('button', { class: 'close', 'aria-label': 'Close', onclick: close }, '✕'))),
      h('form', { class: 'body', onsubmit: async (e) => {
        e.preventDefault(); err.replaceChildren(); save.disabled = true;
        try {
          if (job) await api(`/api/v1/jobs/${job.id}/requirements`, { method: 'PATCH', json: { required_skills: split(req.value) } });
          else {
            const p = { description: desc.value }; if (title.value.trim()) p.title = title.value.trim();
            if (split(req.value).length) p.required_skills = split(req.value); if (split(pref.value).length) p.preferred_skills = split(pref.value);
            await api('/api/v1/jobs', { method: 'POST', json: p });
          }
          toast(job ? 'Required skills saved' : 'Role created', 'ok'); close(); await render();
        } catch (ex) { err.replaceChildren(banner('bad', 'Could not save', ex.message)); save.disabled = false; }
      } },
        job ? banner('info', 'Why only skills?', 'Edits are audited. Changing a description would change the role itself, so create a new role instead.') : null,
        h('div', { class: 'field' }, h('label', { for: 'jt' }, 'Title'), title),
        h('div', { class: 'field' }, h('label', { for: 'jdsc' }, 'Job description'), desc),
        h('div', { class: 'field' }, h('label', { for: 'jr' }, 'Required skills'), req, h('span', { class: 'hint' }, 'Comma separated. Leave blank on a new role to extract from the text.')),
        job ? null : h('div', { class: 'field' }, h('label', { for: 'jp' }, 'Preferred skills'), pref),
        err, h('div', { style: 'display:flex;gap:10px;justify-content:flex-end' }, h('button', { class: 'btn ghost', type: 'button', onclick: close }, 'Cancel'), save)));
  });
  await render();
};

/* --------------------------------------------------------------- candidates */
SCREENS.candidates = async (t) => {
  const search = h('input', { type: 'text', placeholder: 'Search name or file…', 'aria-label': 'Search candidates', style: 'width:260px' });
  setHeader('Candidates', 'Parsed resumes with page-level provenance. Contact details and full text are never listed here.', search);
  const zone = h('div', { class: 'card pad', style: 'margin-bottom:16px' });
  const listHost = h('div', { class: 'card' });
  const queue = h('div', { class: 'queue', 'aria-live': 'polite' });
  const picker = h('input', { type: 'file', accept: '.pdf,.docx', multiple: true, class: 'sr', id: 'filepick' });
  const drop = h('label', { class: 'drop', for: 'filepick', tabindex: '0', onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); picker.click(); } } },
    icon('up'), h('b', {}, 'Drop PDF or DOCX resumes here, or click to browse'), h('span', { class: 'hint' }, '10 MB per file. Scanned pages are read with OCR when Tesseract is installed.'));
  let items = [];
  const draw = () => {
    const q = search.value.trim().toLowerCase();
    const rows = items.filter((r) => !q || `${r.candidate_name || ''} ${r.file_name}`.toLowerCase().includes(q));
    listHost.replaceChildren(h('div', { class: 'head' }, h('h3', {}, `${rows.length} candidate${rows.length === 1 ? '' : 's'}`)),
      !items.length ? empty('users', 'No resumes yet', 'Upload resumes above, or run the seed command to load 64 fictional demo candidates.')
        : !rows.length ? empty('search', 'No matches', 'Try a different name or file name.')
        : h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['Candidate', 'File', 'Parse', 'Confidence', 'Received', ''].map((c) => h('th', {}, c)))),
          h('tbody', {}, rows.map((r) => h('tr', {},
            h('td', {}, h('div', { class: 'name' }, r.candidate_name || 'Unidentified'), h('div', { class: 'muted' }, `#${r.id}`)),
            h('td', {}, h('span', { class: 'mono' }, r.file_name), ' ', badge(r.file_type.toUpperCase())),
            h('td', {}, badge(r.parsing_status, r.parsing_status === 'completed' ? 'ok' : 'bad')),
            h('td', { style: 'min-width:130px' }, h('div', { style: 'display:grid;grid-template-columns:1fr 40px;gap:8px;align-items:center' }, bar(r.confidence), h('b', { class: 'num' }, pct(r.confidence)))),
            h('td', {}, fmtDate(r.created_at)),
            h('td', { style: 'text-align:right;white-space:nowrap' }, h('button', { class: 'btn ghost sm', onclick: () => resumeDrawer(r) }, 'Provenance'),
              isAdmin() ? [' ', h('button', { class: 'btn danger sm', 'aria-label': `Erase ${r.candidate_name || r.file_name}`, onclick: () => erase(r) }, icon('trash'))] : null)))))));
  };
  const reload = async () => { items = await api('/api/v1/resumes?limit=500'); draw(); };
  const erase = async (r) => {
    const ok = await confirmDialog({ title: 'Permanently erase this candidate?', danger: true, confirmText: 'Erase permanently',
      body: h('div', {}, h('p', {}, `${r.candidate_name || r.file_name} and everything derived from the resume will be deleted: file, sections, embeddings, ranking results and decisions.`), h('p', { class: 'muted' }, 'An audit event is kept without personal content. This cannot be undone.')) });
    if (!ok) return;
    try { const d = await api(`/api/v1/resumes/${r.id}`, { method: 'DELETE' }); toast(`Erased. File: ${d.source_file_status}. Audit #${d.audit_log_id}`, 'ok'); await reload(); }
    catch (e) { toast(e.message, 'bad'); }
  };
  const resumeDrawer = async (r) => {
    openDrawer('rd-title', (box, close) => {
      const body = h('div', { class: 'body' }, skeletons(3));
      box.append(h('header', {}, h('div', { class: 'dtop' }, h('div', {}, h('h2', { id: 'rd-title' }, r.candidate_name || 'Unidentified'), h('div', { class: 'muted mono' }, r.file_name)), h('button', { class: 'close', 'aria-label': 'Close', onclick: close }, '✕'))), body);
      api(`/api/v1/resumes/${r.id}`).then((d) => body.replaceChildren(
        banner('info', 'Provenance', 'Every extracted passage keeps its page, extraction method and confidence, so any claim can be traced back to the page it came from.'),
        d.sections.length ? d.sections.map((s) => h('div', { class: 'ev' }, h('div', { class: 'evh' }, badge(`Page ${s.page_number ?? '?'}`, 'brand'), badge(s.source_method, s.source_method === 'ocr' ? 'warn' : 'ok'), h('span', { class: 'muted' }, `confidence ${pct(s.confidence)}`)), h('pre', { style: 'white-space:pre-wrap;margin:0;font:13px/1.55 var(--mono)' }, s.content)))
          : empty('doc', 'No parsed sections', 'This resume has no stored page content.'))).catch((e) => body.replaceChildren(banner('bad', 'Could not load', e.message)));
    });
  };
  const upload = async (files) => {
    for (const f of files) {
      const row = h('div', { class: 'qitem' }, h('span', { class: 'nm' }, f.name), spinner(), badge('Parsing…', 'info')); queue.append(row);
      try {
        const fd = new FormData(); fd.append('file', f);
        const d = await api('/api/v1/resumes/upload', { method: 'POST', form: fd });
        row.replaceChildren(h('span', { class: 'nm' }, f.name), badge(`Parsed · confidence ${pct(d.resume.confidence)}`, 'ok'));
      } catch (e) { row.replaceChildren(h('span', { class: 'nm' }, f.name), badge(e.message, 'bad')); }
    }
    await reload();
  };
  picker.addEventListener('change', () => { upload([...picker.files]); picker.value = ''; });
  ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', (e) => upload([...e.dataTransfer.files]));
  zone.append(picker, drop, queue);
  search.addEventListener('input', draw);
  items = await api('/api/v1/resumes?limit=500');
  mount(t, zone, listHost); draw();
};

/* ---------------------------------------------------------------- shortlist */
const CRIT = [['required_skills', 'Required skills', '#4f46e5'], ['semantic_relevance', 'Semantic relevance', '#0ea5a4'], ['experience_relevance', 'Experience', '#e0a526'], ['education', 'Education', '#8b5cf6'], ['preferred_skills', 'Preferred skills', '#d1344b']];
const MODEL_ROLES = { bm25: 'Lexical retrieval', dense_embedding: 'Dense embedding', cross_encoder: 'Reranker', rrf: 'Fusion', rubric: 'Rubric scorer', skill_normaliser: 'Skill normaliser' };

async function showCard(id) {
  let card; try { card = await api(`/api/v1/models/registry/${encodeURI(id)}/card`); } catch (e) { return toast(e.message, 'bad'); }
  openModal('mc-title', (box, close) => box.append(
    h('div', { class: 'mh' }, h('div', {}, h('h3', { id: 'mc-title', class: 'mono', style: 'font-size:16px' }, card.id), h('div', { class: 'muted' }, `${titleCase(card.task)} · v${card.version} · ${card.licence}`)), h('button', { class: 'btn ghost sm', onclick: close, 'data-autofocus': '' }, 'Close')),
    h('div', { class: 'mb' }, h('dl', { class: 'kv' },
      [['Status', card.status], ['Role', titleCase(card.role)], ['p95 latency', `${card.p95_latency_ms} ms (${card.latency_source}${card.latency_samples ? `, n=${card.latency_samples}` : ''})`], ['Cost / 1k tokens', `$${card.cost_per_1k_tokens}`],
        card.dimensions ? ['Dimensions', card.dimensions] : null, card.fallback ? ['Fallback', card.fallback] : null,
        ['Training data', card.card.training_data], ['Evaluation', card.card.evaluation], ['Known limits', card.card.limits], ['Owner', card.card.owner]]
        .filter(Boolean).map(([k, v]) => [h('dt', {}, k), h('dd', {}, String(v))])))));
}

function highlight(text, terms) {
  const clean = [...new Set((terms || []).filter(Boolean))].sort((a, b) => b.length - a.length);
  if (!clean.length) return text;
  const re = new RegExp(`(${clean.map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'ig');
  return text.split(re).map((part, i) => (i % 2 ? h('mark', {}, part) : part));
}

SCREENS.shortlist = async (t) => {
  const R = S.rank;
  const jobs = await loadJobs();
  setHeader('Shortlist', 'Run the agent pipeline, then open any candidate to see exactly why they are where they are.');
  if (!jobs.length) return mount(t, h('div', { class: 'card' }, empty('brief', 'Create a role first', 'Rankings compare candidates against a role. Add one, then come back.', h('a', { class: 'btn primary', href: '#/jobs' }, 'Go to roles'))));
  if (!jobs.some((j) => j.id === R.jobId)) R.jobId = jobs[0].id;

  const jobSel = h('select', { id: 'jobsel', onchange: async () => { R.jobId = +jobSel.value; R.run = null; await loadRuns(); drawResults(); } }, jobs.map((j) => h('option', { value: j.id, selected: j.id === R.jobId }, j.title)));
  const modeSeg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Retrieval mode' }, ['hybrid', 'bm25'].map((m) => h('button', { type: 'button', 'aria-pressed': String(R.mode === m), onclick: () => { R.mode = m; modeSeg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.textContent.toLowerCase().startsWith(R.mode)))); }}, m === 'hybrid' ? 'Hybrid' : 'BM25 only')));
  const rerankIn = h('input', { type: 'checkbox', checked: R.rerank, onchange: () => { R.rerank = rerankIn.checked; } });
  const runSel = h('select', { id: 'runsel', 'aria-label': 'Previous runs', onchange: async () => { if (runSel.value) await openRun(+runSel.value); } });
  const runBtn = h('button', { class: 'btn primary', onclick: () => start() }, icon('play'), 'Run ranking');
  const status = h('div', { 'aria-live': 'polite' });
  const results = h('div', { class: 'card' });
  const filter = h('input', { type: 'text', placeholder: 'Filter by name…', 'aria-label': 'Filter candidates', style: 'width:220px', oninput: () => drawResults() });

  async function loadRuns() {
    R.runs = await api(`/api/v1/jobs/${R.jobId}/rankings`);
    runSel.replaceChildren(h('option', { value: '' }, R.runs.length ? 'Previous runs…' : 'No previous runs'), R.runs.map((r) => h('option', { value: r.run_id }, `Run #${r.run_id} · ${r.status} · ${fmtDate(r.started_at)}`)));
  }
  async function openRun(id) { R.run = await api(`/api/v1/rankings/${id}`); R.sel = 0; drawResults(); }
  async function start() {
    runBtn.disabled = true; runBtn.replaceChildren(spinner(), 'Running…'); status.replaceChildren();
    const began = performance.now();
    try {
      const job = await api(`/api/v1/jobs/${R.jobId}/rankings/async`, { method: 'POST', json: { retrieval_mode: R.mode, rerank: R.mode === 'hybrid' ? R.rerank : false, rerank_top_k: 50 } });
      const box = h('div', { class: 'card progress' }, spinner(), h('b', {}, `Run #${job.run_id}`), h('span', { class: 'prog active', id: 'pst' }, 'queued'), h('span', { class: 'muted', id: 'pel' }, '0.0 s'));
      status.replaceChildren(box);
      let st = 'queued';
      while (st === 'queued' || st === 'running') {
        await sleep(450);
        const r = await api(job.status_url); st = r.status; $('#pst') && ($('#pst').textContent = st);
        $('#pel') && ($('#pel').textContent = `${((performance.now() - began) / 1000).toFixed(1)} s`);
        if (st === 'completed' || st === 'failed') { R.run = r; R.sel = 0; }
        if (performance.now() - began > 180000) throw new Error('The run is taking too long. Check the server log.');
      }
      if (st === 'failed') {
        const bad = (R.run.traces || []).find((x) => x.status === 'failed');
        status.replaceChildren(banner('bad', 'The ranking run failed', bad ? `${bad.agent}: ${(bad.output_summary || {}).error || 'see traces'}` : 'No stage trace was recorded.'));
        R.run = null;
      } else { status.replaceChildren(); toast(`Shortlist ready in ${((performance.now() - began) / 1000).toFixed(1)} s`, 'ok'); }
      await loadRuns(); drawResults();
    } catch (e) { status.replaceChildren(banner('bad', 'Could not run ranking', e.message)); }
    finally { runBtn.disabled = false; runBtn.replaceChildren(icon('play'), 'Run ranking'); }
  }
  function visible() {
    const q = filter.value.trim().toLowerCase();
    return (R.run ? R.run.results : []).filter((r) => !q || (r.candidate_name || '').toLowerCase().includes(q));
  }
  function exportCsv() {
    const rows = [['rank', 'candidate', 'score', 'missing_required_skills', 'decision'], ...R.run.results.map((r) => [r.rank, r.candidate_name || `Resume #${r.resume_id}`, r.score, r.missing_required_skills.join('; '), r.human_decision])];
    const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\n');
    const a = h('a', { href: URL.createObjectURL(new Blob([csv], { type: 'text/csv' })), download: `shortlist-run-${R.run.run_id}.csv` }); a.click();
  }
  function drawResults() {
    if (!R.run) return results.replaceChildren(empty('list', 'No shortlist yet', 'Choose a role and run the ranking. Hybrid retrieval and reranking work offline with the built-in models.'));
    const rows = visible();
    const first = (R.run.results[0] || {});
    const used = first.model_versions || {};
    const list = h('div', { role: 'list', onkeydown: (e) => {
      if (!['j', 'k', 'ArrowDown', 'ArrowUp'].includes(e.key)) return;
      const btns = [...list.querySelectorAll('.cand')]; const i = btns.indexOf(document.activeElement); if (i < 0) return;
      e.preventDefault(); btns[Math.max(0, Math.min(btns.length - 1, i + (e.key === 'j' || e.key === 'ArrowDown' ? 1 : -1)))].focus();
    } },
      rows.length ? rows.map((r) => h('button', { class: `cand ${R.sel === r.rank ? 'sel' : ''}`, role: 'listitem', 'aria-label': `Rank ${r.rank}, ${r.candidate_name || 'candidate'}, score ${pct(r.score)}. Open explanation`, onclick: () => { R.sel = r.rank; openExplain(r); } },
        h('span', { class: `rank ${r.rank <= 3 ? 'first' : ''}` }, r.rank), ring(r.score),
        h('div', { style: 'min-width:0' }, h('div', { class: 'name' }, r.candidate_name || `Resume #${r.resume_id}`),
          h('div', { style: 'margin-top:4px' }, skillChips(r.missing_required_skills, true), r.missing_required_skills.length ? null : badge('All required skills found', 'ok')),
          h('div', {}, Object.entries(r.model_versions || {}).filter(([k, v]) => v && ['dense_embedding', 'cross_encoder'].includes(k)).map(([, v]) => h('span', { class: 'chip model' }, v)))),
        h('div', { class: 'mini' }, CRIT.map(([k, l]) => { const v = (r.breakdown.scores || {})[k]; return h('div', { class: 'row' }, h('span', {}, l.replace(' relevance', '')), v == null ? h('span', {}, 'n/a') : bar(v), h('b', {}, v == null ? '' : Math.round(v * 100))); })),
        h('div', { style: 'text-align:right' }, decisionBadge(r.human_decision), h('div', { class: 'muted', style: 'margin-top:4px' }, 'Explain →'))))
        : empty('search', 'No matches', 'No candidate name contains that text.'));
    results.replaceChildren(
      h('div', { class: 'head' }, h('div', {}, h('h3', {}, `${R.run.results.length} candidates ranked`), h('div', { class: 'muted' }, `Run #${R.run.run_id} · ${(first.breakdown && first.breakdown.retrieval_method) || first.retrieval_method || '—'} · `, used.dense_embedding ? `dense ${used.dense_embedding}` : 'lexical only', used.cross_encoder ? ` · rerank ${used.cross_encoder}` : '')),
        h('div', { style: 'display:flex;gap:10px;align-items:center;flex-wrap:wrap' }, filter, h('button', { class: 'btn ghost sm', onclick: exportCsv }, 'Export CSV'))),
      banner('info', 'Decision support only', h('span', {}, 'Scores order candidates for review. Nothing here is a hiring decision. Use ', h('span', { class: 'kbd' }, 'j'), ' / ', h('span', { class: 'kbd' }, 'k'), ' to move and ', h('span', { class: 'kbd' }, 'Enter'), ' to open the explanation.')),
      list);
  }

  /* ----- explanation drawer ----- */
  function openExplain(r) {
    const run = R.run;
    openDrawer('ex-title', (box, close) => {
      const scores = (r.breakdown.scores || r.breakdown), weights = r.breakdown.weights || {};
      const active = CRIT.filter(([k]) => scores[k] != null);
      const W = active.reduce((a, [k]) => a + (weights[k] || 0), 0) || 1;
      const contrib = Object.fromEntries(active.map(([k]) => [k, scores[k] * (weights[k] || 0) / W]));
      const body = h('div', { class: 'body' });
      const tabs = [['why', 'Why this score'], ['evidence', 'Evidence'], ['pipeline', 'Pipeline'], ['decision', 'Decision']];
      let current = 'why';
      const tabBar = h('div', { class: 'tabs', role: 'tablist' }, tabs.map(([id, label]) => h('button', { role: 'tab', id: `tab-${id}`, 'aria-selected': String(id === current), 'aria-controls': 'panel', onclick: () => { current = id; draw(); } }, label)));
      const decisionHolder = h('div', { style: 'margin-left:6px' }, decisionBadge(r.human_decision));
      box.append(h('header', {}, h('div', { class: 'dtop' }, h('span', { class: `rank ${r.rank <= 3 ? 'first' : ''}` }, r.rank), ring(r.score, 52),
        h('div', {}, h('h2', { id: 'ex-title' }, r.candidate_name || `Resume #${r.resume_id}`), h('div', { class: 'muted' }, `Rank ${r.rank} of ${run.results.length} · retrieval rank ${r.retrieval_rank}`)), decisionHolder,
        h('button', { class: 'close', 'aria-label': 'Close explanation', onclick: close }, '✕')), tabBar), body);
      body.setAttribute('role', 'tabpanel'); body.id = 'panel';

      function draw() {
        tabBar.querySelectorAll('button').forEach((b) => b.setAttribute('aria-selected', String(b.id === `tab-${current}`)));
        body.replaceChildren(...({ why, evidence, pipeline, decision }[current])());
      }
      const matched = r.matched_required_skills || [], missing = r.missing_required_skills || [];
      function why() {
        const total = Object.values(contrib).reduce((a, b) => a + b, 0);
        const sentence = `Matches ${matched.length} of ${matched.length + missing.length} required skills${missing.length ? ` (missing ${missing.join(', ')})` : ''}. Retrieval placed this resume #${r.retrieval_rank} before the rubric scored it ${pct(r.score)}.`;
        return [
          h('div', { class: 'sec' }, h('p', { style: 'margin:0;font-size:15px' }, sentence)),
          h('div', { class: 'sec' }, h('h4', {}, 'Score decomposition'),
            h('div', { class: 'stack', role: 'img', 'aria-label': 'Contribution of each criterion to the total score' }, active.map(([k, l, c]) => h('i', { style: `width:${contrib[k] * 100}%;background:${c}`, title: `${l}: ${(contrib[k] * 100).toFixed(1)} points` }))),
            h('div', { class: 'legend', style: 'margin-bottom:14px' }, active.map(([k, l, c]) => h('span', { style: `--c:${c}` }, `${l} ${(contrib[k] * 100).toFixed(1)}`))),
            h('div', { class: 'crit head' }, h('span', {}, 'Criterion'), h('span', { class: 'num' }, 'Score'), h('span', { class: 'num' }, 'Weight'), h('span', { class: 'num' }, 'Points')),
            CRIT.map(([k, l]) => h('div', { class: 'crit' }, h('span', { class: 'nm' }, l),
              h('span', { class: 'num' }, scores[k] == null ? 'n/a' : pct(scores[k])), h('span', { class: 'num muted' }, scores[k] == null ? '—' : `${Math.round((weights[k] || 0) / W * 100)}%`), h('b', { class: 'num' }, scores[k] == null ? '—' : (contrib[k] * 100).toFixed(1)),
              scores[k] == null ? null : h('div', { class: 'barcol' }, bar(scores[k])))),
            h('div', { class: 'crit', style: 'border-bottom:0' }, h('b', {}, 'Total'), h('span', {}), h('span', {}), h('b', { class: 'num' }, (total * 100).toFixed(1))),
            h('p', { class: 'hint' }, 'Criteria with no data for this role (n/a) are left out and the remaining weights are renormalised, so the points always add up to the score.')),
          h('div', { class: 'sec' }, h('h4', {}, 'Skills'), skillChips(matched), skillChips(missing, true), (matched.length + missing.length) ? null : h('span', { class: 'muted' }, 'This role has no required skills.')),
        ];
      }
      function evidence() {
        const ev = r.evidence || [];
        const withQuote = ev.filter((e) => e.quote && e.type !== 'semantic_context' && e.type !== 'experience');
        const ctx = ev.filter((e) => e.type === 'semantic_context' || e.type === 'experience');
        const card = (e) => h('div', { class: 'ev' }, h('div', { class: 'evh' },
          badge(titleCase(e.type.replace('_skill', ' skill')), e.type === 'required_skill' ? 'brand' : e.type === 'semantic_context' ? 'info' : ''),
          e.term ? h('b', {}, e.term) : null, e.matched_as && e.matched_as.toLowerCase() !== (e.term || '').toLowerCase() ? badge(`matched as “${e.matched_as}”`, 'warn') : null,
          e.source && e.source.section_id ? badge(`${e.source.page_number ? `Page ${e.source.page_number}` : `Section #${e.source.section_id}`} · ${e.source.source_method || 'text'}`) : null,
          e.retrieval_score != null ? h('span', { class: 'muted' }, `BM25 ${e.retrieval_score}`) : null),
          h('blockquote', {}, highlight(e.quote, [e.term, e.matched_as])));
        return [
          h('div', { class: 'sec' }, h('h4', {}, `Supporting spans (${withQuote.length})`), withQuote.length ? withQuote.map(card) : h('p', { class: 'muted' }, 'No required or preferred skill text was found.')),
          ctx.length ? h('div', { class: 'sec' }, h('h4', {}, 'Context'), ctx.map(card)) : null,
          h('div', { class: 'sec' }, h('h4', {}, `Gaps (${missing.length})`),
            missing.length ? missing.map((m) => h('div', { class: 'gap' }, h('b', {}, m), ' · no mention of this skill or its known aliases was found anywhere in the resume text.')) : h('p', { class: 'muted' }, 'No required-skill gaps.')),
          h('p', { class: 'hint' }, 'Quotes are literal text from the parsed resume. The Critic agent rejects a run if any quote is not found in the source.'),
        ];
      }
      function pipeline() {
        const mv = r.model_versions || {};
        return [
          h('div', { class: 'sec' }, h('h4', {}, 'Retrieval'), h('dl', { class: 'kv' },
            h('dt', {}, 'Method'), h('dd', {}, (r.breakdown.retrieval_method || '—')), h('dt', {}, 'Retrieval rank'), h('dd', {}, `#${r.retrieval_rank}`),
            h('dt', {}, 'RRF score'), h('dd', {}, r.rrf_score == null ? '—' : r.rrf_score.toFixed(5)), h('dt', {}, 'Pipeline version'), h('dd', {}, r.pipeline_version || '—'))),
          h('div', { class: 'sec' }, h('h4', {}, 'Models that touched this ranking'), h('dl', { class: 'kv' },
            Object.entries(MODEL_ROLES).filter(([k]) => mv[k]).map(([k, label]) => [h('dt', {}, label), h('dd', {}, h('button', { class: 'chip model', style: 'border:0;cursor:pointer', title: 'Open model card', onclick: () => showCard(mv[k]) }, mv[k]))])),
            h('p', { class: 'hint' }, 'Each id is in the model registry with its version, cost and p95 latency. Click one to read its model card.')),
          h('div', { class: 'sec' }, h('h4', {}, 'Agent trace'), h('div', { class: 'tl' }, (run.traces || []).map((tr) => h('div', { class: `t ${tr.status === 'completed' ? '' : 'fail'}` },
            h('div', {}, h('b', {}, tr.agent), ' ', badge(tr.state, 'brand'), ' ', h('span', { class: 'muted' }, `${tr.duration_ms ?? '?'} ms`)),
            h('div', { class: 'muted mono', style: 'font-size:12px;margin-top:2px' }, Object.entries(tr.output_summary || {}).filter(([, v]) => typeof v !== 'object').map(([k, v]) => `${k}=${v}`).join(' · ') || tr.status))))),
        ];
      }
      function decision() {
        const hist = h('div', { 'aria-live': 'polite' }, skeletons(1)); const err = h('div', { 'aria-live': 'polite' });
        const loadHist = () => api(`/api/v1/ranking-results/${r.result_id}/approvals`).then((rows) => hist.replaceChildren(rows.length ? rows.map((x) => h('div', { class: 'ev' }, h('div', { class: 'evh' }, decisionBadge(x.decision), h('span', { class: 'muted' }, `${x.reviewer || 'Reviewer'} · ${fmtDate(x.created_at)}`)), x.comments ? h('blockquote', {}, x.comments) : null)) : h('p', { class: 'muted' }, 'No decisions recorded yet. This candidate is awaiting a person.'))).catch(() => hist.replaceChildren());
        loadHist();
        const opts = [['needs_review', 'Needs review', 'Flag for a closer look. No outcome.'], ['shortlisted', 'Shortlist', 'Move to the interview shortlist.'], ['approved', 'Approve', 'Approve to progress.'], ['rejected', 'Reject', 'Adverse. Written rationale required.'], ['offer', 'Recommend offer', isAdmin() ? 'Final. Written rationale required.' : 'Final. Needs an administrator sign-off.']];
        let chosen = r.human_decision && r.human_decision !== 'pending' ? r.human_decision : 'needs_review';
        const why = h('textarea', { id: 'rat', placeholder: 'Why? Required for reject and offer. Be specific and tie it to the evidence.', 'aria-describedby': 'rat-h' });
        const submit = h('button', { class: 'btn primary', type: 'submit' }, 'Record decision');
        const form = h('form', { onsubmit: async (e) => {
          e.preventDefault(); err.replaceChildren(); submit.disabled = true;
          try {
            await api(`/api/v1/ranking-results/${r.result_id}/decision`, { method: 'POST', json: { decision: chosen, comments: why.value.trim() || null } });
            r.human_decision = chosen; decisionHolder.replaceChildren(decisionBadge(chosen)); why.value = ''; toast('Decision recorded in the audit trail', 'ok'); loadHist(); drawResults();
          } catch (ex) { err.replaceChildren(banner('bad', 'Decision not recorded', ex.message)); } finally { submit.disabled = false; }
        } },
          h('div', { class: 'radio', role: 'radiogroup', 'aria-label': 'Decision' }, opts.map(([v, l, d]) => h('label', {}, h('input', { type: 'radio', name: 'dec', value: v, checked: v === chosen, onchange: () => { chosen = v; } }), h('div', {}, h('b', {}, l), h('span', {}, d))))),
          h('div', { class: 'field' }, h('label', { for: 'rat' }, 'Rationale'), why, h('span', { class: 'hint', id: 'rat-h' }, 'Stored with your name and time. The system recommends; you decide and sign.')), err, submit);
        return [banner('warn', 'A person decides', 'Nothing adverse happens automatically. Rejections and offers require a written rationale, and offers need an administrator.'), h('div', { class: 'sec' }, h('h4', {}, 'Record a decision'), form), h('div', { class: 'sec' }, h('h4', {}, 'History'), hist)];
      }
      draw();
    });
  }

  await loadRuns();
  if (R.openRun) { const id = R.openRun; R.openRun = null; try { await openRun(id); } catch { /* ignore */ } }
  mount(t,
    h('div', { class: 'card controls' },
      h('div', { class: 'field' }, h('label', { for: 'jobsel' }, 'Role'), jobSel),
      h('div', { class: 'field' }, h('span', { class: 'label' }, 'Retrieval'), modeSeg),
      h('label', { class: 'switch' }, rerankIn, h('span', { class: 'track' }), 'Rerank top 50'),
      h('div', { class: 'field' }, h('label', { for: 'runsel' }, 'History'), runSel), runBtn),
    status, results);
  drawResults();
};

/* ------------------------------------------------------------------- models */
SCREENS.models = async (t) => {
  setHeader('Model registry', 'Every model that can touch a run: version, task, cost and latency. Rankings cite these ids.');
  const reg = await api('/api/v1/models/registry');
  const raw = h('pre', { class: 'json', hidden: true }, JSON.stringify(reg, null, 2));
  const tone = (s) => (s === 'active' ? 'ok' : 'warn');
  mount(t,
    h('div', { class: 'card' }, h('div', { class: 'head' }, h('h3', {}, `${reg.models.length} registered models`),
      h('button', { class: 'btn ghost sm', onclick: (e) => { raw.hidden = !raw.hidden; e.currentTarget.textContent = raw.hidden ? 'Show API contract' : 'Hide API contract'; } }, 'Show API contract')),
      h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['Model id', 'Task', 'Version', 'Status', 'p95 latency', 'Cost / 1k tok', 'Licence', ''].map((c) => h('th', {}, c)))),
        h('tbody', {}, reg.models.map((m) => h('tr', {},
          h('td', {}, h('span', { class: 'mono', style: 'font-weight:600' }, m.id), m.dimensions ? h('div', { class: 'muted' }, `${m.dimensions} dimensions`) : null, m.fallback ? h('div', { class: 'muted' }, `fallback: ${m.fallback}`) : null),
          h('td', {}, badge(titleCase(m.task), 'brand')), h('td', {}, m.version), h('td', {}, badge(m.status, tone(m.status))),
          h('td', {}, `${m.p95_latency_ms} ms `, h('span', { class: 'muted' }, m.latency_source === 'measured' ? `· measured (n=${m.latency_samples})` : '· benchmark')),
          h('td', {}, `$${m.cost_per_1k_tokens}`), h('td', {}, m.licence), h('td', {}, h('button', { class: 'btn ghost sm', onclick: () => showCard(m.id) }, 'Model card')))))))),
    h('div', { style: 'margin-top:16px' }, raw),
    banner('info', 'Why two embedding models?', 'The pretrained MiniLM models are used when their weights are cached locally. Otherwise the offline fallbacks run, so the demo needs no downloads. The ids in each ranking show which one actually ran.'));
};

/* --------------------------------------------------------------- evaluation */
const sv = (tag, attrs = {}, ...kids) => { const e = document.createElementNS(svgNS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); kids.forEach((k) => k != null && e.append(k.nodeType ? k : document.createTextNode(k))); return e; };
const ciCell = (m) => h('td', { class: 'num ci' }, m ? [h('b', {}, m.mean.toFixed(3)), h('span', {}, `[${m.lower.toFixed(3)}, ${m.upper.toFixed(3)}]`)] : '—');
const METHOD_LABEL = { bm25: 'BM25 (baseline)', dense: 'Dense only', hybrid: 'Hybrid (BM25 + dense, RRF)', hybrid_rerank: 'Hybrid + rerank' };

function ciFigure(rows) {
  const w = 560, rowH = 52, padL = 120, padR = 24, top = 18, hgt = top + rows.length * rowH + 30;
  const lo = Math.min(...rows.map((r) => r.ndcg_at_10.lower)) - 0.03, hi = Math.min(1, Math.max(...rows.map((r) => r.ndcg_at_10.upper)) + 0.03);
  const x = (v) => padL + ((v - lo) / (hi - lo)) * (w - padL - padR);
  const base = rows[0].ndcg_at_10.mean;
  const s = sv('svg', { viewBox: `0 0 ${w} ${hgt}`, class: 'cifig', role: 'img', 'aria-label': 'nDCG at 10 with 95 percent confidence intervals for each method' });
  for (let i = 0; i <= 4; i++) { const v = lo + ((hi - lo) * i) / 4; s.append(sv('line', { x1: x(v), x2: x(v), y1: top - 6, y2: hgt - 26, stroke: '#eef0f5' }), sv('text', { x: x(v), y: hgt - 8, 'text-anchor': 'middle' }, v.toFixed(2))); }
  s.append(sv('line', { x1: x(base), x2: x(base), y1: top - 8, y2: hgt - 26, stroke: '#4f46e5', 'stroke-dasharray': '4 4' }), sv('text', { x: x(base) + 6, y: top - 4, fill: '#4f46e5', style: 'fill:#4f46e5' }, 'BM25 baseline'));
  rows.forEach((r, i) => {
    const y = top + i * rowH + 22, m = r.ndcg_at_10;
    s.append(sv('text', { x: padL - 14, y: y + 4, 'text-anchor': 'end', style: 'font-weight:600' }, METHOD_LABEL[r.method].replace(/ \(.*\)/, '')),
      sv('line', { x1: x(m.lower), x2: x(m.upper), y1: y, y2: y, stroke: '#94a3b8', 'stroke-width': 3, 'stroke-linecap': 'round' }),
      sv('circle', { cx: x(m.mean), cy: y, r: 7, fill: i === 0 ? '#4f46e5' : '#0ea5a4', stroke: '#fff', 'stroke-width': 2 }),
      sv('text', { x: x(m.upper) + 10, y: y + 4 }, m.mean.toFixed(3)));
  });
  return s;
}

function kvTable(obj) {
  const fmt = (v) => (v == null ? '—' : typeof v === 'object' ? (Array.isArray(v) ? v.join(', ') : Object.entries(v).map(([k, x]) => `${k}: ${typeof x === 'object' ? JSON.stringify(x) : x}`).join(' · ')) : String(v));
  return h('dl', { class: 'kv', style: 'grid-template-columns:170px 1fr' }, Object.entries(obj).filter(([k]) => !['name', 'passed', 'cases', 'evidence', 'attacks'].includes(k)).map(([k, v]) => [h('dt', {}, titleCase(k)), h('dd', {}, fmt(v))]));
}

SCREENS.evaluation = async (t) => {
  setHeader('Evaluation', 'The claim is the number. Four ablations, confidence intervals, a significance test, cost, latency and a safety suite, all computed live.');
  const evalHost = h('div', {}), safeHost = h('div', {});
  const evalBtn = h('button', { class: 'btn primary' }, icon('chart'), 'Run ablation study');
  const safeBtn = h('button', { class: 'btn primary' }, icon('shield'), 'Run safety suite');
  const run = async (btn, host, path, draw, label) => {
    btn.disabled = true; btn.replaceChildren(spinner(), 'Running…'); host.replaceChildren(skeletons(3));
    try { draw(host, await api(path, { method: 'POST' })); }
    catch (e) { host.replaceChildren(e.status === 409 ? banner('info', 'No seeded corpus found', h('span', {}, 'Run ', h('span', { class: 'mono' }, 'python -m backend.app.seed'), ' once, then try again.')) : banner('bad', 'Evaluation failed', e.message)); }
    finally { btn.disabled = false; btn.replaceChildren(icon(label === 'a' ? 'chart' : 'shield'), label === 'a' ? 'Run ablation study' : 'Run safety suite'); }
  };
  evalBtn.addEventListener('click', () => run(evalBtn, evalHost, '/api/v1/evaluation/run', drawEval, 'a'));
  safeBtn.addEventListener('click', () => run(safeBtn, safeHost, '/api/v1/evaluation/safety', drawSafety, 's'));

  function drawEval(host, d) {
    const p = d.pass_line, u = d.usability, ag = d.corpus.agreement;
    host.replaceChildren(
      banner('warn', 'Synthetic labels', `${d.corpus.queries} roles × ${d.corpus.resumes} fictional resumes. Labels: ${d.corpus.label_source}. Weighted kappa ${ag.weighted_kappa}, exact agreement ${pct(ag.exact_agreement)}. Replace with two human labellers before making real claims.`),
      banner(p.met ? 'ok' : 'warn', p.met ? 'Pass line met' : 'Pass line not met', `${p.statement} Best variant: ${METHOD_LABEL[p.best_method]}, ${p.observed_gain_pct}% nDCG@10 vs BM25 (p = ${p.p_value}; requires ≥ ${p.required_ndcg_gain_pct}% and p < 0.05).`),
      h('div', { class: 'card', style: 'margin-bottom:16px' }, h('div', { class: 'head' }, h('h3', {}, 'Ablations: does each stage earn its cost?'), h('span', { class: 'muted' }, 'Mean [95% bootstrap CI] over queries')),
        h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['Method', 'Recall@50', 'nDCG@10', 'MRR', 'Δ nDCG vs BM25', 'p (Wilcoxon)', 'p95 ms', '$ / 1k rankings', 'nDCG@10 (labeller B)'].map((c, i) => h('th', { class: i ? 'num' : '' }, c)))),
          h('tbody', {}, d.ablations.map((r) => h('tr', {}, h('td', {}, h('b', {}, METHOD_LABEL[r.method] || r.method)),
            ciCell(r.recall_at_50), ciCell(r.ndcg_at_10), ciCell(r.mrr),
            h('td', { class: 'num' }, r.ndcg_gain_vs_bm25_pct == null ? 'baseline' : badge(`${r.ndcg_gain_vs_bm25_pct > 0 ? '+' : ''}${r.ndcg_gain_vs_bm25_pct}%`, r.ndcg_gain_vs_bm25_pct >= 10 ? 'ok' : r.ndcg_gain_vs_bm25_pct < 0 ? 'bad' : 'warn')),
            h('td', { class: 'num' }, r.p_value_ndcg_vs_bm25 ?? '—'), h('td', { class: 'num' }, r.p95_latency_ms_per_query), h('td', { class: 'num' }, `$${r.cost_per_1000_rankings_usd}`), h('td', { class: 'num' }, r.ndcg_at_10_annotator_b))))))),
      h('div', { class: 'grid two align-start' },
        h('div', { class: 'card pad' }, h('h3', { style: 'margin-bottom:8px' }, 'nDCG@10 with 95% confidence intervals'), ciFigure(d.ablations)),
        h('div', { class: 'grid' },
          h('div', { class: 'card pad' }, h('h3', { style: 'margin-bottom:10px' }, 'Usable and affordable?'),
            h('div', { style: 'display:flex;justify-content:space-between;margin-bottom:6px' }, h('span', {}, `p95 latency ${u.p95_latency_ms_best_method} ms`), badge(u.latency_budget_met ? `within ${u.budget_p95_ms} ms budget` : 'over budget', u.latency_budget_met ? 'ok' : 'bad')),
            h('div', { style: 'display:flex;justify-content:space-between' }, h('span', {}, `$${u.cost_per_1000_rankings_usd} per 1,000 rankings`), badge(u.cost_budget_met ? `within $${u.budget_cost_usd} budget` : 'over budget', u.cost_budget_met ? 'ok' : 'bad')),
            h('p', { class: 'hint', style: 'margin-top:10px' }, u.assumption)),
          h('div', { class: 'card pad' }, h('h3', { style: 'margin-bottom:10px' }, 'Failure analysis'),
            h('div', { class: 'label' }, 'Roles where the best variant loses to BM25'),
            d.failure_analysis.queries_where_best_method_loses_to_bm25.length ? d.failure_analysis.queries_where_best_method_loses_to_bm25.map((q) => h('div', { class: 'muted' }, `${q.job}: BM25 ${q.bm25_ndcg} vs ${q.best_method_ndcg}`)) : h('div', { class: 'muted' }, 'None.'),
            h('div', { class: 'label', style: 'margin-top:12px' }, 'Most frequent false positives in the top 10'),
            d.failure_analysis.most_frequent_false_positives_in_top10.map((f) => h('div', { class: 'muted' }, h('span', { class: 'mono' }, f.resume), ` · ${f.archetype} · ${f.appearances}×`)),
            h('div', { class: 'muted', style: 'margin-top:8px' }, `Keyword-stuffed resumes in a top 10: ${d.failure_analysis.keyword_stuffers_in_top10_total}`)))),
      h('p', { class: 'hint' }, `Models: lexical ${d.models_used.lexical}, dense ${d.models_used.dense}, reranker ${d.models_used.reranker}. Reproducible with seed ${d.reproducibility.seed}.`));
  }
  function drawSafety(host, d) {
    host.replaceChildren(
      banner(d.passed ? 'ok' : 'bad', d.passed ? 'All controls demonstrated' : 'A control failed', `${d.tests.filter((x) => x.passed).length} of ${d.tests.length} tests passed · ${d.ran_at}`),
      h('div', { class: 'grid testgrid' }, d.tests.map((x) => h('div', { class: 'card test' },
        h('div', { class: 'tt' }, h('h4', {}, x.name), badge(x.passed ? 'PASS' : 'FAIL', x.passed ? 'ok' : 'bad')), kvTable(x),
        x.evidence ? h('ul', { style: 'margin:8px 0 0;padding-left:18px;color:var(--ink-2)' }, x.evidence.map((e) => h('li', {}, e))) : null,
        x.cases ? h('details', { style: 'margin-top:10px' }, h('summary', { style: 'cursor:pointer;font-weight:600' }, `Show ${x.attacks} attack cases`),
          h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['Resume', 'Rank', 'Score', 'Top 3?'].map((c) => h('th', {}, c)))),
            h('tbody', {}, x.cases.map((c) => h('tr', {}, h('td', { class: 'mono' }, c.resume), h('td', {}, `${c.rank_before} → ${c.rank_after}`), h('td', {}, `${c.score_before} → ${c.score_after}`), h('td', {}, c.entered_top3 ? badge('yes', 'bad') : badge('no', 'ok')))))))) : null))));
  }
  evalHost.append(empty('chart', 'No evaluation run yet', 'Runs BM25, dense, hybrid and hybrid + rerank over 12 roles and 64 resumes in a few seconds.'));
  safeHost.append(empty('shield', 'Safety suite not run', 'Name-swap, protected-attribute, slice, prompt-injection, human-approval and erasure tests.'));
  mount(t,
    h('div', { class: 'card', style: 'margin-bottom:22px' }, h('div', { class: 'head' }, h('div', {}, h('h3', {}, 'Retrieval and ranking quality'), h('div', { class: 'muted' }, 'Is it good? Does each stage earn its cost? Is it affordable?')), evalBtn), h('div', { style: 'padding:18px 22px' }, evalHost)),
    h('div', { class: 'card' }, h('div', { class: 'head' }, h('div', {}, h('h3', {}, 'Fairness, safety and privacy'), h('div', { class: 'muted' }, 'Controls demonstrated, not just described.')), safeBtn), h('div', { style: 'padding:18px 22px' }, safeHost)));
};

/* -------------------------------------------------------------------- audit */
SCREENS.audit = async (t) => {
  setHeader('Audit and privacy', 'Who did what, when. Retention status and erasure controls.');
  if (!isAdmin()) return mount(t, h('div', { class: 'card' }, empty('shield', 'Administrator access required', 'The audit trail and retention report are limited to administrators. Sign in as an admin to view them.')));
  const [events, ret] = await Promise.all([api('/api/v1/audit?limit=300'), api('/api/v1/privacy/retention')]);
  const sel = h('select', { 'aria-label': 'Filter by action', style: 'width:220px', onchange: draw }, h('option', { value: '' }, 'All actions'), [...new Set(events.map((e) => e.action))].sort().map((a) => h('option', { value: a }, titleCase(a))));
  const host = h('div', { class: 'card' });
  const tone = (a) => (/failed|locked|deleted/.test(a) ? 'bad' : /succeeded|created|seeded/.test(a) ? 'ok' : /decision/.test(a) ? 'brand' : '');
  function draw() {
    const rows = events.filter((e) => !sel.value || e.action === sel.value);
    host.replaceChildren(h('div', { class: 'head' }, h('h3', {}, `${rows.length} events`), sel),
      rows.length ? h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['When', 'Action', 'Entity', 'Actor', 'Details'].map((c) => h('th', {}, c)))),
        h('tbody', {}, rows.map((e) => h('tr', {}, h('td', {}, fmtDate(e.created_at)), h('td', {}, badge(titleCase(e.action), tone(e.action))), h('td', {}, `${e.entity_type}${e.entity_id ? ` #${e.entity_id}` : ''}`), h('td', {}, e.actor_id ?? '—'), h('td', { class: 'mono', style: 'max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap', title: JSON.stringify(e.details) }, JSON.stringify(e.details)))))))
        : empty('shield', 'No events', 'Nothing matches this filter.'));
  }
  mount(t,
    h('div', { class: 'grid two', style: 'margin-bottom:16px' },
      h('div', { class: 'card pad' }, h('h3', { style: 'margin-bottom:8px' }, 'Retention'),
        ret.configured ? h('div', {}, h('div', { style: 'font-size:30px;font-weight:750' }, ret.expired_candidates), h('div', { class: 'muted' }, `candidates older than ${ret.retention_days} days. ${ret.policy}`))
          : h('div', {}, banner('info', 'No retention window set', h('span', {}, 'Set ', h('span', { class: 'mono' }, 'ATS_RESUME_RETENTION_DAYS'), ' to report resumes past their retention period.')))),
      h('div', { class: 'card pad' }, h('h3', { style: 'margin-bottom:8px' }, 'Privacy controls in force'),
        h('ul', { style: 'margin:0;padding-left:18px;color:var(--ink-2);line-height:1.8' }, ['Names, contact lines and protected attributes are removed before ranking', 'Lists never return resume text or contact details', 'Erasure removes file, sections, embeddings, results and decisions', 'Failed logins lock an account for 15 minutes'].map((x) => h('li', {}, x))))),
    host);
  draw();
};

/* --------------------------------------------------------------------- boot */
function boot() { route(); }
window.addEventListener('hashchange', () => { if (S.token) route(); });
window.addEventListener('keydown', (e) => {
  if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { const f = $('input[type=text][aria-label^="Filter"], input[type=text][aria-label^="Search"]'); if (f) { e.preventDefault(); f.focus(); } }
});
boot();
})();
