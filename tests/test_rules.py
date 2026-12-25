"""Rules that need no AI: letter dates, arrival times, titles, letters and their checks."""
import re
import unittest
from datetime import date
from unittest import mock

from helpers import ROOT, TODAY
from familydesk import replies, understand as U, week
from noticelens import explain, verify
from noticelens.pipeline import clean_transcript
from noticelens.relative import letter_date

CORRECTION = ("Riverside Middle School - Correction\nNovember 19, 2026\nCorrection: the field trip permission slip deadline has "
              "moved. The earlier letter said December 1; the new deadline is Wednesday, December 2.\n"
              "The trip date (December 4) and the $12 fee are unchanged.")
CONCERT = ("Riverside Middle School Band\nNovember 18, 2026\nWinter Concert: Tuesday, December 1 at 4:00 pm in the school gym. "
           "Students in\nband must arrive by 3:30 pm.\nFamilies are welcome.")


def ld(text, today=TODAY):
    d = letter_date(text, today)[0]
    return d and d.isoformat()


class LetterDate(unittest.TestCase):
    def test_event_date_is_not_the_letter_date(self):
        self.assertEqual(ld(CORRECTION), "2026-11-19")  # was Dec 4, from "The trip date (December 4)"
        self.assertEqual(ld("Riverside Roundup - Week of November 30\nNovember 20, 2026\nHello"), "2026-11-20")  # was Nov 30

    def test_ways_a_letter_is_dated(self):
        for text in ("Date: November 16, 2026\nDear Families,", "Statement date: November 16, 2026", "Date of this letter: November 16, 2026",
                     "Oak Park Elementary\nMonday, November 16, 2026\nHi", "ParentSquare - Riverside Middle School - Nov 16, 2026\nReminder",
                     "Student: Sofia   Teacher: Mr. Nguyen Date: November 16, 2026"):
            self.assertEqual(ld(text), "2026-11-16", text)

    def test_no_letter_date(self):
        for text in ("Winter Concert: Tuesday, December 1 at 4:00 pm in the school gym.", "Due date: November 10, 2026",
                     "Reminder: library books must be returned by Wednesday, November 18. Thank you!"):
            self.assertIsNone(ld(text), text)

    def test_undated_notice_keeps_its_event(self):
        ev = U.events("Winter Concert: Tuesday, December 1 at 4:00 pm in the school gym.", TODAY, "notice")
        self.assertEqual([(e["date"], e["time"]) for e in ev], [("2026-12-01", "16:00")])  # was []

    def test_one_line_transcript(self):
        self.assertEqual(ld(clean_transcript(CORRECTION.replace("\n", " | ") + " | UNREADABLE")), "2026-11-19")

    def test_year_rolls_over(self):
        self.assertEqual(verify.parse_dates("Return it by January 8", date(2026, 12, 18)), [date(2027, 1, 8)])
        self.assertEqual(verify.parse_dates("It was December 18", date(2027, 1, 8)), [date(2026, 12, 18)])


class Arrival(unittest.TestCase):
    def arrive(self, text):
        e = U.events(text, TODAY, "notice")[0]
        return e["arrive"] and (e["arrive"]["time"], e["arrive"]["group"])

    def test_band_arrives_early(self):
        self.assertEqual(self.arrive(CONCERT), ("15:30", "band"))

    def test_everyone_arrives_early(self):
        self.assertEqual(self.arrive("Cleaning on December 3 at 10:30 am.\nArrive 10 minutes early."), ("10:20", None))

    def test_no_arrival_time(self):
        self.assertIsNone(self.arrive("Concert December 1 at 4:00 pm. The next concert is December 9. Arrive by 3:00 pm."))


class Items(unittest.TestCase):
    def test_right_to_an_interpreter_is_optional(self):
        self.assertIs(verify.condition_rule("You have the right to an interpreter at no cost. Please tell us by Monday, November 30 if you need one.")[0], False)
        self.assertIs(verify.condition_rule("You have the right to an interpreter at no cost.")[0], False)
        self.assertIs(verify.condition_rule("The form must be returned.")[0], True)

    def test_titles_are_cut_at_a_word(self):
        s = "If you need to reschedule, call 555-0178 at least 48 hours before your appointment at the clinic on Elm Street near the park"
        cut = U.clip(s, 80)
        self.assertTrue(cut.endswith("…") and len(cut) <= 80)
        self.assertTrue(s.startswith(cut[:-1]) and s[len(cut) - 1] in " ,", cut)
        self.assertEqual(U.clip("short", 80), "short")

    def test_every_title_and_label_exists_in_every_language(self):
        js = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
        blocks = dict(re.findall(r"\n(en|es|zh|vi|pt): \{\n(.*?)\n\},", js, re.S))
        self.assertEqual(len(blocks), 5)
        keys = {lang: set(re.findall(r'(?:^|, |,\s)\s*(\w+): (?=")', b, re.M)) for lang, b in blocks.items()}
        need = {"ti_" + k for _, k, _ in U.TITLES}
        for lang, have in keys.items():
            self.assertFalse(need - have, lang)
            self.assertFalse({k for k in keys["en"] if not k.endswith("_1")} - have, lang)


FAM = {"parent": "Maria Garcia", "language": "en", "phone": "(555) 014-2290", "children": [
    {"name": "Daniel Garcia", "grade": "7", "teacher": "Ms. Patel"}, {"name": "Sofia Garcia", "grade": "3", "teacher": "Mr. Nguyen"}]}
PAPER = "Conferences are on Tuesday, December 1. Return this by Monday, November 30. The fee is $12.\n□ 3:30 pm\n□ 4:00 pm"


class Checks(unittest.TestCase):
    def facts(self, *lines, **kw):
        return replies.facts_on_paper(lines, PAPER, TODAY, **kw)

    def test_facts_check_can_fail(self):
        """It used to be written as ok: True. Now the letter is read back and compared with the paper."""
        self.assertTrue(self.facts("The conference on Tuesday, December 1 at 3:30 pm. I am sending $12.00.")["ok"])
        for wrong in ("on Tuesday, December 8 at 3:30 pm", "on Tuesday, December 1 at 5:30 pm", "on Monday, December 1", "I am sending $15.00"):
            r = self.facts(wrong)
            self.assertFalse(r["ok"], wrong)
            self.assertTrue(r["facts"])

    def test_worked_out_facts_are_not_said_to_be_on_the_paper(self):
        r = self.facts("I wrote to you on Sunday, November 22. The conferences are on Tuesday, December 1.", dates={"2026-11-22"})
        self.assertEqual((r["ok"], r["facts"], r["worked_out"]), (True, ["December 1"], ["November 22"]))

    def test_no_tick_when_nothing_was_compared(self):
        self.assertIsNone(self.facts("Could you please send me the form?"))

    def test_letters_use_the_demo_day_not_the_clock(self):
        """On January 5, 2027 a December letter used to come back with 2027 dates."""
        class Later(date):
            @classmethod
            def today(cls):
                return cls(2027, 6, 30)
        seen = []

        def fake(prompt, temp):
            seen.append(prompt)
            return "La reunión es el [[DATE1]] por la tarde."
        with mock.patch.object(replies, "date", Later):
            back, ok, _ = replies.back_translate("Dear X,\nThe meeting is on December 1.\n\nThank you,\nA\nB", "es", fake, TODAY)
        self.assertTrue(ok)
        self.assertIn(explain.fmt_date(date(2026, 12, 1), "es"), back)
        self.assertNotIn("date.today", (ROOT / "familydesk" / "replies.py").read_text(encoding="utf-8"))

    def test_date_in_a_note_stays_as_typed(self):
        en, checks = replies.translate_note("No puedo el 1/12.", "es", lambda p, t: "I cannot on [[NUMBER1]].")
        self.assertEqual(en, "I cannot on 1/12.")
        self.assertTrue(all(c["ok"] for c in checks))

    def test_failed_note_is_reported_as_left_out(self):
        en, checks = replies.translate_note("No puedo ir.", "es", lambda p, t: "No puedo ir.")
        self.assertIsNone(en)
        self.assertEqual([(c["name"], c["ok"]) for c in checks], [("note_left_out", False)])


class Waiting(unittest.TestCase):
    def reply(self, **kw):
        return {"id": 1, "kind": "interpreter", "doc_id": 5, "child": "Sofia Garcia", "state": "sent", "sent_on": "2026-11-22",
                "answers": {}, "followup_of": None, **kw}

    def test_school_days_leave_out_weekends_and_closures(self):
        w = week.waiting([self.reply()], {"2026-11-26", "2026-11-27"}, date(2026, 11, 30))[0]
        self.assertEqual((w["days"], w["school_days"]), (8, 4))  # Nov 23, 24, 25, 30

    def test_follow_up_once_and_not_too_soon(self):
        first = self.reply()
        self.assertFalse(week.waiting([first], set(), date(2026, 11, 24))[0]["followup_ready"])
        self.assertTrue(week.waiting([first], set(), date(2026, 11, 25))[0]["followup_ready"])
        fu = self.reply(id=2, kind="followup", followup_of=1, sent_on="2026-11-25")
        w = week.waiting([fu, first], set(), date(2026, 12, 5))
        self.assertEqual(len(w), 1)
        self.assertEqual((w[0]["followup_sent_on"], w[0]["followup_ready"]), ("2026-11-25", False))

    def test_closed_by_an_answer_and_only_for_requests(self):
        day = date(2026, 12, 1)
        self.assertEqual(week.waiting([self.reply(state="answered")], set(), day), [])
        self.assertEqual(week.waiting([self.reply(kind="early_pickup")], set(), day), [])
        self.assertEqual(week.waiting([self.reply(kind="form", answers={"pay": "cash"})], set(), day), [])
        self.assertEqual(len(week.waiting([self.reply(kind="form", answers={"pay": "need_help"})], set(), day)), 1)


if __name__ == "__main__":
    unittest.main()
