import os
import re
import unicodedata
import json
import shutil
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, features

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "news_data.json"
OUTPUT_DIR = BASE_DIR / "output"
POSTER_DIR = OUTPUT_DIR / "posters"
VIDEO_FILE = OUTPUT_DIR / "daily_news_short.mp4"
REVIEW_FILE = OUTPUT_DIR / "review_report.md"
WIDTH = 1080
HEIGHT = 1920
MIN_IMAGE_WIDTH = 320
MIN_IMAGE_HEIGHT = 240
MIN_IMAGE_AREA = 120_000


def compact_text(value, limit):
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    prefix = text[:limit - 1].rsplit(" ", 1)[0]
    return (prefix or text[:limit - 1]).rstrip() + "…"


def load_data():
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"News data file not found: {DATA_FILE}")
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    news = data.get("news", [])
    if not 1 <= len(news) <= 5:
        raise ValueError("news_data.json must contain between 1 and 5 stories.")

    for index, item in enumerate(news, start=1):
        for key in ("headline", "detail", "image", "image_page_url", "image_author", "image_license", "image_attribution", "image_relevance_evidence"):
            if not str(item.get(key, "")).strip():
                raise ValueError(f"News item {index} is missing '{key}'.")
        image_path = (BASE_DIR / item["image"]).resolve()
        if BASE_DIR not in image_path.parents or not image_path.is_file():
            raise ValueError(f"News item {index} image not found: {image_path}")
        try:
            with Image.open(image_path) as image:
                image.verify()
            with Image.open(image_path) as image:
                image.load()
                width, height = image.size
                if (width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT
                        or width * height < MIN_IMAGE_AREA):
                    raise ValueError(f"image is too small: {width}x{height}")
        except (OSError, ValueError) as error:
            raise ValueError(
                f"News item {index} image is not a valid photograph: {image_path}"
            ) from error
        item["image_path"] = image_path

    data["date"] = data.get("updated_at", datetime.now(timezone.utc).isoformat())
    return data


# Newsroom palette: dark navy, lacquer red, metallic gold and warm white.
GOLD = "#ffd76d"
CREAM = "#fff5de"
FONT_ROOTS = (
    BASE_DIR / "assets" / "fonts",
    Path("/usr/share/fonts/truetype/noto"),
    Path("/usr/share/fonts/noto"),
    Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
)
DEVANAGARI = re.compile(r"[\u0900-\u097f\u200c\u200d]+|[^\u0900-\u097f\u200c\u200d]+")
MONTHS = ("जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून",
          "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर")


@lru_cache(maxsize=128)
def fonts(size, bold):
    if not features.check_feature("raqm"):
        raise RuntimeError("Pillow needs libraqm for correctly shaped Hindi text.")
    hindi_names = ("NotoSansDevanagari-Bold.ttf", "NirmalaB.ttf", "mangalb.ttf") if bold else (
        "NotoSansDevanagari-Regular.ttf", "Nirmala.ttf", "mangal.ttf")
    latin_names = ("NotoSans-Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else (
        "NotoSans-Regular.ttf", "arial.ttf", "DejaVuSans.ttf")

    def find(names):
        for root in (*FONT_ROOTS, Path("/usr/share/fonts/truetype/dejavu")):
            for name in names:
                path = root / name
                if path.is_file():
                    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)
        raise RuntimeError("Install Noto Sans and Noto Sans Devanagari fonts (Ubuntu: fonts-noto-core).")

    return find(hindi_names), find(latin_names)


def runs(text, size, bold):
    hindi, latin = fonts(size, bold)
    for part in DEVANAGARI.findall(text):
        font = hindi if "\u0900" <= part[0] <= "\u097f" else latin
        yield part, font


def measure(text, size, bold):
    return sum(font.getlength(part) for part, font in runs(text, size, bold))


def split_long_word(word, size, bold, width):
    # Unusually long identifiers/URLs must not overflow. Keep combining marks,
    # joiners and Devanagari conjuncts attached to their preceding character.
    clusters = []
    for ch in word:
        if clusters and (unicodedata.category(ch).startswith("M") or ch in "\u200c\u200d"
                         or clusters[-1].endswith(("\u094d", "\u200c", "\u200d"))):
            clusters[-1] += ch
        else:
            clusters.append(ch)
    chunks, current = [], ""
    for cluster in clusters:
        if current and measure(current + cluster, size, bold) > width:
            chunks.append(current)
            current = cluster
        else:
            current += cluster
    if current:
        chunks.append(current)
    return chunks


def wrap_text(text, size, bold, width):
    lines, current = [], ""
    words = []
    for word in text.split():
        words.extend(split_long_word(word, size, bold, width)
                     if measure(word, size, bold) > width else [word])
    for word in words:
        trial = f"{current} {word}".strip()
        if current and measure(trial, size, bold) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def fit_text(texts, max_size, min_size, bold, width, height, paragraph_gap=0):
    for size in range(max_size, min_size - 1, -1):
        groups = [wrap_text(text, size, bold, width) for text in texts]
        line_height = round(size * 1.38)
        used = sum(len(lines) * line_height for lines in groups) + paragraph_gap * (len(groups) - 1)
        if used <= height and all(measure(line, size, bold) <= width for lines in groups for line in lines):
            return size, line_height, groups, used
    raise ValueError("News text cannot fit safely in the poster; shorten the source text.")


def draw_line(draw, text, x, baseline, size, bold, fill, shadow=False):
    for part, font in runs(text, size, bold):
        if shadow:
            draw.text((x + 2, baseline + 4), part, font=font, fill="#260b10", anchor="ls")
        draw.text((x, baseline), part, font=font, fill=fill, anchor="ls")
        x += font.getlength(part)


def centered(draw, text, box, max_size, fill, bold=True, shadow=False):
    x1, y1, x2, y2 = box
    size, lh, groups, used = fit_text([text], max_size, 16, bold, x2 - x1, y2 - y1)
    y = y1 + (y2 - y1 - used) / 2 + size
    for line in groups[0]:
        draw_line(draw, line, (x1 + x2 - measure(line, size, bold)) / 2, y, size, bold, fill, shadow)
        y += lh


def gradient(size, top, bottom):
    return ImageOps.colorize(Image.linear_gradient("L").resize(size), top, bottom).convert("RGB")


def rounded_gradient(canvas, box, top, bottom, radius=25, border=0):
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    mask = Image.new("L", (width, height))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius, fill=255)
    if border:
        metal = gradient((width, height), "#fff5b4", "#ac6317")
        canvas.paste(metal, (x1, y1), mask)
        rounded_gradient(canvas, (x1 + border, y1 + border, x2 - border, y2 - border),
                         top, bottom, radius - border)
    else:
        canvas.paste(gradient((width, height), top, bottom), (x1, y1), mask)


def glow(canvas, x, y, radius=74, strength=140, color="#ffb52d"):
    # Small, soft highlights accent the gold trim without covering the words.
    rgb = ImageColor.getrgb(color)
    layer = Image.new("RGBA", (radius * 4, radius * 2), (*rgb, 0))
    alpha = Image.new("L", layer.size)
    ImageDraw.Draw(alpha).ellipse((radius, radius - 7, radius * 3, radius + 7), fill=strength)
    layer.putalpha(alpha.filter(ImageFilter.GaussianBlur(radius / 6)))
    canvas.paste(layer, (x - radius * 2, y - radius), layer)


def edition_date(value):
    try:
        date = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if date.tzinfo is not None:
            date = date.astimezone(timezone(timedelta(hours=5, minutes=30)))
        return f"{date.day} {MONTHS[date.month - 1]} {date.year}"
    except ValueError:
        return compact_text(value, 24)


def supporting_points(detail, headline):
    # Retain the publisher's original meaning. Use bullets only for complete
    # sentences already supplied in the feed; never invent extra facts.
    if detail.strip() == headline.strip():
        return []
    parts = re.split(r"(?<=।)\s*|(?<=[!?])\s+", detail)
    parts = [part.strip() for part in parts if part.strip()]
    return parts if 2 <= len(parts) <= 3 else [detail]


def render_poster(item, index, total, date):
    headline = compact_text(item["headline"], 160)
    detail = compact_text(item["detail"], 300)
    same_text = " ".join(str(item["detail"]).split()) == " ".join(str(item["headline"]).split())
    points = [] if same_text else supporting_points(detail, headline)
    headline_top = 924 if points else 1170
    headline_bottom = 1286 if points else 1644
    photo_bottom = headline_top + 42

    canvas = gradient((WIDTH, HEIGHT), "#0b1c38", "#04101f")
    d = ImageDraw.Draw(canvas)
    # Subtle dotted broadcast texture, away from the main text.
    for y in range(1000, 1810, 20):
        for x in range(15, 1080, 20):
            if x < 145 or x > 930:
                r = 2 if (x + y) % 3 else 3
                d.ellipse((x, y, x + r * 2, y + r * 2), fill="#14365a")

    # Full-width real photograph, avoiding severe crop on wide/tall sources.
    photo_box = (0, 156, 1080, photo_bottom)
    pw, ph = photo_box[2], photo_box[3] - photo_box[1]
    with Image.open(item["image_path"]) as source:
        photo = ImageOps.exif_transpose(source).convert("RGB")
    ratio = photo.width / photo.height
    if .72 <= ratio / (pw / ph) <= 1.46:
        hero = ImageOps.fit(photo, (pw, ph), method=Image.Resampling.LANCZOS)
    else:
        hero = ImageOps.fit(photo, (pw, ph), method=Image.Resampling.LANCZOS)
        hero = ImageEnhance.Brightness(hero.filter(ImageFilter.GaussianBlur(24))).enhance(.58)
        sharp = ImageOps.contain(photo, (pw, ph), method=Image.Resampling.LANCZOS)
        hero.paste(sharp, ((pw - sharp.width) // 2, (ph - sharp.height) // 2))
    canvas.paste(hero, photo_box[:2])
    fade = Image.new("RGBA", (pw, 160), "#061023")
    fade.putalpha(Image.linear_gradient("L").resize(fade.size).point(lambda v: int(v * .6)))
    canvas.paste(fade, (0, photo_box[3] - 160), fade)

    # Shaped red and gold ribbons, inspired by the approved sample.
    d = ImageDraw.Draw(canvas)
    d.polygon([(0, headline_top - 118), (550, headline_top + 20),
               (1080, headline_top - 44), (1080, headline_top + 84), (0, headline_top + 94)], fill="#bc790f")
    d.polygon([(0, headline_top - 101), (550, headline_top + 35),
               (1080, headline_top - 29), (1080, headline_top + 84), (0, headline_top + 94)], fill="#6b0711")
    d.polygon([(0, headline_top - 91), (380, headline_top + 13),
               (0, headline_top - 18)], fill="#bb1322")
    d.polygon([(0, 1733), (1080, 1645), (1080, 1920), (0, 1920)], fill="#680711")
    d.polygon([(0, 1749), (1080, 1661), (1080, 1670), (0, 1758)], fill="#e5aa39")
    d.polygon([(675, 1920), (1080, 1763), (1080, 1791), (735, 1920)], fill="#efb641")
    d.polygon([(0, 1856), (480, 1750), (950, 1920), (0, 1920)], fill="#980b20")

    # Header: a compact masthead, date and category, no fake live/verified mark.
    canvas.paste(gradient((1080, 156), "#a20c18", "#40050d"), (0, 0))
    d = ImageDraw.Draw(canvas)
    d.polygon([(650, 156), (1080, 19), (1080, 156)], fill="#ecac37")
    d.polygon([(692, 156), (1080, 38), (1080, 156)], fill="#af1121")
    d.rectangle((0, 150, 1080, 156), fill="#eabb56")
    rounded_gradient(canvas, (32, 32, 720, 128), "#c21326", "#59030c", 24, 3)
    rounded_gradient(canvas, (738, 32, 1048, 128), "#ffe99f", "#da9119", 22, 2)
    d = ImageDraw.Draw(canvas)
    centered(d, "हिंदी न्यूज़  •  NEWS UPDATE", (52, 42, 700, 118), 42, "#ffffff", shadow=True)
    centered(d, edition_date(date), (750, 42, 1036, 118), 34, "#231404")

    category = compact_text(item.get("category") or "भारत", 24)
    label = f"{category}  »"
    category_width = max(190, min(520, int(measure(label, 40, True)) + 70))
    rounded_gradient(canvas, (43, 190, 43 + category_width, 266), "#fff0a1", "#edaa22", 18, 2)
    centered(ImageDraw.Draw(canvas), label, (56, 196, 30 + category_width, 260), 40, "#32160a")

    # The same premium red headline treatment works with any subject.
    headline_box = (38, headline_top, 1042, headline_bottom)
    rounded_gradient(canvas, headline_box, "#c21125", "#45040d", 32, 5)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((51, headline_top + 13, 1028, headline_bottom - 13), radius=23,
                        outline="#e26345", width=2)
    glow(canvas, 490, headline_top + 1, 95, 205)
    glow(canvas, 618, headline_bottom - 2, 88, 185)
    size, lh, groups, used = fit_text([headline], 83, 33, True, 910, headline_bottom - headline_top - 54)
    d = ImageDraw.Draw(canvas)
    y = headline_top + (headline_bottom - headline_top - used) / 2 + size
    for n, line in enumerate(groups[0]):
        # Warm gold on the opening line and white on subsequent lines.
        draw_line(d, line, (1080 - measure(line, size, True)) / 2, y,
                  size, True, GOLD if n == 0 else "#ffffff", shadow=True)
        y += lh

    # Supporting facts stay within a contrasting gold-trimmed panel.
    if points:
        panel = (38, headline_bottom + 20, 1042, 1644)
        rounded_gradient(canvas, panel, "#102b4c", "#05101f", 30, 3)
        glow(canvas, 522, panel[3] - 2, 64, 110)
        d = ImageDraw.Draw(canvas)
        bullets = len(points) > 1
        text_x = 101 if bullets else 80
        size, lh, groups, used = fit_text(points, 43, 27, True,
                                          994 - text_x, panel[3] - panel[1] - 46, 11)
        y = panel[1] + (panel[3] - panel[1] - used) / 2 + size
        for lines in groups:
            if bullets:
                d.rounded_rectangle((66, int(y - size * .72), 83, int(y - size * .72 + 17)),
                                    4, fill=GOLD)
            for line in lines:
                draw_line(d, line, text_x, y, size, True, CREAM)
                y += lh
            y += 11 if bullets else 0

    # Channel branding and source, inside a clear band above platform controls.
    rounded_gradient(canvas, (38, 1671, 1042, 1761), "#b51424", "#590711", 24, 3)
    d = ImageDraw.Draw(canvas)
    d.ellipse((55, 1679, 129, 1753), fill="#f2bc4a", outline="#fff3af", width=3)
    centered(d, "NA", (58, 1683, 126, 1749), 33, "#42121a")
    centered(d, "@news_and_awareness", (140, 1682, 930, 1750), 49, "#ffffff", shadow=True)
    centered(d, f"{index}/{total}", (938, 1684, 1028, 1748), 30, GOLD)
    publisher = compact_text(item.get("publisher", ""), 55)
    if publisher:
        centered(d, f"स्रोत: {publisher}", (50, 1775, 1030, 1820), 30, CREAM)
    glow(canvas, 642, 1760, 64, 160)
    return canvas


def write_review_report(data, generated):
    lines = ["# Daily News Shorts review report", "", "This report is for human review before publication.", ""]
    for index, (item, poster) in enumerate(zip(data["news"], generated), 1):
        image = (BASE_DIR / item["image"]).relative_to(OUTPUT_DIR).as_posix()
        poster_rel = poster.relative_to(OUTPUT_DIR).as_posix()
        lines.extend([
            f"## {index}. {item['headline']}",
            f"![Licensed photograph preview]({image})",
            f"![Poster preview]({poster_rel})",
            f"- Publisher story: {item['publisher']} — {item['source_url']}",
            f"- Photograph page: {item['image_page_url']}",
            f"- Author: {item['image_author']}",
            f"- License: {item['image_license']} ({item.get('image_license_url', 'license URL not supplied')})",
            f"- Attribution: {item['image_attribution']}",
            f"- Relevance evidence: {item['image_relevance_evidence']}",
            "",
        ])
    REVIEW_FILE.write_text("\n".join(lines), encoding="utf-8")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    VIDEO_FILE.unlink(missing_ok=True)
    if POSTER_DIR.exists():
        shutil.rmtree(POSTER_DIR)
    POSTER_DIR.mkdir(parents=True, exist_ok=True)
    data = load_data()
    generated = []

    total = len(data["news"])
    for index, item in enumerate(data["news"], start=1):
        path = POSTER_DIR / f"news_{index:02d}.png"
        poster = render_poster(item, index, total, data["date"])
        poster.save(path, format="PNG", optimize=True)
        with Image.open(path) as image:
            if image.size != (WIDTH, HEIGHT):
                raise RuntimeError(f"Poster has incorrect size: {path}")
        generated.append(path)

    if len(generated) != len(data["news"]):
        raise RuntimeError("Not all individual news posters were generated.")
    write_review_report(data, generated)
    print(f"SUCCESS: Generated {len(generated)} individual posters.")
    print(f"Review report: {REVIEW_FILE}")
    for path in generated:
        print(path)


if __name__ == "__main__":
    main()

