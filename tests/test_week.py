"""The Garcia family's whole week, replayed from the local model's recorded answers. English letters only: no translation."""
import json
import unittest

from helpers import ROOT, doc, fresh_app, post
from noticelens import pipeline

TRUTH = json.loads((ROOT / "demo" / "truth.json").read_text(encoding="utf-8"))


class Week(unittest.TestCase):
    papers = "photos"

    def setUp(self):
        self.app = fresh_app(load=self.papers)
        fam = self.app.family()
        fam["language"] = "en"
        post(self.app, "/api/family", fam)

    def tearDown(self):
        pipeline.RECORDED = None
        self.app.conn.close()

    def band(self, yes):
        post(self.app, "/api/group", {"child": "Daniel Garcia", "group": "band", "yes": yes})
        return self.app.state()

    def questions(self, kind, paper):
        st = self.app.state()
        _, out, _ = self.app.handle("GET", "/api/reply/questions", {"kind": kind, "doc": str(doc(st, paper)["id"])}, b"")
        return {q["id"]: q for q in json.loads(out)["questions"]}

    def draft(self, kind, paper, **answers):
        return post(self.app, "/api/reply/draft", {"kind": kind, "doc": doc(self.app.state(), paper)["id"], "answers": answers})

    def test_letter_dates(self):
        st = self.app.state()
        for name, want in TRUTH["docs"].items():
            if want["type"]:
                self.assertEqual(doc(st, name)["letter_date"], want["letter_date"], name)

    def test_band_question_decides_the_clash(self):
        st = self.app.state()
        self.assertEqual([(a["group"], a["children"], a["arrive"]) for a in st["asks"]], [("band", ["Daniel Garcia"], "15:30")])
        self.assertEqual([o["recommended"] for o in self.questions("conference", "conf")["time"]["options"]], [False] * 4)  # not before we know
        st = self.band(True)
        self.assertEqual([o["time"] for o in st["options"] if o["clash"]], TRUTH["expected_week"]["clash_if_in_band"])
        self.assertEqual([o["value"] for o in self.questions("conference", "conf")["time"]["options"] if o["recommended"]], ["none"])
        st = self.band(False)
        self.assertEqual([o["time"] for o in st["options"] if o["clash"]], TRUTH["expected_week"]["clash_if_not_in_band"])
        self.assertEqual([o["value"] for o in self.questions("conference", "conf")["time"]["options"] if o["recommended"]], ["15:30"])

    def test_none_of_the_times_works(self):
        self.band(True)
        r = self.draft("conference", "conf", time="none", instead="either", interpreter=False)
        self.assertTrue(r["ok"] and r["all_ok"], r)
        self.assertIn("on Tuesday, December 1 do not work for our family: 3:30 pm, 4:00 pm and 4:30 pm.", r["english"])
        self.assertIn("My other child has a school event at that time.", r["english"])
        self.assertIn("Could you please offer us another time, or a phone call?", r["english"])
        self.assertEqual(self.draft("conference", "conf", interpreter=False)["error"], "pick_time")

    def test_number_at_the_top_is_the_number_of_cards(self):
        for answer in (None, True, False):
            st = self.app.state() if answer is None else self.band(answer)
            self.assertEqual(st["brief"]["conflicts"], len(st["clashes"]))
            self.assertEqual(len(st["clashes"]), 1)

    def test_old_date_is_not_a_to_do(self):
        st = self.app.state()
        fix = doc(st, "trip_fix")["id"]
        self.assertEqual({i["deadline"] for i in st["items"] if i["doc_id"] == fix and i["kind"] != "event"}, {"2026-12-02"})
        self.assertEqual(st["brief"]["money"], TRUTH["expected_week"]["money_due"])

    def test_interpreter_is_not_required(self):
        st = self.app.state()
        rows = [i for i in st["plan"] if i["title"] == "interpreter"]
        self.assertEqual([i["required"] for i in rows], [0])

    def test_no_title_is_cut_inside_a_word(self):
        for i in self.app.state()["items"]:
            words = " ".join((i["sentence"] or "").split())
            if i["task"].endswith("…") or words.startswith(i["task"]):
                rest = words[len(i["task"].rstrip("…")):]
                self.assertFalse(rest[:1].isalnum(), i["task"])

    def test_consent_is_never_assumed(self):
        self.assertEqual(self.draft("form", "trip", pay="cash")["error"], "choose_one")
        yes, no = [o["value"] for o in self.questions("form", "trip")["choice0"]["options"]]
        for lang, words in {"es": ("Doy permiso", "No doy permiso"), "zh": ("我允许", "我不允许"), "vi": ("Tôi cho phép", "Tôi không cho phép"),
                            "pt": ("Dou permissão", "Não dou permissão")}.items():
            fam = self.app.family()
            fam["language"] = lang
            post(self.app, "/api/family", fam)
            for value, want in zip((yes, no), words):
                r = self.draft("form", "trip", choice0=value, pay="cash")
                self.assertTrue(r["all_ok"], r["checks"])
                self.assertIn(want, r["back"])

    def test_fixed_sentences_need_no_ai_in_any_language(self):
        """Every suggested letter except the teacher questions (written by the AI) reads back in all four languages from phrases.py."""
        self.band(True)
        pipeline.RECORDED = {}  # any call to the AI would now fail
        for lang in ("es", "zh", "vi", "pt"):
            fam = self.app.family()
            fam["language"] = lang
            post(self.app, "/api/family", fam)
            for time in ("none", "16:00"):
                for s in self.app.state()["suggestions"]:
                    if s["kind"] in ("question", "late"):
                        continue
                    r = post(self.app, "/api/reply/draft", {"kind": s["kind"], "doc": s["doc_id"], "answers": {
                        "time": time, "pay": "cash", "interpreter": True, "choice0": "YES, my child may go on the trip."}})
                    self.assertTrue(r["ok"] and r["all_ok"], (lang, s["kind"], r))
                    self.assertNotIn("⚠", r["back"])
                    self.assertNotIn("[[", r["back"])

    def test_trip_day_is_on_the_calendar(self):
        trip = [e for e in self.app.state()["events"] if e["title"] == "trip"]
        self.assertEqual([e["deadline"] for e in trip], ["2026-12-04"])  # once, although two papers name it

    def test_late_notes_are_only_for_required_unanswered_errands(self):
        self.band(True)
        r = self.draft("conference", "conf", time="none", instead="either")
        post(self.app, f"/api/reply/{r['id']}/state", {"state": "sent"})
        for _ in range(3):
            post(self.app, "/api/demo/later", {"days": 3})
            st = self.app.state()
            self.assertTrue(all(i["required"] for i in st["plan"] if i["overdue"]))
            self.assertNotIn(doc(st, "conf")["id"], [i["doc_id"] for i in st["plan"] if i["overdue"]])

    def test_waiting_and_the_follow_up(self):
        self.band(True)
        r = self.draft("conference", "conf", time="none", instead="phone_call", interpreter=True)
        self.assertEqual(self.app.state()["waiting"], [])  # a draft is not a sent request
        post(self.app, f"/api/reply/{r['id']}/state", {"state": "sent"})
        st = self.app.state()
        self.assertEqual([(w["days"], w["none_fit"], w["followup_ready"]) for w in st["waiting"]], [(0, True, False)])
        self.assertEqual(st["clashes"], [])  # the parent has written about it
        post(self.app, "/api/demo/later", {"days": 3})
        w = self.app.state()["waiting"][0]
        self.assertEqual((w["days"], w["school_days"], w["followup_ready"]), (3, 3, True))
        f = post(self.app, f"/api/reply/{r['id']}/followup")
        self.assertIn("I wrote to you on Sunday, November 22 to ask for another conference time for Sofia Garcia.", f["english"])
        self.assertTrue(f["all_ok"], f["checks"])
        post(self.app, f"/api/reply/{f['id']}/state", {"state": "sent"})
        w = self.app.state()["waiting"][0]
        self.assertEqual((w["followup_sent_on"], w["followup_ready"]), ("2026-11-25", False))
        self.assertEqual(post(self.app, f"/api/reply/{r['id']}/followup")["error"], "no_follow_up")
        post(self.app, f"/api/reply/{r['id']}/state", {"state": "answered"})
        self.assertEqual(self.app.state()["waiting"], [])

    def test_every_letter_has_its_facts_on_the_paper(self):
        self.band(True)
        for s in self.app.state()["suggestions"]:
            r = post(self.app, "/api/reply/draft", {"kind": s["kind"], "doc": s["doc_id"], "answers": {"time": "16:00", "pay": "cash", "choice0": "yes"}})
            self.assertTrue(r["all_ok"], (s["kind"], r.get("checks")))


class CleanScans(Week):
    """The same week from the clean scans."""
    papers = "docs"


class NotRecorded(unittest.TestCase):
    def tearDown(self):
        pipeline.RECORDED = None

    def test_unknown_photo_or_text_says_it_needs_the_local_ai(self):
        app = fresh_app()
        raw = (ROOT / "demo" / "photos" / "trip.jpg").read_bytes()
        code, out, _ = app.handle("POST", "/api/capture", {"name": "x.jpg"}, raw + b"\0")  # same picture, different file
        self.assertEqual(json.loads(out)["error"], "not_recorded")
        self.assertEqual(post(app, "/api/paste", {"text": "The bake sale is on Friday, December 11 at 3 pm."})["error"], "not_recorded")
        self.assertEqual(app.state()["plan"], [])
        code, out, _ = app.handle("POST", "/api/capture", {"name": "x.jpg"}, raw)
        self.assertTrue(json.loads(out)["ok"])
        app.conn.close()

    def test_unknown_sentence_is_left_out_and_said_so(self):
        app = fresh_app(load="docs")
        st = app.state()
        r = post(app, "/api/reply/draft", {"kind": "form", "doc": doc(st, "trip")["id"], "answers": {"choice0": "yes", "note": "Una frase que nadie grabó."}})
        left = [c for c in r["checks"] if c["name"] == "note_left_out"]
        self.assertEqual([(c["ok"], c["why"]) for c in left], [(False, "not_recorded")])
        self.assertNotIn("grabó", r["english"])
        app.conn.close()


if __name__ == "__main__":
    unittest.main()
