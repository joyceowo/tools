'use strict';
const $ = id => document.getElementById(id);
const state = {mode: 'recent', events: [], members: [], me: null, editing: null, busy: false, connected: false};
const form = $('event-form');
let transport;
const tg = window.Telegram?.WebApp;
function node(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function message(text, error = false) { $('status').textContent = text; $('status').classList.toggle('error', error); }
function setBusy(value) {
  state.busy = value;
  for (const el of document.querySelectorAll('.filters button, .filters input, .filters select, #refresh, #add')) el.disabled = value || !state.connected;
}
async function api(action, extra = {}) { return transport.call({action, initData: tg.initData, ...extra}); }
function badge(member, unavailable = false) {
  const e = node('span', 'badge'); const dot = node('i', 'member-dot');
  dot.style.backgroundColor = /^#[a-f\d]{6}$/i.test(member.Color) ? member.Color : '#475569';
  e.append(dot, document.createTextNode(member.Name + (unavailable ? '（不可用）' : ''))); return e;
}
function findMember(id) { return state.members.find(m => m.UserID === id) || {UserID: id, Name: '未知成員', Color: '#475569', Available: false}; }
function updateFilter() {
  const selected = $('member').value;
  $('member').replaceChildren(new Option('全部成員', ''));
  state.members.forEach(m => $('member').add(new Option(m.Name + (m.Available ? '' : '（不可用）'), m.UserID)));
  if (state.members.some(m => m.UserID === selected)) $('member').value = selected;
}
function displayDate(date) { const d = new Date(date + 'T00:00:00+08:00'); return new Intl.DateTimeFormat('zh-TW', {timeZone: 'Asia/Taipei', month: 'long', day: 'numeric', weekday: 'short'}).format(d); }
function render() {
  $('count').textContent = state.events.length;
  $('range-label').textContent = state.mode === 'recent' ? 'UPCOMING · 30 DAYS' : state.mode === 'month' ? $('month').value : $('month').value + ' 起 · 連續六個月';
  const container = $('events'); container.replaceChildren();
  if (!state.events.length) {
    const e = node('div', 'empty'); e.append(node('span', '', '◷'), node('h3', '', '此範圍無預定行程'), node('p', '', '新增一筆，安排下一個值得期待的日子。')); container.append(e);
  }
  let previous = '';
  state.events.forEach(event => {
    if (event.Date !== previous) { container.append(node('h3', 'day-heading', displayDate(event.Date))); previous = event.Date; }
    const card = node('button', 'event-card'); card.type = 'button';
    card.setAttribute('aria-label', '編輯 ' + event.Title);
    const time = node('span', 'event-time', event.Time || '全天');
    const body = node('span', 'event-body'); body.append(node('strong', 'event-title', event.Title));
    const people = node('span', 'event-people'); event.Members.forEach(id => { const m = findMember(id); people.append(badge(m, !m.Available)); }); body.append(people);
    if (event.Note) body.append(node('span', 'event-note', event.Note));
    card.append(time, body, node('span', 'event-arrow', '›')); card.addEventListener('click', () => openEditor(event)); container.append(card);
  });
  renderMonth();
}
function renderMonth() {
  const grid = $('month-grid'); grid.hidden = state.mode !== 'month'; grid.replaceChildren();
  if (grid.hidden) return;
  ['日', '一', '二', '三', '四', '五', '六'].forEach(day => grid.append(node('span', 'weekday', day)));
  const [year, month] = $('month').value.split('-').map(Number);
  const first = new Date(Date.UTC(year, month - 1, 1)).getUTCDay();
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate();
  for (let n = 0; n < first; n++) grid.append(node('span', 'calendar-blank'));
  for (let day = 1; day <= days; day++) {
    const date = $('month').value + '-' + String(day).padStart(2, '0');
    const cell = node('div', 'calendar-day' + (date === state.today ? ' today' : '')); cell.append(node('span', '', String(day)));
    const dots = node('div', 'calendar-dots');
    const ids = new Set(state.events.filter(e => e.Date === date).flatMap(e => e.Members));
    ids.forEach(id => { const m = findMember(id); const dot = node('i', 'member-dot'); dot.style.backgroundColor = m.Color; dot.title = m.Name; dots.append(dot); });
    cell.append(dots); grid.append(cell);
  }
}
async function load() {
  if (!state.connected || state.busy) return;
  setBusy(true); message('正在讀取行程…');
  try {
    const result = await api('list', {query: {mode: state.mode, month: $('month').value, member: $('member').value}});
    state.events = result.events; state.members = result.members; updateFilter(); render(); message('資料已更新 · 台灣時間');
  } catch (e) { message(e.message, true); }
  finally { setBusy(false); }
}
function openEditor(event = null) {
  if (!state.connected || state.busy) return;
  state.editing = event; form.reset(); $('form-error').textContent = '';
  $('editor-title').textContent = event ? '編輯行程' : '新增行程';
  form.elements.title.value = event?.Title || '';
  form.elements.date.value = event?.Date || state.today;
  form.elements.time.value = event?.Time || ''; form.elements.allDay.checked = !event?.Time;
  form.elements.time.disabled = form.elements.allDay.checked;
  form.elements.note.value = event?.Note || '';
  $('delete').hidden = !event; $('delete').disabled = false; $('save').disabled = false;
  const selected = new Set(event ? event.Members : [state.me.UserID]);
  $('participants').replaceChildren();
  state.members.filter(m => m.Available || selected.has(m.UserID)).forEach(m => {
    const label = node('label', 'participant'); const input = document.createElement('input'); input.type = 'checkbox'; input.name = 'participant'; input.value = m.UserID; input.checked = selected.has(m.UserID);
    if (!m.Available) input.addEventListener('change', () => { if (!input.checked) input.disabled = true; });
    label.append(input, badge(m, !m.Available)); $('participants').append(label);
  });
  $('editor').showModal();
}
function editorBusy(busy) {
  $('editor').dataset.busy = String(busy);
  for (const el of form.querySelectorAll('button, input, textarea')) {
    if (busy) { el.dataset.wasDisabled = String(el.disabled); el.disabled = true; }
    else { el.disabled = el.dataset.wasDisabled === 'true'; delete el.dataset.wasDisabled; }
  }
}
async function mutate(action) {
  const event = state.editing;
  const extra = event ? {eventId: event.EventID, version: event.UpdatedAt} : {};
  if (action === 'save') {
    const ids = Array.from(form.querySelectorAll('input[name=participant]:checked'), e => e.value);
    if (!ids.length) { $('form-error').textContent = '請至少選擇一位參與成員。'; return; }
    if (!form.elements.allDay.checked && !form.elements.time.value) { $('form-error').textContent = '請指定時間，或勾選全天行程。'; return; }
    extra.event = {Title: form.elements.title.value, Date: form.elements.date.value, Time: form.elements.allDay.checked ? '' : form.elements.time.value, Members: ids, Note: form.elements.note.value};
  } else if (!window.confirm('確定刪除「' + event.Title + '」？刪除後無法復原。')) return;
  editorBusy(true); $('form-error').textContent = '';
  let success = false;
  try { await api(action, extra); success = true; }
  catch (e) { $('form-error').textContent = e.message; if (e.code === 'CONFLICT') state.conflict = true; }
  finally { editorBusy(false); }
  if (success) { $('editor').close(); await load(); }
  else if (state.conflict) { $('save').disabled = true; $('delete').disabled = true; state.conflict = false; }
}
form.addEventListener('submit', e => { e.preventDefault(); if (form.reportValidity()) mutate('save'); });
$('delete').addEventListener('click', () => mutate('delete'));
form.elements.allDay.addEventListener('change', () => { form.elements.time.disabled = form.elements.allDay.checked; });
for (const id of ['close', 'cancel']) $(id).addEventListener('click', () => { if ($('editor').dataset.busy !== 'true') $('editor').close(); });
$('editor').addEventListener('cancel', e => { if ($('editor').dataset.busy === 'true') e.preventDefault(); });
$('add').addEventListener('click', () => openEditor()); $('refresh').addEventListener('click', load);
$('member').addEventListener('change', load); $('month').addEventListener('change', () => { if ($('month').value) load(); });
document.querySelectorAll('[data-mode]').forEach(button => button.addEventListener('click', () => {
  if (!state.connected || state.busy) return;
  state.mode = button.dataset.mode;
  document.querySelectorAll('[data-mode]').forEach(b => { b.classList.toggle('selected', b === button); b.setAttribute('aria-pressed', String(b === button)); });
  $('month-label').hidden = state.mode === 'recent'; load();
}));
(async () => {
  setBusy(true);
  const parts = new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Taipei', year: 'numeric', month: '2-digit', day: '2-digit'}).formatToParts(new Date());
  const part = type => parts.find(p => p.type === type).value;
  state.today = part('year') + '-' + part('month') + '-' + part('day'); $('month').value = state.today.slice(0, 7);
  $('stamp-month').textContent = part('month') + ' 月'; $('stamp-day').textContent = part('day');
  try {
    if (!tg?.initData) throw new Error('請從 Telegram 的 Mini App 入口開啟行事曆；一般瀏覽器無法登入。');
    tg.ready(); tg.expand();
    transport = new CalendarTransport(window.CALENDAR_CONFIG.backendUrl);
    const result = await api('bootstrap');
    if (result.approvalRequired) {
      $('identity').textContent = '帳號等待核准或已停用';
      $('events').replaceChildren(node('div', 'empty', '請管理者在 Google Sheets 的 Members 工作表將您的 Active 設為 TRUE，完成後關閉並重新開啟行事曆。'));
      message('已完成登錄。帳號尚未核准或已停用，請聯絡管理者。');
      return;
    }
    state.me = result.me; state.members = result.members; state.today = result.today;
    $('identity').textContent = result.me.Name + '，一起安排下一個日子。'; updateFilter(); state.connected = true;
  } catch (e) { message(e.message, true); }
  finally { setBusy(false); }
  if (state.connected) await load();
})();


