'use strict';

/* ═══════════════ Утилиты ═══════════════ */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const ROLE_RU = { OWNER: 'Владелец', ADULT: 'Взрослый', CHILD: 'Ребёнок', ELDER: 'Старший' };
const STATUS_RU = { ACTIVE: 'активен', ACKED: 'принят', RESOLVED: 'завершён', CANCELLED: 'отменён' };
const EVENT_EMOJI = { SOS: '🆘', HOME: '🏠', OK: '👌' };
const EVENT_TITLE = { SOS: 'Сигнал SOS', HOME: 'Я дома', OK: 'Всё в порядке' };

// Бэкенд хранит время в UTC без суффикса зоны — дописываем "Z" для корректного парсинга.
const parseTs = (s) => new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : s + 'Z');
const fmtTime = (s) => parseTs(s).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
const fmtDate = (s) => parseTs(s).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' });
const fmtDateTime = (s) => `${fmtDate(s)}, ${fmtTime(s)}`;
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const initials = (name) => (name || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();

// Экранирует текст и превращает http(s)-ссылки в кликабельные (для системных сообщений).
function linkify(text) {
  return String(text == null ? '' : text)
    .split(/(https?:\/\/[^\s]+)/g)
    .map((part, i) => i % 2
      ? `<a href="${esc(part)}" target="_blank" rel="noopener">📍 на карте</a>`
      : esc(part))
    .join('');
}
const avatarColor = (uid) => `hsl(${(uid * 57) % 360} 36% 45%)`;

// HTML аватара: фото, если есть, иначе цветные инициалы.
function avatarHtml(uid, name, avatarUrl, extraClass) {
  const cls = `avatar${extraClass ? ' ' + extraClass : ''}`;
  if (avatarUrl) {
    return `<span class="${cls}" style="background-image:url('${esc(avatarUrl)}')"></span>`;
  }
  return `<span class="${cls}" style="background:${avatarColor(uid)}">${esc(initials(name))}</span>`;
}

// Применить аватар к существующему элементу (шапка, превью профиля).
function renderAvatarEl(el, uid, name, avatarUrl) {
  if (avatarUrl) {
    el.textContent = '';
    el.style.background = '';
    el.style.backgroundImage = `url('${avatarUrl}')`;
  } else {
    el.style.backgroundImage = '';
    el.style.background = avatarColor(uid);
    el.textContent = initials(name);
  }
}

// Найти данные участника по user_id (для аватара в чате).
function memberAvatarUrl(uid) {
  if (state.me && uid === state.me.id) return state.me.avatar_url;
  const m = state.members.find((mm) => mm.user_id === uid);
  return m && m.avatar_url;
}

/* ═══════════════ Состояние ═══════════════ */
const state = {
  token: null,
  me: null,
  family: null,
  members: [],
  myMember: null,
  invites: [],
  messages: [],
  events: [],
  notifications: [],
  pollTimer: null,
  tickTimer: null,
};

const canManage = () => state.myMember && ['OWNER', 'ADULT'].includes(state.myMember.role);
const isOwner = () => state.myMember && state.myMember.role === 'OWNER';
const memberName = (userId) => {
  if (state.me && userId === state.me.id) return state.me.display_name;
  const m = state.members.find((m) => m.user_id === userId);
  return (m && m.display_name) || `Участник #${userId}`;
};

/* ═══════════════ API ═══════════════ */
async function api(path, { method = 'GET', body } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* пустое тело */ }
  if (!res.ok) {
    if (res.status === 401 && state.token) { logout(); throw new Error('Сессия истекла, войдите снова'); }
    const detail = data && data.detail;
    const msg = typeof detail === 'string' ? detail
      : Array.isArray(detail) ? detail.map((d) => d.msg).join('; ')
      : `Ошибка ${res.status}`;
    throw new Error(msg);
  }
  return data;
}

/* ═══════════════ Тосты ═══════════════ */
function toast(message, kind = 'info') {
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.textContent = message;
  $('#toasts').append(el);
  requestAnimationFrame(() => el.classList.add('show'));
  setTimeout(() => { el.classList.remove('show'); setTimeout(() => el.remove(), 300); }, 3500);
}
const showError = (e) => toast(e.message || 'Что-то пошло не так', 'error');

/* ═══════════════ Экраны ═══════════════ */
function showScreen(name) {
  for (const id of ['auth', 'onboard', 'app', 'admin']) {
    $(`#screen-${id}`).classList.toggle('hidden', id !== name);
  }
}

/* ═══════════════ Вход / регистрация ═══════════════ */
$('#auth-tabs').addEventListener('click', (e) => {
  const tab = e.target.closest('.tab');
  if (!tab) return;
  $$('.tab', $('#auth-tabs')).forEach((t) => t.classList.toggle('active', t === tab));
  $('#form-login').classList.toggle('hidden', tab.dataset.tab !== 'login');
  $('#form-register').classList.toggle('hidden', tab.dataset.tab !== 'register');
});

$('#form-login').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    await login(f.get('email'), f.get('password'));
  } catch (err) { showError(err); }
});

$('#form-register').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    await api('/auth/register', { method: 'POST', body: {
      email: f.get('email'), password: f.get('password'), display_name: f.get('display_name'),
    }});
    await login(f.get('email'), f.get('password'));
    toast('Добро пожаловать! 👋', 'success');
  } catch (err) { showError(err); }
});

/* ── Забыли пароль / сброс по ссылке из письма ── */
let resetToken = '';

function showAuthForm(name) {
  for (const f of ['login', 'register', 'forgot', 'reset']) {
    $(`#form-${f}`).classList.toggle('hidden', f !== name);
  }
  // Вкладки «Вход/Регистрация» уместны только для своих форм.
  $('#auth-tabs').classList.toggle('hidden', !['login', 'register'].includes(name));
}

$('#btn-forgot').addEventListener('click', () => showAuthForm('forgot'));
$('#btn-forgot-back').addEventListener('click', () => showAuthForm('login'));

$('#form-forgot').addEventListener('submit', async (e) => {
  e.preventDefault();
  const email = new FormData(e.target).get('email');
  try {
    await api('/auth/forgot-password', { method: 'POST', body: { email } });
    toast('Если адрес зарегистрирован — письмо со ссылкой уже отправлено 📨', 'success');
    showAuthForm('login');
  } catch (err) { showError(err); }
});

$('#form-reset').addEventListener('submit', async (e) => {
  e.preventDefault();
  const newPassword = new FormData(e.target).get('new_password');
  try {
    await api('/auth/reset-password', { method: 'POST', body: { token: resetToken, new_password: newPassword } });
    toast('Пароль обновлён — войдите с новым паролем ✔', 'success');
    resetToken = '';
    showAuthForm('login');
  } catch (err) { showError(err); }
});

/* ── Профиль: имя, аватар, пароль ── */
$('#user-chip').addEventListener('click', () => {
  $('#form-update-profile').display_name.value = state.me.display_name;
  renderAvatarEl($('#profile-avatar-preview'), state.me.id, state.me.display_name, state.me.avatar_url);
  // Вход в консоль виден только платформенному суперадмину.
  $('#admin-entry').classList.toggle('hidden', !(state.me && state.me.is_superadmin));
  openModal('#modal-profile');
  refreshPushUi().catch(() => {});
});

$('#form-update-profile').addEventListener('submit', async (e) => {
  e.preventDefault();
  const display_name = new FormData(e.target).get('display_name');
  try {
    state.me = await api('/auth/me', { method: 'PATCH', body: { display_name } });
    renderHeader();
    await refreshAll();
    toast('Имя обновлено ✔', 'success');
  } catch (err) { showError(err); }
});

$('#btn-pick-avatar').addEventListener('click', () => $('#avatar-file').click());
$('#avatar-file').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append('file', file);
  try {
    const headers = { Authorization: `Bearer ${state.token}` };
    const res = await fetch('/auth/me/avatar', { method: 'POST', headers, body: fd });
    if (!res.ok) {
      const d = await res.json().catch(() => null);
      throw new Error((d && d.detail) || 'Не удалось загрузить фото');
    }
    state.me = await res.json();
    renderAvatarEl($('#profile-avatar-preview'), state.me.id, state.me.display_name, state.me.avatar_url);
    renderHeader();
    await refreshAll();
    toast('Фото обновлено ✔', 'success');
  } catch (err) { showError(err); }
  e.target.value = '';
});

$('#form-change-password').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    await api('/auth/change-password', { method: 'POST', body: {
      current_password: f.get('current_password'), new_password: f.get('new_password'),
    }});
    closeModals();
    e.target.reset();
    toast('Пароль изменён ✔', 'success');
  } catch (err) { showError(err); }
});

async function login(email, password) {
  const data = await api('/auth/login', { method: 'POST', body: { email, password } });
  state.token = data.access_token;
  localStorage.setItem('fc_token', state.token);
  await loadSession();
}

function logout() {
  stopPolling();
  state.token = null;
  state.me = null;
  state.family = null;
  localStorage.removeItem('fc_token');
  showScreen('auth');
}
$('#btn-logout').addEventListener('click', logout);
$('#btn-logout-onboard').addEventListener('click', logout);

/* ═══════════════ Приглашение из ссылки ═══════════════ */
async function applyPendingInvite() {
  const code = localStorage.getItem('fc_pending_invite');
  if (!code) return;
  localStorage.removeItem('fc_pending_invite');
  try {
    await api(`/family-invites/${encodeURIComponent(code)}/accept`, { method: 'POST' });
    toast('Приглашение принято — добро пожаловать в семью! 🎉', 'success');
  } catch (err) { showError(err); }
}

/* ═══════════════ Загрузка сессии ═══════════════ */
async function loadSession() {
  state.me = await api('/auth/me');
  await applyPendingInvite();
  const families = await api('/families');
  if (!families.length) {
    showScreen('onboard');
    return;
  }
  state.family = families[0];
  await refreshAll();
  renderHeader();
  showScreen('app');
  scrollChatToBottom(true);
  startPolling();
}

/* ═══════════════ Онбординг ═══════════════ */
$('#form-create-family').addEventListener('submit', async (e) => {
  e.preventDefault();
  const name = new FormData(e.target).get('name');
  try {
    await api('/families', { method: 'POST', body: { name } });
    toast(`Семья «${name}» создана 🎉`, 'success');
    await loadSession();
  } catch (err) { showError(err); }
});

$('#form-accept-invite').addEventListener('submit', async (e) => {
  e.preventDefault();
  const code = new FormData(e.target).get('code').trim();
  try {
    await api(`/family-invites/${encodeURIComponent(code)}/accept`, { method: 'POST' });
    toast('Вы присоединились к семье 🎉', 'success');
    await loadSession();
  } catch (err) { showError(err); }
});

/* ═══════════════ Обновление данных ═══════════════ */
async function refreshAll() {
  const fid = state.family.id;
  const [members, messages, events, notifs] = await Promise.all([
    api(`/families/${fid}/members`),
    api(`/families/${fid}/messages?limit=100`),
    api(`/families/${fid}/safety-events?limit=50`),
    api('/notifications?limit=50'),
  ]);
  state.members = members;
  state.myMember = members.find((m) => m.user_id === state.me.id) || null;
  state.messages = messages.items.slice().reverse(); // API отдаёт новые первыми
  state.events = events.items;
  state.notifications = notifs.items;

  // Приглашения видны только тем, кто может приглашать (OWNER/ADULT).
  if (canManage()) {
    try { state.invites = await api(`/families/${fid}/invites`); }
    catch { state.invites = []; }
  } else {
    state.invites = [];
  }

  renderMembers();
  renderInvites();
  renderMessages();
  renderSafety();
  renderNotifications();
}

function startPolling() {
  stopPolling();
  state.pollTimer = setInterval(() => refreshAll().catch(() => {}), 3500);
  state.tickTimer = setInterval(updateCountdowns, 1000);
}
function stopPolling() {
  clearInterval(state.pollTimer);
  clearInterval(state.tickTimer);
}

/* ═══════════════ Шапка ═══════════════ */
function renderHeader() {
  $('#family-name').textContent = state.family.name;
  $('#user-name').textContent = state.me.display_name;
  renderAvatarEl($('#user-avatar'), state.me.id, state.me.display_name, state.me.avatar_url);
}

/* ═══════════════ Семья ═══════════════ */
function renderMembers() {
  $('#family-sub').textContent = `участников: ${state.members.length}`;
  $('#btn-invite').classList.toggle('hidden', !canManage());

  const list = $('#members-list');
  list.innerHTML = state.members.map((m) => {
    const isMe = m.user_id === state.me.id;
    const name = m.display_name || `Участник #${m.user_id}`;
    const manageBtn = isOwner() && !isMe
      ? `<button class="member-menu-btn" data-member-menu="${m.id}" title="Управление">⋯</button>` : '';
    return `
      <li class="member" data-member="${m.id}">
        ${avatarHtml(m.user_id, name, m.avatar_url)}
        <div class="member-info">
          <div class="member-name">${esc(name)}${isMe ? ' <span class="you">(вы)</span>' : ''}</div>
          <span class="chip ${m.role}">${ROLE_RU[m.role]}</span>
        </div>
        ${manageBtn}
      </li>
      <li class="member-actions hidden" data-member-actions="${m.id}">
        <select data-role-select="${m.id}">
          ${['OWNER', 'ADULT', 'CHILD', 'ELDER'].map((r) =>
            `<option value="${r}" ${r === m.role ? 'selected' : ''}>${ROLE_RU[r]}</option>`).join('')}
        </select>
        <button class="btn small primary" data-role-save="${m.id}">Сменить</button>
        <button class="btn small danger" data-remove="${m.id}">Удалить</button>
      </li>`;
  }).join('');
}

$('#members-list').addEventListener('click', async (e) => {
  const menuBtn = e.target.closest('[data-member-menu]');
  if (menuBtn) {
    $(`[data-member-actions="${menuBtn.dataset.memberMenu}"]`).classList.toggle('hidden');
    return;
  }
  const saveBtn = e.target.closest('[data-role-save]');
  if (saveBtn) {
    const id = saveBtn.dataset.roleSave;
    const role = $(`[data-role-select="${id}"]`).value;
    try {
      await api(`/families/${state.family.id}/members/${id}`, { method: 'PATCH', body: { role } });
      toast('Роль обновлена', 'success');
      await refreshAll();
    } catch (err) { showError(err); }
    return;
  }
  const removeBtn = e.target.closest('[data-remove]');
  if (removeBtn) {
    if (!confirm('Удалить участника из семьи?')) return;
    try {
      await api(`/families/${state.family.id}/members/${removeBtn.dataset.remove}`, { method: 'DELETE' });
      toast('Участник удалён', 'success');
      await refreshAll();
    } catch (err) { showError(err); }
  }
});

/* ═══════════════ Приглашения: список и отзыв ═══════════════ */
function renderInvites() {
  const block = $('#invites-block');
  block.classList.toggle('hidden', state.invites.length === 0);
  $('#invites-list').innerHTML = state.invites.map((inv) => `
    <li class="invite-item">
      <div class="invite-item-info">
        <span class="chip ${inv.role}">${ROLE_RU[inv.role]}</span>
        <code class="invite-item-code">${esc(inv.code.slice(0, 10))}…</code>
      </div>
      <button class="btn small ghost" data-revoke="${inv.id}" title="Отозвать">✕</button>
    </li>`).join('');
}

$('#invites-list').addEventListener('click', async (e) => {
  const btn = e.target.closest('[data-revoke]');
  if (!btn) return;
  if (!confirm('Отозвать это приглашение? Код перестанет действовать.')) return;
  try {
    await api(`/families/${state.family.id}/invites/${btn.dataset.revoke}`, { method: 'DELETE' });
    toast('Приглашение отозвано', 'success');
    await refreshAll();
  } catch (err) { showError(err); }
});

/* ═══════════════ Выход из семьи ═══════════════ */
$('#btn-leave').addEventListener('click', async () => {
  if (!confirm(`Выйти из семьи «${state.family.name}»? Вы потеряете доступ к чату и событиям.`)) return;
  try {
    await api(`/families/${state.family.id}/leave`, { method: 'POST' });
    toast('Вы вышли из семьи', 'success');
    await loadSession();
  } catch (err) { showError(err); }
});

/* ═══════════════ Чат ═══════════════ */
let lastMessageCount = 0;

function renderMessages() {
  const feed = $('#chat-feed');
  if (!state.messages.length) {
    feed.innerHTML = `<div class="chat-empty"><div class="big">💬</div>Здесь пока тихо.<br>Напишите первое сообщение!</div>`;
    lastMessageCount = 0;
    return;
  }
  let lastDay = '';
  let prevSender = null; // для группировки подряд идущих сообщений
  feed.innerHTML = state.messages.map((m) => {
    const day = fmtDate(m.created_at);
    const sep = day !== lastDay ? `<div class="day-sep">${esc(day)}</div>` : '';
    if (sep) prevSender = null;
    lastDay = day;

    if (m.type === 'SYSTEM') {
      prevSender = null;
      return `${sep}<div class="msg system"><div class="msg-col"><div class="bubble">${linkify(m.body)}<span class="msg-time">${fmtTime(m.created_at)}</span></div></div></div>`;
    }

    const mine = m.sender_id === state.me.id;
    const compact = prevSender === m.sender_id;
    prevSender = m.sender_id;
    const name = memberName(m.sender_id);
    const avatar = mine ? '' : avatarHtml(m.sender_id, name, memberAvatarUrl(m.sender_id));
    const author = mine || compact ? '' :
      `<div class="msg-author" style="color:${avatarColor(m.sender_id)}">${esc(name)}</div>`;
    return `${sep}
      <div class="msg ${mine ? 'mine' : 'theirs'} ${compact ? 'compact' : ''}">
        ${avatar}
        <div class="msg-col">
          ${author}
          <div class="bubble">${esc(m.body)}<span class="msg-time">${fmtTime(m.created_at)}</span></div>
        </div>
      </div>`;
  }).join('');

  if (state.messages.length !== lastMessageCount) {
    scrollChatToBottom();
    lastMessageCount = state.messages.length;
  }
}

function scrollChatToBottom(force = false) {
  const sc = $('#chat-scroll');
  const nearBottom = sc.scrollHeight - sc.scrollTop - sc.clientHeight < 160;
  if (force || nearBottom) sc.scrollTop = sc.scrollHeight;
}

$('#form-message').addEventListener('submit', async (e) => {
  e.preventDefault();
  const input = $('#message-input');
  const body = input.value.trim();
  if (!body) return;
  input.value = '';
  try {
    await api(`/families/${state.family.id}/messages`, { method: 'POST', body: { body } });
    await refreshAll();
    scrollChatToBottom(true);
  } catch (err) { input.value = body; showError(err); }
});

/* ═══════════════ Безопасность ═══════════════ */
function renderSafety() {
  const myActiveSos = state.events.find((ev) =>
    ev.type === 'SOS' && ev.status === 'ACTIVE' && ev.triggered_by === state.me.id);
  $('#btn-sos').disabled = Boolean(myActiveSos);
  $('#sos-hint').textContent = myActiveSos
    ? 'Ваш сигнал уже отправлен — семья уведомлена'
    : 'Нажмите, если нужна помощь — семья получит уведомление';

  // Активные SOS — крупными карточками.
  const active = state.events.filter((ev) => ev.type === 'SOS' && ['ACTIVE', 'ACKED'].includes(ev.status));
  $('#active-events').innerHTML = active.map((ev) => {
    const mine = ev.triggered_by === state.me.id;
    const deadline = ev.cancel_deadline_at ? parseTs(ev.cancel_deadline_at).getTime() : 0;
    const buttons = [];
    if (canManage() && ev.status === 'ACTIVE') buttons.push(`<button class="btn primary" data-ack="${ev.id}">Принять</button>`);
    if (canManage()) buttons.push(`<button class="btn soft" data-resolve="${ev.id}">Завершить</button>`);
    if (mine && ev.status === 'ACTIVE' && Date.now() < deadline)
      buttons.push(`<button class="btn ghost" data-cancel="${ev.id}">Отменить <span class="countdown" data-deadline="${deadline}"></span></button>`);
    const mapLink = ev.map_url
      ? `<a class="map-link" href="${esc(ev.map_url)}" target="_blank" rel="noopener">📍 Показать на карте</a>` : '';
    return `
      <div class="event-card ${ev.status === 'ACKED' ? 'acked' : ''}">
        <h4>🆘 SOS — ${esc(memberName(ev.triggered_by))}</h4>
        <p class="hint">${fmtDateTime(ev.created_at)}${ev.status === 'ACKED' ? ` · принял: ${esc(memberName(ev.acked_by))}` : ''}</p>
        ${mapLink}
        <div class="row">${buttons.join('')}</div>
      </div>`;
  }).join('');

  // Журнал.
  const list = $('#events-list');
  if (!state.events.length) {
    list.innerHTML = '<li class="events-empty">Событий пока нет — и это хорошо 🌿</li>';
  } else {
    list.innerHTML = state.events.slice(0, 15).map((ev) => `
      <li class="event-row">
        <span class="event-emoji">${EVENT_EMOJI[ev.type] || '📍'}</span>
        <div class="event-text">
          <div>${esc(EVENT_TITLE[ev.type] || ev.type)} — ${esc(memberName(ev.triggered_by))}</div>
          <div class="event-meta">${fmtDateTime(ev.created_at)}</div>
        </div>
        <span class="pill ${ev.status}">${STATUS_RU[ev.status]}</span>
      </li>`).join('');
  }
  updateCountdowns();
}

function updateCountdowns() {
  for (const el of $$('.countdown')) {
    const left = Math.max(0, Math.round((Number(el.dataset.deadline) - Date.now()) / 1000));
    el.textContent = left > 0 ? `(${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')})` : '';
  }
}

$('#active-events').addEventListener('click', async (e) => {
  const actions = [
    ['data-ack', 'ack', 'SOS принят — семья видит, что вы занялись этим'],
    ['data-resolve', 'resolve', 'Событие завершено'],
    ['data-cancel', 'cancel', 'Сигнал отменён'],
  ];
  for (const [attr, action, okMsg] of actions) {
    const btn = e.target.closest(`[${attr}]`);
    if (!btn) continue;
    try {
      await api(`/safety-events/${btn.getAttribute(attr)}/${action}`, { method: 'POST' });
      toast(okMsg, 'success');
      await refreshAll();
    } catch (err) { showError(err); }
    return;
  }
});

$('#btn-sos').addEventListener('click', () => openModal('#modal-sos'));

// Получить координаты, если пользователь разрешит. Никогда не отклоняется:
// при отказе/ошибке/таймауте возвращает null — SOS уходит и без геолокации.
function tryGetLocation() {
  return new Promise((resolve) => {
    if (!('geolocation' in navigator)) return resolve(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lon: pos.coords.longitude }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 }
    );
  });
}

$('#btn-confirm-sos').addEventListener('click', async () => {
  const note = $('#sos-note').value.trim();
  const btn = $('#btn-confirm-sos');
  btn.disabled = true;
  btn.textContent = 'Определяем место…';
  const loc = await tryGetLocation();
  btn.textContent = 'Отправить SOS';
  btn.disabled = false;
  try {
    await api(`/families/${state.family.id}/safety/sos`, {
      method: 'POST',
      body: { note: note || null, lat: loc && loc.lat, lon: loc && loc.lon },
    });
    closeModals();
    $('#sos-note').value = '';
    toast(loc ? 'SOS отправлен с местоположением' : 'SOS отправлен — семья уведомлена', 'success');
    await refreshAll();
  } catch (err) { showError(err); }
});

$('#btn-status-home').addEventListener('click', () => sendStatus('HOME', 'Семья знает: вы дома 🏠'));
$('#btn-status-ok').addEventListener('click', () => sendStatus('OK', 'Семья знает: у вас всё хорошо 👌'));
async function sendStatus(type, okMsg) {
  try {
    await api(`/families/${state.family.id}/safety/status`, { method: 'POST', body: { type } });
    toast(okMsg, 'success');
    await refreshAll();
  } catch (err) { showError(err); }
}

/* ═══════════════ Уведомления ═══════════════ */
function renderNotifications() {
  const unread = state.notifications.filter((n) => !n.read_at).length;
  const badge = $('#notif-badge');
  badge.classList.toggle('hidden', unread === 0);
  badge.textContent = unread > 9 ? '9+' : unread;

  const list = $('#notifs-list');
  if (!state.notifications.length) {
    list.innerHTML = '<li class="notifs-empty">Уведомлений пока нет</li>';
    return;
  }
  list.innerHTML = state.notifications.map((n) => `
    <li class="notif ${n.read_at ? '' : 'unread'}" data-notif="${n.id}" ${n.read_at ? '' : 'title="Нажмите, чтобы отметить прочитанным"'}>
      <h4>${esc(n.title)}</h4>
      ${n.body ? `<p>${esc(n.body)}</p>` : ''}
      <div class="event-meta">${fmtDateTime(n.created_at)}</div>
    </li>`).join('');
}

$('#notifs-list').addEventListener('click', async (e) => {
  const item = e.target.closest('.notif.unread');
  if (!item) return;
  try {
    await api(`/notifications/${item.dataset.notif}/read`, { method: 'POST' });
    await refreshAll();
  } catch (err) { showError(err); }
});

function toggleDrawer(open) {
  $('#drawer-notifs').classList.toggle('hidden', !open);
  $('#drawer-backdrop').classList.toggle('hidden', !open);
}
$('#btn-bell').addEventListener('click', () => toggleDrawer(true));
$('#btn-close-drawer').addEventListener('click', () => toggleDrawer(false));
$('#drawer-backdrop').addEventListener('click', () => toggleDrawer(false));

/* ═══════════════ Приглашения: ссылка + QR ═══════════════ */
let inviteLink = '';
let inviteCode = '';

$('#btn-invite').addEventListener('click', () => {
  $('#invite-step-form').classList.remove('hidden');
  $('#invite-step-code').classList.add('hidden');
  openModal('#modal-invite');
});

$('#btn-create-invite').addEventListener('click', async () => {
  try {
    const invite = await api(`/families/${state.family.id}/invites`, {
      method: 'POST', body: { role: $('#invite-role').value },
    });
    inviteCode = invite.code;
    // Адрес берём из настроек сервера (FAMILY_CELL_BASE_URL): QR должен
    // содержать адрес, доступный с других устройств, а не 127.0.0.1.
    let origin = location.origin;
    try {
      const cfg = await api('/meta/config');
      if (cfg.base_url) origin = cfg.base_url.replace(/\/+$/, '');
    } catch { /* нет конфига — используем адрес из строки браузера */ }
    inviteLink = `${origin}/?invite=${encodeURIComponent(invite.code)}`;
    $('#invite-link-value').textContent = inviteLink;
    $('#invite-code-value').textContent = invite.code;
    const ok = window.QR.draw($('#invite-qr'), inviteLink, 6);
    $('.qr-wrap').classList.toggle('hidden', !ok);
    $('#invite-step-form').classList.add('hidden');
    $('#invite-step-code').classList.remove('hidden');
  } catch (err) { showError(err); }
});

async function copyText(text, okMsg) {
  try {
    await navigator.clipboard.writeText(text);
    toast(okMsg, 'success');
  } catch {
    toast('Не удалось скопировать — выделите текст вручную', 'error');
  }
}
$('#btn-copy-invite').addEventListener('click', () => copyText(inviteLink, 'Ссылка скопирована 📋'));
$('#btn-copy-code').addEventListener('click', () => copyText(inviteCode, 'Код скопирован 📋'));

/* ═══════════════ Модальные окна ═══════════════ */
function openModal(sel) { $(sel).classList.remove('hidden'); }
function closeModals() { $$('.modal').forEach((m) => m.classList.add('hidden')); }
$$('.modal').forEach((m) => m.addEventListener('click', (e) => {
  if (e.target === m || e.target.closest('[data-close]')) closeModals();
}));
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { closeModals(); toggleDrawer(false); } });

/* ═══════════════ Мобильные вкладки ═══════════════ */
function setView(view) {
  if (!['family', 'chat', 'safety'].includes(view)) return;
  document.body.dataset.view = view;
  $$('.tabbar button').forEach((b) => b.classList.toggle('active', b.dataset.goto === view));
  if (view === 'chat') scrollChatToBottom(true);
}
$$('.tabbar button').forEach((btn) => btn.addEventListener('click', () => setView(btn.dataset.goto)));

/* ═══════════════ Service worker (офлайн + установка на телефон) ═══════════════ */
if ('serviceWorker' in navigator) {
  // Работает только в secure context (https или localhost) — иначе тихо пропускаем.
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}

/* ═══════════════ Web Push ═══════════════ */
const pushSupported = () =>
  'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;

function urlBase64ToUint8Array(base64) {
  const padding = '='.repeat((4 - (base64.length % 4)) % 4);
  const b64 = (base64 + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(b64);
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

async function pushState() {
  // Возвращает 'unsupported' | 'unavailable' | 'on' | 'off'.
  if (!pushSupported()) return 'unsupported';
  let key;
  try { key = (await api('/push/vapid-public-key')).public_key; }
  catch { return 'unavailable'; }
  if (!key) return 'unavailable';
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  return sub ? 'on' : 'off';
}

async function enablePush() {
  const { public_key: key } = await api('/push/vapid-public-key');
  if (!key) throw new Error('Push не настроен на сервере');
  const perm = await Notification.requestPermission();
  if (perm !== 'granted') throw new Error('Разрешение на уведомления не выдано');
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(key),
  });
  const json = sub.toJSON();
  await api('/push/subscribe', { method: 'POST', body: {
    endpoint: json.endpoint, keys: { p256dh: json.keys.p256dh, auth: json.keys.auth },
  }});
}

async function disablePush() {
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  if (sub) {
    await api('/push/unsubscribe', { method: 'POST', body: { endpoint: sub.endpoint } }).catch(() => {});
    await sub.unsubscribe().catch(() => {});
  }
}

async function refreshPushUi() {
  const st = await pushState();
  const row = $('#push-row');
  const sep = $('.push-sep');
  const show = st === 'on' || st === 'off';
  row.classList.toggle('hidden', !show);
  sep.classList.toggle('hidden', !show);
  if (!show) return;
  const btn = $('#btn-push-toggle');
  if (st === 'on') {
    $('#push-status').textContent = 'Включены на этом устройстве';
    btn.textContent = 'Выключить';
    btn.dataset.action = 'off';
  } else {
    $('#push-status').textContent = 'Сигналы SOS и сообщения на это устройство';
    btn.textContent = 'Включить';
    btn.dataset.action = 'on';
  }
}

$('#btn-push-toggle').addEventListener('click', async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    if (btn.dataset.action === 'on') {
      await enablePush();
      toast('Push-уведомления включены 🔔', 'success');
    } else {
      await disablePush();
      toast('Push-уведомления выключены', 'success');
    }
    await refreshPushUi();
  } catch (err) { showError(err); }
  btn.disabled = false;
});

/* ═══════════════ SuperAdmin Console ═══════════════ */
const ADMIN_PAGE = 50;
const adminState = {
  tab: 'dash',
  users: { items: [], total: 0, offset: 0, q: '' },
  families: { items: [], total: 0, offset: 0, q: '' },
  audit: { items: [], total: 0, offset: 0, q: '' },
};

const STAT_LABELS = {
  users_total: 'Пользователей', users_active: 'Активных', users_blocked: 'Заблокировано',
  superadmins: 'Суперадминов', users_new_7d: 'Новых за 7 дней',
  families_total: 'Семей', families_new_7d: 'Новых семей за 7 дней',
  members_active: 'Активных участий', messages_total: 'Сообщений',
  sos_active: 'Активных SOS', push_subscriptions: 'Push-подписок',
};

function openAdmin() {
  closeModals();
  showScreen('admin');
  setAdminTab('dash');
}

function setAdminTab(tab) {
  adminState.tab = tab;
  $$('#admin-tabs button').forEach((b) => b.classList.toggle('active', b.dataset.atab === tab));
  $$('.admin-pane').forEach((p) => p.classList.toggle('hidden', p.dataset.apane !== tab));
  if (tab === 'dash') loadDash();
  else if (tab === 'users') loadUsers();
  else if (tab === 'families') loadFamilies();
  else if (tab === 'audit') loadAudit();
}

$('#admin-tabs').addEventListener('click', (e) => {
  const btn = e.target.closest('button[data-atab]');
  if (btn) setAdminTab(btn.dataset.atab);
});
$('#btn-open-admin').addEventListener('click', openAdmin);
$('#btn-admin-back').addEventListener('click', () => { showScreen('app'); });
$('#btn-admin-logout').addEventListener('click', logout);

function adminPager(container, st, reload) {
  if (st.total <= ADMIN_PAGE) { container.innerHTML = ''; return; }
  const from = st.offset + 1;
  const to = Math.min(st.offset + ADMIN_PAGE, st.total);
  const prevDis = st.offset === 0 ? 'disabled' : '';
  const nextDis = to >= st.total ? 'disabled' : '';
  container.innerHTML = `
    <button class="btn small soft" data-page="prev" ${prevDis}>← Назад</button>
    <span class="pager-info">${from}–${to} из ${st.total}</span>
    <button class="btn small soft" data-page="next" ${nextDis}>Вперёд →</button>`;
  container.onclick = (e) => {
    const b = e.target.closest('button[data-page]');
    if (!b || b.disabled) return;
    st.offset += b.dataset.page === 'next' ? ADMIN_PAGE : -ADMIN_PAGE;
    if (st.offset < 0) st.offset = 0;
    reload();
  };
}

/* ── Дашборд ── */
async function loadDash() {
  try {
    const s = await api('/admin/stats');
    const cells = Object.keys(STAT_LABELS).map((k) =>
      `<div class="stat-card"><div class="stat-num">${esc(s[k])}</div><div class="stat-label">${STAT_LABELS[k]}</div></div>`);
    cells.push(`<div class="stat-card ${s.push_enabled ? 'ok' : 'off'}"><div class="stat-num">${s.push_enabled ? '✓' : '—'}</div><div class="stat-label">Push настроен</div></div>`);
    cells.push(`<div class="stat-card ${s.smtp_configured ? 'ok' : 'off'}"><div class="stat-num">${s.smtp_configured ? '✓' : '—'}</div><div class="stat-label">SMTP настроен</div></div>`);
    $('#stat-grid').innerHTML = cells.join('');
  } catch (err) { showError(err); }
}

/* ── Пользователи ── */
async function loadUsers() {
  const st = adminState.users;
  try {
    const qs = `limit=${ADMIN_PAGE}&offset=${st.offset}` + (st.q ? `&q=${encodeURIComponent(st.q)}` : '');
    const page = await api(`/admin/users?${qs}`);
    st.items = page.items; st.total = page.total;
    renderUsers();
  } catch (err) { showError(err); }
}

function userBadges(u) {
  let b = '';
  if (u.is_superadmin) b += '<span class="admin-badge sa">🛡 админ</span>';
  if (!u.is_active) b += '<span class="admin-badge blocked">заблокирован</span>';
  return b;
}

function renderUsers() {
  const st = adminState.users;
  if (!st.items.length) { $('#users-list').innerHTML = '<div class="admin-empty">Ничего не найдено</div>'; }
  else $('#users-list').innerHTML = st.items.map((u) => `
    <div class="admin-row" data-uid="${u.id}">
      ${avatarHtml(u.id, u.display_name, u.avatar_url)}
      <div class="admin-row-main">
        <div class="admin-row-title">${esc(u.display_name)} ${userBadges(u)}</div>
        <div class="admin-row-sub">${esc(u.email)} · семей: ${u.families_count} · ${fmtDate(u.created_at)}</div>
      </div>
      <div class="admin-row-actions">
        <button class="btn tiny soft" data-act="user-detail">Детали</button>
        <button class="btn tiny soft" data-act="user-reset">Сброс пароля</button>
        <button class="btn tiny ${u.is_active ? 'warn' : 'ok'}" data-act="user-block">${u.is_active ? 'Заблокировать' : 'Разблокировать'}</button>
        <button class="btn tiny danger" data-act="user-delete">Удалить</button>
      </div>
    </div>`).join('');
  adminPager($('#users-pager'), st, loadUsers);
}

$('#users-list').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-act]');
  if (!btn) return;
  const id = +e.target.closest('.admin-row').dataset.uid;
  const u = adminState.users.items.find((x) => x.id === id);
  const act = btn.dataset.act;
  try {
    if (act === 'user-detail') return showUserDetail(id);
    if (act === 'user-reset') {
      const r = await api(`/admin/users/${id}/reset-password`, { method: 'POST' });
      await copyText(r.reset_url, 'Ссылка сброса скопирована 📋');
      return;
    }
    if (act === 'user-block') {
      const block = u.is_active;
      await api(`/admin/users/${id}/${block ? 'block' : 'unblock'}`, { method: 'POST' });
      toast(block ? 'Пользователь заблокирован' : 'Пользователь разблокирован', 'success');
      return loadUsers();
    }
    if (act === 'user-delete') {
      if (!confirm(`Удалить пользователя «${u.display_name}» (${u.email})? Действие необратимо.`)) return;
      await api(`/admin/users/${id}`, { method: 'DELETE' });
      toast('Пользователь удалён', 'success');
      return loadUsers();
    }
  } catch (err) { showError(err); }
});

$('#users-search').addEventListener('input', (e) => {
  adminState.users.q = e.target.value.trim();
  adminState.users.offset = 0;
  clearTimeout(adminState.users._t);
  adminState.users._t = setTimeout(loadUsers, 300);
});

async function showUserDetail(id) {
  try {
    const u = await api(`/admin/users/${id}`);
    const rows = u.memberships.length
      ? u.memberships.map((m) => `<li>${esc(m.family_name)} — <span class="chip ${m.role}">${ROLE_RU[m.role]}</span> <span class="hint">с ${fmtDate(m.joined_at)}</span></li>`).join('')
      : '<li class="hint">Не состоит ни в одной семье</li>';
    $('#admin-detail-body').innerHTML = `
      <div class="detail-head">${avatarHtml(u.id, u.display_name, u.avatar_url, 'big')}
        <div><h3>${esc(u.display_name)} ${userBadges(u)}</h3><p class="hint">${esc(u.email)}</p></div></div>
      <p class="hint">Зарегистрирован: ${fmtDateTime(u.created_at)} · ID ${u.id}</p>
      <h4>Семьи (${u.memberships.length})</h4>
      <ul class="detail-list">${rows}</ul>`;
    openModal('#modal-admin-detail');
  } catch (err) { showError(err); }
}

/* ── Семьи ── */
async function loadFamilies() {
  const st = adminState.families;
  try {
    const qs = `limit=${ADMIN_PAGE}&offset=${st.offset}` + (st.q ? `&q=${encodeURIComponent(st.q)}` : '');
    const page = await api(`/admin/families?${qs}`);
    st.items = page.items; st.total = page.total;
    renderFamilies();
  } catch (err) { showError(err); }
}

function renderFamilies() {
  const st = adminState.families;
  if (!st.items.length) { $('#families-list').innerHTML = '<div class="admin-empty">Ничего не найдено</div>'; }
  else $('#families-list').innerHTML = st.items.map((f) => `
    <div class="admin-row" data-fid="${f.id}">
      <span class="avatar" style="background:${avatarColor(f.id)}">${esc((f.name[0] || '?').toUpperCase())}</span>
      <div class="admin-row-main">
        <div class="admin-row-title">${esc(f.name)}</div>
        <div class="admin-row-sub">участников: ${f.members_count} · сообщений: ${f.messages_count} · владелец: ${esc(f.owners.join(', ') || '—')}</div>
      </div>
      <div class="admin-row-actions">
        <button class="btn tiny soft" data-act="family-detail">Детали</button>
        <button class="btn tiny danger" data-act="family-delete">Удалить</button>
      </div>
    </div>`).join('');
  adminPager($('#families-pager'), st, loadFamilies);
}

$('#families-list').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-act]');
  if (!btn) return;
  const id = +e.target.closest('.admin-row').dataset.fid;
  const f = adminState.families.items.find((x) => x.id === id);
  try {
    if (btn.dataset.act === 'family-detail') return showFamilyDetail(id);
    if (btn.dataset.act === 'family-delete') {
      if (!confirm(`Удалить семью «${f.name}» со всем чатом, событиями и приглашениями? Действие необратимо.`)) return;
      await api(`/admin/families/${id}`, { method: 'DELETE' });
      toast('Семья удалена', 'success');
      return loadFamilies();
    }
  } catch (err) { showError(err); }
});

$('#families-search').addEventListener('input', (e) => {
  adminState.families.q = e.target.value.trim();
  adminState.families.offset = 0;
  clearTimeout(adminState.families._t);
  adminState.families._t = setTimeout(loadFamilies, 300);
});

async function showFamilyDetail(id) {
  try {
    const f = await api(`/admin/families/${id}`);
    const rows = f.members.map((m) => `<li>${avatarHtml(m.user_id, m.display_name, null)} <span>${esc(m.display_name || ('#' + m.user_id))}</span> <span class="chip ${m.role}">${ROLE_RU[m.role]}</span> <span class="hint">${esc(m.email)}</span></li>`).join('');
    $('#admin-detail-body').innerHTML = `
      <h3>${esc(f.name)}</h3>
      <p class="hint">ID ${f.id} · создана ${fmtDateTime(f.created_at)} · сообщений: ${f.messages_count}</p>
      <h4>Участники (${f.members_count})</h4>
      <ul class="detail-list members-detail">${rows || '<li class="hint">Нет активных участников</li>'}</ul>`;
    openModal('#modal-admin-detail');
  } catch (err) { showError(err); }
}

/* ── Аудит ── */
async function loadAudit() {
  const st = adminState.audit;
  try {
    const qs = `limit=${ADMIN_PAGE}&offset=${st.offset}` + (st.q ? `&action=${encodeURIComponent(st.q)}` : '');
    const page = await api(`/admin/audit?${qs}`);
    st.items = page.items; st.total = page.total;
    renderAudit();
  } catch (err) { showError(err); }
}

function renderAudit() {
  const st = adminState.audit;
  if (!st.items.length) { $('#audit-list').innerHTML = '<div class="admin-empty">Записей нет</div>'; }
  else $('#audit-list').innerHTML = st.items.map((a) => {
    const meta = a.meta && Object.keys(a.meta).length ? ' · ' + esc(JSON.stringify(a.meta)) : '';
    const who = a.actor_email ? esc(a.actor_email) : (a.actor_user_id ? 'user#' + a.actor_user_id : 'система');
    const fam = a.family_id ? ` · семья #${a.family_id}` : '';
    return `<div class="audit-row">
      <code class="audit-action">${esc(a.action)}</code>
      <div class="admin-row-sub">${who}${fam}${meta}</div>
      <div class="audit-time">${fmtDateTime(a.created_at)}</div>
    </div>`;
  }).join('');
  adminPager($('#audit-pager'), st, loadAudit);
}

$('#audit-search').addEventListener('input', (e) => {
  adminState.audit.q = e.target.value.trim();
  adminState.audit.offset = 0;
  clearTimeout(adminState.audit._t);
  adminState.audit._t = setTimeout(loadAudit, 300);
});

/* ═══════════════ Старт ═══════════════ */
(async function init() {
  // ?invite=КОД — приглашение; ?reset=ТОКЕН — сброс пароля из письма;
  // #token=…, #view=… — отладочные параметры.
  const search = new URLSearchParams(location.search);
  const hash = new URLSearchParams(location.hash.slice(1));
  const invite = search.get('invite');
  const reset = search.get('reset');
  const hashToken = hash.get('token');
  const view = hash.get('view');
  if (invite) localStorage.setItem('fc_pending_invite', invite);
  if (hashToken) localStorage.setItem('fc_token', hashToken);
  if (invite || reset || hashToken || view) history.replaceState(null, '', location.pathname);
  if (view) setView(view);

  if (reset) {
    resetToken = reset;
    showScreen('auth');
    showAuthForm('reset');
    return;
  }

  state.token = localStorage.getItem('fc_token');
  if (!state.token) {
    if (localStorage.getItem('fc_pending_invite')) $('#invite-banner').classList.remove('hidden');
    showScreen('auth');
    return;
  }
  try {
    await loadSession();
  } catch {
    logout();
  }
})();
