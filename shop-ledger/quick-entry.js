import {openVoiceEntry} from './voice-entry.js';
import {sendGoogle} from './connection.js';

// Quick entries share an ID prefix. Legacy records are grouped by store and date.
export function lastEntries(rows) {
  const latest = new Map();
  for (const r of rows) {
    const old = latest.get(r.store);
    if (!old || r.date > old.date || (r.date === old.date && r.updatedAt > old.updatedAt)) latest.set(r.store, r);
  }
  const result = new Map();
  for (const r of rows) {
    const last = latest.get(r.store);
    if (r.date !== last.date) continue;
    if (/^quick-[\w-]+_\d+$/.test(last.id) && !r.id.startsWith(last.id.split('_')[0] + '_')) continue;
    if (!result.has(r.store)) result.set(r.store, { day: r.date.slice(5).replace('-', '/'), f: [] });
    result.get(r.store).f.push([r.category, r.amount, r.type]);
  }
  return result;
}

// An exact category beats a partial match. Never infer a type for the same name
// in income and expenses, or silently select a new category.
export function defaultCategoryIndex(matches, term) {
  if (!term || !matches.length) return -1;
  const exact = matches.findIndex(name => name === term);
  const index = exact === -1 ? 0 : exact;
  return matches.indexOf(matches[index], index + 1) === -1 ? index : -1;
}

function setupNotesToggle(host, button) {
  function sync() {
    const on = host.classList.contains('showNotes');
    button.setAttribute('aria-pressed', String(on));
    button.textContent = on ? '收起' : '備註';
  }
  button.onclick = () => {
    host.classList.toggle('showNotes');
    sync();
  };
  sync();
}

export function setupQuickEntry(host, storage, submit, daily = null) {
  const shadow = host.attachShadow({ mode: 'open' });
  shadow.innerHTML = '<link rel="stylesheet" href="quick-entry.css"><div id="quick"></div>';
  const root = shadow.querySelector('#quick'),
    q = (s) => root.querySelector(s);
  let closeMenu, closeVoice;
  let voiceAccount=null, voiceAllowed=false, voiceGeneration=0, voiceCheckedAt=0, checking=false;
  let voiceMode='hidden';
  function showVoice(mode=voiceMode) {
    if(mode!==voiceMode){
      voiceMode=mode;
      host.dispatchEvent(new Event('voice-mode'));
    }
    const button=q('#voice');
    if (!button || daily) return;
    button.hidden=!voiceAllowed;
    const demo=voiceAccount==='demo';
    button.querySelector('small').hidden=!demo;
    button.title=demo?'語音記帳（模擬）':'語音記帳';
    button.setAttribute('aria-label',button.title);
    button.onclick=voice;
  }
  async function setVoice(connection, refresh=false) {
    if (daily) return;
    // Keep only the status in memory. Each new session still needs a fresh grant.
    if (connection!==voiceAccount) {
      closeVoice?.();
      voiceAccount=connection;
      voiceAllowed=connection==='demo';
      voiceCheckedAt=0;
      checking=false;
      voiceGeneration++;
      showVoice(voiceAllowed?'demo':'hidden');
    }
    if (!connection || connection==='demo' || checking || closeVoice) return;
    if (!refresh && Date.now()-voiceCheckedAt<60000) return;
    const generation=++voiceGeneration;
    let mode='hidden';
    checking=true;
    try {
      const {data}=await sendGoogle(connection,'voiceStatus');
      if (generation!==voiceGeneration) return;
      voiceAllowed=data.ok===true && data.available===true;
      if(voiceAllowed)mode='live';
      else if(data.code==='QUOTA_EXCEEDED' || (data.ok && (data.quota?.dayRemaining===0 || data.quota?.monthRemaining===0)))mode='quota';
    } catch {
      if (generation===voiceGeneration) voiceAllowed=false;
    } finally {
      if (generation===voiceGeneration) {
        checking=false;
        voiceCheckedAt=Date.now();
        showVoice(mode);
      }
    }
  }
  // Keep focus on the input so the software keyboard stays open between rows.
  function revealAmount() {
    const field = shadow.activeElement;
    if (!field?.matches('.amt')) return;
    const viewport = window.visualViewport;
    const upper = daily ? q('.pills') : document.querySelector('.app-header');
    const top = Math.max(viewport?.offsetTop || 0, upper?.getBoundingClientRect().bottom || 0) + 6;
    const bottom = Math.min((viewport?.offsetTop || 0) + (viewport?.height || innerHeight),
      q('.quick-actions').getBoundingClientRect().top) - 6;
    const rect = field.getBoundingClientRect();
    if (bottom - top < rect.height) return;
    const delta = Math.max(0, rect.bottom - bottom) + Math.min(0, rect.top - top);
    if (delta) (host.closest('.gScroll') || window).scrollBy({ top: delta, behavior: 'instant' });
  }
  window.visualViewport?.addEventListener('resize', revealAmount);
  root.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.isComposing || e.keyCode === 229 || e.altKey || e.metaKey || e.ctrlKey) return;
    const field = e.target;
    if (!field.matches('.amt,.pick')) return;
    const enter = e.key === 'Enter' && field.matches('.amt');
    if (!enter && (e.key !== 'Tab' || host.classList.contains('showNotes'))) return;
    const fields = [...root.querySelectorAll('section .amt, #extras .pick, #extras .amt')];
    const next = fields[fields.indexOf(field) + (e.shiftKey ? -1 : 1)];
    if (enter) e.preventDefault();
    if (!next) return;
    e.preventDefault();
    next.focus({ preventScroll: true });
  });
  let shops = [],
    records = [],
    names = new Set(),
    day = '';
  const esc = (s) => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  let active = 0,
    drafts = Object.create(null),
    d;
  const removeIcon =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const fmt = (n) => Number(n).toLocaleString('en-US', { maximumFractionDigits: 2 }),
    net = (n) => '<b class="' + (n < 0 ? 'neg' : n > 0 ? 'pos' : '') + '">' + fmt(n) + '</b>',
    sum = (f) => f.reduce((t, x) => t + Math.round((Number(x[1]) || 0) * 100), 0) / 100;
  const summary = (v, c) =>
    '<div><small>收入</small><b>' +
    fmt(v) +
    '</b></div><div><small>支出</small><b>' +
    fmt(c) +
    '</b></div><div><small>結餘</small>' +
    net(Math.round((v - c) * 100) / 100) +
    '</div>';

  let minDay,
    maxDay,
    incomeNames = [];
  function dateField() {
    return (
      '<input type="date" id="quick-date" aria-label="記帳日期" min="' +
      minDay +
      '" max="' +
      maxDay +
      '" value="' +
      day +
      '" required >'
    );
  }
  function bar() {
    return (
      '<div class="row"><b>門市</b><button type="button" class="rail-toggle" aria-expanded="false" aria-controls="shop-pills" hidden>展開</button>' +
      dateField() +
      (daily ? '' : '<button type="button" hidden id="voice" aria-label="語音記帳（模擬）" title="語音記帳（模擬）" aria-haspopup="dialog"><small>模擬</small><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 11a7 7 0 0 0 14 0m-7 7v4m-3 0h6"/></svg></button>') +
      '</div>' +
      '<div id="shop-pills" class="pills" aria-label="選擇門市">' +
      shops
        .map(
          (s, i) =>
            '<button aria-pressed="' +
            (active === i) +
            '" data-store="' +
            i +
            '">' +
            esc(s || '未指定') +
            '<span class="count" hidden></span></button>',
        )
        .join('') +
      '</div>'
    );
  }

  let pendingKey, account, source, settings, clock, resize, startDate;
  function start(date) {
    startDate = date;
  }
  const unsavedKeys = new Set();
  function render(key, catalog, rows, today, coverage) {
    if (!startDate && account === key && source === rows && settings === catalog && clock === today) return;
    if (account !== key) unsavedKeys.clear();
    if (startDate || account !== key || !day || (clock !== today && day === clock)) day = startDate || today;
    startDate = null;
    const draftKey = (date) => 'quick-draft-v2:' + key + ':' + date;
    pendingKey = draftKey;
    const loadDay = () => Object.assign(Object.create(null), daily?.data ?? storage.get(pendingKey(day), {}));
    drafts = loadDay();
    account = key;
    source = rows;
    settings = catalog;
    clock = today;
    minDay = coverage.startYear + '-01-01';
    maxDay = coverage.endYear + '-12-31';
    const stores = catalog.stores.filter((s) => s.active);
    shops = stores.map((s) => s.name);
    // Keep drafts reachable after a store is renamed or deactivated.
    if (!daily)
      for (const name of Object.keys(drafts)) {
        const renamed = stores.find((s) => s.aliases.includes(name));
        if (renamed && !drafts[renamed.name]) {
          drafts[renamed.name] = drafts[name];
          delete drafts[name];
        } else if (!shops.includes(name) && name !== '共同支出') shops.push(name);
      }

    const categories = (type) => catalog.categories.filter((c) => c.active && c.type === type).map((c) => c.name);
    names = new Set(categories('expense'));
    incomeNames = categories('income');
    const previous = daily ? new Map() : lastEntries(rows);
    const preferred = daily?.initial ?? storage.get('quick-store-' + account);
    if (!daily && !catalog.stores.some((s) => s.name === '共同支出' || s.aliases.includes('共同支出')))
      shops.push('共同支出');
    records = shops.map((name) => previous.get(name) || { day: '', f: [] });
    const fallback = shops.find((s) => s !== '共同支出') ?? shops[0];
    if (shops.length) {
      const chosen = shops.includes(preferred)
        ? preferred
        : (stores.find((s) => s.id === catalog.defaultStore)?.name ?? fallback);
      entry(shops.indexOf(chosen));
      return;
    }
    root.innerHTML = '<p>請先到<a href="#management">管理頁</a>新增或啟用門市。</p>';
  }
  function clearSaved() {
    unsavedKeys.delete(pendingKey(day));
    storage.remove(pendingKey(day));
    drafts = Object.create(null);
    source = null;
  }
  function discard() {
    closeVoice?.();
    closeMenu?.();
    for (const key of unsavedKeys) {
      storage.remove(key);
      storage.remove(key + ':retry');
    }
    unsavedKeys.clear();
    drafts = Object.create(null);
    day = '';
    source = null;
    host.classList.remove('showNotes');
  }
  function mark(type) {
    return '<span class="kind ' + type + '">' + (type === 'income' ? '收入' : '支出') + '</span>';
  }
  function draftFor(i) {
    const prev = records[i];
    return drafts[shops[i]] ??= {
      day: prev.day,
      f: prev.f.map(([name, amount, type]) => [name, type === 'income' ? '' : amount, false, type, amount]),
      extra: [],
    };
  }

  function voice() {
    if (!voiceAllowed || closeVoice) return;
    const connection=voiceAccount;
    const snapshot = drafts;
    const existing = [];
    let incomplete = 0;
    // Keep references to original rows so identical manual entries remain distinct.
    function collect(store, source, previous) {
      const [item, value] = source;
      const type = source[previous ? 3 : 2];
      const note = source[previous ? 5 : 4];
      const review=previous?null:source[5];
      if (!complete([item, value, type]) && !(review && Number(value)>0)) {
        if (previous || source.some(Boolean)) incomplete++;
        return;
      }
      const order = existing.length;
      existing.push({id:'manual-'+order, order, store, item, note, review, source, previous, origin:store,
        amount:Number(value) * (type === 'expense' ? -1 : 1)});
    }
    for (const store of shops) {
      const draft = drafts[store];
      if (!draft) continue;
      for (const row of draft.f) if (row[2]) collect(store, row, true);
      for (const row of draft.extra) collect(store, row, false);
    }
    closeVoice = openVoiceEntry({
      date:day, initial:shops[active], stores:shops, existing, incomplete,
      categories:{income:[...incomeNames], expense:[...names],
        spoken:settings.categories.filter(c=>c.active&&c.voiceAliases?.length)
          .map(({type,name,voiceAliases})=>({type,name,voiceAliases}))},
      issue:connection==='demo'?null:async()=>{
        const {data}=await sendGoogle(connection,'voiceToken',{requestId:crypto.randomUUID()});
        if (connection!==voiceAccount) throw Error('帳本已變更');
        if (!data.ok || data.quota?.dayRemaining===0 || data.quota?.monthRemaining===0) {
          voiceAllowed=false;
          voiceCheckedAt=0;
          showVoice(data.ok || data.code==='QUOTA_EXCEEDED'?'quota':'hidden');
        }
        return data;
      },
      onClose:()=>{
        closeVoice=null;
        if (connection!=='demo' && connection===voiceAccount) setVoice(connection,true);
      },
      apply(rows, current) {
        if (drafts !== snapshot || host.inert || host.hidden) return false;
        for (const row of rows) {
          const original = row.source;
          if (original && !row.changed) continue;
          const target = draftFor(shops.indexOf(row.store));
          const value = Math.abs(row.amount);
          if (original && row.previous && target.f.includes(original) && row.item === original[0]) {
            original[1] = value;
            continue;
          }
          // The sixth slot is local review metadata. The batch serializer sends only slots 0–4.
          const kind=row.review?.level==='low'?'':row.amount>0?'income':'expense';
          const next = [row.item, value, kind, undefined, row.note || '', row.review||null];
          if (original && !row.previous && target.extra.includes(original)) {
            Object.assign(original, {0:row.item, 1:value, 2:kind, 5:row.review||null});
            continue;
          }
          if (original) {
            if (row.previous) original[2] = false;
            else {
              const list = drafts[row.origin].extra;
              list.splice(list.indexOf(original), 1);
            }
          }
          if (target.extra.at(-1)?.every(x => !x)) target.extra.pop();
          target.extra.push(next);
        }
        const first=rows.find(row=>row.review && row.store===current)||rows.find(row=>row.review);
        entry(shops.indexOf(first?.store||current));
        requestAnimationFrame(()=>{
          const flagged=q('.review-line:not([hidden])');
          if(flagged)flagged.scrollIntoView({block:'center'});
          else q('#voice')?.focus({preventScroll:true});
        });
        return true;
      },
    });
  }
  function entry(i) {
    closeMenu?.();
    const prevLeft = q('.pills')?.scrollLeft;
    const fromKey = shadow.activeElement?.matches('.pills button:focus-visible');
    active = i;
    if (!daily && shops[i] !== '共同支出') storage.set('quick-store-' + account, shops[i]);
    d = draftFor(i);
    root.innerHTML =
      bar() +
      '<main><section><div class="row line entryHeading"><h2>' +
      (daily ? '當日收支' : '上次收支' + (d.day ? '<small>' + esc(d.day) + '</small>' : '')) +
      '</h2><button type="button" id="showNotes" class="sub">備註</button>' +
      (d.f.length ? '<button type="button" id="all" class="sub"></button>' : '') +
      '</div>' +
      d.f
        .map(
          (x, j) =>
            '<div class="row line"><label><input type="checkbox" ' +
            (x[2] ? 'checked' : '') +
            '>' +
            mark(x[3]) +
            '<span class="category"></span></label><input inputmode="decimal" class="amt" aria-label="上次收支金額 ' +
            (j + 1) +
            '"></div>',
        )
        .join('') +
      (daily || d.f.length ? '' : '<div class="line left"><small>尚無收支紀錄</small></div>') +
      '</section><div id="extras"></div></main><footer><div class="row sum" aria-live="polite"></div><div role="alert"></div><div class="quick-actions"><button class="action" id="save">儲存帳目</button></div></footer>';
    setupNotesToggle(host, q('#showNotes'));
    if (!daily) showVoice();
    q('#quick-date').onchange = (e) => {
      if (!e.target.value || !e.target.checkValidity()) {
        e.target.value = day;
        return;
      }
      day = e.target.value;
      if (daily) return;
      drafts = Object.assign(Object.create(null), daily?.data ?? storage.get(pendingKey(day), {}));
      entry(active);
    };
    q('.pills').onclick = (e) => {
      const b = e.target.closest('button');
      if (b) entry(Number(b.dataset.store));
    };
    root.querySelectorAll('.category').forEach((el, j) => {
      const x = d.f[j],
        box = el.parentElement.querySelector('input'),
        field = el.parentElement.nextElementSibling;
      el.textContent = x[0];
      addNote(el.closest('.line'), x, 5);
      field.dataset.tone = x[3];
      field.setAttribute('aria-label', x[0] + (x[3] === 'income' ? '收入' : '支出') + '金額');
      if (x[3] === 'expense') field.placeholder = '0';
      box.onchange = () => {
        x[2] = box.checked;
        update();
        if (x[3] === 'income' && x[2] && !x[1]) field.focus();
      };
      money(el.parentElement.nextElementSibling, x[1], (v) => {
        x[1] = v;
        box.checked = x[2] = true;
      });
    });
    if (q('#all'))
      q('#all').onclick = () => {
        const on = !d.f.every((x) => x[2]);
        root.querySelectorAll('[type=checkbox]').forEach((el, j) => {
          el.checked = d.f[j][2] = on;
        });
        update();
        const emptyIncome = d.f.findIndex((x) => x[3] === 'income' && !x[1]);
        if (on && emptyIncome !== -1) root.querySelectorAll('section .amt')[emptyIncome].focus();
      };
    q('#save').onclick = save;
    extras();
    update();
    const rail = q('.pills'),
      current = rail.children[i];
    const toggle = q('.rail-toggle');
    let expanded = false;
    function reveal() {
      if (expanded) return;
      const left = current.getBoundingClientRect().left - rail.getBoundingClientRect().left;
      if (left < 0 || left + current.offsetWidth > rail.clientWidth)
        rail.scrollLeft += left + (current.offsetWidth - rail.clientWidth) / 2;
    }
    const track = document.createElement('div'),
      thumb = document.createElement('div');
    track.className = 'rail-track';
    track.append(thumb);
    rail.after(track);
    function indicate() {
      const fits = rail.scrollWidth <= rail.clientWidth;
      toggle.hidden = !expanded && fits;
      track.hidden = expanded || fits;
      if (track.hidden) return;
      thumb.style.width = (100 * rail.clientWidth) / rail.scrollWidth + '%';
      thumb.style.transform = 'translateX(' + (100 * rail.scrollLeft) / rail.clientWidth + '%)';
    }
    toggle.onclick = () => {
      expanded = rail.classList.toggle('expanded');
      toggle.setAttribute('aria-expanded', String(expanded));
      toggle.textContent = expanded ? '收合' : '展開';
      reveal();
      indicate();
    };
    rail.onscroll = indicate;
    rail.scrollLeft = prevLeft || 0;
    reveal();
    indicate();
    resize?.disconnect();
    resize = new ResizeObserver(() => {
      if (!daily) {
        const bounds = host.getBoundingClientRect();
        host.style.setProperty('--dock-left', bounds.left + 'px');
        host.style.setProperty('--dock-width', bounds.width + 'px');
      }
      host.style.setProperty('--dock', q('.quick-actions').offsetHeight + 'px');
      reveal();
      indicate();
    });
    resize.observe(rail);
    resize.observe(document.documentElement);
    resize.observe(q('.quick-actions'));
    if (fromKey) current.focus({ preventScroll: true });
    rail.onkeydown = (e) => {
      const next =
        e.target[
          e.key === 'ArrowRight' ? 'nextElementSibling' : e.key === 'ArrowLeft' ? 'previousElementSibling' : 'none'
        ];
      if (next) {
        e.preventDefault();
        next.focus();
      }
    };
    let origin,
      start,
      drag = false;
    rail.onpointerdown = (e) => {
      drag = false;
      if (!expanded && e.pointerType === 'mouse' && e.button === 0) {
        origin = e.clientX;
        start = rail.scrollLeft;
      }
    };
    rail.onpointermove = (e) => {
      if (origin == null || !(e.buttons & 1)) return;
      const dx = e.clientX - origin;
      if (Math.abs(dx) > 4) {
        drag = true;
        rail.setPointerCapture(e.pointerId);
      }
      if (drag) rail.scrollLeft = start - dx;
    };
    rail.onpointerup = rail.onpointercancel = () => {
      origin = null;
    };
    rail.addEventListener(
      'click',
      (e) => {
        if (drag && e.detail) {
          e.stopPropagation();
          drag = false;
        }
      },
      true,
    );
    rail.onwheel = (e) => {
      if (expanded) return;
      if (e.deltaX || e.ctrlKey) return;
      const before = rail.scrollLeft;
      rail.scrollLeft += e.deltaY;
      if (rail.scrollLeft !== before) e.preventDefault();
    };
  }
  function money(el, value, change) {
    el.enterKeyHint = 'next';
    el.value = value === '' ? '' : fmt(value);
    const size = () => el.classList.toggle('long', fmt(Number(el.value.replaceAll(',', '')) || 0).length > 6);
    size();
    el.onfocus = () => {
      el.value = el.value.replaceAll(',', '');
      el.dataset.valid = el.value;
      el.select();
      requestAnimationFrame(revealAmount);
    };
    el.oninput = () => {
      const text = el.value.replaceAll(',', '');
      if (!/^\d{0,9}(?:\.\d{0,2})?$/.test(text)) {
        el.value = el.dataset.valid || '';
        return;
      }
      el.value = text;
      el.dataset.valid = text;
      size();
      change(el.value);
      update();
      requestAnimationFrame(revealAmount);
    };
    el.onblur = () => {
      if (el.value && el.value !== '.') el.value = fmt(el.value);
    };
  }

  function extras() {
    q('#extras').replaceChildren();
    d.extra.forEach(addRow);
    ensureBlank();
  }
  function ensureBlank() {
    const last = d.extra.at(-1);
    if (last && !last[5] && (!last[2] || !Number(last[1]))) return;
    const blank = ['', '', ''];
    d.extra.push(blank);
    addRow(blank);
  }
  function addRow(x) {
    const el = document.createElement('div');
    el.className = 'new line';
    el.innerHTML =
      '<div class="picker"><input class="pick" aria-expanded="false" role="combobox" aria-autocomplete="list" aria-label="收支分類" placeholder="選擇收支分類" maxlength="40" autocomplete="off"></div><input class="amt" inputmode="decimal" aria-label="金額" placeholder="金額"><button type="button" aria-label="移除這筆">' +
      removeIcon +
      '</button><div class="choices" hidden><div class="options" role="listbox"></div></div>';
    const [wrap, amount, remove, panel] = el.children;
    const pick = wrap.firstChild,
      options = panel.firstChild;
    options.id = 'choices-' + crypto.randomUUID();
    pick.setAttribute('aria-controls', options.id);
    pick.enterKeyHint = 'next';
    const review=document.createElement('div');
    review.className='review-line';
    const reason=document.createElement('span'), resolve=document.createElement('button');
    resolve.type='button';
    review.append(reason,resolve);
    const kinds=[];
    if(x[5]?.newCategory){
      for(const [kind,label] of [['expense','支出'],['income','收入']]){
        if(kind==='income' && shops[active]==='共同支出')continue;
        const button=document.createElement('button');
        button.type='button';
        button.textContent=label;
        button.className='review-kind';
        button.onclick=()=>{ x[2]=kind; x[5]=null; close(); changed(); };
        kinds.push(button);
        review.append(button);
      }
    }
    el.append(review);
    function showReview(){
      review.hidden=!x[5];
      if(!x[5])return;
      const proposed=x[5].newCategory && !!x[0] && !x[2];
      for(const button of kinds)button.hidden=!proposed;
      resolve.hidden=!!proposed;
      reason.textContent=proposed?'新分類':'待確認 · '+x[5].raw;
      if(proposed && !x[5].raw.includes(x[0])){
        const heard=document.createElement('span');
        heard.textContent='聽到「'+x[5].raw+'」';
        reason.append(document.createElement('br'),heard);
      }
      resolve.textContent=x[2]?'確認分類':'選擇分類';
    }
    resolve.onclick=()=>{
      if(!x[2]){pick.focus();pick.select();return;}
      x[5]=null;
      changed();
    };
    let highlighted;
    function highlight(option) {
      highlighted?.removeAttribute('aria-selected');
      highlighted = option;
      if (!option) return pick.removeAttribute('aria-activedescendant');
      option.setAttribute('aria-selected', 'true');
      pick.setAttribute('aria-activedescendant', option.id);
      const bounds = options.getBoundingClientRect(), rect = option.getBoundingClientRect();
      if (rect.bottom > bounds.bottom) options.scrollTop += rect.bottom - bounds.bottom;
      else if (rect.top < bounds.top) options.scrollTop += rect.top - bounds.top;
    }
    let events;
    function placeMenu(event) {
      if (!el.isConnected || !el.getClientRects().length) return close();
      const viewport = window.visualViewport;
      const top = viewport?.offsetTop || 0;
      const upper = Math.max(top, daily ? q('.pills').getBoundingClientRect().bottom :
        document.querySelector('.app-header')?.getBoundingClientRect().bottom || 0);
      const lower = Math.min(top + (viewport?.height || innerHeight), q('.quick-actions').getBoundingClientRect().top);
      let field = wrap.getBoundingClientRect();
      // The keyboard can resize the visible area after the input receives focus.
      if (event?.type === 'scroll' && (field.top >= lower || field.bottom <= upper)) return close();
      if (event?.type !== 'scroll' && lower - upper > field.height + 70 && (field.bottom > lower - 6 || field.top < upper + 6)) {
        const delta = field.bottom > lower - 6 ? field.bottom - lower + 6 : field.top - upper - 6;
        (host.closest('.gScroll') || window).scrollBy({ top: delta, behavior: 'instant' });
        field = wrap.getBoundingClientRect();
      }
      const row = el.getBoundingClientRect();
      const above = field.top - upper - 6;
      const below = lower - field.bottom - 6;
      const upwards = below < 236 && above > below;
      options.style.maxHeight = Math.max(0, Math.min(220, (upwards ? above : below) - 16)) + 'px';
      panel.style.width = row.width + 'px';
      panel.style.left = row.left + 'px';
      panel.style.top = (upwards ? field.top - panel.offsetHeight - 5 : field.bottom + 5) + 'px';
    }
    function close() {
      highlight(null);
      events?.abort();
      if (closeMenu === close) closeMenu = null;
      panel.hidden = true;
      pick.setAttribute('aria-expanded', 'false');
    }
    function list() {
      const term = x[2] ? '' : pick.value.trim();
      const matches = [];
      options.replaceChildren();
      const groups = [
        ['income', '收入', new Set(incomeNames)],
        ['expense', '支出', new Set(names)],
      ];
      if (shops[active] === '共同支出') groups.shift();
      for (const [key, title, items] of groups) {
        for (const draft of Object.values(drafts))
          for (const [name, , kind] of draft.extra) if (kind === key && name) items.add(name);
      }
      function choice(key, title, item, create) {
        const b = document.createElement('button');
        b.type = 'button';
        b.id = options.id + '-' + options.childElementCount;
        b.tabIndex = -1;
        if (!create) matches.push(item);
        b.dataset.tone = key;
        b.setAttribute('role', 'option');
        b.setAttribute('aria-label', (create ? '＋ 新增' : '') + title + '－' + item);
        b.innerHTML = mark(key);
        const text = document.createElement('span');
        text.className = 'choice-name';
        text.textContent = (create ? '＋ 新增 ' : '') + item;
        b.append(text);
        b.onclick = () => {
          x[2] = key;
          x[0] = item;
          if(x[5])x[5]=null;
          close();
          changed();
          amount.focus();
        };
        options.append(b);
      }
      for (const [key, title, items] of groups)
        for (const item of items) {
          if ((title + '－' + item).toLowerCase().includes(term.toLowerCase())) choice(key, title, item, false);
        }
      if (term) for (const [key, title, items] of groups) if (!items.has(term)) choice(key, title, term, true);
      options.scrollTop = 0;
      highlight(options.children[defaultCategoryIndex(matches, term)]);
    }
    function openList() {
      if (closeMenu !== close) {
        closeMenu?.();
        closeMenu = close;
        events = new AbortController();
        const opts = { signal: events.signal, passive: true };
        window.addEventListener('resize', placeMenu, opts);
        window.addEventListener('scroll', placeMenu, { ...opts, capture: true });
        window.visualViewport?.addEventListener('resize', placeMenu, opts);
        window.visualViewport?.addEventListener('scroll', placeMenu, opts);
        document.addEventListener('pointerdown', e => {
          if (!e.composedPath().includes(el)) close();
        }, { ...opts, capture: true });
      }
      panel.hidden = false;
      pick.setAttribute('aria-expanded', 'true');
      list();
      placeMenu();
    }
    wrap.onclick = (e) => {
      if (e.target === wrap) {
        pick.focus();
        openList();
      }
    };
    pick.onfocus = () => {
      openList();
      if (x[2]) pick.select();
    };
    pick.onclick = () => {
      if (panel.hidden) openList();
      if (x[2]) pick.select();
    };
    pick.oninput = () => {
      x[2] = '';
      x[0] = pick.value;
      if(x[5])delete x[5].newCategory;
      showReview();
      pick.dataset.tone = '';
      amount.dataset.tone = '';
      wrap.querySelector('.kind')?.remove();
      pick.setAttribute('aria-label', '收支分類');
      update();
      openList();
    };
    el.addEventListener('keydown', (e) => {
      if (e.isComposing || e.keyCode === 229) return;
      if (e.target === pick && !e.ctrlKey && !e.altKey && !e.metaKey) {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          if (panel.hidden) openList();
          const down = e.key === 'ArrowDown';
          highlight(highlighted ? (down ? highlighted.nextElementSibling : highlighted.previousElementSibling) || highlighted
            : down ? options.firstElementChild : options.lastElementChild);
          return;
        }
        if (e.key === 'Enter' || (e.key === 'Tab' && !e.shiftKey && highlighted)) {
          e.preventDefault();
          if (panel.hidden) openList();
          if (highlighted) highlighted.click();
          else if (x[2]) amount.focus();
          else highlight(options.firstElementChild);
          return;
        }
      }
      if (e.key === 'Escape' && !panel.hidden) {
        e.preventDefault();
        pick.focus();
        close();
      }
    });
    el.addEventListener('focusout', (e) => {
      if (e.relatedTarget && !el.contains(e.relatedTarget)) close();
    });
    amount.addEventListener('focus', close);
    function sync() {
      showReview();
      amount.dataset.tone = x[2];
      pick.dataset.tone = x[2];
      wrap.querySelector('.kind')?.remove();
      if (x[2]) wrap.insertAdjacentHTML('afterbegin', mark(x[2]));
      pick.setAttribute('aria-label', x[2] ? (x[2] === 'income' ? '收入分類' : '支出分類') : '收支分類');
      pick.value = x[0];
      remove.hidden = !x.some(Boolean);
      el.classList.toggle('blank', remove.hidden);
    }
    function changed() {
      sync();
      if (!x.some(Boolean) && d.extra.at(-1) !== x) {
        d.extra.splice(d.extra.indexOf(x), 1);
        el.remove();
      }
      ensureBlank();
      update();
    }
    money(amount, x[1], (v) => {
      x[1] = v;
      changed();
    });
    remove.onclick = () => {
      d.extra.splice(d.extra.indexOf(x), 1);
      el.remove();
      ensureBlank();
      update();
    };
    sync();
    addNote(el, x, 4);
    q('#extras').append(el);
  }

  function addNote(el, x, index) {
    const note = document.createElement('input');
    note.className = 'rowNote';
    note.placeholder = '備註（選填）';
    note.maxLength = 300;
    note.value = x[index] || '';
    note.setAttribute('aria-label', '備註');
    note.oninput = () => {
      x[index] = note.value;
      update();
    };
    const box = document.createElement('div');
    box.className = 'notes';
    box.append(note);
    el.append(box);
  }

  const itemsFor = (draft) =>
    draft
      ? draft.f
          .filter((x) => x[2])
          .map((x) => [x[0], x[1], x[3], undefined, x[5]])
          .concat(draft.extra.filter((x) => x[0].trim() || x[1] !== '' || x[3] || x[4] || x[5]))
      : [];
  const groups = () => shops.map((name) => [name, itemsFor(drafts[name])]).filter(([, items]) => items.length);
  const complete = ([name, amount, type]) =>
    !!(name.trim() && type && Number(amount) > 0 && Number(amount) <= 999999999);
  function amounts(items) {
    return summary(...['income', 'expense'].map((type) => sum(items.filter((x) => x[2] === type && !x[5]))));
  }
  function markRequired(field, missing) {
    if (missing) field.setAttribute('aria-invalid', 'true');
    else field.removeAttribute('aria-invalid');
  }
  function update() {
    root.querySelectorAll('#extras .new').forEach((row, index) => {
      const item = d.extra[index];
      const started = !!(item[0].trim() || item[1] !== '' || item[3] || item[4]);
      markRequired(row.querySelector('.pick'), started && !item[2] && !item[5]);
      const amount = row.querySelector('.amt');
      markRequired(amount, started && !(Number(item[1]) > 0));
      amount.placeholder = started ? '填金額' : '金額';
    });
    if (q('#all')) {
      q('#all').textContent = d.f.every((x) => x[2]) ? '取消全選' : '全選';
      root.querySelectorAll('section .amt').forEach((field, index) => {
        const item = d.f[index];
        markRequired(field, item[2] && !(Number(item[1]) > 0));
        if (item[3] === 'income') field.placeholder = item[2] ? '輸入金額' : fmt(item[4]);
      });
    }
    const list = groups(),
      all = list.flatMap(([, items]) => items),
      here = itemsFor(d);
    const showAll = list.length > 1;
    const flagged=all.filter(item=>item[5]).length;
    root.querySelectorAll('.pills button').forEach((btn, i) => {
      const lines = itemsFor(drafts[shops[i]]),
        badge = btn.querySelector('.count');
      badge.hidden = !lines.length;
      badge.title = daily ? '當日有收支' : '有未儲存的收支';
      badge.classList.toggle(
        'missing',
        lines.some((r) => r[5] || !complete(r)),
      );
      btn.setAttribute(
        'aria-label',
        shops[i] + (lines.some(r=>r[5])?'，語音待確認':'') + (lines.length ? (daily ? '，當日有收支' : '，有未儲存的收支') : ''),
      );
    });
    let area = q('.totals');
    if (!area) {
      area = document.createElement('div');
      area.className = 'totals';
      area.setAttribute('aria-live', 'polite');
      q('.sum').replaceWith(area);
    }
    const line = (label, items) =>
      '<div class="compactLine"><strong title="' +
      esc(label).replaceAll('"', '&quot;') +
      '">' +
      esc(label) +
      '</strong>' +
      amounts(items) +
      '</div>';
    const scrollTop = area.querySelector('.storeTotals')?.scrollTop || 0;
    const subtotals = showAll
      ? '<div class="storeTotals">' + list.map(([name, items]) => line(name || '未指定', items)).join('') + '</div>'
      : line(list[0]?.[0] || shops[active] || '未指定', list[0]?.[1] || here);
    area.innerHTML =
      '<div class="compactLabels"><span>'+(flagged && !showAll?'已確認合計':'門市')+'</span><span>收入</span><span>支出</span><span>結餘</span></div>' +
      subtotals +
      (showAll ? line(flagged?'已確認合計':'全部合計', all) : '');
    if (area.parentElement !== q('.quick-actions')) q('.quick-actions').prepend(area);
    const longest = Math.max(...[...area.querySelectorAll('b')].map(el => el.textContent.length));
    area.classList.toggle('dense', longest > 7);
    area.classList.toggle('large-values', longest > 9);
    area.classList.toggle('many', list.length > 3);
    area.classList.toggle('stacked', [...area.querySelectorAll('strong')].some(el=>el.textContent.length > 5) ||
      longest > 6);
    // Stacked totals hide the store column heading.
    if(flagged && !showAll && area.classList.contains('stacked')){
      area.querySelector('.compactLine strong').textContent+=' · 已確認合計';
    }
    if (showAll) {
      const scroller = area.querySelector('.storeTotals');
      scroller.scrollTop = scrollTop;
      const current = scroller.children[list.findIndex(([name]) => name === shops[active])];
      if (current) {
        const row = current.getBoundingClientRect(), box = scroller.getBoundingClientRect();
        if (row.top < box.top) scroller.scrollTop += row.top - box.top;
        else if (row.bottom > box.bottom) scroller.scrollTop += row.bottom - box.bottom;
      }
    }
    const dock = q('.quick-actions');
    host.style.setProperty('--dock', dock.offsetHeight + 'px');
    if (daily) q('#save').disabled = !all.length;
    q('#save').textContent = daily ? '儲存當日帳目' : all.length ? '儲存全部帳目' : '儲存帳目';
    q('[role=alert]').textContent = '';
    const pending = all.filter(item => !complete(item)).length;
    if (flagged) q('#save').textContent='核對語音草稿（'+flagged+' 筆待確認）';
    else if (pending) q('#save').textContent += '（' + pending + ' 筆待填）';
    if (!daily) {
      const key = pendingKey(day);
      const kept = Object.fromEntries(Object.entries(drafts).filter(([, v]) =>
        itemsFor(v).length || v.f.some(x => x[5] || String(x[1]) !== String(x[3] === 'income' ? '' : x[4]))));
      if (Object.keys(kept).length) {
        unsavedKeys.add(key);
        storage.set(key, kept);
      } else {
        unsavedKeys.delete(key);
        storage.remove(key);
      }
    }
  }
  async function confirmCategories(list) {
    if(daily)return true;
    const newNames=new Set();
    for(const [,items] of list)for(const [value,,type] of items){
      const name=value.trim();
      if(settings.categories.some(c=>c.type===type && (c.name===name || c.aliases.includes(name))))continue;
      newNames.add((type==='income'?'收入':'支出')+' · '+name);
    }
    if(!newNames.size)return true;
    const modal=document.createElement('dialog');
    modal.className='category-confirm';
    modal.setAttribute('aria-labelledby','new-category-title');
    modal.innerHTML='<h2 id="new-category-title">新增分類並儲存帳目？</h2><ul></ul><div><button type="button" autofocus>返回修改</button><button type="button">新增並儲存</button></div>';
    for(const name of newNames){
      const li=document.createElement('li');
      li.textContent=name;
      modal.querySelector('ul').append(li);
    }
    const [back,accept]=modal.querySelectorAll('button');
    back.onclick=()=>modal.close();
    accept.onclick=()=>modal.close('save');
    shadow.append(modal);
    const closeOnLeave=()=>modal.close();
    window.addEventListener('hashchange',closeOnLeave);
    try{
      return await new Promise(resolve=>{
        modal.onclose=()=>resolve(modal.returnValue==='save');
        modal.showModal();
      });
    }finally{
      window.removeEventListener('hashchange',closeOnLeave);
      modal.remove();
    }
  }
  async function save() {
    const list = groups();
    if (!list.length) {
      q('[role=alert]').textContent = '請先勾選或新增收支';
      return;
    }
    if (!q('#quick-date').reportValidity()) return;
    const flagged=list.find(([,items])=>items.some(item=>item[5]));
    if(flagged){
      entry(shops.indexOf(flagged[0]));
      const target=q('.review-line:not([hidden])');
      target?.scrollIntoView({block:'center'});
      target?.querySelector('button:not([hidden])')?.focus({preventScroll:true});
      return;
    }
    for (const [store, items] of list) {
      const bad = items.find((r) => !complete(r));
      if (bad) {
        entry(shops.indexOf(store));
        const field = q('input[aria-invalid="true"]');
        const hint = !bad[2] ? '請選擇收支分類' : '請填寫「' + bad[0] + '」的金額';
        q('[role=alert]').textContent = store + '：' + hint + '，尚未儲存。';
        if (field) {
          field.focus({ preventScroll: true });
          requestAnimationFrame(revealAmount);
        }
        return;
      }
    }
    const fingerprint = JSON.stringify([day, list]);
    const before=drafts, catalog=settings;
    if(!await confirmCategories(list))return;
    if(before!==drafts || settings!==catalog || fingerprint!==JSON.stringify([day,groups()]) || host.inert || host.hidden)return;
    const key = pendingKey(day) + ':retry';
    const old = daily ? daily.retry : storage.get(key);
    const retry = old?.fingerprint === fingerprint ? old : { fingerprint, id: 'quick-' + crypto.randomUUID() };
    if (daily) daily.retry = retry;
    else storage.set(key, retry);
    host.inert = true;
    const button = q('#save');
    const label = button.textContent;
    button.disabled = true;
    button.textContent = '儲存中…';
    try {
      await submit(
        day,
        list.map(([s, f]) => [s, f.map(([name, v, t, id, note]) => [name.trim(), Number(v), t, id, note])]),
        retry.id,
      );
      if (!daily) storage.remove(key);
    } catch (e) {
      q('[role=alert]').textContent = e.message;
      q('[role=alert]').scrollIntoView({ block: 'center' });
    } finally {
      if (button.isConnected) host.inert = false;
      button.disabled = false;
      button.textContent = label;
    }
  }
  return { start, render, setVoice, voiceMode:()=>voiceMode, clearSaved, hasChanges: () => unsavedKeys.size > 0, discard,
    dispose: () => {
      closeMenu?.();
      resize?.disconnect();
      window.visualViewport?.removeEventListener('resize', revealAmount);
    } };
}
