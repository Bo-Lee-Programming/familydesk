"""Record the demo video of the real app by script (Playwright + headless Chromium), no voice: on-screen captions,
a visible cursor, and waiting time sped up (and labelled "sped up").

    python -I tools/record_demo.py [output folder]      (server must be running: start_this_pc.bat, port 8770, --today 2026-11-22)
    -> docs/video/familydesk_demo.mp4  (+ raw .webm and segments.json)
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs" / "video"
URL = "http://127.0.0.1:8770/"
FFMPEG = None
_LOCAL = Path.home() / "AppData/Roaming/Python/Python313/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe"
try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = str(_LOCAL) if _LOCAL.exists() else shutil.which("ffmpeg")

OVERLAY = r"""
(() => {
  if (window.__fdOverlay) return; window.__fdOverlay = true;
  const css = document.createElement('style');
  css.textContent = `
   #__cap{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:1100px;background:rgba(17,22,38,.92);
     color:#fff;font:600 21px/1.35 "Segoe UI",sans-serif;padding:12px 22px;border-radius:12px;z-index:99999;text-align:center;
     box-shadow:0 6px 24px rgba(0,0,0,.3);transition:opacity .3s}
   #__cap:empty{opacity:0}
   #__tag{position:fixed;top:14px;right:16px;background:#c2570c;color:#fff;font:700 14px "Segoe UI";padding:5px 12px;border-radius:8px;z-index:99999}
   #__tag:empty{display:none}
   #__cur{position:fixed;width:22px;height:22px;border-radius:50%;background:rgba(47,85,212,.35);border:2px solid #2f55d4;
     z-index:99998;pointer-events:none;transition:left .55s ease, top .55s ease, transform .15s;left:640px;top:400px}
   #__cur.click{transform:scale(.6)}
   #__card{position:fixed;inset:0;background:#10162a;color:#fff;z-index:100000;display:flex;flex-direction:column;align-items:center;justify-content:center;
     font-family:"Segoe UI",sans-serif;text-align:center;padding:40px}
   #__card h1{font-size:54px;margin:0 0 12px} #__card p{font-size:24px;max-width:900px;line-height:1.45;color:#cfd6ea;margin:6px 0}
   #__card .b{color:#ffd84d;font-weight:700}`;
  document.documentElement.appendChild(css);
  for (const id of ['__cap','__tag','__cur']) { const d = document.createElement('div'); d.id = id; document.documentElement.appendChild(d); }
})();
"""


class Rec:
    def __init__(self, page):
        self.page, self.t0, self.fast = page, time.monotonic(), []

    def now(self):
        return time.monotonic() - self.t0

    def ov(self):
        self.page.evaluate(OVERLAY)

    def cap(self, text, hold=0.0):
        self.ov()
        self.page.evaluate("t => document.getElementById('__cap').textContent = t", text)
        if hold:
            time.sleep(hold)

    def card(self, html, hold):
        self.ov()
        self.page.evaluate("h => { let c = document.getElementById('__card'); if (!c) { c = document.createElement('div'); c.id='__card'; document.documentElement.appendChild(c);} c.innerHTML = h; }", html)
        time.sleep(hold)
        self.page.evaluate("() => document.getElementById('__card')?.remove()")

    def point(self, sel):
        self.ov()
        loc = self.page.locator(sel).first
        loc.scroll_into_view_if_needed()
        b = loc.bounding_box()
        if b:
            self.page.evaluate("([x,y]) => { const c = document.getElementById('__cur'); c.style.left = x+'px'; c.style.top = y+'px'; }",
                               [b["x"] + b["width"] / 2 - 11, b["y"] + b["height"] / 2 - 11])
            time.sleep(0.7)
        return loc

    def click(self, sel, pause=0.6):
        if "nav button" in sel or 'data-act="close"' in sel or 'data-act="sent"' in sel:
            self.cap("")  # a caption belongs to the screen it describes: clear it when the scene changes
        loc = self.point(sel)
        self.page.evaluate("() => { const c = document.getElementById('__cur'); c.classList.add('click'); setTimeout(() => c.classList.remove('click'), 200); }")
        loc.click()
        time.sleep(pause)

    def wait_fast(self, fn, speed=4.0):
        """Run a slow step and mark that stretch to be sped up in the final video."""
        self.page.evaluate("() => { document.getElementById('__tag') && (document.getElementById('__tag').textContent = 'sped up'); }")
        a = self.now()
        fn()
        b = self.now()
        self.page.evaluate("() => { const t = document.getElementById('__tag'); if (t) t.textContent = ''; }")
        if b - a > 2:
            self.fast.append((a, b, speed))

    def scroll(self, dy, steps=6, pause=0.06):
        for _ in range(steps):
            self.page.mouse.wheel(0, dy / steps)
            time.sleep(pause)
        time.sleep(0.4)


def api(page, path, body=None):
    return page.evaluate("async ([p, b]) => (await fetch(p, b === null ? {} : {method: 'POST', body: JSON.stringify(b)})).json()", [path, body])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw"
    shutil.rmtree(raw, ignore_errors=True)
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True)
        ctx = br.new_context(viewport={"width": 1280, "height": 800}, record_video_dir=str(raw),
                             record_video_size={"width": 1280, "height": 800}, locale="en-US")
        page = ctx.new_page()
        page.goto(URL + "?lang=en")
        api(page, "/api/demo/empty", {})
        page.evaluate("() => { try { localStorage.setItem('fd_lang', 'en'); } catch (e) {} }")
        page.goto(URL + "?lang=en")
        R = Rec(page)
        R.card("<h1>FamilyDesk</h1><p>A school-paperwork office for families who don't read English well.</p>"
               "<p>Runs on the family's own computer. Nothing is uploaded.</p><p style='font-size:17px;margin-top:30px'>"
               "Demo with fictional papers · date fixed to Sunday, Nov 22, 2026 · captions, no voice</p>", 5)
        R.cap("María reads Spanish. Her two children go to two different schools. This week: a pile of English papers.", 4.5)

        # 1. add the papers
        R.click('nav button[data-page="inbox"]', 1)
        R.cap("She photographs every paper (from her phone too) — here, 12 phone photos at once.", 1.5)
        files = sorted((ROOT / "demo" / "photos").glob("*.jpg")) + [ROOT / "demo" / "docs" / "blurry.png"]
        R.point("#drop")
        R.wait_fast(lambda: (page.set_input_files("#file", [str(f) for f in files]),
                             page.wait_for_selector("#busy", state="visible", timeout=10000),
                             page.wait_for_selector("#busy", state="hidden", timeout=600000)), speed=6)
        R.cap("A small AI model reads each one locally, decides what kind of paper it is — and whose.", 3)
        R.cap("She also pastes a reminder from the school's app.", 0.5)
        page.fill("#pastebox", (ROOT / "demo" / "docs" / "parentsquare_trip.txt").read_text(encoding="utf-8"))
        time.sleep(0.8)
        R.wait_fast(lambda: (R.click('[data-act="paste"]', 0.2), page.wait_for_selector("#busy", state="hidden", timeout=120000)))
        R.scroll(420)
        R.cap("Type and child for every paper: notice, form, bill, report card, bus, appointment — Daniel, Sofia, or all children.", 4)

        # 2. switch to Spanish, the week
        R.cap("Now in María's language.", 1)
        R.point("#uilang")
        page.select_option("#uilang", "es")
        R.click('nav button[data-page="week"]', 0.5)
        R.wait_fast(lambda: page.wait_for_function("() => Object.keys(XL).length > 5", timeout=180000), speed=4)
        page.evaluate("window.scrollTo(0,0)")
        R.cap("Her week: things to do, $20.50 to pay (plus $15 optional), one date changed, a time clash, replies to send.", 4.5)
        R.scroll(380)
        R.point(".att-change")
        R.cap("A correction letter moved the permission-slip deadline: old and new sentences side by side. The calendar already uses Dec 2.", 5)
        R.point(".att-clash")
        R.cap("Sofia's conference is at the same time as Daniel's concert. One slot, 3:30, depends on something only she knows.", 3.5)
        R.point(".ask")
        R.cap("“Students in band must arrive by 3:30.” So FamilyDesk asks: is Daniel in the band?", 3.5)
        R.click(".ask [data-yes='1']", 1.2)
        R.point(".att-clash")
        R.cap("He is — so none of the three times works. It says so, instead of picking a bad one.", 3.5)

        # 3. ask the school for another time
        R.click(".att-clash [data-pre=none]", 1.2)
        R.cap("She asks for another time or a phone call, and for an interpreter — her right.", 2.5)
        R.wait_fast(lambda: (R.click('[data-act="compose"]', 0.2), page.wait_for_selector("#draft .checks", timeout=180000)))
        R.point("#draft .letters")
        R.cap("The English letter for the school — and what it says, in Spanish. Dates, times and names come from code, not the AI.", 5.5)
        R.point("#draft .checks")
        R.cap("Each date and time in the letter is compared with the school's paper. The checks cover facts — she checks the meaning.", 4)
        R.click('[data-act="sent"]', 1)
        page.wait_for_selector("#waiting .att-wait")
        R.point("#waiting .att-wait")
        R.cap("Sent is not finished. The request stays open until the school answers.", 3)
        R.click('[data-act="later"]', 1)
        page.wait_for_selector('[data-act="followup"]')
        R.point('[data-act="followup"]')
        R.cap("Three school days later (demo clock moved forward): still no answer. FamilyDesk offers one polite reminder letter.", 4.5)

        # 4. the permission slip
        st = api(page, "/api/state")
        doc = {d["filename"]: d["id"] for d in st["docs"]}
        R.click('nav button[data-page="inbox"]', 0.8)
        R.click(f'.doc[data-doc="{doc["trip.jpg"]}"]', 1.2)
        R.cap("The permission slip: each to-do is linked to its sentence. The blanks were found on the photo.", 3.5)
        R.click('.dd [data-act="reply"][data-kind="form"]', 1.2)
        R.cap("Family details fill the blanks — only the signature is left for her.", 3)
        page.check('input[name="pay"][value="cash"]')
        R.point('textarea[name="note"]')
        page.type('textarea[name="note"]', "Daniel es alérgico al maní. Por favor no le den nada con maní.", delay=28)
        R.cap("Her note: Daniel is allergic to peanuts (“maní”).", 0.3)
        R.wait_fast(lambda: (R.click('[data-act="compose"]', 0.2), page.wait_for_selector("#draft .checks", timeout=180000)))
        R.point("#draft .letters")
        R.cap("In our tests the same AI on its own translated “maní” as “corn”. FamilyDesk locks allergy words and weekdays: “peanuts”.", 6)
        R.click('[data-act="close"]', 0.8)

        # 5. report card
        R.click(f'.doc[data-doc="{doc["report.jpg"]}"]', 1.5)
        R.point(".dd .tbl")
        R.cap("The report card in plain Spanish: Reading is “almost at grade level” — the place to focus, with questions for the teacher.", 5)
        R.click('[data-act="close"]', 0.6)

        # 6. calendar
        R.click('nav button[data-page="calendar"]', 1.5)
        R.cap("One calendar for both children and both schools — closures, the bus time change, the concert — exported with reminders.", 5)

        # 7. when things go wrong
        R.click('nav button[data-page="inbox"]', 0.6)
        page.fill("#pastebox", "Reminder: library books must be returned by Wednesday, November 18. Thank you!")
        R.wait_fast(lambda: (R.click('[data-act="paste"]', 0.2), page.wait_for_selector("#busy", state="hidden", timeout=120000)))
        R.click('nav button[data-page="week"]', 1)
        R.point(".att-who")
        R.cap("When something goes wrong it says so: a paper that names no child → “Whose paper is this?”", 3.5)
        R.click('.att-who [data-act="setchild"]', 1.2)
        R.point(".att-bad")
        R.cap("A blurry photo is stopped before the AI runs. A missed deadline gets a short late note. Nothing earlier is lost.", 5)

        # 8. end card
        R.cap("", 0)
        R.card("<h1>How we checked it</h1>"
               "<p>The whole week from phone photos, 3 independent runs: <span class='b'>every check right in every run</span> "
               "(paper type, child, letter dates, to-dos, changed date, duplicate, clash, money, forms, report card).</p>"
               "<p>20 parent notes in 4 languages: allergy words and weekdays right <span class='b'>@TERMS@ of 14</span> — "
               "the same AI alone: @PLAIN@ of 14.</p>"
               "<p style='font-size:19px'>Limits: printed English papers · fictional test data · the parent's sentence can come out in clumsy English.</p>"
               "<p style='font-size:19px'>Built from Nov 8: first the reading engine (NoticeLens), then, from Nov 21, FamilyDesk around it. Dated log in the repository.</p>", 9)
        R.card("<h1>FamilyDesk</h1><p>The school office in your language, on your own computer.</p>", 3.5)
        segs = R.fast
        vid = page.video.path()
        ctx.close()
        br.close()
    webm = OUT / "familydesk_demo_raw.webm"
    shutil.move(vid, webm)
    (OUT / "segments.json").write_text(json.dumps(segs, indent=1), encoding="utf-8")
    print("raw:", webm, "sped-up segments:", segs)
    if FFMPEG:
        assemble(webm, segs, OUT / "familydesk_demo.mp4")


def assemble(webm, segs, out):
    """Speed up the marked waiting stretches; everything else at normal speed."""
    dur = float(subprocess.run([FFMPEG, "-i", str(webm)], capture_output=True, text=True).stderr.split("Duration: ")[1]
                .split(",")[0].split(":")[-1]) + 60 * int(subprocess.run([FFMPEG, "-i", str(webm)], capture_output=True, text=True)
                .stderr.split("Duration: ")[1].split(",")[0].split(":")[1])
    parts, cur = [], 0.0
    for a, b, sp in segs:
        if a > cur:
            parts.append((cur, a, 1.0))
        parts.append((a, b, sp))
        cur = b
    parts.append((cur, dur, 1.0))
    f, labels = [], []
    for k, (a, b, sp) in enumerate(parts):
        f.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=(PTS-STARTPTS)/{sp}[v{k}]")
        labels.append(f"[v{k}]")
    f.append("".join(labels) + f"concat=n={len(parts)}:v=1:a=0,fps=30,format=yuv420p[out]")
    subprocess.run([FFMPEG, "-y", "-i", str(webm), "-filter_complex", ";".join(f), "-map", "[out]",
                    "-c:v", "libx264", "-crf", "20", "-preset", "medium", str(out)], check=True, capture_output=True)
    d = subprocess.run([FFMPEG, "-i", str(out)], capture_output=True, text=True).stderr.split("Duration: ")[1].split(",")[0]
    print("final:", out, "duration", d)


if __name__ == "__main__":
    main()
