/* The no-install demo: FamilyDesk's own Python (familydesk/, noticelens/) running inside the page with Pyodide.
   The page asks the same questions it asks the local server; App.answer() answers them. Only the AI's answers are
   replayed (demo/recorded/answers.json). Photos you add stay in this page's memory. */
"use strict";
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.29.0/full/";
importScripts(PYODIDE + "pyodide.js");
let answer;
const ready = (async () => {
  const py = await loadPyodide({ indexURL: PYODIDE });
  const zip = fetch("familydesk.zip").then((r) => { if (!r.ok) throw new Error("familydesk.zip " + r.status); return r.arrayBuffer(); });
  await py.loadPackage(["pillow", "sqlite3"]);
  py.unpackArchive(await zip, "zip", { extractDir: "/fd" });
  answer = py.runPython(`
import json, sys
from datetime import date
from pathlib import Path
sys.path.insert(0, "/fd")
from noticelens import pipeline
saved = json.loads(Path("/fd/demo/recorded/answers.json").read_text(encoding="utf-8"))
pipeline.RECORDED = saved["answers"]
from familydesk.app import App
app = App(date.fromisoformat(saved["today"]))
lambda method, url, body: app.answer(method, url, body.to_bytes() if body else b"")
`);
})();
ready.then(() => postMessage({ ready: true }), (e) => postMessage({ failed: String(e.message || e) }));
onmessage = async ({ data: { id, method, url, body } }) => {
  await ready;
  const out = answer(method, url, body), [status, bytes, type] = out.toJs();
  out.destroy();
  const copy = bytes.slice();
  postMessage({ id, status, type, body: copy }, [copy.buffer]);
};
