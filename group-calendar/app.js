'use strict';
const $ = id => document.getElementById(id);
const model = window.CalendarModel;
const state = {mode: 'recent', month: '', events: [], pool: [], coverage: null, updatedAt: 0, members: [], me: null, editing: null, fetching: false, mutating: false, connected: false};
const form = $('event-form');
const tg = window.Telegram?.WebApp;
function applyTheme() {
  if (tg?.colorScheme === 'light' || tg?.colorScheme === 'dark') document.documentElement.dataset.theme = tg.colorScheme;
}
applyTheme();
if (typeof tg?.onEvent === 'function') tg.onEvent('themeChanged', applyTheme);
let transport;
const FRESH_MS = 60000;
function node(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function todayTaipei() {
  const parts = new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const p = type => parts.find(x => x.type === type).value;
  return p('year') + '-' + p('month') + '-' + p('day');
}
function message(text, error = false) { $('status').textContent = text; $('status').classList.toggle('error', error); }
function controls() {
  document.querySelectorAll('.filters button, .filters select').forEach(el => { el.disabled = !state.connected || state.mutating; });
  $('refresh').disabled = !state.connected || state.fetching || state.mutating;
  $('add').disabled = !state.connected || state.fetching || state.mutating;
  const step = state.mode === 'half' ? 6 : 1;
  $('prev-month').disabled ||= state.month < model.monthAdd('1901-01', step);
  $('next-month').disabled ||= state.month > model.monthAdd('9998-12', -step);
}
async function api(action, extra = {}) { return transport.call({action, initData: tg.initData, ...extra}); }
function memberLabel(member, unavailable = false) {
  const e = node('span', 'member-label'), dot = node('i', 'member-dot');
  dot.style.backgroundColor = /^#[a-f\d]{6}$/i.test(member.Color) ? member.Color : '#475569';
  e.append(dot, document.createTextNode(member.Name + (unavailable ? '（不可用）' : ''))); return e;
}
function findMember(id) { return state.members.find(m => m.UserID === id) || {UserID:id,Name:'未知成員',Color:'#475569',Available:false}; }
function updateFilter() {
  const selected = $('member').value;
  $('member').replaceChildren(new Option('全部成員', ''));
  state.members.forEach(m => $('member').add(new Option(m.Name + (m.Available ? '' : '（不可用）'), m.UserID)));
  if (state.members.some(m => m.UserID === selected)) $('member').value = selected;
}
function displayDate(date) {
  return new Intl.DateTimeFormat('zh-TW', {timeZone:'Asia/Taipei',year:'numeric',month:'long',day:'numeric',weekday:'short'}).format(new Date(date + 'T00:00:00+08:00'));
}
function compactDate(date) { return date.slice(0,4) === state.today.slice(0,4) ? date.slice(5).replace('-', '/') : date.replaceAll('-', '/'); }
function monthLabel(month) { const [y,m] = month.split('-'); return y + ' 年 ' + Number(m) + ' 月'; }
function interval() { state.today = todayTaipei(); return model.range(state.mode, state.month, state.today); }
function render() {
  state.events = model.select(state.pool, interval(), $('member').value);
  $('count').textContent = state.events.length + ' 筆';
  $('view-title').textContent = state.mode === 'recent' ? '近期行程' : state.mode === 'month' ? '月份行程' : '半年行程';
  $('month-navigation').hidden = state.mode === 'recent';
  $('month-caption').textContent = state.mode === 'half' ? monthLabel(state.month) + ' — ' + monthLabel(model.monthAdd(state.month, 5)) : monthLabel(state.month);
  $('prev-month').setAttribute('aria-label', state.mode === 'half' ? '前六個月' : '上一個月');
  $('next-month').setAttribute('aria-label', state.mode === 'half' ? '後六個月' : '下一個月');
  const container = $('events'); container.replaceChildren();
  if (!state.events.length) {
    const empty = node('div', 'empty'); empty.append(node('h3', '', state.fetching ? '正在載入此範圍行程' : '此範圍無預定行程'), node('p', '', '點「新增行程」開始安排。')); container.append(empty);
  }
  let previous = '';
  state.events.forEach(event => {
    if (event.StartDate !== previous) { container.append(node('h3', 'day-heading', displayDate(event.StartDate))); previous = event.StartDate; }
    const card = node('button', 'event-card'); card.type = 'button'; card.disabled = state.mutating;
    card.setAttribute('aria-label', '編輯 ' + event.Title);
    const body = node('span', 'event-body'); body.append(node('strong', 'event-title', event.Title));
    const date = event.StartDate === event.EndDate ? compactDate(event.StartDate) : compactDate(event.StartDate) + ' — ' + compactDate(event.EndDate);
    body.append(node('span', 'event-date', date + ' · ' + (event.Time || '全天')));
    const people = node('span', 'event-people'); event.Members.forEach(id => { const m = findMember(id); people.append(memberLabel(m, !m.Available)); }); body.append(people);
    if (event.Note) body.append(node('span', 'event-note', event.Note));
    card.append(body); card.addEventListener('click', () => openEditor(event)); container.append(card);
  });
  renderMonth(); controls();
}
function renderMonth() {
  const grid = $('month-grid'); grid.hidden = state.mode !== 'month'; grid.replaceChildren(); if (grid.hidden) return;
  ['日','一','二','三','四','五','六'].forEach(day => grid.append(node('span', 'weekday', day)));
  const [year,month] = state.month.split('-').map(Number);
  const first = new Date(Date.UTC(year,month - 1,1)).getUTCDay(), days = new Date(Date.UTC(year,month,0)).getUTCDate();
  for (let n=0;n<first;n++) grid.append(node('span','calendar-blank'));
  for (let day=1;day<=days;day++) {
    const date = state.month + '-' + String(day).padStart(2,'0');
    const cell = node('div','calendar-day' + (date === state.today ? ' today' : '')); cell.append(node('span','',String(day)));
    const dots = node('div','calendar-dots');
    const ids = new Set(state.events.filter(e => e.StartDate <= date && e.EndDate >= date).flatMap(e => e.Members));
    ids.forEach(id => { const m=findMember(id), dot=node('i','member-dot'); dot.style.backgroundColor=m.Color; dot.title=m.Name; dots.append(dot); });
    cell.append(dots); grid.append(cell);
  }
}
function blockAccess(error) {
  if (!['AUTH','AUTH_EXPIRED','APPROVAL_REQUIRED','DISABLED'].includes(error.code)) return false;
  state.connected=false;state.pool=[];state.events=[];state.members=[];state.coverage=null;state.me=null;
  $('editor').close();updateFilter();render();message(error.message,true);return true;
}
function acceptSnapshot(result) {
  if (result.schemaVersion !== 2 || !Array.isArray(result.events) || !result.coverage) throw new Error('後端版本尚未更新，請先部署新版 Apps Script，再重新開啟行事曆。');
  state.pool=result.events;state.coverage=result.coverage;state.members=result.members;state.updatedAt=Date.now();
  updateFilter();
}
async function load(force = false) {
  if (!state.connected || state.mutating) return;
  render();
  if (!force && model.covered(state.coverage,interval()) && Date.now()-state.updatedAt<FRESH_MS) return;
  if (state.fetching) return;
  state.fetching=true;controls();message(state.pool.length ? '目前顯示已載入資料，正在同步…' : '正在讀取行程…');
  let succeeded=false;
  try {
    const result=await api('list',{query:{mode:'window',month:state.mode==='recent'?state.today.slice(0,7):state.month}});
    acceptSnapshot(result);succeeded=true;message('資料已同步 · 台灣時間');
  } catch(e) { if (!blockAccess(e)) message(e.message,true); }
  finally { state.fetching=false; if(state.connected)render();controls(); }
  // The user may navigate beyond the requested window while the request is in flight.
  if (succeeded && !model.covered(state.coverage,interval())) await load();
}
function openEditor(event = null) {
  if (!state.connected || state.fetching || state.mutating) return;
  state.editing=event;form.reset();$('form-error').textContent='';
  $('editor-title').textContent=event?'編輯行程':'新增行程';
  form.elements.title.value=event?.Title||'';
  const defaultDate=state.mode==='recent'?state.today:(state.month===state.today.slice(0,7)?state.today:state.month+'-01');
  form.elements.startDate.value=event?.StartDate||defaultDate;form.elements.startDate.dataset.previous=form.elements.startDate.value;
  form.elements.endDate.value=event?.EndDate||defaultDate;form.elements.endDate.min=form.elements.startDate.value;
  form.elements.time.value=event?.Time||'';form.elements.allDay.checked=!event?.Time;form.elements.time.disabled=form.elements.allDay.checked;$('time-field').hidden=form.elements.allDay.checked;
  form.elements.note.value=event?.Note||'';
  $('delete').hidden=!event;$('delete').disabled=false;$('save').disabled=false;
  const selected=new Set(event?event.Members:[state.me.UserID]);$('participants').replaceChildren();
  state.members.filter(m=>m.Available||selected.has(m.UserID)).forEach(m=>{
    const label=node('label','participant'),input=document.createElement('input');input.type='checkbox';input.name='participant';input.value=m.UserID;input.checked=selected.has(m.UserID);
    if(!m.Available)input.addEventListener('change',()=>{if(!input.checked)input.disabled=true;});
    label.append(input,memberLabel(m,!m.Available));$('participants').append(label);
  });$('editor').showModal();
}
function editorBusy(busy) {
  state.mutating=busy;$('editor').dataset.busy=String(busy);
  form.querySelectorAll('button,input,textarea').forEach(el=>{
    if(busy){el.dataset.wasDisabled=String(el.disabled);el.disabled=true;}
    else{el.disabled=el.dataset.wasDisabled==='true';delete el.dataset.wasDisabled;}
  });controls();
}
async function mutate(action) {
  const event=state.editing,extra=event?{eventId:event.EventID,version:event.UpdatedAt}:{};
  if(action==='save'){
    const ids=Array.from(form.querySelectorAll('input[name=participant]:checked'),e=>e.value);
    if(!ids.length){$('form-error').textContent='請至少選擇一位參與成員。';return;}
    if(form.elements.endDate.value<form.elements.startDate.value){$('form-error').textContent='結束日期不可早於開始日期。';return;}
    if(!form.elements.allDay.checked&&!form.elements.time.value){$('form-error').textContent='請指定開始時間，或勾選全天活動。';return;}
    extra.event={Title:form.elements.title.value,StartDate:form.elements.startDate.value,EndDate:form.elements.endDate.value,Time:form.elements.allDay.checked?'':form.elements.time.value,Members:ids,Note:form.elements.note.value};
  }else if(!window.confirm('確定刪除「'+event.Title+'」？刪除後無法復原。'))return;
  editorBusy(true);$('form-error').textContent='';let result,conflict=false;
  try{result=await api(action,extra);}
  catch(e){$('form-error').textContent=e.message;conflict=e.code==='CONFLICT';blockAccess(e);}
  finally{editorBusy(false);}
  if(result){
    const id=action==='save'?result.event.EventID:event.EventID;
    state.pool=state.pool.filter(e=>e.EventID!==id);
    if(action==='save')state.pool.push(result.event);
    $('editor').close();render();
    if(result.notification&&result.notification.status!=='sent')message(result.notification.message,true);
    else message(action==='save'?'行程已儲存，已通知群組':'行程已刪除');
  }else if(conflict){$('save').disabled=true;$('delete').disabled=true;await load(true);}
}
form.addEventListener('submit',e=>{e.preventDefault();if(form.reportValidity())mutate('save');});
$('delete').addEventListener('click',()=>mutate('delete'));
form.elements.allDay.addEventListener('change',()=>{form.elements.time.disabled=form.elements.allDay.checked;$('time-field').hidden=form.elements.allDay.checked;});
form.elements.startDate.addEventListener('change',()=>{
  form.elements.endDate.min=form.elements.startDate.value;
  if(!form.elements.endDate.value||form.elements.endDate.value===form.elements.startDate.dataset.previous||form.elements.endDate.value<form.elements.startDate.value)form.elements.endDate.value=form.elements.startDate.value;
  form.elements.startDate.dataset.previous=form.elements.startDate.value;
});
for(const id of ['close'])$(id).addEventListener('click',()=>{if(!state.mutating)$('editor').close();});
$('editor').addEventListener('cancel',e=>{if(state.mutating)e.preventDefault();});
$('add').addEventListener('click',()=>openEditor());$('refresh').addEventListener('click',()=>load(true));$('member').addEventListener('change',()=>load());
for(const [id,direction]of [['prev-month',-1],['next-month',1]])$(id).addEventListener('click',()=>{
  if(!state.connected||state.mutating)return;
  state.month=model.monthAdd(state.month,direction*(state.mode==='half'?6:1));load();
});
document.querySelectorAll('[data-mode]').forEach(button=>button.addEventListener('click',()=>{
  if(!state.connected||state.mutating)return;state.mode=button.dataset.mode;
  document.querySelectorAll('[data-mode]').forEach(b=>{b.classList.toggle('selected',b===button);b.setAttribute('aria-pressed',String(b===button));});load();
}));
function refreshIfVisible(){if(!document.hidden&&!$('editor').open&&state.connected&&!state.fetching&&!state.mutating&&Date.now()-state.updatedAt>=FRESH_MS)load(true);}
document.addEventListener('visibilitychange',refreshIfVisible);setInterval(refreshIfVisible,FRESH_MS);
(async()=>{
  state.today=todayTaipei();state.month=state.today.slice(0,7);controls();
  try{
    if(!tg?.initData)throw new Error('請從 Telegram 的 Mini App 入口開啟行事曆；一般瀏覽器無法登入。');
    tg.ready();tg.expand();message('正在連線並載入行程…');
    transport=new window.CalendarTransport(window.CALENDAR_CONFIG.backendUrl);
    const result=await api('bootstrap',{month:state.month});
    if(result.approvalRequired){$('identity').textContent='帳號等待核准或已停用';$('events').replaceChildren(node('div','empty','請管理者在 Google Sheets 的 Members 工作表將您的 Active 設為 TRUE，完成後關閉並重新開啟行事曆。'));message('帳號尚未核准或已停用，請聯絡管理者。');return;}
    acceptSnapshot(result);state.me=result.me;state.connected=true;
    $('identity').textContent=result.me.Name+' · 台灣時間';render();message('資料已同步 · 台灣時間');
  }catch(e){message(e.message,true);}finally{controls();}
})();

