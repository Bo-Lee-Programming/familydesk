"""Turn the clean demo papers into realistic phone photos: a sheet lying on a table, shot at a slight angle,
with uneven light, a shadow, grain and JPEG compression.

    python -I demo/make_photos.py      -> demo/photos/*.jpg  (same names as demo/docs/*.png)

Also renders one extra, denser paper (a weekly school newsletter with several items) to test a realistic layout.
Deterministic (fixed seed).
"""
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_demo as B  # noqa: E402

NEWSLETTER = {"id": "newsletter", "font": "georgia", "blocks": [
    ("title", "Riverside Roundup - Week of November 30"),
    ("p", "November 20, 2026"),
    ("p", "Picture retake day is Thursday, December 3. Students who were absent on picture day should bring the "
          "retake form and $15 on that day."),
    ("p", "Spirit Week starts Monday, November 30: Monday is pajama day, Wednesday is crazy hat day."),
    ("p", "The PTA meeting is Tuesday, December 8 at 6:30 pm in the library. All families are welcome; Spanish "
          "interpretation will be available."),
    ("p", "Grade 7 families: science fair project proposals are due Friday, December 11. Ask your child's science "
          "teacher for the proposal form."),
    ("p", "Lost and found items will be donated on December 18. Please check for missing jackets before then."),
]}


def table(w, h, rng):
    base = Image.new("RGB", (w, h), (139, 101, 70))
    d = ImageDraw.Draw(base)
    for y in range(0, h, 3):  # wood grain
        c = 120 + int(25 * ((y * 7919) % 97) / 97)
        d.line([(0, y), (w, y + rng.randint(-4, 4))], fill=(c + 25, int(c * 0.72), int(c * 0.5)), width=2)
    return base.filter(ImageFilter.GaussianBlur(1.2))


def photo(paper, rng):
    paper = paper.convert("RGB")
    W, H = paper.size
    # paper tint and texture
    tint = Image.new("RGB", paper.size, (246, 242, 232))
    paper = Image.blend(paper, tint, 0.12)
    noise = Image.effect_noise(paper.size, 18).convert("RGB")
    paper = Image.blend(paper, noise, 0.04)
    # place on a table with margin, then perspective
    mw, mh = int(W * 0.18), int(H * 0.12)
    canvas = table(W + 2 * mw, H + 2 * mh, rng)
    shadow = Image.new("L", (W, H), 0)
    canvas.paste((60, 45, 30), (mw + 14, mh + 18), Image.new("L", (W, H), 150).filter(ImageFilter.GaussianBlur(10)))
    canvas.paste(paper, (mw, mh))
    cw, ch = canvas.size
    j = lambda a: rng.uniform(-a, a)  # noqa: E731
    k = 0.045
    quad = (j(k) * cw, j(k) * ch, j(k) * cw, ch - j(k) * ch, cw - j(k) * cw, ch - j(k) * ch, cw - j(k) * cw, j(k) * ch)
    img = canvas.transform(canvas.size, Image.QUAD, quad, Image.BICUBIC)
    img = img.rotate(rng.uniform(-2.5, 2.5), resample=Image.BICUBIC, expand=False, fillcolor=(120, 85, 60))
    # uneven light: brighter at one corner, a soft hand/phone shadow across one side
    light = Image.radial_gradient("L").resize(img.size).point(lambda v: 255 - v // 3)
    img = Image.composite(img, ImageEnhance.Brightness(img).enhance(0.72), light)
    sh = Image.linear_gradient("L").rotate(rng.choice([0, 90, 180, 270])).resize(img.size).point(lambda v: max(0, v - 150) * 1.6)
    img = Image.composite(Image.new("RGB", img.size, (40, 35, 30)), img, sh.point(lambda v: int(v * 0.35)))
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.6, 1.1)))
    img = Image.blend(img, Image.effect_noise(img.size, 30).convert("RGB"), 0.05)
    img = img.resize((int(img.width * 1.4), int(img.height * 1.4)), Image.BICUBIC)  # phones shoot large
    return img


def main():
    rng = random.Random(20261122)
    out = HERE / "photos"
    out.mkdir(exist_ok=True)
    specs = {s["id"]: s for s in B.DOCS_SPEC}
    n = 0
    for sid, s in specs.items():
        if s.get("blur"):
            continue
        photo(B.render(s), rng).save(out / f"{sid}.jpg", quality=82)
        n += 1
    photo(B.render(NEWSLETTER), rng).save(out / "newsletter.jpg", quality=82)
    print(n + 1, "phone-style photos ->", out)


if __name__ == "__main__":
    main()
