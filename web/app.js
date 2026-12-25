"use strict";
/* FamilyDesk front end. Plain JS, no build step. All text goes through t() (see i18n.js). */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
let S = null;            // state from /api/state
let LANG = "en";         // interface language
let XL = {};             // item id -> explanation in LANG
let page = "week";

/* ---------- helpers ---------- */
const parseISO = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const daysFrom = (a, b) => Math.round((parseISO(b) - parseISO(a)) / 86400000);
function fmtDate(iso, opt = {}) {
  if (!iso) return t("no_date");
  return parseISO(iso).toLocaleDateString(LOCALE[LANG], { weekday: opt.long ? "long" : "short", month: opt.long ? "long" : "short", day: "numeric" });
}
function fmtTime(hhmm) {
  if (!hhmm) return "";
  const [h, m] = hhmm.split(":").map(Number);
  return new Date(2000, 0, 1, h, m).toLocaleTimeString(LOCALE[LANG], { hour: "numeric", minute: "2-digit" });
}
function when(iso) {
  if (!iso) return "";
  const n = daysFrom(S.today, iso);
  return n < 0 ? t("days_ago", { n: -n }) : n === 0 ? t("today") : n === 1 ? t("tomorrow") : t("in_days", { n });
}
const money = (v) => v == null ? "" : "$" + Number(v).toFixed(2).replace(/\.00$/, "");
function childChip(name) {
  if (!name) return `<span class="kid kid-none">${t("whose")}</span>`;
  if (name === "ALL") return `<span class="kid kid-all">${t("all_children")}</span>`;
  const i = S.family.children.findIndex((c) => c.name === name);
  return `<span class="kid kid-${i}">${esc(name.split(" ")[0])}</span>`;
}
const docById = (id) => S.docs.find((d) => d.id === id);
const itemById = (id) => S.items.find((i) => i.id === id);
const unreadTitle = (d) => t(d.source === "photo" && d.error !== "not_recorded" ? "unreadable_photo" : "not_read");
function docTitle(d) {
  if (!d) return "";
  if (d.error) return unreadTitle(d);
  const first = (d.transcript || "").split("\n")[0].replace(/\s*\|.*/, "");
  return (first.length > 60 ? first.slice(0, 60).replace(/[\s,]+\S*$/, "") + "…" : first) || d.filename;
}
const KIND_ICON = { notice: "📄", form: "✍️", bill: "💵", report_card: "📊", transport: "🚌", appointment: "🩺" };
const LABEL_CLS = { checked: "st-checked", corrected: "st-corrected", computed: "st-computed", needs_review: "st-review" };

async function api(path, body, raw) {
  const opt = body === undefined ? {} : { method: "POST", body: raw ? body : JSON.stringify(body) };
  try {
    if (window.FD) return JSON.parse(new TextDecoder().decode((await FD.call(opt.method || "GET", path, opt.body)).body));  // browser demo (web/)
    return await (await fetch(path, opt)).json();
  } catch { return { ok: false, error: "server_unreachable" }; }
}
const photoURL = {};     // browser demo only: paper id -> blob address
async function showPhotos(root) {
  for (const el of $$("img[data-paper]", root)) {
    const id = el.dataset.paper;
    if (!window.FD) { el.src = `/api/doc/${id}/image`; continue; }
    if (!photoURL[id]) { const r = await FD.call("GET", `/api/doc/${id}/image`); photoURL[id] = URL.createObjectURL(new Blob([r.body], { type: r.type })); }
    el.src = photoURL[id];
  }
}
/* A short title in the parent's language: written by hand when a rule knows the errand, else the AI's translation. */
const titleOf = (i) => i.kind === "closure" ? t("school_closed") : i.title ? t("ti_" + i.title) : (LANG !== "en" && XL[i.id]?.task) || i.task;
/* The line under it: what the paper says, in the parent's language when the translation passed its checks. */
function saysOf(i) {
  if (i.kind === "closure") return "";
  if (LANG === "en") return i.title && i.sentence ? `<div class="says" lang="en">${esc(i.sentence)}</div>` : "";
  const x = XL[i.id];
  if (x?.sentence || (i.title && x?.task)) return `<div class="says">${esc(x.sentence || x.task)}</div>`;
  return i.sentence ? `<div class="says" lang="en"><span class="muted">${t("in_english")}:</span> ${esc(i.sentence)}</div>` : "";
}
const first = (n) => (n || "").split(" ")[0];
const groupName = (g) => t("grp_" + g.replace(/ club$/, "").replace(/ /g, "_"), {}, g);
const samples = () => INFO.recorded ? INFO.samples || {} : {};

/* ---------- load / render ---------- */
async function load() {
  S = await api("/api/state");
  render();
  explainPlan();
}
function render() {
  $$("nav button").forEach((b) => b.classList.toggle("on", b.dataset.page === page));
  applyStatic();
  const v = { week: viewWeek, inbox: viewInbox, calendar: viewCalendar, replies: viewReplies, family: viewFamily }[page];
  $("#main").innerHTML = v();
  bind();
}
function go(p) { page = p; render(); window.scrollTo(0, 0); }

/* ---------- This week ---------- */
const PILE = ["trip", "conf", "lunch", "concert", "iep", "report"];  // static/pile: small pictures of the fictional sample papers
function flow(left) {
  // the first screen: the pile of papers on one side, the one plan it becomes on the other
  const b = S.brief, docs = S.docs.filter((d) => d.source === "photo" && !d.error), empty = !S.docs.length && left === undefined;
  const pics = docs.length && left === undefined ? docs.slice(-6).map((d) => `<img data-paper="${d.id}" alt="">`) : PILE.slice(0, left === undefined ? 6 : Math.min(6, left)).map((p) => `<img src="pile/${p}.jpg" alt="">`);
  const tiles = empty ? [] : [
    ["todo", b.todo, t("tile_todo", { n: b.todo }), "calendar"], ["money", money(b.money), t("tile_money"), "calendar"],
    ["changes", b.changes, t("tile_changes", { n: b.changes }), "attention"], ["conflicts", b.conflicts, t("tile_conflicts", { n: b.conflicts }), "attention"],
    ["replies", b.replies, t("tile_replies", { n: b.replies }), "replies"], ...(b.waiting ? [["waiting", b.waiting, t("tile_waiting"), "waiting"]] : [])];
  return `<div class="flow">
    <div class="pile" aria-hidden="true">${pics.join("")}</div>
    <div class="pilecap">${left !== undefined ? t("flow_left", { n: left }) : t("flow_papers", { n: empty ? 13 : S.docs.length })}</div>
    <div class="flowarrow" aria-hidden="true">→</div>
    <div class="oneplan"><div class="planhead">${t("flow_plan")}</div>
    ${empty ? `<div class="example">
        <div>⚠️ ${t("ti_permission")}: <s>${fmtDate("2026-12-01")}</s> → <b>${fmtDate("2026-12-02")}</b></div>
        <div>⏰ ${t("bs_conflicts", { n: 1 })}</div><div>💵 <b>$20.50</b> ${t("tile_money")}</div><div class="small muted">${t("flow_example")}</div></div>`
    : `<div class="tiles">${tiles.map(([k, n, l, to]) => `<button class="tile tile-${k} ${(+String(n).replace(/[$,]/g, "") || 0) ? "" : "zero"}" data-act="go" data-to="${to}"><b>${n}</b><span>${l}</span></button>`).join("")}</div>`}</div></div>`;
}
function viewWeek() {
  const empty = !S.docs.length;
  return `
  <section class="hero">
    <h2>${empty ? t("flow_head") : t("brief_head", { name: first(S.family.parent) })}</h2>
    ${flow()}
    ${empty ? `<div class="hero-actions"><button class="btn btn-primary" data-act="demo">${t("load_demo")}</button>
        <button class="btn btn-ghost" data-act="go" data-to="inbox">${t("add_first")}</button></div>
        ${BOOT ? `<div class="busy"><div class="spinner"></div><div id="bootmsg">${BOOT}</div></div>` : ""}<p class="muted">${t("empty_sub")}</p>`
    : `<p class="muted">${INFO.demo_day ? `<span class="chip">${t("demo_day", { d: fmtDate(S.today, { long: 1 }) })}</span> ` : ""}${briefSentence()} <button class="linkbtn" data-act="speak">🔊 ${t("read_aloud")}</button></p>`}
  </section>
  ${empty ? "" : `<section id="attention">${attention()}</section>${waitingCards()}<section><h3>${t("coming_up")}</h3>${agenda(14)}</section>`}`;
}
/* ---------- waiting on the school ---------- */
function waitingCards() {
  if (!S.waiting.length) return "";
  return `<section id="waiting"><h3>⏳ ${t("w_head")}</h3><div class="att-grid">${S.waiting.map((w) => {
    const letter = S.replies.find((r) => r.id === w.reply_id);
    const since = w.days === 0 ? t("w_today") : t("w_since", { d: fmtDate(w.sent_on), n: w.days, m: w.school_days });
    return `<div class="att att-wait"><div class="att-head">${RK_ICON[w.kind]} ${w.none_fit ? t("w_none_fit") : t("rk_" + w.kind)} ${childChip(w.child)}</div>
      <div class="waitdays"><b>${w.days}</b> <span>${since}</span></div>
      ${w.followup_sent_on ? `<div class="okc chip">${t("w_follow_sent", { d: fmtDate(w.followup_sent_on) })}</div>` : w.followup_ready ? "" : `<div class="small muted">${t("w_not_yet", { n: 3 })}</div>`}
      <details class="small"><summary>${t("w_letter")}</summary><pre class="letter">${esc(letter.english)}</pre></details>
      <div class="row">${w.followup_ready ? `<button class="btn btn-small btn-primary" data-act="followup" data-reply="${w.reply_id}">${t("w_follow")}</button>` : ""}
      <button class="btn btn-small btn-ghost" data-act="answered" data-reply="${w.reply_id}">${t("w_answered")}</button></div></div>`;
  }).join("")}</div>${INFO.demo_day ? `<div class="row">${S.options.some((o) => o.date && daysFrom(S.today, o.date) >= 3) ? `<button class="btn btn-small btn-ghost" data-act="later">⏩ ${t("demo_later")}</button>` : ""} <span class="small muted">${t("demo_day", { d: fmtDate(S.today, { long: 1 }) })}</span></div>` : ""}</section>`;
}
function briefSentence() {
  const b = S.brief, parts = [];
  parts.push(t("bs_todo", { n: b.todo }));
  if (b.money) parts.push(t("bs_money", { m: money(b.money) }) + (b.money_optional ? " " + t("bs_money_opt", { m: money(b.money_optional) }) : ""));
  if (b.changes) parts.push(t("bs_changes", { n: b.changes }));
  if (b.conflicts) parts.push(t("bs_conflicts", { n: b.conflicts }));
  if (b.replies) parts.push(t("bs_replies", { n: b.replies }));
  return parts.join(" · ");
}
function attention() {
  const cards = [], top = [];
  for (const c of S.changes) {
    const od = docById(c.old_doc), nd = docById(c.new_doc);
    cards.push(`<div class="att att-change"><div class="att-head">⚠️ ${t("date_changed")} ${childChip(c.child)}</div>
      <div class="att-title">${esc(titleOf(itemById(c.new)))}</div>
      <div class="change-dates"><s>${fmtDate(c.old_date, { long: 1 })}</s> → <b>${fmtDate(c.new_date, { long: 1 })}</b></div>
      <div class="sbs"><div><span class="small muted">${t("old_paper")} · ${fmtDate(od.letter_date)}</span><q>${esc(c.old_sentence)}</q></div>
      <div><span class="small muted">${t("new_paper")} · ${fmtDate(nd.letter_date)}</span><q class="new">${esc(c.new_sentence)}</q></div></div>
      <div class="small muted">${t("change_note")}</div></div>`);
  }
  const askedHere = new Set();
  for (const c of S.clashes) {  // the server counts these same cards for the number at the top
    if (c.type === "events") {
      const [a, b] = c.events.map(itemById);
      cards.push(`<div class="att att-clash"><div class="att-head">⏰ ${t("time_clash")} · ${fmtDate(c.date, { long: 1 })}</div>
        <div>${t("clash_events", { a: `${esc(titleOf(a))} ${childChip(a.child)}`, b: `${esc(titleOf(b))} ${childChip(b.child)}` })}</div></div>`);
      continue;
    }
    const ev = itemById(c.event), ask = S.asks.find((x) => x.event === c.event);
    if (ask) askedHere.add(ask.event);
    const stuck = !c.free.length && !c.maybe.length;
    const opts = S.options.filter((o) => o.doc === c.doc);
    const paper = (id, kid, title) => { const d = docById(id); return `<button class="ppr" data-act="opendoc" data-doc="${id}">${d.source === "photo" ? `<img data-paper="${id}" alt="">` : ""}<span>${childChip(kid)} <b>${esc(title)}</b></span></button>`; };
    top.push(`<div class="att att-clash att-two"><div class="att-head">⏰ ${t("time_clash")} · ${fmtDate(c.date, { long: 1 })}</div>
      <div class="two">${paper(c.doc, c.child, t("ti_conference"))}<span class="plus">+</span>${paper(ev.doc_id, ev.child, titleOf(ev) + " · " + fmtTime(ev.time))}
      <div class="times">${opts.map((o) => `<div class="tm ${o.clash.length ? "tm-no" : o.maybe.length ? "tm-may" : "tm-ok"}"><b>${fmtTime(o.time)}</b><i>${o.clash.length ? "✗" : o.maybe.length ? "?" : "✓"}</i></div>`).join("")}</div></div>
      <div>${t("clash_text", { opt: esc(c.times.join(", ")), kid: childChip(c.child), ev: esc(titleOf(ev)), kid2: childChip(ev.child), time: fmtTime(ev.time) + (ev.busy_from !== ev.time ? ", " + t("arrive_by", { time: fmtTime(ev.busy_from) }) : "") })}</div>
      ${stuck ? `<div class="nofit">${t("clash_all")}</div>` : ""}
      ${c.maybe.length ? `<div>${t("clash_maybe", { opt: esc(c.maybe.map((x) => x.text).join(", ")) })}</div>` : ""}${ask ? askGroup(ask) : ""}
      ${ask ? "" : `<div><button class="btn btn-primary" data-act="reply" data-kind="conference" data-doc="${c.doc}" data-pre="${stuck ? "none" : c.free[0].time}">${stuck ? t("ask_another") : t("choose_instead", { opt: esc(c.free[0].text) })}</button></div>`}</div>`);
  }
  for (const k of S.asks.filter((x) => !askedHere.has(x.event))) {
    const ev = itemById(k.event);
    cards.push(`<div class="att att-who"><div class="att-head">❓ ${esc(titleOf(ev))} · ${fmtDate(ev.deadline)}</div>${askGroup(k)}</div>`);
  }
  for (const id of S.brief.needs_child) {
    const d = docById(id);
    cards.push(`<div class="att att-who"><div class="att-head">❓ ${t("whose_paper")}</div><div>${esc(docTitle(d))}</div>
      <div class="row">${S.family.children.map((c) => `<button class="btn btn-small btn-ghost" data-act="setchild" data-doc="${id}" data-child="${esc(c.name)}">${esc(c.name.split(" ")[0])}</button>`).join("")}
      <button class="btn btn-small btn-ghost" data-act="setchild" data-doc="${id}" data-child="ALL">${t("all_children")}</button></div></div>`);
  }
  for (const id of S.brief.unread) {
    const d = docById(id);
    cards.push(`<div class="att att-bad"><div class="att-head">${d.source === "photo" ? "📷" : "✉️"} ${unreadTitle(d)}</div>
      <div class="small">${t("err_" + (d.error || "unknown"))} ${t("err_help_" + (d.error || "unknown"), {}, "")}</div>
      <div class="row">${["service_down", "model_not_installed"].includes(d.error) ? `<button class="btn btn-small btn-primary" data-act="retry" data-doc="${id}">${t("try_again")}</button>` : d.error === "not_recorded" ? "" : `<button class="btn btn-small btn-ghost" data-act="go" data-to="inbox">${t("retake")}</button>`}
      <button class="btn btn-small btn-ghost" data-act="deldoc" data-doc="${id}">${t("remove")}</button></div></div>`);
  }
  for (const i of S.plan.filter((x) => x.overdue)) {
    cards.push(`<div class="att att-bad"><div class="att-head">⌛ ${t("overdue")} ${childChip(i.child)}</div><div>${esc(titleOf(i))} · ${fmtDate(i.deadline)}</div>
      <button class="btn btn-small btn-primary" data-act="reply" data-kind="late" data-doc="${i.doc_id}">${t("write_late")}</button></div>`);
  }
  return cards.length + top.length ? `<h3>${t("needs_attention")}</h3>${top.join("")}<div class="att-grid">${cards.join("")}</div>` : "";
}
function askGroup(k) {
  return k.children.map((n) => `<div class="ask"><b>${t("ask_group", { kid: esc(first(n)), group: esc(groupName(k.group)) })}</b>
    <div class="small">${t("ask_why", { kid: esc(first(n)), time: fmtTime(k.arrive) })}</div><q lang="en">${esc(k.sentence)}</q>
    <div class="row">${[["yes", 1], ["no", 0]].map(([w, v]) => `<button class="btn btn-small btn-ghost" data-act="group" data-child="${esc(n)}" data-group="${esc(k.group)}" data-yes="${v}">${t(w)}</button>`).join("")}</div></div>`).join("");
}
function agenda(days) {
  const end = new Date(parseISO(S.today)); end.setDate(end.getDate() + days);
  const endIso = end.toISOString().slice(0, 10);
  const rows = [];
  for (const i of S.plan) if (i.deadline && i.deadline >= S.today && i.deadline <= endIso) rows.push({ ...i, _t: "todo" });
  for (const e of S.events) if (e.deadline >= S.today && e.deadline <= endIso) rows.push({ ...e, _t: e.kind });
  rows.sort((a, b) => (a.deadline + (a.time || "99")).localeCompare(b.deadline + (b.time || "99")));
  if (!rows.length) return `<p class="muted">${t("nothing_soon")}</p>`;
  let html = "", day = "";
  for (const r of rows) {
    if (r.deadline !== day) { day = r.deadline; html += `<div class="day"><b>${fmtDate(day, { long: 1 })}</b> <span class="muted small">${when(day)}</span>${S.closures.includes(day) ? `<span class="closed">${t("no_school")}</span>` : ""}</div>`; }
    html += row(r);
  }
  return `<div class="agenda">${html}</div>`;
}
function row(r) {
  const done = r.state === "done";
  const icon = r._t === "closure" ? "🏫" : r._t === "event" ? (r.data?.is_transport ? "🚌" : "📅") : (r.amount ? "💵" : "✅");
  const src = (r.sources || []).length > 1 ? `<span class="chip">${t("n_papers", { n: r.sources.length })}</span>` : "";
  return `<div class="arow ${done ? "done" : ""}" data-act="opendoc" data-doc="${r.doc_id}" data-item="${r.id}">
    <span class="aicon">${icon}</span>
    <div class="abody"><div class="atitle">${esc(titleOf(r))} ${childChip(r.child)}</div>
      ${saysOf(r)}
      <div class="chips">${r.time ? `<span class="chip">${fmtTime(r.time)}</span>` : ""}${r.busy_from && r.busy_from !== r.time ? `<span class="chip warnc">${t("arrive_by", { time: fmtTime(r.busy_from) })}</span>` : ""}${r.amount ? `<span class="chip money">${money(r.amount)}</span>` : ""}
      ${r._t === "todo" ? `<span class="chip ${r.required ? "req" : "opt"}">${r.required ? t("required") : t("optional")}</span>` : ""}
      ${r.label && r._t === "todo" ? `<span class="st ${LABEL_CLS[r.label]}">${t("lab_" + r.label)}</span>` : ""}${src}</div></div>
    ${r._t === "todo" ? `<button class="tick ${done ? "on" : ""}" data-act="toggle" data-item="${r.id}" title="${t("mark_done")}">✓</button>` : ""}
  </div>`;
}
function speak() {
  if (!("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(t("brief_head", { name: S.family.parent.split(" ")[0] }) + ". " + briefSentence().replace(/·/g, ","));
  u.lang = LOCALE[LANG];
  speechSynthesis.cancel(); speechSynthesis.speak(u);
}
async function explainPlan() {
  if (LANG === "en" || !S || !S.plan.length) return;
  const src = [...S.plan.filter((i) => i.deadline || i.amount), ...S.events.filter((e) => e.kind === "event" && e.time)];
  const items = src.map((i) => ({ task: i.task, sentence: i.sentence, deadline: i.deadline, amount: i.amount ? money(i.amount) : null, required: !!i.required }));
  const ids = src.map((i) => i.id);
  if (!items.length || !["es", "zh", "vi", "pt"].includes(LANG)) return;
  const r = await api("/api/explain", { lang: LANG, items });
  if (!r.ok) return;
  r.items.forEach((x, k) => { XL[ids[k]] = x; });
  if ((page === "week" || page === "calendar") && $("#modal").hidden) render();
}

/* ---------- Inbox ---------- */
function viewInbox() {
  const kids = S.family.children;
  return `
  <section class="capture">
    <label class="drop" id="drop"><input id="file" type="file" accept="image/*" multiple hidden>
      <span class="drop-icon">📷</span><span class="drop-main">${t("add_photo")}</span><span class="small muted">${t("add_photo_sub")}</span></label>
    <div class="paste"><textarea id="pastebox" placeholder="${t("paste_ph")}"></textarea>
      <div class="row"><select id="whofor"><option value="">${t("auto_child")}</option>${kids.map((c) => `<option>${esc(c.name)}</option>`).join("")}<option value="ALL">${t("all_children")}</option></select>
      <button class="btn btn-ghost" data-act="paste">${t("add_text")}</button></div>
      ${(samples().messages || []).length ? `<div class="small">${t("try_sample")} ${samples().messages.map((m, k) => `<button class="linkbtn" data-act="samplemsg" data-k="${k}">${esc(m.split("\n").pop().slice(0, 34))}…</button>`).join(" · ")}</div>` : ""}</div>
  </section>
  <div id="busy" class="busy" hidden><div class="spinner"></div><div><b id="busy-t"></b><div class="small muted" id="busy-s"></div></div></div>
  <div id="capmsg"></div>
  ${S.family && PHONE ? `<p class="phone">📱 ${t("phone_hint")} <b>${esc(PHONE)}</b></p>` : ""}
  <h3>${t("papers")} <span class="muted small">(${S.docs.length})</span></h3>
  <div class="docs">${[...S.docs].reverse().map(docCard).join("") || `<p class="muted">${t("no_papers")}</p>`}</div>`;
}
function docCard(d) {
  const n = S.items.filter((i) => i.doc_id === d.id).length;
  return `<button class="doc ${d.error ? "doc-bad" : ""}" data-act="opendoc" data-doc="${d.id}">
    ${d.source === "photo" ? `<img data-paper="${d.id}" alt="">` : `<div class="txticon">✉️</div>`}
    <div class="dbody"><div class="dtitle">${esc(docTitle(d))}</div>
      <div class="chips">${d.error ? `<span class="chip bad">${t("err_short_" + d.error)}</span>` :
        `<span class="chip">${KIND_ICON[d.kind] || "📄"} ${t("kind_" + d.kind)}</span>${childChip(d.child)}<span class="chip">${t("n_items", { n })}</span>`}
      ${d.letter_date ? `<span class="muted small">${fmtDate(d.letter_date)}</span>` : ""}</div></div></button>`;
}
async function capture(files) {
  const done = [];
  for (const [k, f] of files.entries()) {
    busy(files.length > 1 ? t("reading_n", { i: k + 1, n: files.length }) : t("reading"), f.name);
    const buf = await prepare(f);
    const r = await api(`/api/capture?name=${encodeURIComponent(f.name)}&child=${encodeURIComponent($("#whofor")?.value || "")}`, buf, true);
    done.push(r);
  }
  busy(); await load(); after(done.find((r) => !r.ok) || done.at(-1));  // draw first: drawing clears the message
}
async function pasteText() {
  const text = $("#pastebox").value.trim();
  if (!text) return;
  busy(t("reading"), t("pasted"));
  const r = await api("/api/paste", { text, child: $("#whofor").value });
  busy(); await load(); after(r);
}
function after(r) {
  const el = $("#capmsg"); if (!el) return;
  if (r.ok) el.innerHTML = `<div class="okmsg">✓ ${t("added", { kind: t("kind_" + r.kind) })} ${childChip(r.child)}</div>`;
  else if (r.error === "duplicate") { el.innerHTML = `<div class="alert"><b>${t("err_duplicate")}</b> <button class="btn btn-small btn-ghost" data-act="opendoc" data-doc="${r.doc_id}">${t("open_it")}</button></div>`; bind(el); }
  else el.innerHTML = `<div class="alert ${["service_down", "model_not_installed", "server_unreachable", "not_recorded"].includes(r.error) ? "bad" : ""}"><b>${t("err_" + r.error)}</b><div class="small">${t("err_help_" + r.error)}</div><div class="small">${t("kept")}</div></div>`;
}
function busy(title, sub) {
  const b = $("#busy"); if (!b) return;
  b.hidden = !title; if (title) { $("#busy-t").textContent = title; $("#busy-s").textContent = sub || ""; }
}
async function prepare(file) {
  if (INFO.recorded) return file.arrayBuffer();  // recorded answers belong to the exact file: never re-encode it
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const k = Math.min(1, 2000 / Math.max(bmp.width, bmp.height));
    if (k === 1 && file.size < 3e6) return file.arrayBuffer();
    const c = document.createElement("canvas"); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    return (await new Promise((r) => c.toBlob(r, "image/jpeg", 0.92))).arrayBuffer();
  } catch { return file.arrayBuffer(); }
}

/* ---------- document detail (modal) ---------- */
function openDoc(id, itemId) {
  const d = docById(id); if (!d) return;
  const items = S.items.filter((i) => i.doc_id === id);
  const ex = d.extras || {};
  const ki = d.kind_info || {}, ci = d.child_info || {};
  const sugg = S.suggestions.filter((s) => s.doc_id === id);
  const spans = items.map((i, k) => ({ k, span: i.data?.span, id: i.id })).filter((x) => x.span);
  modal(`<div class="dd">
    <div class="dd-text"><h4>${t("what_paper_says")}</h4>${d.source === "photo" ? `<details><summary class="small">${t("show_photo")}</summary><img class="ddimg" data-paper="${d.id}"></details>` : ""}
      <div class="notice">${highlight(d.transcript || "", spans, itemId)}</div></div>
    <div class="dd-side">
      <h4>${t("what_we_found")}</h4>
      ${d.error ? `<div class="alert bad">${t("err_" + d.error)}${["service_down", "model_not_installed"].includes(d.error) ? ` <button class="btn btn-small btn-primary" data-act="retry" data-doc="${d.id}">${t("try_again")}</button>` : ""}</div>` : `
      <div class="facts"><div><span class="muted small">${t("type")}</span> ${KIND_ICON[d.kind] || ""} <b>${t("kind_" + d.kind)}</b> <span class="small muted">${t("how_" + (ki.how || "ai"))}</span></div>
        <div><span class="muted small">${t("for")}</span> ${childChip(d.child)} <span class="small muted">${ci.how === "parent" ? t("you_chose") : t("matched_by")}</span>
        <select data-act="setchild2" data-doc="${d.id}"><option value="">${t("change")}</option>${S.family.children.map((c) => `<option>${esc(c.name)}</option>`).join("")}<option value="ALL">${t("all_children")}</option></select></div></div>
      <div class="dd-items">${items.map((i) => `<div class="ditem ${i.id === itemId ? "on" : ""}" data-act="hl" data-item="${i.id}">
        <div><b>${esc(titleOf(i))}</b></div>${i.title && i.task !== titleOf(i) ? `<div class="small muted" lang="en">${esc(i.task)}</div>` : ""}
        <div class="chips">${i.deadline ? `<span class="chip">${fmtDate(i.deadline)}${i.time ? " " + fmtTime(i.time) : ""}</span>` : `<span class="chip">${t("no_date")}</span>`}${i.data?.arrive ? `<span class="chip warnc">${i.data.arrive.group ? esc(groupName(i.data.arrive.group)) + ": " : ""}${t("arrive_by", { time: fmtTime(i.data.arrive.time) })}</span>` : ""}
        ${i.amount ? `<span class="chip money">${money(i.amount)}</span>` : ""}${i.label ? `<span class="st ${LABEL_CLS[i.label]}">${t("lab_" + i.label)}</span>` : ""}</div>
        ${i.superseded_by ? `<div class="small" style="color:var(--warn)">⚠️ ${t("replaced_by", { d: fmtDate(itemById(i.superseded_by)?.deadline, { long: 1 }) })}</div>` : ""}
        ${i.dup_of ? `<div class="small muted">${t("same_as_other")}</div>` : ""}
        ${i.data?.from_rule === "other_dates" ? `<div class="how small">${t("found_by_rule")}</div>` : i.data?.from_rule === "correction" ? `<div class="how small">${t("found_correction")}</div>` : i.data?.anchor_date && LANG !== "en" ? `<div class="how small">${t("how_from", { d: fmtDate(i.data.anchor_date, { long: 1 }) })}</div>` : i.how ? `<div class="how small">${esc(i.how)}</div>` : ""}${i.condition ? `<div class="cond small"><b>${t("only_if")}</b> ${esc(i.condition)}</div>` : ""}</div>`).join("") || `<p class="muted small">${t("no_items")}</p>`}</div>
      ${formBlock(d, ex)}${reportBlock(ex.report)}
      ${(ex.rejected || []).length ? `<details class="small"><summary>${t("dropped", { n: ex.rejected.length })}</summary>${ex.rejected.map((r) => `<div>• ${esc(r.task)} — <i>${esc(r.quote || "")}</i></div>`).join("")}</details>` : ""}
      ${sugg.length ? `<h4>${t("reply_to_school")}</h4><div class="row">${sugg.map((s) => `<button class="btn btn-small btn-primary" data-act="reply" data-kind="${s.kind}" data-doc="${d.id}">${t("rk_" + s.kind)}</button>`).join("")}</div>` : ""}`}
      <div class="row end"><button class="btn btn-small btn-ghost" data-act="deldoc" data-doc="${d.id}">${t("remove_paper")}</button></div>
    </div></div>`);
}
function formBlock(d, ex) {
  if (!(ex.fields || []).length && !(ex.choices || []).length) return "";
  const kid = S.family.children.find((c) => c.name === d.child);
  return `<h4>✍️ ${t("form_fields")}</h4><table class="tbl">${(ex.fields || []).map((f) => `<tr><td>${esc(f.label)}</td><td class="muted small">${/sign/i.test(f.label) ? t("you_sign") : kid ? t("from_profile") : t("ask_you")}</td></tr>`).join("")}</table>
    ${(ex.choices || []).map((g) => `<div class="small">${t("tick_one")}: ${g.map((c) => `<span class="chip">☐ ${esc(c.text)}</span>`).join(" ")}</div>`).join("")}`;
}
function reportBlock(r) {
  if (!r || !r.rows?.length) return "";
  return `<h4>📊 ${t("report_explained")}</h4><table class="tbl">${r.rows.map((x) => `<tr class="${x.subject === r.focus ? "focus" : ""}"><td>${esc(x.subject)}</td><td><b>${esc(x.score)}</b></td><td>${esc(x.meaning ? t("score_" + (x.meaning || "").toLowerCase().replace(/[^a-z]+/g, "_"), {}, x.meaning) : x.comment)}</td></tr>`).join("")}</table>
    ${r.focus ? `<div class="small">${t("focus_on", { s: esc(r.focus) })}</div>` : ""}
    ${(r.questions || []).length ? `<div class="small muted">${t("ai_questions")}</div><ul class="small">${r.questions.map((q) => `<li>${esc(q)}</li>`).join("")}</ul>` : ""}`;
}
function highlight(text, spans, itemId) {
  const n = text.length, own = new Array(n).fill(null);
  for (const s of spans) for (let i = s.span[0]; i < Math.min(s.span[1], n); i++) own[i] = s.id;
  let h = "", i = 0;
  while (i < n) { const o = own[i]; let j = i; while (j < n && own[j] === o) j++;
    const c = esc(text.slice(i, j)); h += o ? `<mark class="${o === itemId ? "on" : ""}" data-item="${o}">${c}</mark>` : c; i = j; }
  return h;
}
function modal(html) {
  $("#modal").innerHTML = `<div class="mbox"><button class="mclose" data-act="close">✕</button>${html}</div>`;
  $("#modal").hidden = false; bind($("#modal"));
}
function closeModal() { $("#modal").hidden = true; $("#modal").innerHTML = ""; }

/* ---------- Calendar ---------- */
function viewCalendar() {
  const start = parseISO(S.today); start.setDate(start.getDate() + 1); start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
  const cells = [];
  for (let k = 0; k < 21; k++) {
    const d = new Date(start); d.setDate(start.getDate() + k);
    const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const its = [...S.plan.filter((i) => i.deadline === iso).map((i) => ({ ...i, _t: "todo" })), ...S.events.filter((e) => e.deadline === iso).map((e) => ({ ...e, _t: e.kind }))]
      .sort((a, b) => (a.time || "99").localeCompare(b.time || "99"));
    const clash = S.clashes.some((c) => c.date === iso);
    cells.push(`<div class="cell ${iso === S.today ? "today" : ""} ${iso < S.today ? "past" : ""} ${S.closures.includes(iso) ? "closedday" : ""}">
      <div class="cdate">${d.toLocaleDateString(LOCALE[LANG], { weekday: "short", day: "numeric", month: d.getDate() === 1 || k === 0 ? "short" : undefined })}${clash ? " ⏰" : ""}</div>
      ${its.map((i) => `<button class="cev kidb-${kidIndex(i.child)} ${i.state === "done" ? "done" : ""}" data-act="opendoc" data-doc="${i.doc_id}" data-item="${i.id}">${i.time ? fmtTime(i.time) + " " : ""}${esc(i._t === "closure" ? t("no_school") : titleOf(i))}${i.amount ? " · " + money(i.amount) : ""}</button>`).join("")}</div>`);
  }
  return `<div class="calhead"><h3>${t("three_weeks")}</h3><div class="row">${S.family.children.map((c, i) => `<span class="kid kid-${i}">${esc(c.name.split(" ")[0])}</span>`).join("")}<span class="kid kid-all">${t("all_children")}</span>
    <button class="btn btn-small btn-primary" data-act="ics">📅 ${t("export_ics")}</button></div></div>
    <div class="cal">${["mon", "tue", "wed", "thu", "fri", "sat", "sun"].map((w, k) => `<div class="wd">${new Date(2026, 10, 23 + k).toLocaleDateString(LOCALE[LANG], { weekday: "short" })}</div>`).join("")}${cells.join("")}</div>`;
}
const kidIndex = (n) => n === "ALL" ? "all" : S.family.children.findIndex((c) => c.name === n);
function ics() {
  const st = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//FamilyDesk//EN"];
  const f = (s) => String(s).replace(/[\\;,]/g, (c) => "\\" + c).replace(/\n/g, "\\n");
  const all = [...S.plan.filter((i) => i.deadline && i.state !== "done"), ...S.events];
  all.forEach((i, k) => {
    const d = i.deadline.replace(/-/g, "");
    L.push("BEGIN:VEVENT", `UID:${st}-${k}@familydesk.local`, `DTSTAMP:${st}`);
    if (i.time) { const tt = i.time.replace(":", "") + "00"; L.push(`DTSTART:${d}T${tt}`, `DURATION:PT1H`); }
    else { const n = parseISO(i.deadline); n.setDate(n.getDate() + 1); L.push(`DTSTART;VALUE=DATE:${d}`, `DTEND;VALUE=DATE:${n.toISOString().slice(0, 10).replace(/-/g, "")}`); }
    L.push(`SUMMARY:${f(`[${(i.child || "").split(" ")[0]}] ${i.kind === "closure" ? "No school" : i.task}${i.amount ? " (" + money(i.amount) + ")" : ""}`)}`,
      `DESCRIPTION:${f((i.busy_from && i.busy_from !== i.time ? `Arrive by ${i.busy_from}. ` : "") + "From the paper: " + (i.sentence || ""))}`, "BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY", `DESCRIPTION:${f(i.task)}`, "END:VALARM", "END:VEVENT");
  });
  L.push("END:VCALENDAR");
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([L.join("\r\n")], { type: "text/calendar" })); a.download = "family-school.ics"; a.click();
}

/* ---------- Replies ---------- */
function viewReplies() {
  const open = S.suggestions.filter((s) => !s.done), done = S.suggestions.filter((s) => s.done);
  return `${waitingCards()}<h3>${t("replies_to_send")}</h3>
  <div class="sugg">${open.map((s) => suggCard(s)).join("") || `<p class="muted">${t("no_replies")}</p>`}</div>
  ${done.length ? `<h3>${t("sent")}</h3><div class="sugg">${done.map((s) => suggCard(s, true)).join("")}</div>` : ""}
  ${S.replies.length ? `<h3>${t("history")}</h3><div class="hist">${S.replies.slice(0, 12).map((r) => `<details class="histrow"><summary>${t("rk_" + r.kind)} ${childChip(r.child)} <span class="chip ${r.state === "draft" ? "" : "okc"}">${t("state_" + r.state)}</span></summary><pre>${esc(r.english)}</pre></details>`).join("")}</div>` : ""}`;
}
function suggCard(s, done) {
  const d = docById(s.doc_id);
  return `<div class="scard ${done ? "done" : ""}"><div class="sk">${RK_ICON[s.kind] || "✉️"}</div><div class="sbody"><b>${t("rk_" + s.kind)}</b> ${childChip(s.child)}
    <div class="small muted">${esc(docTitle(d))}</div><div class="small">${t("rkd_" + s.kind)}</div></div>
    <button class="btn btn-small ${done ? "btn-ghost" : "btn-primary"}" data-act="reply" data-kind="${s.kind}" data-doc="${s.doc_id}">${done ? t("again") : t("write_it")}</button></div>`;
}
const RK_ICON = { conference: "🗓️", form: "✍️", interpreter: "🗣️", early_pickup: "🚗", fee_help: "🤝", question: "❓", late: "⌛", followup: "⏳" };

async function openReply(kind, docId, pre) {
  const r = await api(`/api/reply/questions?kind=${kind}&doc=${docId}`);
  const d = docById(docId);
  const qs = r.questions || [];
  modal(`<div class="composer"><h3>${RK_ICON[kind] || ""} ${t("rk_" + kind)} ${childChip(d.child)}</h3><p class="small muted">${t("rkd_" + kind)}</p>
    <form id="qform">${qs.map((q) => question(q, q.id === "time" ? pre : null)).join("")}</form>
    <div class="row"><button class="btn btn-primary" data-act="compose" data-kind="${kind}" data-doc="${docId}">${t("write_english")}</button></div>
    <div id="draft"></div></div>`);
  for (const q of qs.filter((x) => x.only_if)) {  // "What would you like instead?" only after "None of these times works"
    const [name, value] = q.only_if, show = () => { $(`#qform [data-q="${q.id}"]`).hidden = $(`#qform input[name="${name}"]:checked`)?.value !== value; };
    $$(`#qform input[name="${name}"]`).forEach((el) => el.addEventListener("change", show)); show();
  }
  // English questions written by the AI: show what each one means before the parent picks it
  const multi = qs.find((q) => q.type === "multi");
  if (multi && LANG !== "en" && ["es", "zh", "vi", "pt"].includes(LANG)) {
    const x = await api("/api/explain", { lang: LANG, items: multi.options.map((o) => ({ task: o.text, sentence: o.text })) });
    if (x.ok) $$("#qform input[type=checkbox]").forEach((el, k) => { const it = x.items[k];
      if (it && it.ok) el.parentElement.insertAdjacentHTML("beforeend", `<div class="xl small" lang="${LANG}">${esc(it.sentence)}</div>`); });
  }
}
function question(q, pre) {
  const lab = `<div class="qlab">${t(q.label, { amount: money(q.amount) })}</div>`;
  const evName = (c) => esc(c.title_key ? t("ti_" + c.title_key) : c.title);
  if (q.type === "choice") return `<div class="q" data-q="${q.id}">${lab}<div class="opts">${q.options.map((o, k) => {
    const on = pre ? o.value === pre : (o.recommended || (k === 0 && !q.options.some((x) => x.recommended) && !["pay", "help", "time"].includes(q.id) && !q.id.startsWith("choice")));
    const clash = [...(o.clash || []).map((c) => t("clashes_with", { ev: evName(c), kid: esc(first(c.child)), time: fmtTime(c.time) + (c.arrive ? ", " + t("arrive_by", { time: fmtTime(c.arrive) }) : "") })),
      ...(o.maybe || []).map((c) => t("maybe_clashes", { ev: evName(c), kid: esc(first(c.child)), time: fmtTime(c.arrive) }))].join(", ");
    return `<label class="opt ${clash ? "warn" : ""}"><input type="radio" name="${q.id}" value="${esc(o.value)}" ${on ? "checked" : ""}> ${esc(t("opt_" + o.value, {}, o.text))}${o.recommended ? ` <span class="chip okc">${t("recommended")}</span>` : ""}${clash ? `<div class="small">⚠️ ${clash}</div>` : ""}</label>`;
  }).join("")}</div></div>`;
  if (q.type === "multi") return `<div class="q">${lab}${q.options.map((o, k) => `<label class="opt"><input type="checkbox" name="${q.id}" value="${esc(o.value)}" ${k < 2 ? "checked" : ""}> ${esc(o.text)}</label>`).join("")}</div>`;
  if (q.type === "yesno") return `<div class="q"><label class="opt"><input type="checkbox" name="${q.id}" ${q.default ? "checked" : ""}> ${t(q.label)}</label></div>`;
  if (q.type === "text") return `<div class="q">${lab}<input name="${q.id}" value="${esc(q.default || "")}"></div>`;
  if (q.type === "info") return `<div class="q">${lab}<div><b>${esc(q.value)}</b></div></div>`;
  if (q.type === "fields") return `<div class="q">${lab}<table class="tbl">${q.fields.map((f, k) => `<tr><td>${esc(f.label)}</td><td>${f.source === "parent_signs" ? `<i class="muted">${t("you_sign")}</i>` : `<input data-field="${k}" value="${esc(f.value || "")}" placeholder="${t("ask_you")}">`}</td></tr>`).join("")}</table><script type="application/json" id="fields-json">${esc(JSON.stringify(q.fields))}</script></div>`;
  if (q.type === "free") return `<div class="q">${lab}<textarea name="note" lang="${S.family.language}" placeholder="${t("note_ph")}"></textarea>${(samples().notes?.[S.family.language] || []).length ? `<div class="small">${t("try_sample")} ${samples().notes[S.family.language].map((m) => `<button type="button" class="linkbtn" data-act="samplenote">${esc(m)}</button>`).join(" · ")}</div>` : ""}</div>`;
  return "";
}
async function compose(kind, docId) {
  const f = $("#qform"), ans = {};
  for (const el of f.querySelectorAll("input, textarea")) {
    if (el.dataset.field !== undefined) continue;
    if (el.type === "radio") { if (el.checked) ans[el.name] = el.value; }
    else if (el.type === "checkbox" && el.name === "interpreter") ans.interpreter = el.checked;
    else if (el.type === "checkbox") { if (el.checked) (ans[el.name] = ans[el.name] || []).push(el.value); }
    else ans[el.name] = el.value;
  }
  const fj = $("#fields-json");
  if (fj) { const fields = JSON.parse(fj.textContent.replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&"));
    f.querySelectorAll("[data-field]").forEach((el) => { fields[+el.dataset.field].value = el.value; }); ans.fields = fields; }
  $("#draft").innerHTML = `<div class="busy"><div class="spinner"></div><div>${t("writing")}</div></div>`;
  const r = await api("/api/reply/draft", { kind, doc: docId, answers: ans });
  showDraft(r);
}
function checkLine(c) {
  const facts = { facts: esc((c.facts || []).join(", ")) };
  const label = c.name === "facts_on_paper" ? t(c.ok ? "chk_facts_on_paper" : "chk_facts_missing", facts)
      + ((c.worked_out || []).length ? `</span> <span class="chk note">= ${t("chk_worked_out", { facts: esc(c.worked_out.join(", ")) })}` : "")
    : c.name === "note_left_out" ? t(c.why === "not_recorded" ? "chk_note_left_out_rec" : "chk_note_left_out")
    : c.name === "back_translation" && !c.ok ? t("chk_back_missing") + (c.why === "not_recorded" ? ` (${t("err_short_not_recorded")})` : "") : t("chk_" + c.name);
  return `<span class="chk ${!c.ok ? "no" : c.note ? "note" : "ok"}">${!c.ok ? "⚠" : c.note ? "👁" : "✓"} ${label}${c.locked && c.locked.length ? ": " + esc([...new Set(c.locked)].join(", ")) : ""}</span>`;
}
function showDraft(r) {
  if (!r.ok) { $("#draft").innerHTML = `<div class="alert bad">${t("err_" + (r.error || "unknown"))}<div class="small">${esc(r.detail || "")}</div></div>`; return; }
  const bad = r.checks.filter((c) => !c.ok);
  $("#draft").innerHTML = `
    <div class="sbs letters"><div><h4>${t("english_for_school")}</h4><pre id="eng">${esc(r.english)}</pre></div>
      <div><h4>${t("what_it_says", { lang: LANGNAME[S.family.language] })}</h4><pre lang="${S.family.language}">${esc(r.back)}</pre></div></div>
    <div class="checks">${r.checks.map(checkLine).join("")}</div><p class="small">${t("chk_meaning")}</p>
    ${bad.length ? `<div class="alert bad small">${t("check_failed")}</div>` : ""}
    ${r.guide ? `<h4>✍️ ${t("fill_guide")}</h4><table class="tbl">${r.guide.map((g) => `<tr><td>${esc(g.label)}</td><td><b>${g.value ? esc(g.value) : `<i>${g.source === "parent_signs" ? t("you_sign") : t("ask_you")}</i>`}</b></td></tr>`).join("")}</table>` : ""}
    <div class="row"><button class="btn btn-ghost" data-act="copy">📋 ${t("copy")}</button><button class="btn btn-ghost" data-act="print">🖨️ ${t("print")}</button>
      <button class="btn btn-primary" data-act="sent" data-reply="${r.id}">✓ ${t("mark_sent")}</button></div>`;
  bind($("#draft"));
  $("#draft").scrollIntoView({ block: "start" });  // the finished letter, not the form above it
}
async function openFollowUp(replyId) {
  const w = S.waiting.find((x) => x.reply_id === replyId);
  modal(`<div class="composer"><h3>⏳ ${t("rk_followup")} ${childChip(w.child)}</h3><p class="small muted">${t("rkd_followup")}</p>
    <div id="draft"><div class="busy"><div class="spinner"></div><div>${t("writing")}</div></div></div></div>`);
  showDraft(await api(`/api/reply/${replyId}/followup`, {}));
}

/* ---------- Family ---------- */
function viewFamily() {
  const f = S.family;
  return `<h3>${t("family")}</h3><p class="small muted">${t("family_sub")}</p>
  <form id="famform" class="fam">
    <label>${t("parent_name")}<input name="parent" value="${esc(f.parent)}"></label>
    <label>${t("home_language")}<select name="language">${Object.entries(LANGNAME).map(([k, v]) => `<option value="${k}" ${f.language === k ? "selected" : ""}>${v}</option>`).join("")}</select></label>
    <label>${t("phone")}<input name="phone" value="${esc(f.phone)}"></label>
    <label>${t("address")}<input name="address" value="${esc(f.address || "")}"></label>
    ${f.children.map((c, i) => `<fieldset><legend>${childChip(c.name)}</legend>${["name", "grade", "school", "teacher", "birthday", "allergies"].map((k) => `<label>${t("f_" + k)}<input name="c${i}_${k}" value="${esc(c[k] || "")}"></label>`).join("")}</fieldset>`).join("")}
  </form>
  <div class="row"><button class="btn btn-primary" data-act="savefam">${t("save")}</button><button class="btn btn-ghost" data-act="addkid">+ ${t("add_child")}</button></div>
  <h3>${t("demo")}</h3><p class="small muted">${t("demo_sub")}</p>
  <div class="row"><button class="btn btn-ghost" data-act="demo">${t("load_demo")}</button><button class="btn btn-ghost" data-act="emptydemo">${t("start_empty")}</button></div>`;
}
async function saveFamily(addKid) {
  const fd = new FormData($("#famform")), f = { ...S.family, children: S.family.children.map((c) => ({ ...c })) };
  for (const [k, v] of fd.entries()) { const m = k.match(/^c(\d+)_(\w+)$/); if (m) f.children[+m[1]][m[2]] = v; else f[k] = v; }
  if (addKid) f.children.push({ name: "New Child", grade: "", school: "", teacher: "", birthday: "", allergies: "" });
  await api("/api/family", f); await load();
}

/* ---------- events ---------- */
function bind(root = document) {
  showPhotos(root);
  $$("[data-act]", root).forEach((el) => {
    const a = el.dataset.act;
    if (el.tagName === "SELECT") { el.onchange = () => act(a, el); return; }
    el.onclick = (e) => { if (a === "toggle") e.stopPropagation(); if (["opendoc", "hl"].includes(a) && e.target.closest("[data-act=toggle]")) return; act(a, el, e); };
  });
  const fi = $("#file", root); if (fi) fi.onchange = (e) => capture([...e.target.files]);
  const dr = $("#drop", root);
  if (dr) { dr.ondragover = (e) => { e.preventDefault(); dr.classList.add("over"); }; dr.ondragleave = () => dr.classList.remove("over");
    dr.ondrop = (e) => { e.preventDefault(); dr.classList.remove("over"); capture([...e.dataTransfer.files]); }; }
}
async function act(a, el) {
  const d = el.dataset;
  if (a === "go") { const at = ["attention", "waiting"].includes(d.to); go(at ? "week" : d.to); if (at) $("#" + d.to)?.scrollIntoView(); }
  if (a === "group") { await api("/api/group", { child: d.child, group: d.group, yes: d.yes === "1" }); await load(); }
  if (a === "followup") openFollowUp(+d.reply);
  if (a === "answered") { await api(`/api/reply/${d.reply}/state`, { state: "answered" }); await load(); }
  if (a === "later") { await api("/api/demo/later", { days: 3 }); await load(); $("#waiting")?.scrollIntoView(); }
  if (a === "samplemsg") $("#pastebox").value = samples().messages[+d.k];
  if (a === "samplenote") $("#qform textarea[name=note]").value = el.textContent;
  if (a === "demo") {
    if (window.FD) { el.disabled = true; await FD.ready; }
    const r = await api("/api/demo/files", { set: "photos" });
    if (!r.files) return;
    XL = {}; for (const k in photoURL) delete photoURL[k];
    S = await api("/api/state"); await homeLanguage();
    for (const [k, f] of r.files.entries()) {  // the pile shrinks and the plan fills in, paper by paper
      $("#main").innerHTML = `<section class="hero"><h2>${t("reading_n", { i: k + 1, n: r.files.length })}</h2>${flow(r.files.length - k)}
        <div class="bar"><i style="width:${Math.round((k / r.files.length) * 100)}%"></i></div><p class="small muted">${esc(f.split("/").pop())} · ${t("flow_example")}</p></section>`;
      const one = await api("/api/demo/one", { file: f });
      if (["service_down", "model_not_installed", "server_unreachable"].includes(one.error)) break;
      S = await api("/api/state");
    }
    page = "week"; await load(); window.scrollTo(0, 0);
  }
  if (a === "retry") { busy(t("reading"), ""); const r = await api(`/api/doc/${d.doc}/retry`, {}); busy(); closeModal(); await load(); after(r); }
  if (a === "emptydemo") { await api("/api/demo/empty", {}); XL = {}; await load(); }
  if (a === "speak") speak();
  if (a === "paste") pasteText();
  if (a === "opendoc") openDoc(+d.doc, d.item ? +d.item : null);
  if (a === "hl") { $$(".ditem").forEach((x) => x.classList.toggle("on", x === el)); $$("mark").forEach((m) => m.classList.toggle("on", m.dataset.item === d.item)); $(`mark[data-item="${d.item}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" }); }
  if (a === "close") closeModal();
  if (a === "toggle") { const it = itemById(+d.item); await api(`/api/item/${d.item}/state`, { state: it.state === "done" ? "open" : "done" }); await load(); }
  if (a === "setchild") { await api(`/api/doc/${d.doc}/child`, { child: d.child }); await load(); }
  if (a === "setchild2") { if (!el.value) return; await api(`/api/doc/${d.doc}/child`, { child: el.value }); closeModal(); await load(); }
  if (a === "deldoc") { if (!confirm(t("confirm_remove"))) return; await api(`/api/doc/${d.doc}/delete`, {}); closeModal(); await load(); }
  if (a === "reply") openReply(d.kind, +d.doc, d.pre);
  if (a === "compose") compose(d.kind, +d.doc);
  if (a === "copy") { await navigator.clipboard?.writeText($("#eng").textContent); el.textContent = "✓ " + t("copied"); }
  if (a === "print") { const w = window.open(""); w.document.write(`<pre style="font:16px/1.5 Georgia,serif;white-space:pre-wrap">${esc($("#eng").textContent)}</pre>`); w.print(); }
  if (a === "sent") { await api(`/api/reply/${d.reply}/state`, { state: "sent" }); closeModal(); await load(); }
  if (a === "ics") ics();
  if (a === "savefam") saveFamily();
  if (a === "addkid") saveFamily(true);
}

/* ---------- boot ---------- */
let PHONE = null, INFO = {}, BOOT = "";
async function health() {
  const h = await api("/api/health"), el = $("#health");
  el.className = "pill " + (h.recorded ? "pill-rec" : h.ok ? "pill-ok" : "pill-bad");
  el.textContent = h.recorded ? `● ${t("rec_pill")}` : h.ok ? `● ${t("ai_ready")}` : h.error === "model_not_installed" ? t("err_model_not_installed") : `● ${t("ai_off")}`;
  if (!h.ok && !h.recorded) { clearTimeout(health.again); health.again = setTimeout(health, 4000); }  // look again: it may only be busy, or just started
}
function applyStatic() {
  document.documentElement.lang = LANG;
  $$("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
  const b = $("#recbanner"); if (b) b.textContent = t("rec_banner");
}
const EMPTY = { today: "2026-11-22", family: { parent: "", language: "es", children: [] }, docs: [], items: [], plan: [], events: [], options: [],
  changes: [], clashes: [], asks: [], waiting: [], replies: [], suggestions: [], closures: [], brief: { needs_child: [], unread: [] } };
/* Reading the page in another language makes it the family's language: letters are then translated back into it. (English keeps
   the family's own language, so an English reader still sees what the Garcias see.) */
async function homeLanguage() {
  if (LANG === "en" || S === EMPTY || S.family.language === LANG) return;
  S.family.language = LANG;
  await api("/api/family", S.family);
}
async function boot() {
  const saved = (() => { try { return localStorage.getItem("fd_lang"); } catch { return null; } })();
  LANG = new URLSearchParams(location.search).get("lang") || saved || "en";
  if (!T[LANG]) LANG = "en";
  $("#uilang").value = LANG;
  $("#uilang").onchange = (e) => { LANG = e.target.value; try { localStorage.setItem("fd_lang", LANG); } catch {} XL = {}; homeLanguage(); render(); explainPlan(); health(); };
  if (window.FD) {  // browser demo: show the first screen while Python loads inside the page
    S = EMPTY; BOOT = t("boot_1"); render();
    try { await FD.ready; } catch (e) { BOOT = `${t("boot_fail")} <span class="small muted">${esc(e.message || e)}</span>`; render(); return; }
    BOOT = "";
  }
  INFO = await api("/api/info"); PHONE = INFO.phone_url;
  S = await api("/api/state");
  $$("nav button").forEach((b) => b.onclick = () => go(b.dataset.page));
  page = new URLSearchParams(location.search).get("page") || "week";
  render(); health(); explainPlan();
  const p = new URLSearchParams(location.search);
  if (p.get("doc")) openDoc(+p.get("doc"), p.get("item") ? +p.get("item") : null);
  if (p.get("reply")) { const [k, dd] = p.get("reply").split(":"); await openReply(k, +dd, p.get("pre"));
    if (p.get("note")) $("#qform textarea[name=note]").value = p.get("note");
    if (p.get("pay")) $$(`#qform input[name=pay]`).forEach((el) => { el.checked = el.value === p.get("pay"); });
    if (p.get("compose")) { await compose(k, +dd); $("#draft").scrollIntoView(); } }
}
boot();
