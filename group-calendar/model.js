/* Calendar interval and view model. Shared by browser rendering and local tests. */
(function(root) {
  'use strict';
  const monthAdd = (month, delta) => { const d = new Date(month + '-01T00:00:00Z'); d.setUTCMonth(d.getUTCMonth() + delta); return d.toISOString().slice(0, 7); };
  const addDays = (date, delta) => { const d = new Date(date + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + delta); return d.toISOString().slice(0, 10); };
  const range = (mode, month, today) => mode === 'recent' ? {start: today, end: addDays(today, 29)} : {start: month + '-01', end: addDays(monthAdd(month, mode === 'half' ? 6 : 1) + '-01', -1)};
  const overlaps = (event, interval) => event.StartDate <= interval.end && event.EndDate >= interval.start;
  const covered = (coverage, interval) => !!coverage && coverage.start <= interval.start && coverage.end >= interval.end;
  const compare = (a, b) => (a.StartDate + ' ' + (a.Time || '')).localeCompare(b.StartDate + ' ' + (b.Time || '')) || a.EndDate.localeCompare(b.EndDate) || a.Title.localeCompare(b.Title) || a.EventID.localeCompare(b.EventID);
  const select = (events, interval, member = '') => events.filter(e => overlaps(e, interval) && (!member || e.Members.includes(member))).sort(compare);
  function monthWeeks(month, events) {
    const start = month + '-01', end = addDays(monthAdd(month, 1) + '-01', -1);
    const first = addDays(start, -new Date(start + 'T00:00:00Z').getUTCDay());
    const weeks = [];
    for (let date = first; date <= end; date = addDays(date, 7)) {
      const days = Array.from({length: 7}, (_, i) => addDays(date, i));
      const segments = select(events, {start: days[0], end: days[6]})
        .map(event => ({event, start: event.StartDate < days[0] ? days[0] : event.StartDate, end: event.EndDate > days[6] ? days[6] : event.EndDate}))
        .sort((a, b) => a.start.localeCompare(b.start) || b.end.localeCompare(a.end) || compare(a.event, b.event));
      const lanes = [];
      segments.forEach(segment => {
        let lane = lanes.findIndex(end => end < segment.start);
        if (lane < 0) lane = lanes.length;
        lanes[lane] = segment.end;
        segment.lane = lane;
        segment.column = days.indexOf(segment.start) + 1;
        segment.span = days.indexOf(segment.end) - segment.column + 2;
      });
      weeks.push({days, segments});
    }
    return weeks;
  }
  const model = {monthAdd, addDays, range, overlaps, covered, compare, select, monthWeeks};
  if (typeof module !== 'undefined' && module.exports) module.exports = model;
  else root.CalendarModel = Object.freeze(model);
})(typeof window !== 'undefined' ? window : globalThis);
