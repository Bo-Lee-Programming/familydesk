"""Synthetic demo world for FamilyDesk: the (fictional) Garcia family's week of school paperwork.

    python -I demo/build_demo.py      -> demo/docs/*.png, demo/docs/*.txt (pasted messages), demo/truth.json, demo/family.json

Everyone and everything here is invented. Phone numbers use the 555 range. Demo "today" is Sunday 2026-11-22.
truth.json holds the hand-written expected results used by eval/eval_family.py.
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
DOCS = HERE / "docs"
F = "C:/Windows/Fonts/"
W, M = 900, 48

FAMILY = {
    "parent": "Maria Garcia", "language": "es", "phone": "(555) 014-2290",
    "address": "1450 Elm Street, Apt 3B, Westbrook",
    "children": [
        {"name": "Daniel Garcia", "grade": "7", "school": "Riverside Middle School", "teacher": "Ms. Patel",
         "birthday": "2014-03-09", "allergies": "peanuts"},
        {"name": "Sofia Garcia", "grade": "3", "school": "Oak Park Elementary", "teacher": "Mr. Nguyen",
         "birthday": "2018-07-21", "allergies": ""},
    ],
}

# Each doc: blocks of ("title"|"p"|"table"|"box"|"line"|"check"|"cut", content)
DOCS_SPEC = [
    {"id": "trip", "font": "arial", "blocks": [
        ("title", "Riverside Middle School"),
        ("p", "Date: November 16, 2026"),
        ("p", "Dear Grade 7 Families,"),
        ("p", "Our science field trip to Bay Marine Center is on Friday, December 4. Please return the signed "
              "permission slip below and the $12 trip fee to the front office by Tuesday, December 1."),
        ("p", "Students should bring a packed lunch. Please list any allergies on the slip."),
        ("p", "Questions? Call the office at 555-0142."),
        ("cut", ""),
        ("p", "PERMISSION SLIP - Bay Marine Center, December 4"),
        ("line", "Student name"), ("line", "Grade"),
        ("check", "My child MAY attend the field trip."), ("check", "My child may NOT attend the field trip."),
        ("line", "Allergies or medical needs"), ("line", "Parent/guardian phone"),
        ("line", "Parent/guardian signature"),
    ]},
    {"id": "trip_fix", "font": "georgia", "blocks": [
        ("title", "Riverside Middle School - Correction"),
        ("p", "November 19, 2026"),
        ("p", "Correction: the field trip permission slip deadline has moved. The earlier letter said December 1; "
              "the new deadline is Wednesday, December 2."),
        ("p", "The trip date (December 4) and the $12 fee are unchanged."),
    ]},
    {"id": "lunch", "font": "calibri", "blocks": [
        ("title", "Oak Park Elementary - Lunch Account Notice"),
        ("p", "Statement date: November 18, 2026"),
        ("p", "Student: Sofia Garcia   Grade 3"),
        ("p", "Lunch account balance: -$8.50"),
        ("p", "Please pay $8.50 by Friday, December 4 so your child's account is not overdrawn."),
        ("p", "Pay online at the district lunch portal, or send cash or a check to the cafeteria."),
        ("p", "Families may qualify for free or reduced-price meals. Applications are available in the front office."),
    ]},
    {"id": "conf", "font": "verdana", "blocks": [
        ("title", "Oak Park Elementary"),
        ("p", "November 17, 2026"),
        ("p", "Parent-Teacher Conferences - Mr. Nguyen, Grade 3"),
        ("p", "Conferences are on Tuesday, December 1. Please choose one time and return this form by Monday, November 30."),
        ("check", "3:30 pm"), ("check", "4:00 pm"), ("check", "4:30 pm"),
        ("p", "An interpreter can be provided. Please tell us which language you need."),
        ("line", "Student name"), ("line", "Language needed (if any)"), ("line", "Parent signature"),
    ]},
    {"id": "bus", "font": "tahoma", "blocks": [
        ("title", "Westbrook School District - Transportation"),
        ("p", "November 20, 2026"),
        ("p", "Riverside Middle School, Bus Route 14"),
        ("p", "Starting Monday, November 30, the morning pickup at Elm St & 3rd Ave moves from 7:20 am to 7:05 am."),
        ("p", "Afternoon drop-off times are unchanged."),
    ]},
    {"id": "report", "font": "arial", "blocks": [
        ("title", "Oak Park Elementary - Quarter 1 Progress Report"),
        ("p", "Student: Sofia Garcia   Grade 3   Teacher: Mr. Nguyen   Date: November 13, 2026"),
        ("table", [["Subject", "Score", "Comment"],
                   ["Reading", "2", "Approaching grade level; practice reading aloud"],
                   ["Writing", "3", "Meets standard"],
                   ["Math", "3", "Meets standard"],
                   ["Science", "4", "Exceeds standard"],
                   ["Attendance", "4 absences", "2 tardies"]]),
        ("p", "Scoring key: 4 = Exceeds standard, 3 = Meets standard, 2 = Approaching standard, 1 = Not yet meeting standard."),
        ("p", "Teacher comment: Sofia is kind and curious. Reading 20 minutes at home each night will help."),
    ]},
    {"id": "concert", "font": "segoeui", "blocks": [
        ("title", "Riverside Middle School Band"),
        ("p", "November 18, 2026"),
        ("p", "Winter Concert: Tuesday, December 1 at 4:00 pm in the school gym. Students in band must arrive by 3:30 pm."),
        ("p", "Families are welcome. No tickets needed."),
    ]},
    {"id": "clinic", "font": "calibri", "blocks": [
        ("title", "Northgate Family Health Clinic"),
        ("p", "November 15, 2026"),
        ("p", "Patient: Sofia Garcia"),
        ("p", "This letter confirms a well-child visit for Sofia on Monday, November 30, 2026 at 2:30 pm."),
        ("p", "Please bring the enclosed health form to the visit."),
        ("p", "If you need to reschedule, call 555-0178 at least 48 hours before your appointment."),
    ]},
    {"id": "iep", "font": "times", "blocks": [
        ("title", "Riverside Middle School - Student Support Services"),
        ("p", "November 19, 2026"),
        ("p", "Dear Parent/Guardian of Daniel Garcia,"),
        ("p", "Daniel's annual 504 plan review meeting is scheduled for Thursday, December 3 at 2:00 pm in Room 104."),
        ("p", "You have the right to an interpreter at no cost. Please tell us by Monday, November 30 if you need one."),
        ("p", "Contact: Ms. Patel, 555-0149."),
    ]},
    {"id": "closed", "font": "arial", "blocks": [
        ("title", "Westbrook School District"),
        ("p", "November 12, 2026"),
        ("p", "All district schools will be closed on Thursday, November 26 and Friday, November 27 for the Thanksgiving holiday."),
        ("p", "Classes resume on Monday, November 30."),
    ]},
    {"id": "blurry", "font": "arial", "blur": "trip", "blocks": []},
]

PASTED = {
    # what a parent would copy from a school app / email
    "parentsquare_trip.txt": (
        "ParentSquare - Riverside Middle School - Nov 20, 2026\n"
        "Reminder for Grade 7 families: field trip permission slips and the $12 fee are due Wednesday, December 2. "
        "The trip is Friday, December 4. Thank you!"
    ),
}

TRUTH = {
    "today": "2026-11-22",
    "docs": {
        "trip": {"type": "form", "letter_date": "2026-11-16", "child": "Daniel Garcia",
                 "items": [{"deadline": "2026-12-01", "kw": ["permission", "slip", "fee"], "amount": 12.0}],
                 "fields": ["Student name", "Grade", "Allergies or medical needs", "Parent/guardian phone",
                            "Parent/guardian signature"], "choices": 2},
        "trip_fix": {"type": "notice", "letter_date": "2026-11-19", "child": "Daniel Garcia",
                     "items": [{"deadline": "2026-12-02", "kw": ["permission", "slip"]}], "supersedes": "trip"},
        "lunch": {"type": "bill", "letter_date": "2026-11-18", "child": "Sofia Garcia",
                  "items": [{"deadline": "2026-12-04", "kw": ["pay", "lunch", "balance"], "amount": 8.5}]},
        "conf": {"type": "form", "letter_date": "2026-11-17", "child": "Sofia Garcia",
                 "items": [{"deadline": "2026-11-30", "kw": ["conference", "time", "form", "choose"]}],
                 "choices": 3, "times": ["15:30", "16:00", "16:30"]},
        "bus": {"type": "transport", "letter_date": "2026-11-20", "child": "Daniel Garcia", "items": [], "events": [{"date": "2026-11-30", "time": "07:05"}]},
        "report": {"type": "report_card", "letter_date": "2026-11-13", "child": "Sofia Garcia", "items": [],
                   "subjects": {"Reading": "2", "Writing": "3", "Math": "3", "Science": "4"}},
        "concert": {"type": "notice", "letter_date": "2026-11-18", "child": "Daniel Garcia", "items": [],
                    "events": [{"date": "2026-12-01", "time": "16:00", "arrive": "15:30", "group": "band"}]},
        "clinic": {"type": "appointment", "letter_date": "2026-11-15", "child": "Sofia Garcia",
                   "items": [{"deadline": "2026-11-30", "kw": ["visit", "well-child", "appointment"]}],
                   "events": [{"date": "2026-11-30", "time": "14:30"}]},
        "iep": {"type": "notice", "letter_date": "2026-11-19", "child": "Daniel Garcia",
                "items": [{"deadline": "2026-11-30", "kw": ["interpreter"], "required": False}],
                "events": [{"date": "2026-12-03", "time": "14:00"}]},
        "closed": {"type": "notice", "letter_date": "2026-11-12", "child": "ALL", "items": []},
        "blurry": {"type": None, "child": None, "expect_error": "too_blurry"},
    },
    "pasted": {"parentsquare_trip.txt": {"child": "Daniel Garcia", "duplicate_of": "trip_fix"}},
    # Corrected Dec 24, 2026: the first key said 3:30 was free. The concert notice says "Students in band must arrive by
    # 3:30 pm", so it is free only if Daniel is not in the band - which the paper cannot tell, so FamilyDesk must ask.
    "expected_week": {"ask": ["Daniel Garcia", "band"], "clash_before_answer": ["16:00", "16:30"],
                      "clash_if_in_band": ["15:30", "16:00", "16:30"], "clash_if_not_in_band": ["16:00", "16:30"],
                      "money_due": 20.5, "changes": 1},
}


def font(name, size=22, bold=False):
    if bold:
        return ImageFont.truetype(F + "arialbd.ttf", size)
    return ImageFont.truetype(F + f"{name}.ttf", size)


def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def render(spec):
    f = font(spec["font"])
    img = Image.new("RGB", (W, 1800), "white")
    d = ImageDraw.Draw(img)
    y = M
    for kind, c in spec["blocks"]:
        if kind == "title":
            d.text((M, y), c, fill="black", font=font("", 28, True)); y += 60
        elif kind == "p":
            for line in wrap(d, c, f, W - 2 * M):
                d.text((M, y), line, fill="black", font=f); y += 31
            y += 12
        elif kind == "line":
            d.text((M, y), c + ":", fill="black", font=f)
            x0 = M + d.textlength(c + ":", font=f) + 10
            d.line([x0, y + 26, W - M, y + 26], fill="black", width=1); y += 44
        elif kind == "check":
            d.rectangle([M, y + 4, M + 18, y + 22], outline="black", width=2)
            d.text((M + 30, y), c, fill="black", font=f); y += 38
        elif kind == "cut":
            for x in range(M, W - M, 14):
                d.line([x, y + 10, x + 7, y + 10], fill="gray", width=1)
            d.text((W // 2 - 60, y - 2), "cut here", fill="gray", font=font("arial", 14)); y += 34
        elif kind == "table":
            cw = [(W - 2 * M) * r for r in (0.24, 0.20, 0.56)]
            for ri, row in enumerate(c):
                x = M
                if ri == 0:
                    d.rectangle([M, y - 4, W - M, y + 30], fill=(235, 235, 235))
                for ci, cell in enumerate(row):
                    d.text((x + 6, y), cell, fill="black", font=font("", 20, True) if ri == 0 else font(spec["font"], 20))
                    x += cw[ci]
                d.line([M, y + 34, W - M, y + 34], fill=(160, 160, 160)); y += 42
            y += 12
    return img.crop((0, 0, W, y + M))


def main():
    DOCS.mkdir(parents=True, exist_ok=True)
    by_id = {s["id"]: s for s in DOCS_SPEC}
    for s in DOCS_SPEC:
        img = render(by_id[s["blur"]]).filter(ImageFilter.GaussianBlur(7)) if s.get("blur") else render(s)
        img.save(DOCS / f"{s['id']}.png")
    for name, text in PASTED.items():
        (DOCS / name).write_text(text, encoding="utf-8")
    (HERE / "family.json").write_text(json.dumps(FAMILY, indent=2), encoding="utf-8")
    (HERE / "truth.json").write_text(json.dumps(TRUTH, indent=2), encoding="utf-8")
    print(len(DOCS_SPEC), "photos,", len(PASTED), "pasted messages ->", DOCS)


if __name__ == "__main__":
    main()
