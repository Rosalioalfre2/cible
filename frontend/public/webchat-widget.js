/* Burbuja de WebChat embebible. Uso:
   <script src="https://TU_FRONTEND/webchat-widget.js" data-api="https://TU_API" data-token="TOKEN" data-title="Chat" async></script> */
(() => {
  const s = document.currentScript;
  const api = (s.dataset.api || '').replace(/\/$/, ''), token = s.dataset.token;
  if (!api || !token) return console.error('webchat-widget: faltan data-api / data-token');
  const base = `${api}/api/channels/webhooks/webchat/${token}`;
  const sid = localStorage.wcSid ||= 'web-' + crypto.randomUUID().slice(0, 12);
  const seen = new Set();
  const color = s.dataset.color || '#1976d2';

  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;right:20px;bottom:20px;z-index:2147483647';
  const root = host.attachShadow({ mode: 'open' }); // aísla estilos del tema de WordPress
  root.innerHTML = `<style>
    *{box-sizing:border-box;font:14px system-ui,sans-serif}
    #b{width:56px;height:56px;border-radius:50%;border:0;background:${color};color:#fff;font-size:26px;cursor:pointer;box-shadow:0 2px 10px #0004}
    #w{display:none;width:320px;height:420px;margin-bottom:12px;background:#fff;border-radius:12px;box-shadow:0 4px 24px #0004;flex-direction:column;overflow:hidden}
    #w.open{display:flex}
    h4{margin:0;padding:12px;background:${color};color:#fff}
    #l{flex:1;overflow:auto;padding:8px;background:#fafafa}
    .m{margin:4px 0;padding:6px 10px;border-radius:10px;max-width:80%;white-space:pre-wrap;word-wrap:break-word}
    .in{background:${color};color:#fff;margin-left:auto}.out{background:#eee}
    form{display:flex;border-top:1px solid #ddd}input{flex:1;border:0;padding:10px;outline:0}
    button.s{border:0;background:none;color:${color};padding:0 12px;cursor:pointer;font-weight:600}
  </style>
  <div id="w"><h4></h4><div id="l"></div><form><input placeholder="Escribe un mensaje…" autocomplete="off"><button class="s">Enviar</button></form></div>
  <button id="b" aria-label="Abrir chat">💬</button>`;
  const $ = q => root.querySelector(q);
  $('h4').textContent = s.dataset.title || 'Chat';
  $('#b').onclick = () => { $('#w').classList.toggle('open'); poll(); };

  $('form').onsubmit = async e => {
    e.preventDefault();
    const input = $('input'), contenido = input.value.trim();
    if (!contenido) return;
    const r = await fetch(`${base}/mensaje/`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sid, contenido }) });
    if (r.ok) { input.value = ''; poll(); }
  };

  async function poll() {
    if (!$('#w').classList.contains('open')) return;
    try {
      const r = await fetch(`${base}/mensajes/?session_id=${encodeURIComponent(sid)}`);
      if (!r.ok) return;
      for (const m of (await r.json()).mensajes) {
        if (seen.has(m.id)) continue; seen.add(m.id);
        const d = document.createElement('div');
        d.className = 'm ' + (m.direccion === 'entrante' ? 'in' : 'out');
        d.textContent = m.contenido; $('#l').append(d); $('#l').scrollTop = 1e9;
      }
    } catch (_) {}
  }
  setInterval(poll, 3000);
  document.body.append(host);
})();
