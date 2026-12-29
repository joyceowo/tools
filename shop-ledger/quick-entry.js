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
    if (last.id.startsWith('quick-') && !r.id.startsWith(last.id.split('_')[0] + '_')) continue;
    if (!result.has(r.store)) result.set(r.store, { day: r.date.slice(5).replace('-', '/'), f: [] });
    result.get(r.store).f.push([r.category, r.amount, r.type]);
  }
  return result;
}

export function setupQuickEntry(host, storage, submit) {
  const shadow = host.attachShadow({ mode: 'open' });
  shadow.innerHTML = '<link rel="stylesheet" href="quick-entry.css"><div id="quick"></div>';
  const root = shadow.querySelector('#quick'),
    q = (s) => root.querySelector(s);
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
    net = (n) => '<b class="' + (n < 0 ? 'neg' : n > 0 ? 'pos' : '') + '">' + (n > 0 ? '+' : '') + fmt(n) + '</b>',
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
      '<div class="row"><b>門市</b>' +
      dateField() +
      '</div>' +
      '<div class="pills" aria-label="選擇門市">' +
      shops
        .map(
          (s, i) => '<button aria-pressed="' + (active === i) + '" data-store="' + i + '">' + esc(s) + '</button>',
        )
        .join('') +
      '</div>'
    );
  }

  let account, source, settings, clock, resize;
  function render(key, catalog, rows, today, coverage) {
    if (account === key && source === rows && settings === catalog && clock === today) return;
    if (account !== key || clock !== today) {
      drafts = Object.create(null);
      day = today;
    } else {
      // Refresh suggestions after a sync or single entry while preserving user input.
      for (const [shop, draft] of Object.entries(drafts)) {
        if (
          !draft.extra.some((row) => row.some(Boolean)) &&
          !draft.f.some(
            ([, value, checked, type, previous]) => checked || value !== (type === 'income' ? '' : previous),
          )
        )
          delete drafts[shop];
      }
    }
    account = key;
    source = rows;
    settings = catalog;
    clock = today;
    minDay = coverage.startYear + '-01-01';
    maxDay = coverage.endYear + '-12-31';
    const stores = catalog.stores.filter((s) => s.active);
    shops = stores.map((s) => s.name);

    const categories = (type) => catalog.categories.filter((c) => c.active && c.type === type).map((c) => c.name);
    names = new Set(categories('expense'));
    incomeNames = categories('income');
    const previous = lastEntries(rows);
    records = shops.map((name) => previous.get(name) || { day: '', f: [] });
    const preferred = storage.get('quick-store-' + account);
    if (shops.length) {
      entry(Math.max(0, shops.indexOf(preferred ?? stores.find((s) => s.id === catalog.defaultStore)?.name)));
      return;
    }
    root.innerHTML = '<p>請先到<a href="#management">管理頁</a>新增或啟用門市。</p>';
  }
  function clearSaved() {
    delete drafts[shops[active]];
    source = null;
    day = clock;
  }
  function mark(type) {
    return '<span class="kind ' + type + '">' + (type === 'income' ? '收入' : '支出') + '</span>';
  }
  function entry(i) {
    const prevLeft = q('.pills')?.scrollLeft;
    const fromKey = shadow.activeElement?.matches('.pills button:focus-visible');
    active = i;
    storage.set('quick-store-' + account, shops[i]);
    const prev = records[i];
    d = drafts[shops[i]] ??= {
      day: prev.day,
      f: prev.f.map(([name, amount, type]) => [name, type === 'income' ? '' : amount, false, type, amount]),
      extra: [],
    };
    root.innerHTML =
      bar() +
      '<main><section><div class="row line"><h2>上次收支　<small>' +
      d.day +
      '</small></h2>' +
      (d.f.some((x) => x[3] === 'expense') ? '<button id="all" class="sub"></button>' : '') +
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
      (d.f.length ? '' : '<div class="line left"><small>尚無收支紀錄</small></div>') +
      '</section><div id="extras"></div></main><footer><div class="row sum" aria-live="polite"></div><div role="alert"></div><button class="action" id="save">儲存帳目</button></footer>';
    q('#quick-date').oninput = (e) => (day = e.target.value);
    q('.pills').onclick = (e) => {
      const b = e.target.closest('button');
      if (b) entry(Number(b.dataset.store));
    };
    root.querySelectorAll('.category').forEach((el, j) => {
      const x = d.f[j],
        box = el.parentElement.querySelector('input'),
        field = el.parentElement.nextElementSibling;
      el.textContent = x[0];
      field.dataset.tone = x[3];
      field.setAttribute('aria-label', x[0] + (x[3] === 'income' ? '收入' : '支出') + '金額');
      field.placeholder = x[3] === 'income' ? fmt(x[4]) : '0';
      box.onchange = () => {
        x[2] = box.checked;
        update();
        if (x[3] === 'income' && x[2] && !x[1]) {
          field.placeholder = '輸入金額';
          field.focus();
        } else if (x[3] === 'income') field.placeholder = fmt(x[4]);
      };
      money(el.parentElement.nextElementSibling, x[1], (v) => {
        x[1] = v;
        box.checked = x[2] = true;
      });
    });
    if (q('#all'))
      q('#all').onclick = () => {
        const on = !d.f.every((x) => x[3] !== 'expense' || x[2]);
        root.querySelectorAll('[type=checkbox]').forEach((el, j) => {
          if (d.f[j][3] === 'expense') el.checked = d.f[j][2] = on;
        });
        update();
      };
    q('#save').onclick = save;
    extras();
    update();
    const rail = q('.pills'),
      current = rail.children[i];
    function reveal() {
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
      track.hidden = rail.scrollWidth <= rail.clientWidth;
      if (track.hidden) return;
      thumb.style.width = (100 * rail.clientWidth) / rail.scrollWidth + '%';
      thumb.style.transform = 'translateX(' + (100 * rail.scrollLeft) / rail.clientWidth + '%)';
    }
    rail.onscroll = indicate;
    rail.scrollLeft = prevLeft || 0;
    reveal();
    indicate();
    resize?.disconnect();
    resize = new ResizeObserver(() => {
      reveal();
      indicate();
    });
    resize.observe(rail);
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
      if (e.pointerType === 'mouse' && e.button === 0) {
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
      if (e.deltaX || e.ctrlKey) return;
      const before = rail.scrollLeft;
      rail.scrollLeft += e.deltaY;
      if (rail.scrollLeft !== before) e.preventDefault();
    };
  }
  function money(el, value, change) {
    el.value = value === '' ? '' : fmt(value);
    const size = () => el.classList.toggle('long', fmt(Number(el.value.replaceAll(',', '')) || 0).length > 6);
    size();
    el.onfocus = () => {
      el.value = el.value.replaceAll(',', '');
      el.dataset.valid = el.value;
      el.select();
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
    if (last && (!last[2] || !Number(last[1]))) return;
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
    function close() {
      panel.hidden = true;
      pick.setAttribute('aria-expanded', 'false');
    }
    function list() {
      const term = x[2] ? '' : pick.value.trim();
      options.replaceChildren();
      const groups = [
        ['income', '收入', new Set(incomeNames)],
        ['expense', '支出', new Set(names)],
      ];
      for (const [key, title, items] of groups) {
        for (const draft of Object.values(drafts))
          for (const [name, , kind] of draft.extra) if (kind === key && name) items.add(name);
      }
      function choice(key, title, item, create) {
        const b = document.createElement('button');
        b.type = 'button';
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
    }
    function openList() {
      panel.hidden = false;
      pick.setAttribute('aria-expanded', 'true');
      list();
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
      pick.dataset.tone = '';
      amount.dataset.tone = '';
      wrap.querySelector('.kind')?.remove();
      pick.setAttribute('aria-label', '收支分類');
      update();
      openList();
    };
    el.addEventListener('keydown', (e) => {
      if (e.isComposing) return;
      if (e.key === 'Escape' && !panel.hidden) {
        e.preventDefault();
        pick.focus();
        close();
      }
      if (e.target === pick && e.key === 'ArrowDown') {
        e.preventDefault();
        openList();
        options.firstChild?.focus();
      }
      if (e.target === pick && e.key === 'Enter') {
        e.preventDefault();
        if (!panel.hidden) options.firstChild?.focus();
      }
      if (options.contains(e.target) && ['ArrowUp', 'ArrowDown'].includes(e.key)) {
        e.preventDefault();
        (e.key === 'ArrowDown' ? e.target.nextElementSibling : e.target.previousElementSibling || pick)?.focus();
      }
    });
    el.addEventListener('focusout', (e) => {
      if (e.relatedTarget && !el.contains(e.relatedTarget)) close();
    });
    amount.addEventListener('focus', close);
    function sync() {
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
    q('#extras').append(el);
  }
  const selected = () =>
    d.f
      .filter((x) => x[2])
      .map((x) => [x[0], x[1], x[3]])
      .concat(d.extra);
  function update() {
    if (q('#all'))
      q('#all').textContent = d.f.every((x) => x[3] !== 'expense' || x[2]) ? '取消全選支出' : '全選支出';
    const items = selected();
    q('.sum').innerHTML = summary(
      sum(items.filter((x) => x[2] === 'income')),
      sum(items.filter((x) => x[2] === 'expense')),
    );
    q('.sum').classList.toggle(
      'wide',
      [...root.querySelectorAll('.sum b')].some((b) => b.textContent.length > 7),
    );
    q('[role=alert]').textContent = '';
  }
  async function save() {
    const f = selected()
      .filter((x) => x[0].trim() || x[1] !== '')
      .map((x) => [x[0].trim(), +x[1], x[2]]);
    const err = q('[role=alert]');
    if (f.some((x) => !x[2])) {
      err.textContent = '請選擇收入或支出';
      return;
    }
    if (f.some((x) => !x[0] || !x[1])) {
      err.textContent = '請填寫分類名稱和大於零的金額';
      return;
    }
    if (!f.length) {
      err.textContent = '請新增收入或支出，或勾選上次收支';
      return;
    }
    if (!q('#quick-date').reportValidity()) return;

    const fingerprint = JSON.stringify([day, shops[active], f]);
    if (d.fingerprint !== fingerprint) {
      d.fingerprint = fingerprint;
      d.batch = 'quick-' + crypto.randomUUID();
    }
    try {
      await submit(day, shops[active], f, d.batch);
    } catch (error) {
      err.textContent = error.message;
    }
  }
  return { render, clearSaved };
}
