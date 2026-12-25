"""Shared by the tests: the demo family's week, read with the local model's recorded answers (no AI needed to run the tests)."""
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from familydesk import db  # noqa: E402
from familydesk.app import App, demo_files  # noqa: E402
from noticelens import pipeline  # noqa: E402

TODAY = date(2026, 11, 22)
ANSWERS = json.loads((ROOT / "demo" / "recorded" / "answers.json").read_text(encoding="utf-8"))["answers"]


def fresh_app(today=TODAY, load=None, recorded=True):
    tmp = Path(tempfile.mkdtemp(prefix="fd_test_"))
    db.DATA, db.DB = tmp, tmp / "test.db"
    pipeline.RECORDED = ANSWERS if recorded else {}
    app = App(today)
    app.demo("empty", {})
    for f in demo_files(load) if load else []:
        app.demo("one", {"file": f})
    return app


def post(app, path, body=None):
    code, out, _ = app.handle("POST", path, {}, json.dumps(body or {}).encode())
    return json.loads(out)


def doc(st, stem):
    return next(d for d in st["docs"] if Path(d["filename"]).stem == stem)
