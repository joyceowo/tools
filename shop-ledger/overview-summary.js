import { totals, shiftDay } from './ledger.js';
import { rangeRows, previousRange, compareRanges } from './reporting.js';
import { comparisonTone } from './chart-design.js';
const money = (value) => new Intl.NumberFormat('zh-TW', { maximumFractionDigits: 2 }).format(value);
const overviewPercent = new Intl.NumberFormat('zh-TW', { maximumFractionDigits: 0, signDisplay: 'exceptZero' });
export function overviewRanges(end) {
  const date = new Date(end + 'T12:00:00Z');
  date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7));
  const year = end.slice(0, 4),
    month = end.slice(0, 7),
    iso = (d) => d.toISOString().slice(0, 10);
  const monday = iso(date),
    sunday = iso(new Date(date.getTime() + 6 * 86400000));
  const monthEnd = iso(new Date(Date.UTC(+year, +month.slice(5), 0)));
  return [
    { start: monday, end: sunday },
    { start: month + '-01', end: monthEnd },
    { start: year + '-01-01', end: year + '-12-31' },
  ];
}
export function setupOverview(panel) {
  let compareView = false;
  function showPeriods(end, source, annualCoverage) {
    const year = end.slice(0, 4),
      month = end.slice(0, 7),
      spans = overviewRanges(end);
    const { start: monday, end: sunday } = spans[0];
    const values = spans.map((span, index) => {
      const { start } = span,
        list = rangeRows(source, span),
        sum = totals(list),
        prior = previousRange(span, 'year');
      // Keep full calendar months across leap years and compare seven full days.
      if (index === 1) prior.end = overviewRanges(prior.start)[1].end;
      if (index === 0) prior.start = shiftDay(prior.end, -6);
      const changes = compareView ? compareRanges(source, span, prior) : [];
      return ['income', 'expense', 'balance'].map((key) => {
        if (!list.length || +start.slice(0, 4) < annualCoverage.startYear) return '—';
        if (!compareView)
          return (
            '<span class="' + (sum[key] < 0 ? 'negative-amount' : '') + '">' + money(sum[key] / 100) + '</span>'
          );
        const pct = changes.find((r) => r.metric === key)?.percent;
        return pct == null || +prior.start.slice(0, 4) < annualCoverage.startYear
          ? '—'
          : '<span class="comparison-change ' +
              comparisonTone(key, pct) +
              '">' +
              overviewPercent.format(pct) +
              '%</span>';
      });
    });

    const short = (s) => s.slice(5).split('-').map(Number).join('/');
    const weekLabel = short(monday) + '–' + short(sunday);
    panel.innerHTML =
      '<div class="until"><strong>收支總覽</strong><button type="button" aria-pressed="' +
      compareView +
      '">' +
      (compareView ? '回到金額' : '較去年同期') +
      '</button></div><table><thead><tr><th>' +
      (compareView ? '增減' : '元') +
      '</th><th aria-label="當週 ' +
      monday +
      ' 至 ' +
      sunday +
      '">當週<small>' +
      weekLabel +
      '</small></th><th>' +
      Number(month.slice(5)) +
      ' 月</th><th>' +
      year +
      ' 年</th></tr></thead><tbody>' +
      ['收入', '支出', '結餘']
        .map((s, i) => '<tr><th>' + s + '</th>' + values.map((v) => '<td>' + v[i] + '</td>').join('') + '</tr>')
        .join('') +
      '</tbody></table>';
    panel.querySelector('button').onclick = () => {
      compareView = !compareView;
      showPeriods(end, source, annualCoverage);
      panel.querySelector('button').focus({ preventScroll: true });
    };
  }
  return showPeriods;
}
