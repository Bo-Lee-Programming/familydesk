"""Walk through the browser demo like a visitor, in headless Chromium, and check what the page shows.

    python tools/build_web.py && python tools/check_page.py [--lang es] [--width 375] [--shots FOLDER]

Pile -> plan -> "Is Daniel in the band?" -> none of the times works -> letter -> sent -> three days later -> follow-up,
then a paper and a sentence nobody recorded. Exits with an error if a step fails or the page logs an error.
"""
import argparse
import functools
import http.server
import json
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="en")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--shots")
    a = ap.parse_args()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT / "web")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    errors, t0 = [], time.time()
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True)
        ctx = br.new_context(viewport={"width": a.width, "height": 812 if a.width < 600 else 900}, device_scale_factor=2 if a.width < 600 else 1)
        page = ctx.new_page()
        page.set_default_timeout(60000)
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def step(name, full=False):
            wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            print(f"{time.time() - t0:6.1f}s  {name}" + (f"  !! {wide}px too wide" if wide > 0 else ""), flush=True)
            if wide > 0:
                errors.append(f"{name}: page is {wide}px too wide")
            if a.shots:
                page.screenshot(path=str(Path(a.shots) / f"{a.lang}_{a.width}_{name}.png"), full_page=full)

        def state():
            return json.loads(page.evaluate("FD.call('GET', '/api/state').then((r) => new TextDecoder().decode(r.body))"))

        page.goto(f"http://127.0.0.1:{srv.server_port}/?lang={a.lang}")
        page.wait_for_selector(".pile img")
        step("1_first_screen")
        page.evaluate("FD.ready")
        page.wait_for_selector(".hero .busy", state="detached")
        step("2_python_ready")
        page.click("[data-act=demo]")
        page.wait_for_selector(".att-clash", timeout=180000)
        if a.lang != "en":
            page.wait_for_function("Object.keys(XL).length > 5")
        assert page.locator(".att-clash").count() == state()["brief"]["conflicts"] == 1
        step("3_week", True)
        page.click(".ask [data-yes='1']")
        page.wait_for_selector(".att-clash [data-pre=none]")
        step("4_no_time_works")
        page.click(".att-clash [data-pre=none]")
        page.wait_for_selector("[data-q=instead]:visible")
        page.click("[data-act=compose]")
        page.wait_for_selector("#eng")
        assert "do not work for our family" in page.inner_text("#eng")
        assert not page.locator(".chk.no").count(), page.inner_text(".checks")
        assert a.lang == "en" or page.get_attribute("#draft pre[lang]:not([lang=en])", "lang") == a.lang  # translated back for this reader
        page.wait_for_timeout(400)
        box = page.locator("#eng").bounding_box()
        assert 0 <= box["y"] < page.viewport_size["height"] * 0.7, box  # the finished letter is on the screen, not below it
        step("5_letter")
        page.click("[data-act=sent]")
        page.wait_for_selector("#waiting .att-wait")
        assert not page.locator(".att-clash").count()
        page.click("[data-act=later]")
        page.wait_for_selector("[data-act=followup]")
        step("6_waiting")
        page.click("[data-act=followup]")
        page.wait_for_selector("#eng")
        assert "I wrote to you on Sunday, November 22" in page.inner_text("#eng")
        assert not page.locator(".chk.no").count(), page.inner_text(".checks")
        step("7_follow_up")
        page.click("[data-act=sent]")
        page.wait_for_selector(".att-wait .okc")
        assert not page.locator("[data-act=followup]").count()
        # peanut note on the permission slip
        page.click("nav button[data-page=replies]")
        page.click("[data-act=reply][data-kind=form]")
        page.wait_for_selector("[data-act=samplenote]")
        assert not page.locator("[data-q=choice0] input:checked").count()  # consent is never pre-ticked
        page.locator("[data-q=choice0] input").first.check()
        page.locator("[data-act=samplenote]").first.click()
        page.click("[data-act=compose]")
        page.wait_for_selector("#eng")
        assert "peanuts" in page.inner_text("#eng")
        page.locator("#draft").scroll_into_view_if_needed()
        step("8_peanuts")
        assert page.locator("#draft").inner_text().count("⚠") == 0
        page.fill("textarea[name=note]", "Una frase que nadie grabó.")
        page.click("[data-act=compose]")
        page.wait_for_selector(".chk.no")
        assert "grabó" not in page.inner_text("#eng")
        step("9_unrecorded_sentence")
        page.click("[data-act=close]")
        for name in ("calendar", "inbox"):
            page.click(f"nav button[data-page={name}]")
            time.sleep(1)
            step(f"10_{name}", True)
        page.set_input_files("#file", str(ROOT / "demo" / "photos" / "trip.jpg"))  # same file as before: recognised, not read twice
        page.wait_for_selector("#capmsg [data-act=opendoc]")
        page.fill("#pastebox", "The bake sale is on Friday, December 11 at 3 pm in the gym.")
        page.click("[data-act=paste]")
        page.wait_for_selector("#capmsg .alert.bad")
        time.sleep(2)
        assert page.locator("#capmsg .alert.bad").is_visible()  # it used to vanish when the list was redrawn
        step("11_unrecorded_paper")
        br.close()
    print("errors:", errors or "none")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
