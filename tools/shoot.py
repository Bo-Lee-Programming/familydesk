"""Screenshots of the real app with headless Chromium: the pictures in docs/screens/.

    python server.py --today 2026-11-22        (in another window, with Ollama running)
    python tools/shoot.py                      uses the local AI for every step; replaces what is on that server with the demo week
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "docs" / "screens"
URL = "http://127.0.0.1:8770/"


def main():
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True)
        page = br.new_context(viewport={"width": 1280, "height": 900}).new_page()
        page.set_default_timeout(240000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def shot(name, full=False):
            page.screenshot(path=str(OUT / name), full_page=full)
            print(name, flush=True)

        def go(name):
            page.click(f"nav button[data-page={name}]")
            page.wait_for_timeout(800)

        def explained():
            page.wait_for_function("Object.keys(XL).length > 5")
            page.wait_for_timeout(500)

        def write_letter():
            page.click("[data-act=compose]")
            page.wait_for_selector("#eng")
            page.wait_for_timeout(500)

        def modal(name):  # the whole dialog, not only the visible part
            page.set_viewport_size({"width": 1280, "height": 1500})
            page.wait_for_timeout(400)
            page.locator(".mbox").screenshot(path=str(OUT / name))
            print(name, flush=True)
            page.set_viewport_size({"width": 1280, "height": 900})
            page.click("[data-act=close]")

        page.goto(URL + "?lang=es")
        page.evaluate("fetch('/api/demo/empty', {method: 'POST', body: '{}'}).then((r) => r.json())")
        page.goto(URL + "?lang=es")
        page.wait_for_selector("[data-act=demo]")
        shot("00_pile_to_plan_es.png")
        page.click("[data-act=demo]")
        page.wait_for_selector(".att-clash")
        explained()
        shot("02_week_es.png")
        doc = page.evaluate("Object.fromEntries(S.docs.map((d) => [d.filename, d.id]))")
        go("inbox")
        shot("03_inbox_es.png")
        for f, name in (("trip.jpg", "04_paper_trip_es.png"), ("report.jpg", "06_report_card_es.png")):
            page.click(f'.doc[data-doc="{doc[f]}"]')
            page.wait_for_timeout(1500)
            modal(name)
        go("calendar")
        shot("05_calendar_es.png", True)
        go("replies")
        page.click("[data-act=reply][data-kind=form]")
        page.wait_for_selector("[data-act=samplenote], textarea[name=note]")
        page.locator("[data-q=choice0] input").first.check()
        page.check("input[name=pay][value=cash]")
        page.fill("textarea[name=note]", "Daniel es alérgico al maní. Por favor no le den nada con maní.")
        write_letter()
        modal("07_reply_form_es.png")
        go("week")
        page.click(".ask [data-yes='1']")
        page.click(".att-clash [data-pre=none]")
        page.wait_for_selector("[data-act=compose]")
        write_letter()
        page.set_viewport_size({"width": 1280, "height": 1500})
        page.locator(".mbox").screenshot(path=str(OUT / "08_reply_conference_es.png"))
        page.set_viewport_size({"width": 1280, "height": 900})
        page.click("[data-act=sent]")
        page.wait_for_selector("#waiting .att-wait")
        page.click("[data-act=later]")
        page.wait_for_selector("[data-act=followup]")
        page.wait_for_timeout(1000)
        page.evaluate("document.querySelector('#waiting').scrollIntoView()")
        shot("09_waiting_es.png")
        page.click("[data-act=followup]")
        page.wait_for_selector("#eng")
        page.wait_for_timeout(500)
        page.locator(".mbox").screenshot(path=str(OUT / "10_follow_up_es.png"))
        page.goto(URL + "?lang=en")
        page.wait_for_selector(".flow")
        page.wait_for_timeout(1000)
        shot("01_week_en.png")
        br.close()
    print("page errors:", errors or "none")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
