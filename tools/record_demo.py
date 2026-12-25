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
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True)
        # off camera: read the demo week with the local AI, so that the film can open on the problem
        page = br.new_context(locale="en-US").new_page()
        page.set_default_timeout(400000)
        page.goto(URL + "?lang=en")
        api(page, "/api/demo/empty", {})
        page.goto(URL + "?lang=en")
        page.click("[data-act=demo]")
        page.wait_for_selector(".att-clash")
        page.context.close()

        ctx = br.new_context(viewport={"width": 1280, "height": 800}, record_video_dir=str(raw),
                             record_video_size={"width": 1280, "height": 800}, locale="en-US")
        page = ctx.new_page()
        R = Rec(page)
        page.goto(URL + "?lang=en")
        page.wait_for_selector(".att-clash")

        # 1. two papers, one question
        page.evaluate("window.scrollTo(0, document.querySelector('.att-clash').offsetTop - 60)")
        R.cap("Two papers from two schools. Sofia's teacher offers three times. Daniel has a concert the same afternoon.", 5)
        R.point(".ask")
        R.cap("One line decides everything: “Students in band must arrive by 3:30.” No paper says if Daniel is in the band. So FamilyDesk asks.", 5)
        R.click(".ask [data-yes='1']", 1)
        page.evaluate("window.scrollTo(0, document.querySelector('.att-clash').offsetTop - 60)")
        R.cap("He is. Now none of the three times works, and FamilyDesk says so instead of booking a bad one.", 4)
        R.click(".att-clash [data-pre=none]", 1)
        R.cap("María reads Spanish. She taps what she wants: another time or a phone call, and an interpreter.", 2.5)
        R.wait_fast(lambda: (R.click('[data-act="compose"]', 0.2), page.wait_for_selector("#draft .checks", timeout=180000)))
        R.cap("The English letter for the school, and what it says in Spanish. Names, dates and times come from code, not from the AI.", 5.5)
        R.click('[data-act="sent"]', 1)
        page.wait_for_selector("#waiting .att-wait")
        R.point("#waiting .att-wait")
        R.cap("Sent is not finished: the request stays open until the school answers.", 2.5)
        R.click('[data-act="later"]', 1)
        page.wait_for_selector('[data-act="followup"]')
        R.click('[data-act="followup"]', 0.5)
        page.wait_for_selector("#eng")
        R.cap("Three school days later (we moved the demo clock): no answer yet, so one polite reminder is ready.", 4)

        # 2. where the plan comes from: reading, live
        page.goto(URL + "?lang=en")
        api(page, "/api/demo/empty", {})
        page.goto(URL + "?lang=en")
        R.click('nav button[data-page="inbox"]', 0.6)
        files = sorted((ROOT / "demo" / "photos").glob("*.jpg")) + [ROOT / "demo" / "docs" / "blurry.png"]
        trip = [f for f in files if f.name == "trip.jpg"]
        R.cap("Where does the plan come from? From photos. This one is read live by a small AI on this laptop. No cut, no internet.", 1)
        R.point("#drop")
        add(page, trip)
        R.cap("Which paper it is, and whose: Daniel's permission slip.", 2.5)
        R.wait_fast(lambda: (R.cap("The other 11 photos, at once."), add(page, [f for f in files if f not in trip])), speed=10)
        R.cap("One photo is too blurry. It is stopped before the AI sees it, and she is asked to take it again.", 1)
        page.fill("#pastebox", (ROOT / "demo" / "docs" / "parentsquare_trip.txt").read_text(encoding="utf-8"))
        R.wait_fast(lambda: (R.click('[data-act="paste"]', 0.2), page.wait_for_selector("#busy", state="hidden", timeout=120000)))

        # 3. the week, in her language
        page.select_option("#uilang", "es")
        R.click('nav button[data-page="week"]', 0.5)
        R.wait_fast(lambda: page.wait_for_function("() => Object.keys(XL).length > 5", timeout=180000), speed=8)
        page.evaluate("window.scrollTo(0,0)")
        R.cap("One plan for both children, in Spanish: what to do, $20.50 to pay, one changed date, one time clash.", 4.5)
        R.point(".att-change")
        R.cap("A correction letter moved a deadline. Old and new sentences side by side; the calendar uses the new date.", 4.5)

        # 4. the permission slip
        doc = {d["filename"]: d["id"] for d in api(page, "/api/state")["docs"]}
        R.click('nav button[data-page="inbox"]', 0.6)
        R.click(f'.doc[data-doc="{doc["trip.jpg"]}"]', 1)
        R.cap("Every to-do is tied to its sentence on the paper. A to-do the paper does not say is dropped.", 3.5)
        R.click('.dd [data-act="reply"][data-kind="form"]', 1)
        R.cap("The form is filled from the family's details. Permission is hers alone: nothing is ticked in advance.", 2.5)
        R.click("[data-q=choice0] input", 0.4)
        page.check('input[name="pay"][value="cash"]')
        R.point('textarea[name="note"]')
        page.type('textarea[name="note"]', "Daniel es alérgico al maní. Por favor no le den nada con maní.", delay=25)
        R.wait_fast(lambda: (R.click('[data-act="compose"]', 0.2), page.wait_for_selector("#draft .checks", timeout=180000)))
        R.cap("“Maní” means peanut. In our tests this AI on its own wrote “manioc”. FamilyDesk locks allergy words before the AI translates.", 6)

        # 5. what we measured
        R.cap("", 0)
        R.card(END, 10)
        R.card("<h1>FamilyDesk</h1><p>Every school paper, one plan, in your language. On your own computer.</p>", 3)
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


# only numbers that stand in eval/results/
END = """<h1>What we measured</h1>
<p>This fictional week, read live 3 times from phone photos: <span class='b'>@PHOTOS@</span>.</p>
<p>20 parent notes in 4 languages. Allergy words and weekdays right: <span class='b'>13 of 14</span>. The same AI alone: 9 of 14.</p>
<p style='font-size:19px'>Limits: printed English papers, our own test family, not yet tried with real families. The AI can miss a to-do.</p>"""


def add(page, files):
    page.set_input_files("#file", [str(f) for f in files])
    page.wait_for_selector("#busy", state="visible", timeout=10000)
    page.wait_for_selector("#busy", state="hidden", timeout=600000)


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
