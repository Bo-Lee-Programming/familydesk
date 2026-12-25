"""Build the no-install browser demo into web/ (plain files, any static host can serve them).

    python tools/build_web.py
    python -m http.server 8790 --bind 127.0.0.1 --directory web      -> http://127.0.0.1:8790

web/ is the same page (static/) and the same Python (familydesk/, noticelens/) as the installed version, plus the fictional
papers and the local model's recorded answers. Pyodide itself is loaded from jsDelivr when the page opens.
"""
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
PACK = ["familydesk/*.py", "noticelens/*.py", "demo/*.json", "demo/docs/*", "demo/photos/*", "demo/recorded/answers.json"]


def main():
    (WEB / "pile").mkdir(parents=True, exist_ok=True)
    for f in ("app.js", "i18n.js", "style.css"):
        shutil.copyfile(ROOT / "static" / f, WEB / f)
    for f in (ROOT / "static" / "pile").glob("*.jpg"):
        shutil.copyfile(f, WEB / "pile" / f.name)
    for f in ("worker.js", "fd.js"):
        shutil.copyfile(ROOT / "browser" / f, WEB / f)
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    html, n1 = re.subn(r"<nav>", '<div id="recbanner" class="recbanner"></div>\n<nav>', html, count=1)
    html, n2 = re.subn(r'<script src="i18n.js">', '<script src="fd.js"></script>\n<script src="i18n.js">', html, count=1)
    assert n1 == n2 == 1
    (WEB / "index.html").write_text(html, encoding="utf-8", newline="\n")
    with zipfile.ZipFile(WEB / "familydesk.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for pat in PACK:
            for f in sorted(ROOT.glob(pat)):
                info = zipfile.ZipInfo(f.relative_to(ROOT).as_posix(), (2026, 12, 24, 0, 0, 0))  # same input, same zip
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, f.read_bytes())
    print("web/", round(sum(f.stat().st_size for f in WEB.rglob("*") if f.is_file()) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
