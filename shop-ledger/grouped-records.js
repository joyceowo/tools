import { setupQuickEntry, setupNotesToggle } from './quick-entry.js';
import { validateRow, storeLabel } from './ledger.js';
import { assertEntryDate } from './annual-window.js';
import { resolveName } from './catalog.js';

export function setupGroupedRecords({ $, escapeHtml, money, getState, commit, confirmDiscard }) {
  const groupState = new Map(),
    groupPanel = $('groups');
  const sheet = document.createElement('dialog');
  sheet.id = 'groupSheet';
  sheet.setAttribute('aria-labelledby', 'groupTitle');
  document.body.append(sheet);
  const h = escapeHtml;
  const groupKey = (date, store) => JSON.stringify([date, store]);
  const totalOf = (items) =>
    items.reduce((v, r) => v + (r.type === 'income' ? 1 : -1) * Math.round(r.amount * 100), 0) / 100;
  const signed = (v) => (v > 0 ? '+' : '') + money(v);
  const amountTag = (v) => '<b class="net ' + (v < 0 ? 'loss' : '') + '">' + signed(v) + '</b>';
  const arrow =
    '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M5.5 3 10.5 8l-5 5"/></svg>';
  function grouped(list) {
    const dates = new Map();
    for (const r of list) {
      if (!dates.has(r.date)) dates.set(r.date, new Map());
      const map = dates.get(r.date);
      if (!map.has(r.store)) map.set(r.store, []);
      map.get(r.store).push(r);
    }
    const editors = [];
    let markup = '',
      storeIndex = 0;
    function start(key, def, cls) {
      return (
        '<details class="' +
        cls +
        '" data-key="' +
        h(key) +
        '" ' +
        ((groupState.get(key) ?? def) ? 'open' : '') +
        '>'
      );
    }
    for (const [date, stores] of dates) {
      const dayItems = [...stores.values()].flat();
      const dow = '日一二三四五六'[new Date(date + 'T12:00:00Z').getUTCDay()];
      const editIndex = editors.push(() => openDay(date, dayItems.length, dayItems[0].store)) - 1;
      markup +=
        '<div class="dayBox">' +
        start(date, true, 'gDay') +
        '<summary>' +
        arrow +
        '<span>' +
        date.replaceAll('-', '/') +
        '（' +
        dow +
        '）</span>' +
        amountTag(totalOf(dayItems)) +
        '</summary>';
      for (const [store, items] of stores) {
        const key = groupKey(date, store),
          index = storeIndex++;

        markup +=
          '<div class="gWrap">' +
          start(key, index < 2, 'gStore') +
          '<summary>' +
          arrow +
          '<span>' +
          h(storeLabel(store)) +
          '</span>' +
          amountTag(totalOf(items)) +
          '</summary><div class="gRows">';
        for (const r of items) {
          markup +=
            '<div class="gSwipe" data-record-id="' +
            h(r.id) +
            '"><div class="gTools"><button data-edit="' +
            h(r.id) +
            '">修改</button><button data-delete="' +
            h(r.id) +
            '">刪除</button></div><button class="gRow" data-id="' +
            h(r.id) +
            '"><span class="gType ' +
            r.type +
            '">' +
            (r.type === 'income' ? '收入' : '支出') +
            '</span><span>' +
            h(r.category) +
            (r.note ? '<small>' + h(r.note) + '</small>' : '') +
            '</span><span class="gMoney">' +
            (r.type === 'income' ? '+' : '−') +
            money(r.amount) +
            '</span></button></div>';
        }
        markup += '</div></details></div>';
      }
      markup +=
        '</details><button class="gEdit" data-group="' +
        editIndex +
        '" aria-label="' +
        date +
        ' 修改當日">修改當日</button></div>';
    }
    if (
      markup &&
      ($('filter-type').value !== 'all' || $('filter-category').value || $('filter-search').value.trim())
    )
      markup = '<div class="gFiltered">結餘僅計入符合篩選條件的收支</div>' + markup;
    groupPanel.innerHTML =
      markup ||
      '<p class="gEmpty">這段期間沒有符合條件的記錄。<br><button id="records-adjust-period">調整期間</button></p>';
    groupPanel.querySelectorAll('details').forEach(
      (el) =>
        (el.ontoggle = () => {
          if (el.isConnected) groupState.set(el.dataset.key, el.open);
        }),
    );
    groupPanel.onclick = (e) => {
      const btn = e.target.closest('button');
      if (!btn || btn.closest('[data-delete],[data-edit],#records-adjust-period')) return;
      if (btn.dataset.group != null) editors[btn.dataset.group]();
      else {
        const r = list.find((r) => r.id === btn.dataset.id);
        openDay(r.date, list.filter((x) => x.date === r.date).length, r.store);
      }
    };
  }

  function openDay(date, shown, initial) {
    const { view, rows, catalog, annualCoverage, revision, blocked } = getState();
    if (blocked || sheet.open) return;
    const original = view.filter((r) => r.date === date);
    const expected = rows.filter((r) => r.date === date);
    const names = [
      ...new Set([...original.map((r) => r.store), ...catalog.stores.filter((s) => s.active).map((s) => s.name)]),
    ];
    if (
      !catalog.stores.some((s) => s.name === '共同支出' || s.aliases.includes('共同支出')) &&
      !names.includes('共同支出')
    )
      names.push('共同支出');
    const data = Object.create(null);
    for (const name of names)
      data[name] = {
        day: '',
        f: [],
        extra: original.filter((r) => r.store === name).map((r) => [r.category, r.amount, r.type, r.id, r.note]),
      };
    sheet.innerHTML =
      '<header><button id="gCancel">取消</button><strong id="groupTitle">修改當日帳目</strong><button id="showNotes" aria-pressed="false">備註</button></header><div class="gScroll">' +
      (shown < original.length
        ? '<div id="gNotice">含篩選外的 ' + (original.length - shown) + ' 筆，以下為當日全部門市。</div>'
        : '') +
      '<div id="dayFields"></div></div>';
    const host = $('dayFields');
    setupNotesToggle(host, $('showNotes'));
    let dirty = false;
    let saving = false;
    const editor = setupQuickEntry(
      host,
      null,
      async (day, groups, batch) => {
        assertEntryDate(day, annualCoverage, Number(date.slice(0, 4)));
        let index = 0;
        const stamp = new Date().toISOString();
        const updated = groups.flatMap(([store, items]) =>
          items.map(([name, amount, type, id, note]) => {
            const category = resolveName(catalog, 'categories', name, type);
            const before = original.find((r) => r.id === id);
            const same =
              before &&
              day === date &&
              before.category === category &&
              before.amount === amount &&
              before.type === type &&
              before.note === note;
            if (same) return expected.find((r) => r.id === id);
            if (catalog.categories.some((c) => c.name === category && c.type === type && !c.active))
              throw Error(category + ' 已停用');
            return validateRow({
              date: day,
              store,
              category,
              amount,
              type,
              id: id || batch + '_' + index++,
              note: note || '',
              updatedAt: stamp,
            });
          }),
        );
        const removed = original.filter((r) => !updated.some((v) => v.id === r.id)).length;
        const deleteDay = updated.length === 0;
        const warning = deleteDay ? '刪除 ' + date + ' 全部門市共 ' + removed + ' 筆帳目' : [
          day !== date
            ? '將 ' +
              date +
              ' 全部門市的帳目移到 ' +
              day +
              (rows.some((r) => r.date === day) ? '，並與原有帳目合併' : '')
            : '',
          removed ? '移除 ' + removed + ' 筆原有收支' : '',
        ]
          .filter(Boolean)
          .join('，');
        if (warning && !confirm(warning + '，確定儲存？')) {
          host.shadowRoot.querySelector('#save').disabled = false;
          return;
        }
        saving = true;
        $('gCancel').disabled = true;
        try {
          await commit(updated, { deleteDay, expectedRecords: expected, expectedRevision: revision, originalDate: date });
          if (deleteDay) groupState.delete(date);
          else groupState.set(day, true);
          sheet.close();
        } finally {
          saving = false;
          $('gCancel').disabled = false;
        }
      },
      { data, initial },
    );
    sheet.showModal();
    editor.render(
      'day',
      { ...catalog, stores: names.map((name) => ({ name, active: true })) },
      [],
      date,
      annualCoverage,
    );
    host.shadowRoot.addEventListener('input', () => (dirty = true));
    host.shadowRoot.addEventListener('click', (e) => {
      if (e.target.closest('.new>button,.options button')) dirty = true;
    });
    function cancel() {
      if (saving) return;
      if (dirty) confirmDiscard('當日帳目', () => sheet.close());
      else sheet.close();
    }
    $('gCancel').onclick = cancel;
    sheet.oncancel = (e) => {
      e.preventDefault();
      cancel();
    };
    sheet.onclose = () => {
      editor.dispose();
      sheet.replaceChildren();
    };
    $('gCancel').focus({ preventScroll: true });
  }

  return grouped;
}
