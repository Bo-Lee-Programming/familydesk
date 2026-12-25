"""Screenshots of FamilyDesk pages with headless Edge (for README / Devpost / before-after records).
usage: python -I tools/shoot.py <out.png> "<query string>" [width] [height]
"""
import subprocess
import sys
from pathlib import Path

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
out = Path(sys.argv[1]).resolve()
out.parent.mkdir(parents=True, exist_ok=True)
query = sys.argv[2] if len(sys.argv) > 2 else ""
w = sys.argv[3] if len(sys.argv) > 3 else "1280"
h = sys.argv[4] if len(sys.argv) > 4 else "900"
url = "http://127.0.0.1:8770/" + (("?" + query) if query else "")
profile = Path(__file__).resolve().parent / ".edge-profile"
subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",
                f"--window-size={w},{h}", "--virtual-time-budget=60000", f"--screenshot={out}", url],
               capture_output=True, timeout=240)
print(out.name, out.exists())
