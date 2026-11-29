'use strict';
const $ = id => document.getElementById(id);
const model = window.CalendarModel;
const state = {month: '', selectedDate: '', events: [], pool: [], coverage: null, updatedAt: 0, members: [], me: null, editing: null, fetching: false, mutating: false, connected: false, booting: true, previewing: false, verifying: false, sessionAvailable: false, cacheEpoch: 0, cacheReadUser: null, lastAttempt: 0};
const form = $('event-form');
let tg = window.Telegram?.WebApp;
function applyTheme() {
  // A single Rilakkuma theme, independent of Telegram or device appearance.
  if (typeof tg?.setHeaderColor === 'function') tg.setHeaderColor('#fffcf8');
  if (typeof tg?.setBackgroundColor === 'function') tg.setBackgroundColor('#fffdf8');
}
async function telegramReady() {
  if (window.Telegram?.WebApp) return window.Telegram.WebApp;
  const sdk = $('telegram-sdk');
  if (!sdk || sdk.dataset.state) return window.Telegram?.WebApp;
  await new Promise(resolve => {
    const done = () => { clearTimeout(timer); sdk.removeEventListener('load', done); sdk.removeEventListener('error', done); resolve(); };
    const timer = setTimeout(done, 15000);
    sdk.addEventListener('load', done); sdk.addEventListener('error', done);
  });
  return window.Telegram?.WebApp;
}
let transport;
const snapshotCache = window.CalendarSnapshotCache;
let snapshotKey = null;
const FRESH_MS = 60000;
function node(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function todayTaipei() {
  const parts = new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const p = type => parts.find(x => x.type === type).value;
  return p('year') + '-' + p('month') + '-' + p('day');
}
function message(text, error = false) {
  $('status').textContent = error ? text : ''; $('status').hidden = !error;
  $('status').classList.toggle('error', error);
}

function controls() {
  document.querySelectorAll('.month-navigation button').forEach(el => { el.disabled = !(state.connected || state.previewing); });
  $('refresh').disabled = !state.sessionAvailable || state.booting || state.verifying || state.fetching || state.mutating;
  $('refresh').classList.toggle('loading', state.booting || state.verifying || state.fetching);
  $('add').disabled = !state.connected || state.fetching || state.mutating;
  const step = 1;
  if(typeof model?.monthAdd==='function'&&state.month){
    $('prev-month').disabled ||= state.month < model.monthAdd('1901-01', step);
    $('next-month').disabled ||= state.month > model.monthAdd('9998-12', -step);
  }
}
async function api(action, extra = {}) { return transport.call({action, initData: tg.initData, ...extra}); }
function memberLabel(member, unavailable = false) {
  const e = node('span', 'member-label'), dot = node('i', 'member-dot');
  dot.style.backgroundColor = /^#[a-f\d]{6}$/i.test(member.Color) ? member.Color : '#475569';
  e.append(dot, document.createTextNode(member.Name + (unavailable ? '（不可用）' : ''))); return e;
}
function findMember(id) { return state.members.find(m => m.UserID === id) || {UserID:id,Name:'未知成員',Color:'#475569',Available:false}; }
function displayDate(date) {
  return new Intl.DateTimeFormat('zh-TW', {timeZone:'Asia/Taipei',year:'numeric',month:'long',day:'numeric',weekday:'short'}).format(new Date(date + 'T00:00:00+08:00'));
}
function compactDate(date) { return date.slice(0,4) === state.today.slice(0,4) ? date.slice(5).replace('-', '/') : date.replaceAll('-', '/'); }
function monthLabel(month) { const [y,m] = month.split('-'); return y + ' 年 ' + Number(m) + ' 月'; }
function interval() { state.today = todayTaipei(); return model.range('month', state.month, state.today); }
function render() {
  state.events = model.select(state.pool, interval());
  $('month-number').textContent = String(Number(state.month.slice(5)));
  $('month-year').textContent = state.month.slice(0,4);
  $('month-caption').setAttribute('aria-label', monthLabel(state.month) + '，回到今天');
  $('month-grid').setAttribute('aria-busy', String(state.fetching || !state.connected));
  renderDay(); renderMonth(); controls();
}
function renderDay() {
  $('day-title').textContent = displayDate(state.selectedDate);
  const container = $('events'); container.replaceChildren();
  if(!state.connected&&!state.previewing)return;
  const dailyEvents = model.select(state.pool, {start: state.selectedDate, end: state.selectedDate});
  if(!dailyEvents.length)container.append(node('p','day-empty',state.previewing&&!model.covered(state.coverage,{start:state.selectedDate,end:state.selectedDate})?'此日期尚未快取':'無行程'));
  dailyEvents.forEach(event => {
    const card = node('button', 'event-card'); card.type = 'button'; card.disabled = state.mutating || !state.connected;
    card.setAttribute('aria-label', '編輯 ' + event.Title);
    const time = node('span', 'event-time', event.Time || '全天');
    if(event.EndTime)time.append(node('span','event-end-time',event.EndTime));
    const band = node('span', 'event-owner-color');
    band.style.background = model.eventPalette(event.Members.map(id=>findMember(id).Color)).background;
    const body = node('span', 'event-body'); body.append(node('strong', 'event-title', event.Title));
    if(event.StartDate!==event.EndDate)body.append(node('span','event-summary',compactDate(event.StartDate)+' — '+compactDate(event.EndDate)));
    const arrow = node('span','event-arrow','›'); arrow.setAttribute('aria-hidden','true');
    card.append(time,band,body,arrow); card.addEventListener('click', () => openEditor(event)); container.append(card);
  });
}
function validateFrontend_() {
  if (!model || ['monthAdd','range','select','covered','monthWeeks','eventPalette'].some(name=>typeof model[name]!=='function')) {
    throw new Error('前端檔案版本不一致，請同步更新 index.html、app.js、model.js 後重新開啟。');
  }
}
function calendarOwnerEvents_(events) {
  // Older deployed models lack this optional helper. Preserve the same rendering behavior.
  return typeof model.memberCalendarEvents==='function' ? model.memberCalendarEvents(events) : events.flatMap(event=>event.Members.map(id=>({...event,Members:[id]})));
}
function renderMonth() {
  const grid = $('month-grid'); grid.replaceChildren();
  const weekdays = node('div', 'weekdays'); weekdays.setAttribute('aria-hidden', 'true');
  ['日','一','二','三','四','五','六'].forEach(day => weekdays.append(node('span', 'weekday', day)));
  grid.append(weekdays);
  const weeks = model.monthWeeks(state.month, calendarOwnerEvents_(state.pool));
  grid.parentElement.style.setProperty('--weeks',String(weeks.length));
  const lanes = 3;
  grid.style.setProperty('--lanes', String(lanes));
  weeks.forEach(week => {
    const row = node('div', 'calendar-week');
    week.days.forEach((date, index) => {
      const inMonth = date.slice(0, 7) === state.month;
      const count = state.pool.filter(e => e.StartDate <= date && e.EndDate >= date).length;
      const cell = node('button', 'calendar-day' + (!inMonth ? ' outside' : '') + (date === state.today ? ' today' : '') + (date === state.selectedDate ? ' selected' : ''));
      cell.setAttribute('data-date', date);
      cell.type = 'button'; cell.style.gridColumn = String(index + 1); cell.disabled = !(state.connected || state.previewing);
      cell.setAttribute('aria-label', displayDate(date) + '，' + count + ' 筆行程');
      cell.setAttribute('aria-pressed', String(date === state.selectedDate));
      if (date === state.today) cell.setAttribute('aria-current', 'date');
      cell.append(node('span', 'day-number', String(Number(date.slice(8)))));
      const hidden = week.segments.filter(s => s.lane >= lanes && s.start <= date && s.end >= date).length;
      if (hidden) cell.append(node('span', 'day-more', '+' + hidden));
      cell.addEventListener('click', () => selectDate(date));
      row.append(cell);
    });
    week.segments.filter(s => s.lane < lanes).forEach(segment => {
      const e = segment.event;
      const bar = node('button', 'calendar-event' + (e.StartDate < segment.start ? ' continued-start' : '') + (e.EndDate > segment.end ? ' continued-end' : ''));
      bar.type = 'button'; bar.disabled = !(state.connected || state.previewing);
      bar.style.gridColumn = segment.column + ' / span ' + segment.span; bar.style.gridRow = String(segment.lane + 2);
      const info = e.Title + '，' + e.StartDate + ' 至 ' + e.EndDate + '，' + (e.Time ? e.Time+(e.EndTime?' ～ '+e.EndTime:'') : '全天') + '，' + e.Members.map(id => findMember(id).Name).join('、');
      bar.title = info; bar.setAttribute('aria-label', '查看 ' + info);
      bar.append(node('span', 'calendar-event-title', e.Title));
      const stripe = node('span', 'calendar-colors');
      const palette = model.eventPalette(e.Members.map(id => findMember(id).Color));
      bar.style.background = 'transparent'; bar.style.color = '#493a30';
      bar.style.setProperty('--event-fill', palette.background);
      bar.style.setProperty('--event-label-background', palette.labelBackground);
      stripe.style.background = palette.stripe;
      bar.append(stripe);bar.addEventListener('click', click => {
        // Use the week columns so margins on the event bar cannot shift the date.
        const bounds = row.getBoundingClientRect();
        const column = click.detail === 0 ? segment.column - 1 : Math.floor((click.clientX - bounds.left) / (bounds.width / 7));
        const index = Math.max(segment.column - 1, Math.min(segment.column + segment.span - 2, column));
        selectDate(week.days[index]);
      });row.append(bar);
    });
    grid.append(row);
  });
}
function selectDate(date) {
  if(!(state.connected||state.previewing))return;
  state.selectedDate=date;state.month=date.slice(0,7);load();
  $('events').scrollTop=0;
}
function blockAccess(error) {
  if (!['AUTH','AUTH_EXPIRED','APPROVAL_REQUIRED','DISABLED'].includes(error.code)) return false;
  state.cacheEpoch++;state.previewing=false;state.connected=false;
  if(snapshotKey)snapshotCache?.remove(snapshotKey).catch(()=>{});
  state.pool=[];state.events=[];state.members=[];state.coverage=null;state.me=null;
  if($('delete-confirm').open)$('delete-confirm').close('cancel');
  $('editor').close();render();message(error.message,true);return true;
}
function acceptSnapshot(result) {
  if (result.schemaVersion !== 3 || !Array.isArray(result.events) || !result.coverage) throw new Error('後端版本尚未更新，請先部署新版 Apps Script，再重新開啟行事曆。');
  state.pool=result.events;state.coverage=result.coverage;state.members=result.members;state.updatedAt=Date.now();
}
async function load(force = false) {
  if (state.mutating) { render(); return; }
  if(!state.connected){if(state.previewing)render();return;}
  render();
  if (!force && model.covered(state.coverage,interval()) && Date.now()-state.updatedAt<FRESH_MS) return;
  if (state.fetching) return;
  state.fetching=true;controls();message();
  let succeeded=false;
  try {
    const result=await api('list',{query:{mode:'window',month:state.month}});
    acceptSnapshot(result);persistSnapshot();succeeded=true;message();
  } catch(e) { if (!blockAccess(e)) message(e.message,true); }
  finally { state.fetching=false; if(state.connected)render();controls(); }
  // The user may navigate beyond the requested window while the request is in flight.
  if (succeeded && !model.covered(state.coverage,interval())) await load();
}
function openEditor(event = null, draft = null) {
  if (!state.connected || state.fetching || state.mutating) return;
  const values=draft||event;
  state.editing=event;form.reset();$('form-error').textContent='';
  $('editor-title').textContent=event?'編輯行程':'新增行程';
  form.elements.title.value=values?.Title||'';
  const defaultDate=state.selectedDate;
  form.elements.startDate.value=values?.StartDate||defaultDate;form.elements.startDate.dataset.previous=form.elements.startDate.value;
  form.elements.endDate.value=values?.EndDate||defaultDate;form.elements.endDate.min=form.elements.startDate.value;
  form.elements.time.value=values?.Time||'';form.elements.endTime.value=values?.EndTime||'';form.elements.allDay.checked=!values?.Time;syncTimeFields();
  $('time-range-hint').hidden=!values?.Time||!!values?.EndTime;
  form.elements.note.value=values?.Note||'';
  $('delete').hidden=!event;$('delete').disabled=false;$('save').disabled=false;
  const existing = new Set(values ? values.Members : []);
  const selected = values ? (values.Members.length===1 ? values.Members[0] : '') : state.me.UserID;
  $('participants').replaceChildren();
  $('owner-hint').hidden = !event || event.Members.length===1;
  state.members.filter(m=>m.Available||existing.has(m.UserID)).forEach(m=>{
    const label=node('label','participant'),input=document.createElement('input');input.type='radio';input.name='participant';input.value=m.UserID;input.checked=selected===m.UserID;input.required=true;
    label.append(input,memberLabel(m,!m.Available));$('participants').append(label);
  });$('editor').showModal();
}
function editorBusy(busy) {
  state.mutating=busy;$('editor').dataset.busy=String(busy);
  form.querySelectorAll('button,input,select,textarea').forEach(el=>{
    if(busy){el.dataset.wasDisabled=String(el.disabled);el.disabled=true;}
    else{el.disabled=el.dataset.wasDisabled==='true';delete el.dataset.wasDisabled;}
  });controls();
}
function confirmEventDeletion(event) {
  const dialog = $('delete-confirm');
  $('delete-event-title').textContent = event.Title;
  dialog.returnValue = '';
  return new Promise(resolve => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'delete'), {once: true});
    dialog.showModal();
  });
}
function operationProblem(title, text, recover = null) {
  message(text,true);
  $('operation-problem-title').textContent=title;
  $('operation-problem-text').textContent=text;
  const restore=$('restore-draft');
  restore.hidden=!recover;
  restore.onclick=()=>{ $('operation-problem').close(); recover?.(); };
  if(!$('operation-problem').open)$('operation-problem').showModal();
}
async function mutate(action) {
  const event=state.editing,extra=event?{eventId:event.EventID,version:event.UpdatedAt}:{};
  if(!state.connected||state.mutating)return;
  if(action==='save'){
    const ids=Array.from(form.querySelectorAll('input[name=participant]:checked'),e=>e.value);
    if(ids.length!==1){$('form-error').textContent='請選擇一個所屬行事曆。';return;}
    if(form.elements.endDate.value<form.elements.startDate.value){$('form-error').textContent='結束日期不可早於開始日期。';return;}
    if(!form.elements.allDay.checked){
      if(!form.elements.time.value||!form.elements.endTime.value){$('form-error').textContent='請設定開始與結束時間。';return;}
      if(form.elements.endDate.value+'T'+form.elements.endTime.value<=form.elements.startDate.value+'T'+form.elements.time.value){$('form-error').textContent='結束日期時間必須晚於開始日期時間。';return;}
    }
    extra.event={Title:form.elements.title.value,StartDate:form.elements.startDate.value,EndDate:form.elements.endDate.value,Time:form.elements.allDay.checked?'':form.elements.time.value,EndTime:form.elements.allDay.checked?'':form.elements.endTime.value,Members:ids,Note:form.elements.note.value};
  }else {
    if(!event||!await confirmEventDeletion(event))return;
    if(!state.connected||state.mutating||state.editing!==event)return;
  }
  const pendingId=event?.EventID||'pending:'+Date.now();
  const draft=extra.event;
  editorBusy(true);$('form-error').textContent='';
  $('editor').close();
  state.pool=state.pool.filter(e=>e.EventID!==pendingId);
  if(action==='save')state.pool.push({...event,...draft,EventID:pendingId,UpdatedAt:event?.UpdatedAt||''});
  message();render();
  let result,failure;
  try{result=await api(action,extra);}
  catch(error){failure=error;}
  // Never persist an optimistic event or restore private data after access is denied.
  state.pool=state.pool.filter(e=>e.EventID!==pendingId);
  if(result){
    if(action==='save')state.pool.push(result.event);
  }else if(event){state.pool.push(event);}
  editorBusy(false);
  if(result){
    render();persistSnapshot();
    if(result.notification&&result.notification.status!=='sent')operationProblem('群組通知異常',result.notification.message);
    if(state.coverage&&!model.covered(state.coverage,interval()))await load();
  }else{
    const denied=blockAccess(failure);
    if(!denied)render();
    const uncertain=!failure.code||failure.code==='INTERNAL';
    const recover=!denied&&!uncertain&&failure.code!=='CONFLICT'&&action==='save'&&state.connected
      ? ()=>openEditor(event,draft) : null;
    operationProblem(uncertain?'操作結果尚未確認':'操作未完成',
      uncertain?'「'+(draft?.Title||event.Title)+'」的操作結果尚未確認。請重新整理確認行程後再決定是否重試。'+failure.message
        :failure.message,recover);
    if(!denied&&(failure.code==='CONFLICT'||uncertain)){
      state.updatedAt=0;
      await load(true);
    }
  }
}
form.addEventListener('submit',e=>{e.preventDefault();if(form.reportValidity())mutate('save');});
$('delete').addEventListener('click',()=>mutate('delete'));
function initTimePickers() {
  form.querySelectorAll('.time-picker').forEach(picker => {
    const field = form.elements[picker.dataset.timeField];
    const hour = picker.querySelector('.time-hour'), minute = picker.querySelector('.time-minute');
    for (const [select, count, placeholder] of [[hour, 24, '時'], [minute, 60, '分']]) {
      const empty = node('option', '', placeholder); empty.value = ''; select.append(empty);
      for (let i = 0; i < count; i++) {
        const value = String(i).padStart(2, '0'), option = node('option', '', value);
        option.value = value; select.append(option);
      }
    }
    const update = () => { field.value = hour.value && minute.value ? hour.value + ':' + minute.value : ''; };
    hour.addEventListener('change', update); minute.addEventListener('change', update);
  });
}
initTimePickers();
function syncTimeFields() {
  const allDay=form.elements.allDay.checked;
  for(const name of ['time','endTime']){form.elements[name].disabled=allDay;form.elements[name].required=!allDay;}
  form.querySelectorAll('.time-picker').forEach(picker => {
    const [hour = '', minute = ''] = form.elements[picker.dataset.timeField].value.split(':');
    for (const [selector, value] of [['.time-hour', hour], ['.time-minute', minute]]) {
      const select = picker.querySelector(selector);
      select.value = value; select.disabled = allDay; select.required = !allDay;
    }
  });
  form.querySelectorAll('.time-entry').forEach(el=>{el.hidden=allDay;});
}
form.elements.allDay.addEventListener('change',syncTimeFields);
form.elements.startDate.addEventListener('change',()=>{
  form.elements.endDate.min=form.elements.startDate.value;
  if(!form.elements.endDate.value||form.elements.endDate.value===form.elements.startDate.dataset.previous||form.elements.endDate.value<form.elements.startDate.value)form.elements.endDate.value=form.elements.startDate.value;
  form.elements.startDate.dataset.previous=form.elements.startDate.value;
});
for(const id of ['close'])$(id).addEventListener('click',()=>{if(!state.mutating)$('editor').close();});
$('editor').addEventListener('cancel',e=>{if(state.mutating)e.preventDefault();});
$('add').addEventListener('click',()=>openEditor());$('refresh').addEventListener('click',()=>state.connected?load(true):verifySession());
$('month-caption').addEventListener('click',()=>{
  if(!(state.connected||state.previewing))return;
  state.today=todayTaipei();state.selectedDate=state.today;state.month=state.today.slice(0,7);load();
});
function changeMonth(direction) {
  if(!(state.connected||state.previewing))return;
  state.month=model.monthAdd(state.month,direction);
  const last=model.range('month',state.month,state.today).end;
  state.selectedDate=state.month+'-'+state.selectedDate.slice(8);if(state.selectedDate>last)state.selectedDate=last;load();
}
for(const [id,direction]of [['prev-month',-1],['next-month',1]])$(id).addEventListener('click',()=>changeMonth(direction));
let gesture = null, suppressClickUntil = 0;
let lastDateTap = null, tapPointer = null, ignoreNextDateTap = false;
function resetDateTap() { lastDateTap=null;tapPointer=null; }
function pointerDate(e) {
  const cell=e.target?.closest('.calendar-day');
  if(cell)return cell.getAttribute('data-date');
  const bar=e.target?.closest('.calendar-event');
  if(!bar)return null;
  const row=bar.parentElement,bounds=row.getBoundingClientRect();
  const column=Math.max(0,Math.min(6,Math.floor((e.clientX-bounds.left)/(bounds.width/7))));
  return row.querySelectorAll('.calendar-day')[column]?.getAttribute('data-date')||null;
}
$('month-grid').addEventListener('pointerdown',e=>{
  ignoreNextDateTap=false;
  if(e.isPrimary===false||e.button>0){resetDateTap();return;}
  tapPointer={x:e.clientX,y:e.clientY,time:Date.now()};
  if(e.pointerType==='touch')gesture={...tapPointer};
});
$('month-grid').addEventListener('pointermove',e=>{
  if(tapPointer&&Math.hypot(e.clientX-tapPointer.x,e.clientY-tapPointer.y)>10){
    resetDateTap();ignoreNextDateTap=true;
  }
});
$('month-grid').addEventListener('pointerup',e=>{
  if(tapPointer&&Date.now()-tapPointer.time>500){lastDateTap=null;ignoreNextDateTap=true;}
  tapPointer=null;
  if(!gesture)return;
  const dx=e.clientX-gesture.x,dy=e.clientY-gesture.y,elapsed=Date.now()-gesture.time;gesture=null;
  if(Math.abs(dx)>60&&Math.abs(dy)<45&&elapsed<700){
    const next=model.monthAdd(state.month,dx<0?1:-1);
    if(next>='1901-01'&&next<='9998-12'){resetDateTap();suppressClickUntil=Date.now()+400;changeMonth(dx<0?1:-1);}
  }
});
$('month-grid').addEventListener('pointercancel',()=>{gesture=null;resetDateTap();});
$('month-grid').addEventListener('scroll',resetDateTap);
$('month-grid').addEventListener('contextmenu',e=>{if(e.target?.closest('.calendar-day, .calendar-event'))e.preventDefault();});
$('month-grid').addEventListener('click',e=>{
  if(Date.now()<suppressClickUntil){e.preventDefault();e.stopPropagation();return;}
  if(ignoreNextDateTap){ignoreNextDateTap=false;lastDateTap=null;return;}
  const date=pointerDate(e);
  if(e.detail===0||!date||!state.connected||state.fetching||state.mutating){lastDateTap=null;return;}
  const now=Date.now();
  // Track the date, since selecting it replaces the calendar's button elements.
  if(lastDateTap?.date===date&&now-lastDateTap.time<=400){
    resetDateTap();e.preventDefault();e.stopPropagation();
    state.selectedDate=date;state.month=date.slice(0,7);render();openEditor();
  }else{lastDateTap={date,time:now};}
},true);
window.addEventListener('blur',()=>{gesture=null;resetDateTap();});
window.addEventListener('resize',()=>{if(state.connected||state.previewing)renderMonth();});
function persistSnapshot() {
  if(!state.connected||state.mutating||!state.me||!snapshotKey||!snapshotCache)return;
  snapshotCache.save(snapshotKey,state.me.UserID,{schemaVersion:3,me:state.me,members:state.members,events:state.pool,coverage:state.coverage}).catch(()=>{});
}
function restoreSnapshot(userId) {
  if(!snapshotCache||!userId||state.cacheReadUser===userId)return;
  if(state.cacheReadUser&&state.cacheReadUser!==userId){state.cacheEpoch++;state.previewing=false;state.pool=[];state.members=[];state.coverage=null;}
  state.cacheReadUser=userId;
  const epoch=state.cacheEpoch,cacheKey=snapshotCache.key(window.CALENDAR_CONFIG.backendUrl,userId);
  if(!cacheKey)return;snapshotKey=cacheKey;
  snapshotCache.load(cacheKey,userId).then(cached=>{
    if(!cached||state.connected||epoch!==state.cacheEpoch)return;
    state.pool=cached.snapshot.events;state.members=cached.snapshot.members;state.me=cached.snapshot.me;state.coverage=cached.snapshot.coverage;
    state.updatedAt=cached.savedAt;state.previewing=true;render();
    message();
  }).catch(()=>{});
}
async function verifySession() {
  if(state.verifying||!tg?.initData)return;
  state.verifying=true;state.lastAttempt=Date.now();controls();let succeeded=false;
  try {
    message();
    transport=transport||window.CALENDAR_TRANSPORT||new window.CalendarTransport(window.CALENDAR_CONFIG.backendUrl);
    await transport.ready;
    const result=await api('bootstrap',{month:state.month});
    if(result.approvalRequired){const error=new Error('帳號尚未核准或已停用，請聯絡管理者。');error.code='APPROVAL_REQUIRED';throw error;}
    acceptSnapshot(result);
    if(!result.me?.UserID||result.me.Active!==true)throw new Error('身分資料不完整，請重新開啟行事曆。');
    state.cacheEpoch++;state.me=result.me;state.connected=true;state.previewing=false;
    snapshotKey=snapshotCache?.key(window.CALENDAR_CONFIG.backendUrl,result.me.UserID)||null;
    render();persistSnapshot();message();succeeded=true;
  } catch(error) {
    if(!blockAccess(error))message(state.previewing?'暫時無法同步，顯示上次行程（唯讀）。'+error.message:error.message,true);
    if(transport?.frame&&!transport.peer){transport.frame.remove();if(window.CALENDAR_TRANSPORT===transport)window.CALENDAR_TRANSPORT=null;transport=null;}
  } finally {state.verifying=false;controls();}
  if(succeeded&&!model.covered(state.coverage,interval()))await load();
}
function refreshIfVisible(){
  if(document.hidden||$('editor').open||state.fetching||state.mutating||state.verifying||state.booting)return;
  if(state.connected&&Date.now()-state.updatedAt>=FRESH_MS)load(true);
  else if(state.previewing&&state.sessionAvailable&&Date.now()-state.lastAttempt>=FRESH_MS)verifySession();
}
document.addEventListener('visibilitychange',refreshIfVisible);setInterval(refreshIfVisible,FRESH_MS);
(async()=>{
  try{
    state.today=todayTaipei();state.month=state.today.slice(0,7);state.selectedDate=state.today;validateFrontend_();render();
    snapshotCache?.registerShell();
    restoreSnapshot(snapshotCache?.identityHint(tg,window.location.hash));
    tg=await telegramReady();applyTheme();
    if(!tg?.initData)return;
    state.sessionAvailable=true;tg.ready();tg.expand();
    restoreSnapshot(snapshotCache?.identityHint(tg,window.location.hash));
    await verifySession();
  }catch(error){message(error.message,true);}finally{state.booting=false;controls();}
})();
