/* A postMessage bridge keeps initData out of URLs and avoids unsupported CORS workarounds. */
class CalendarTransport {
  constructor(backendUrl) {
    const url = new URL(backendUrl);
    if (url.origin !== 'https://script.google.com' || !/^\/macros\/s\/[A-Za-z0-9_-]+\/exec$/.test(url.pathname) || backendUrl.includes('REPLACE_')) throw new Error('請先完成部署設定，再從 Telegram 開啟行事曆。');
    this.channel = Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, '0')).join('');
    this.pending = new Map();
    this.ready = new Promise((resolve, reject) => {
      this.readyTimer = setTimeout(() => reject(new Error('行事曆後端連線逾時。請確認匿名部署權限及前端網域設定。')), 45000);
      this.resolveReady = resolve;
    });
    window.addEventListener('message', e => this.onMessage(e));
    url.searchParams.set('channel', this.channel);
    this.frame = document.createElement('iframe'); this.frame.hidden = true; this.frame.title = '行事曆安全連線'; this.frame.src = url.href;
    document.body.append(this.frame);
  }
  onMessage(event) {
    let origin;
    try { origin = new URL(event.origin); } catch { return; }
    if (origin.protocol !== 'https:' || !(origin.hostname === 'script.googleusercontent.com' || origin.hostname.endsWith('-script.googleusercontent.com'))) return;
    const m = event.data;
    if (!m || m.calendarBridge !== true || m.channel !== this.channel) return;
    if (m.kind === 'ready' && !this.peer) {
      this.peer = event.source; this.peerOrigin = event.origin;
      clearTimeout(this.readyTimer); this.resolveReady(); return;
    }
    if (event.source !== this.peer || event.origin !== this.peerOrigin || m.kind !== 'response') return;
    const pending = this.pending.get(m.id); if (!pending) return;
    clearTimeout(pending.timer); this.pending.delete(m.id);
    if (m.result?.ok) pending.resolve(m.result.data);
    else { const error = new Error(m.result?.error?.message || '後端回應異常'); error.code = m.result?.error?.code; pending.reject(error); }
  }
  async call(request) {
    await this.ready;
    const id = crypto.randomUUID();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error('操作逾時，結果尚未確認。請重新整理查核資料，再決定是否重試。'));
      }, 90000);
      this.pending.set(id, {resolve, reject, timer});
      this.peer.postMessage({kind: 'request', channel: this.channel, id, request}, this.peerOrigin);
    });
  }
}
window.CalendarTransport = CalendarTransport;

// Start the bridge while the independent Telegram SDK is downloading.
// This hint only starts a connection; the backend still verifies signed initData.
if (window.CALENDAR_CONFIG?.backendUrl && (window.Telegram?.WebApp?.initData || /(?:^#|&)tgWebAppData=/.test(window.location?.hash || ''))) {
  try {
    window.CALENDAR_TRANSPORT = new CalendarTransport(window.CALENDAR_CONFIG.backendUrl);
    window.CALENDAR_TRANSPORT.ready.catch(() => {});
  } catch (_) { /* The normal startup path displays configuration errors. */ }
}
