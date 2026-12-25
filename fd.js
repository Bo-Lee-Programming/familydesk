/* Browser demo only: window.FD stands in for the local server (see api() in app.js). */
"use strict";
window.FD = (() => {
  const w = new Worker("worker.js"), waiting = new Map();
  let n = 0, ok, bad;
  const ready = new Promise((a, b) => { ok = a; bad = b; });
  ready.catch(() => {});
  w.onerror = (e) => bad(new Error(e.message || "worker"));
  w.onmessage = ({ data }) => {
    if (data.ready) return ok();
    if (data.failed) return bad(new Error(data.failed));
    waiting.get(data.id)(data); waiting.delete(data.id);
  };
  async function call(method, url, body) {
    await ready;
    const bytes = body === undefined ? null : typeof body === "string" ? new TextEncoder().encode(body) : new Uint8Array(body);
    return new Promise((done) => { waiting.set(++n, done); w.postMessage({ id: n, method, url, body: bytes }); });
  }
  return { ready, call };
})();
