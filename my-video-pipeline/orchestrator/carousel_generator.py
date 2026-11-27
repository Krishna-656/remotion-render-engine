"""Generate and render organic 8-slide Instagram Carousel posts (1080x1350)."""

from __future__ import annotations

import argparse
import json
import os
import random
import textwrap
from io import BytesIO
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

SLIDE_WIDTH = 1080
SLIDE_HEIGHT = 1350
GEMINI_CAROUSEL_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-3.5-flash:generateContent"
)

# Slide 1 & 8 are candid photos; Slides 2-7 alternate note / photo / note / photo / note / photo
SLIDE_MODES = ("photo", "note", "photo", "note", "photo", "note", "photo", "photo")


def _collect_keys(*env_names: str) -> list[str]:
    keys: list[str] = []
    for name in env_names:
        raw = os.getenv(name, "").strip()
        if not raw:
            continue
        for part in raw.split(","):
            k = part.strip()
            if k and "replace" not in k and k not in keys:
                keys.append(k)
    return keys


def _load_font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _build_carousel_prompt(topic: str, language: str, hook_style: str) -> str:
    lang_note = (
        "Write all on-screen text and caption in natural spoken Tenglish "
        "(Telugu written in English letters, like friends texting — e.g. 'meeru', 'chusara', 'ippudu'). "
        "Keep tech words in English."
        if language == "telugish"
        else "Write all on-screen text and caption in casual, conversational English (lowercase or natural sentence case, like a friend sharing a tip)."
    )

    return f"""Act as an organic tech content creator and social media strategist. Create an Instagram carousel post (8 slides) about "{topic}".

STRICT STYLE & ANTI-AD RULES:
- Must feel like a native, authentic tip-dump shared by a senior tech friend — NEVER a corporate ad or sales pitch.
- No watermarks, brand logos, or "buy now" phrasing.
- Slide 1 (Hook) & Slide 8 (CTA): keep ultra-short (12-18 words) so they hit fast.
- Slides 2-7 (The Value): give REAL, meaty, save-worthy technical depth (35-55 words per slide): a punchy headline PLUS 2-3 specific, concrete `bullets` (exact mechanisms, real examples, numbers, or actionable steps) so the reader genuinely learns something worth bookmarking!
- {lang_note}
- Hook style for Slide 1: {hook_style}. Make Slide 1 a curiosity-gap question or surprising claim that provokes the user to swipe to Slide 2 for the answer.

SLIDE-BY-SLIDE STRUCTURE (exact 8 slides):
1. Slide 1 (photo): Hook question/claim (max 15 words) + short swipe teaser + candid Pexels photo query.
2. Slide 2 (note): Relatable problem — why it happens in real systems + 2-3 concrete consequences (`bullets`).
3. Slide 3 (photo): Deep Mechanism / Tip #1 — how it actually works under the hood + 2 concrete `bullets` + candid Pexels photo query.
4. Slide 4 (note): Tip #2 / Step-by-step fix — exact setting, pattern, or rule + 2-3 actionable `bullets`.
5. Slide 5 (photo): Real-world scenario / Tip #3 — what happens in production + 2 concrete `bullets` + candid Pexels photo query.
6. Slide 6 (note): Common mistake vs Pro fix (Tip #4) — 2-3 crisp `bullets` comparing wrong vs right approach.
7. Slide 7 (photo): Honest verdict — when to use it vs when to skip it + 2 crisp `bullets` + candid Pexels photo query.
8. Slide 8 (photo): Organic CTA — low-pressure prompt asking followers to save for later or comment their experience + candid Pexels photo query.

Return ONLY valid JSON:
{{
  "slides": [
    {{
      "slideNumber": 1,
      "tag": "WAIT A SEC",
      "headline": "Short punchy hook question",
      "body": "1-line context or subtext",
      "bullets": ["Concrete point 1 (use 2-3 bullets on slides 2-7, empty [] on slides 1 and 8)", "Concrete point 2"],
      "imageQuery": "person holding smartphone desk candid"
    }}
  ],
  "caption": "Short conversational caption under 40 words ending with 3 to 5 relevant hashtags"
}}"""


def _fallback_carousel_plan(topic: str, language: str) -> dict[str, Any]:
    if language == "telugish":
        slides = [
            {"slideNumber": 1, "tag": "WAIT...", "headline": f"{topic} gurinchi ee trick mee phone lo try chesara?", "body": "Swipe chesi chudandi ->", "imageQuery": "person using smartphone coffee desk"},
            {"slideNumber": 2, "tag": "PROBLEM", "headline": "Default settings valla chala speed miss avuthunnaru.", "body": "90% mandhi idi check kuda cheyyaru.", "imageQuery": ""},
            {"slideNumber": 3, "tag": "TIP 01", "headline": "First background sync & auto-checks limit cheyyandi.", "body": "Latency ventane taggutundi.", "imageQuery": "laptop screen dark room coding"},
            {"slideNumber": 4, "tag": "TIP 02", "headline": "Cache & smart presets on cheskondi.", "body": "Prathi sari wait cheyyalsina avasaram undadu.", "imageQuery": ""},
            {"slideNumber": 5, "tag": "TIP 03", "headline": "Shortcuts tho daily workflow 2x fast avuthundi.", "body": "Okkasari set chesthe chalu.", "imageQuery": "minimalist desk keyboard monitor"},
            {"slideNumber": 6, "tag": "TIP 04", "headline": "Unused permissions & heavy extensions off cheyyandi.", "body": "Battery & RAM rendu save avuthayi.", "imageQuery": ""},
            {"slideNumber": 7, "tag": "HONEST VERDICT", "headline": "Daily heavy users ki idi game-changer.", "body": "5 minutes lo setup complete.", "imageQuery": "person working laptop cafe"},
            {"slideNumber": 8, "tag": "SAVE THIS", "headline": "Malli marchipokunda ee post save cheskondi.", "body": "Meeru eppudaina idi try chesara? Comments lo cheppandi.", "imageQuery": "smartphone photography aesthetic desk"},
        ]
        caption = f"{topic} ni easy ga handle cheyyadaniki ee 4 simple tips try cheyyandi. Save cheskondi! #TechTelugu #TechTips #Productivity"
    else:
        slides = [
            {"slideNumber": 1, "tag": "WAIT...", "headline": f"why does {topic.lower()} feel way slower than it should?", "body": "swipe for the real fix ->", "imageQuery": "person using smartphone coffee desk"},
            {"slideNumber": 2, "tag": "THE PROBLEM", "headline": "most default setups quietly waste resources in the background.", "body": "almost nobody checks these four settings.", "imageQuery": ""},
            {"slideNumber": 3, "tag": "TIP 01", "headline": "turn off unnecessary background polling first.", "body": "cuts wasted requests immediately.", "imageQuery": "laptop screen dark room coding"},
            {"slideNumber": 4, "tag": "TIP 02", "headline": "enable local caching before scaling anything else.", "body": "fast reads beat raw compute every time.", "imageQuery": ""},
            {"slideNumber": 5, "tag": "TIP 03", "headline": "batch small tasks instead of running them one by one.", "body": "less overhead, smoother flow.", "imageQuery": "minimalist desk keyboard monitor"},
            {"slideNumber": 6, "tag": "TIP 04", "headline": "remove unused extensions and bloated defaults.", "body": "cleaner setup = fewer random crashes.", "imageQuery": ""},
            {"slideNumber": 7, "tag": "HONEST VERDICT", "headline": "takes 5 minutes and helps anyone building or tweaking daily.", "body": "no paid tools needed.", "imageQuery": "person working laptop cafe"},
            {"slideNumber": 8, "tag": "SAVE FOR LATER", "headline": "bookmark this before your next setup.", "body": "which tip surprised you most? drop it below.", "imageQuery": "smartphone photography aesthetic desk"},
        ]
        caption = f"quick no-BS guide to {topic.lower()}. save this for later! #TechTips #Productivity #SystemDesign #BuildInPublic"
    return {"slides": slides, "caption": caption}


def generate_carousel_plan(
    topic: str,
    *,
    language: str = "english",
    hook_style: str = "curiosity",
    api_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Generate an 8-slide organic Instagram Carousel plan via Gemini with safe fallback."""
    keys = api_keys if api_keys is not None else _collect_keys("GEMINI_API_KEYS", "GEMINI_API_KEY")
    prompt = _build_carousel_prompt(topic, language, hook_style)

    for key in keys:
        try:
            resp = requests.post(
                GEMINI_CAROUSEL_URL,
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
                },
                timeout=(10, 90),
            )
            if not resp.ok:
                continue
            raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(raw, strict=False)
            raw_slides = parsed.get("slides")
            caption = str(parsed.get("caption") or "").strip()
            if isinstance(raw_slides, list) and len(raw_slides) >= 7 and caption:
                slides: list[dict[str, Any]] = []
                for idx, item in enumerate(raw_slides[:8]):
                    if not isinstance(item, dict):
                        continue
                    mode = SLIDE_MODES[idx] if idx < len(SLIDE_MODES) else "photo"
                    raw_bullets = item.get("bullets") or []
                    bullets = [str(b).strip()[:110] for b in raw_bullets[:3] if str(b).strip()] if isinstance(raw_bullets, list) else []
                    slides.append(
                        {
                            "slideNumber": idx + 1,
                            "mode": mode,
                            "tag": str(item.get("tag") or f"SLIDE {idx + 1}")[:28],
                            "headline": str(item.get("headline") or "").strip()[:160],
                            "body": str(item.get("body") or "").strip()[:160],
                            "bullets": bullets,
                            "imageQuery": str(item.get("imageQuery") or topic).strip()[:80],
                        }
                    )
                if len(slides) >= 7:
                    return {"slides": slides, "caption": caption}
        except Exception as exc:
            print(f"Notice: Carousel Gemini generation failed ({exc}); trying fallback.")

    fallback = _fallback_carousel_plan(topic, language)
    for idx, slide in enumerate(fallback["slides"]):
        slide["mode"] = SLIDE_MODES[idx]
    return fallback


def _fetch_pexels_photo(query: str, pexels_keys: list[str]) -> Image.Image | None:
    for key in pexels_keys:
        try:
            resp = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": key},
                params={"query": query or "minimalist tech desk", "orientation": "portrait", "per_page": 6},
                timeout=15,
            )
            if not resp.ok:
                continue
            photos = resp.json().get("photos", [])
            if not photos:
                continue
            chosen = random.choice(photos[:4])
            src_url = chosen.get("src", {}).get("large2x") or chosen.get("src", {}).get("large")
            if not src_url:
                continue
            img_resp = requests.get(src_url, timeout=20)
            if img_resp.ok:
                return Image.open(BytesIO(img_resp.content)).convert("RGB")
        except Exception:
            continue
    return None


def _cover_crop(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src_w, src_h = img.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w, new_h = int(src_w * scale), int(src_h * scale)
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def _render_photo_slide(slide: dict[str, Any], photo: Image.Image | None, is_first: bool) -> Image.Image:
    if photo is not None:
        canvas = _cover_crop(photo, SLIDE_WIDTH, SLIDE_HEIGHT).convert("RGBA")
    else:
        canvas = Image.new("RGBA", (SLIDE_WIDTH, SLIDE_HEIGHT), (23, 26, 32, 255))

    # Subtle dark readability scrim so white/dark native text stickers pop naturally
    overlay = Image.new("RGBA", (SLIDE_WIDTH, SLIDE_HEIGHT), (12, 15, 22, 115))
    canvas = Image.alpha_composite(canvas, overlay)
    draw = ImageDraw.Draw(canvas)

    font_tag = _load_font(26, bold=True)
    font_head = _load_font(50 if is_first else 44, bold=True)
    font_body = _load_font(34, bold=False)
    font_bullet = _load_font(31, bold=False)

    tag = slide.get("tag", "").strip()
    headline = slide.get("headline", "").strip()
    body = slide.get("body", "").strip()
    bullets = [str(b).strip() for b in (slide.get("bullets") or [])[:3] if str(b).strip()]

    wrapped_head = textwrap.wrap(headline, width=22 if is_first else 25)
    wrapped_body = textwrap.wrap(body, width=34) if body else []
    wrapped_bullets = [textwrap.wrap(f"• {b}", width=35) for b in bullets]

    # Native Instagram-style rounded card sticker centered in the middle
    card_pad_x, card_pad_y = 50, 44
    line_h_head = 62 if is_first else 56
    line_h_body = 44
    line_h_bullet = 41
    bullets_height = sum(len(lines) * line_h_bullet + 12 for lines in wrapped_bullets)
    card_h = (
        card_pad_y * 2
        + (56 if tag else 0)
        + len(wrapped_head) * line_h_head
        + (len(wrapped_body) * line_h_body + 18 if wrapped_body else 0)
        + (bullets_height + 16 if wrapped_bullets else 0)
    )
    card_w = SLIDE_WIDTH - 120
    card_x = 60
    card_y = max(120, (SLIDE_HEIGHT - card_h) // 2)

    # Crisp native sticker background (warm white on Slide 1 hook, translucent carbon on others)
    if is_first:
        draw.rounded_rectangle([card_x, card_y, card_x + card_w, card_y + card_h], radius=28, fill=(255, 255, 255, 242))
        head_color = (23, 26, 32, 255)
        body_color = (75, 80, 90, 255)
        bullet_color = (45, 50, 60, 255)
        tag_bg = (62, 106, 225, 255)
        tag_fg = (255, 255, 255, 255)
    else:
        draw.rounded_rectangle([card_x, card_y, card_x + card_w, card_y + card_h], radius=28, fill=(20, 23, 30, 232))
        head_color = (255, 255, 255, 255)
        body_color = (205, 210, 220, 255)
        bullet_color = (232, 236, 244, 255)
        tag_bg = (62, 106, 225, 210)
        tag_fg = (255, 255, 255, 255)

    cursor_y = card_y + card_pad_y
    if tag:
        bbox = draw.textbbox((0, 0), tag, font=font_tag)
        tw = (bbox[2] - bbox[0]) + 36
        draw.rounded_rectangle([card_x + card_pad_x, cursor_y, card_x + card_pad_x + tw, cursor_y + 42], radius=10, fill=tag_bg)
        draw.text((card_x + card_pad_x + 18, cursor_y + 6), tag, font=font_tag, fill=tag_fg)
        cursor_y += 64

    for line in wrapped_head:
        draw.text((card_x + card_pad_x, cursor_y), line, font=font_head, fill=head_color)
        cursor_y += line_h_head

    if wrapped_body:
        cursor_y += 14
        for line in wrapped_body:
            draw.text((card_x + card_pad_x, cursor_y), line, font=font_body, fill=body_color)
            cursor_y += line_h_body

    if wrapped_bullets:
        cursor_y += 16
        for b_lines in wrapped_bullets:
            for line in b_lines:
                draw.text((card_x + card_pad_x, cursor_y), line, font=font_bullet, fill=bullet_color)
                cursor_y += line_h_bullet
            cursor_y += 10

    return canvas.convert("RGB")


def _render_note_slide(slide: dict[str, Any], index: int) -> Image.Image:
    # Alternate light Apple Notes paper (#FAF9F5) and minimalist carbon note (#171A20)
    is_light = index % 2 == 1
    bg = (250, 249, 245) if is_light else (23, 26, 32)
    fg = (23, 26, 32) if is_light else (244, 244, 244)
    sub_fg = (92, 94, 98) if is_light else (168, 173, 184)
    rule_color = (232, 230, 224) if is_light else (38, 42, 52)
    accent = (62, 106, 225) if is_light else (250, 204, 21)

    canvas = Image.new("RGB", (SLIDE_WIDTH, SLIDE_HEIGHT), bg)
    draw = ImageDraw.Draw(canvas)

    # Subtle notebook horizontal guide lines
    for y in range(180, SLIDE_HEIGHT - 140, 84):
        draw.line([(72, y), (SLIDE_WIDTH - 72, y)], fill=rule_color, width=2)

    font_tag = _load_font(28, bold=True)
    font_head = _load_font(52, bold=True)
    font_body = _load_font(36, bold=False)
    font_bullet = _load_font(34, bold=False)

    tag = slide.get("tag", "").strip()
    headline = slide.get("headline", "").strip()
    body = slide.get("body", "").strip()
    bullets = [str(b).strip() for b in (slide.get("bullets") or [])[:3] if str(b).strip()]

    wrapped_head = textwrap.wrap(headline, width=23)
    wrapped_body = textwrap.wrap(body, width=32) if body else []
    wrapped_bullets = [textwrap.wrap(b, width=31) for b in bullets]

    cursor_y = 220
    draw.rectangle([90, cursor_y, 98, cursor_y + 40], fill=accent)
    draw.text((118, cursor_y + 2), tag, font=font_tag, fill=accent)
    cursor_y += 84

    for line in wrapped_head:
        draw.text((90, cursor_y), line, font=font_head, fill=fg)
        cursor_y += 68

    if wrapped_body:
        cursor_y += 22
        for line in wrapped_body:
            draw.text((90, cursor_y), line, font=font_body, fill=sub_fg)
            cursor_y += 48

    if wrapped_bullets:
        cursor_y += 32
        for b_lines in wrapped_bullets:
            draw.ellipse([92, cursor_y + 13, 104, cursor_y + 25], fill=accent)
            for b_idx, line in enumerate(b_lines):
                draw.text((126, cursor_y), line, font=font_bullet, fill=fg)
                cursor_y += 46
            cursor_y += 20

    # Subtle swipe indicator bottom-right
    draw.text((SLIDE_WIDTH - 170, SLIDE_HEIGHT - 110), f"{index + 1}/8 ->", font=_load_font(28, bold=True), fill=sub_fg)
    return canvas


def render_carousel_slides(
    plan: dict[str, Any],
    out_dir: Path,
    *,
    pexels_keys: list[str] | None = None,
) -> list[Path]:
    """Render all carousel slides to 1080x1350 JPEGs and write caption.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    p_keys = pexels_keys if pexels_keys is not None else _collect_keys("PEXELS_API_KEY")

    slide_paths: list[Path] = []
    for idx, slide in enumerate(plan.get("slides", [])):
        mode = slide.get("mode") or (SLIDE_MODES[idx] if idx < len(SLIDE_MODES) else "photo")
        if mode == "photo":
            photo = _fetch_pexels_photo(slide.get("imageQuery", ""), p_keys)
            img = _render_photo_slide(slide, photo, is_first=(idx == 0))
        else:
            img = _render_note_slide(slide, idx)

        target = out_dir / f"slide_{idx + 1}.jpg"
        img.save(target, format="JPEG", quality=92)
        slide_paths.append(target)

    (out_dir / "caption.txt").write_text(plan.get("caption", "").strip(), encoding="utf-8")
    (out_dir / "carousel_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return slide_paths


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Generate and render an 8-slide Instagram Carousel")
    parser.add_argument("topic", help="Carousel topic")
    parser.add_argument("--language", choices=("english", "telugish"), default="english")
    parser.add_argument("--hook-style", default="curiosity")
    parser.add_argument("--out-dir", type=Path, default=Path("out/carousel"))
    args = parser.parse_args()

    plan = generate_carousel_plan(args.topic, language=args.language, hook_style=args.hook_style)
    paths = render_carousel_slides(plan, args.out_dir.resolve())
    print(json.dumps({"slides": [str(p) for p in paths], "caption": plan["caption"]}))


if __name__ == "__main__":
    main()
