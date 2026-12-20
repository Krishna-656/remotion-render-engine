from __future__ import annotations

import argparse
import logging
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Editable list of bookish / banned words that shouldn't appear in natural spoken Tenglish
BANNED_WORDS = {
    "mariyu",
    "yokka",
    "cheyabadinadi",
    "dwara",
    "prathi",
    "okkaru",
    "pramukhamaina",
    "samasya",
    "vyavastha",
    "upayogistharu",
    "prapancham",
    "nirdharinchu",
    "rey",  # rude / aggressive slang strictly prohibited
}

# Pronoun consistency forms
MEERU_FORBIDDEN = {"nuvvu", "neeku", "nee", "ninnu"}
NUVVU_FORBIDDEN = {"meeru", "meeku", "mee", "mimmalni"}

PROMPT_TEMPLATE_PATH = Path(__file__).parent / "prompts" / "tenglish_writer.txt"
PROMPT_TEMPLATES = {
    "roman_tenglish": PROMPT_TEMPLATE_PATH,
    "telugu_unicode": Path(__file__).parent / "prompts" / "telugu_unicode_writer.txt",
    "tenglish_unicode": Path(__file__).parent / "prompts" / "tenglish_unicode_writer.txt",
}

GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-3.5-flash:generateContent"
)
GEMINI_TIMEOUT = (10, 45)
GEMINI_MAX_ATTEMPTS = 1
GEMINI_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


@dataclass
class LintResult:
    passed: bool
    errors: list[str]
    warnings: list[str]
    word_count: int
    paragraph_count: int
    longest_sentence: int
    longest_sentence_text: str
    paragraphs: list[str]


def clean_text_paragraphs(text: str) -> list[str]:
    """Extract paragraphs split by blank lines, stripping markdown fences or stray blank lines."""
    # Strip markdown fences if present
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        if "```" in cleaned:
            cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()

    # Split on double or multiple newlines
    raw_paras = re.split(r"\n\s*\n+", cleaned)
    paras = [p.strip() for p in raw_paras if p.strip()]
    return paras


def split_sentences(paragraph: str) -> list[str]:
    """Split paragraph into sentences on full stops, question marks, or exclamation marks."""
    # Avoid splitting on decimal numbers like 4.5 or 3.8
    cleaned_p = paragraph.strip()
    # Split on . ? ! । followed by whitespace or end of string
    parts = re.split(r"(?<=[.?!।])\s+", cleaned_p)
    return [p.strip() for p in parts if p.strip()]


def count_words(text: str, unicode_mode: bool = False) -> int:
    """Count words in text (whitespace tokens for Telugu Unicode scripts)."""
    if unicode_mode:
        return len(re.findall(r"\S+", text))
    return len(re.findall(r"\b[\w'-]+\b", text))


def lint_tenglish_script(
    script_text: str,
    min_words: int = 130,
    max_words: int = 150,
    address: str = "meeru",
    script_mode: str = "roman_tenglish",
) -> LintResult:
    """
    Check script against strict human-rhythm and Tenglish/Telugu formatting rules:
    - Exactly 6 paragraphs
    - Words in range (+/-10% tolerance)
    - No banned words (in roman_tenglish mode)
    - Native Telugu Unicode presence (in telugu_unicode / tenglish_unicode modes)
    - No sentence over 14 words (flag over 16 as hard error)
    - No emojis, markdown, headings, ellipses, brackets, quotes
    - Not mixing meeru/mee with nuvvu/nee (in roman_tenglish mode)
    - Last paragraph has a question mark
    """
    errors: list[str] = []
    warnings: list[str] = []
    is_unicode_mode = script_mode in ("telugu_unicode", "tenglish_unicode")

    paragraphs = clean_text_paragraphs(script_text)
    total_words = count_words(script_text, unicode_mode=is_unicode_mode)

    # 1. Paragraph count check
    if len(paragraphs) != 6:
        errors.append(f"Expected exactly 6 paragraphs, found {len(paragraphs)}.")

    # 2. Word count tolerance (+/- 10%)
    min_allowed = round(min_words * 0.9)
    max_allowed = round(max_words * 1.1)
    if total_words < min_allowed:
        errors.append(
            f"Word count too low: {total_words} words (minimum required is {min_allowed})."
        )
    elif total_words > max_allowed:
        errors.append(
            f"Word count too high: {total_words} words (maximum allowed is {max_allowed})."
        )

    if not is_unicode_mode:
        # 3. Banned words check (whole word, case-insensitive)
        words_lower = re.findall(r"\b[a-zA-Z]+\b", script_text.lower())
        found_banned = sorted(set(words_lower) & BANNED_WORDS)
        if found_banned:
            errors.append(f"Contains banned bookish/disallowed words: {', '.join(found_banned)}.")

        # 4. Pronoun consistency check
        addr_clean = address.strip().lower()
        if addr_clean == "meeru":
            found_clash = sorted(set(words_lower) & MEERU_FORBIDDEN)
            if found_clash:
                errors.append(
                    f"Address is 'meeru' but found forbidden informal pronouns: {', '.join(found_clash)}."
                )
        elif addr_clean == "nuvvu":
            found_clash = sorted(set(words_lower) & NUVVU_FORBIDDEN)
            if found_clash:
                errors.append(
                    f"Address is 'nuvvu' but found forbidden formal pronouns: {', '.join(found_clash)}."
                )
    else:
        if not re.search(r"[\u0C00-\u0C7F]", script_text):
            errors.append("Expected native Telugu Unicode script (తెలుగు లిపి) for Pocket TTS.")
        if script_mode == "telugu_unicode" and re.search(r"\b[a-zA-Z]{2,}\b", script_text):
            errors.append("Pure Telugu mode must not contain English/Roman words.")

    # 5. Formatting checks: no emojis, markdown, headings, ellipses, brackets, quotes
    if re.search(r"\.{2,}|…", script_text):
        errors.append("Ellipses (...) found. Use only single full stops, commas or question marks.")

    if re.search(r"[\[\]\(\)\{\}]", script_text):
        errors.append("Brackets or parentheses found. Keep text purely spoken without brackets.")

    if re.search(r'["\'“”‘’`]', script_text):
        errors.append("Quotes or backticks found. Remove all quotation marks.")

    if re.search(r"[*_#~>]", script_text):
        errors.append("Markdown formatting symbols (*, _, #, ~, >) found.")

    # Check for headings or section labels like "Beat 1:", "Hook:", "Scene 1:"
    if re.search(
        r"(?i)(?:^|\n)\s*(?:beat|paragraph|scene|title|hook|introduction|takeaway)\s*\d*[:\-]",
        script_text,
    ):
        errors.append("Structural headings or labels found (e.g., 'Beat 1:', 'Hook:').")

    # Check for emojis
    if re.search(r"[\U00010000-\U0010ffff]|[\u2600-\u27bf]|[\u2300-\u23ff]", script_text):
        errors.append("Emojis found. Emojis must not be in narration.")

    # 6. Sentence length check (max 14 words; flag >16 as hard error)
    longest_sentence_len = 0
    longest_sentence_text = ""

    hard_sentence_limit = 24 if is_unicode_mode else 16
    for p_idx, para in enumerate(paragraphs):
        sentences = split_sentences(para)
        for sent in sentences:
            s_words = count_words(sent, unicode_mode=is_unicode_mode)
            if s_words > longest_sentence_len:
                longest_sentence_len = s_words
                longest_sentence_text = sent

            if s_words > hard_sentence_limit:
                errors.append(
                    f"Sentence exceeds {hard_sentence_limit} words ({s_words} words) in paragraph {p_idx + 1}: '{sent}'."
                )
            elif s_words > 14:
                warnings.append(
                    f"Sentence exceeds 14 words ({s_words} words) in paragraph {p_idx + 1}: '{sent}'."
                )

    # 7. Last paragraph question mark check
    if paragraphs:
        last_para = paragraphs[-1]
        if "?" not in last_para:
            errors.append("Last paragraph must contain a question mark '?' to trigger comments.")

    passed = len(errors) == 0
    return LintResult(
        passed=passed,
        errors=errors,
        warnings=warnings,
        word_count=total_words,
        paragraph_count=len(paragraphs),
        longest_sentence=longest_sentence_len,
        longest_sentence_text=longest_sentence_text,
        paragraphs=paragraphs,
    )


def mask_key(key: str) -> str:
    """Mask key for safe logging."""
    if len(key) <= 8:
        return "***"
    return f"{key[:4]}...{key[-4:]}"


def get_api_keys(explicit_key: str | None = None) -> list[str]:
    """Resolve Gemini API keys from argument or environment."""
    load_dotenv(Path(__file__).parent.parent / ".env")
    if explicit_key:
        return [explicit_key]
    keys_str = os.getenv("GEMINI_API_KEYS", "") or os.getenv("GEMINI_API_KEY", "")
    keys = [k.strip() for k in keys_str.split(",") if k.strip()]
    if not keys:
        raise ValueError("No GEMINI_API_KEY found in environment or arguments.")
    return keys


def call_gemini_text(
    prompt: str,
    api_keys: list[str],
    temperature: float = 1.0,
    top_p: float = 0.95,
) -> str:
    """Call Gemini generateContent with multi-model + multi-key fallback."""
    from .gemini_client import post_gemini_generate_content

    response, used_model = post_gemini_generate_content(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "topP": top_p,
            },
        },
        api_keys,
        timeout=GEMINI_TIMEOUT,
        max_attempts_per_key=GEMINI_MAX_ATTEMPTS,
        label="Gemini Tenglish",
        post_fn=requests.post,
    )
    candidates = response.json().get("candidates", [])
    if not candidates:
        raise ValueError("Gemini returned no candidates.")
    logger.info("Tenglish script generated using model: %s", used_model)
    return candidates[0]["content"]["parts"][0]["text"].strip()


def load_prompt_template(script_mode: str = "roman_tenglish") -> str:
    """Load prompt template for the requested script mode."""
    template_path = PROMPT_TEMPLATES.get(script_mode, PROMPT_TEMPLATE_PATH)
    if not template_path.is_file():
        raise FileNotFoundError(f"Prompt template missing: {template_path}")
    return template_path.read_text(encoding="utf-8")


def generate_tenglish_script(
    topic: str,
    hook_style: str = "curiosity",
    address: str | None = None,
    min_words: int | None = None,
    max_words: int | None = None,
    api_key: str | None = None,
    api_keys: list[str] | None = None,
    script_mode: str = "roman_tenglish",
) -> tuple[str, LintResult]:
    """
    Generate natural Tenglish or Telugu Unicode voiceover script with 6 beats:
    1. Loads prompt template with filled placeholders
    2. Calls Gemini at temperature 1.0, topP 0.95
    3. Lints the output
    4. If lint fails, makes ONE repair call at temperature 0.3
    5. Returns final script text and LintResult
    """
    keys = api_keys or get_api_keys(api_key)

    addr = address or os.getenv("TENGLISH_ADDRESS", "meeru")
    min_w = min_words or int(os.getenv("TENGLISH_MIN_WORDS", "130"))
    max_w = max_words or int(os.getenv("TENGLISH_MAX_WORDS", "150"))
    target_words = (min_w + max_w) // 2
    seconds = round(target_words / 2.4)

    raw_template = load_prompt_template(script_mode)
    prompt = raw_template.format(
        topic=topic,
        hook_style=hook_style,
        address=addr,
        min_words=min_w,
        max_words=max_w,
        seconds=seconds,
    )

    # 1. Primary generation call (temp 1.0, topP 0.95)
    first_pass_text = call_gemini_text(prompt, keys, temperature=1.0, top_p=0.95)
    lint_result = lint_tenglish_script(first_pass_text, min_w, max_w, addr, script_mode=script_mode)

    if lint_result.passed:
        return "\n\n".join(lint_result.paragraphs), lint_result

    # 2. Repair call (temp 0.3, topP 0.95)
    logger.info("Tenglish script lint failed with %d error(s); triggering ONE repair pass...", len(lint_result.errors))
    bullet_errors = "\n".join(f"- {err}" for err in lint_result.errors)
    repair_prompt = (
        f"Fix only these problems and keep everything else unchanged:\n"
        f"{bullet_errors}\n\n"
        f"ORIGINAL SCRIPT:\n{first_pass_text}\n\n"
        f"OUTPUT: only the six paragraphs, separated by one blank line. No titles, no word counts, no explanations."
    )

    try:
        repaired_text = call_gemini_text(repair_prompt, keys, temperature=0.3, top_p=0.95)
        repaired_lint = lint_tenglish_script(repaired_text, min_w, max_w, addr, script_mode=script_mode)
        if not repaired_lint.passed:
            logger.warning(
                "Tenglish script repair still has %d error(s): %s",
                len(repaired_lint.errors),
                repaired_lint.errors,
            )
        return "\n\n".join(repaired_lint.paragraphs), repaired_lint
    except Exception as exc:
        logger.warning("Tenglish repair call failed (%s); using first pass result.", exc)
        return "\n\n".join(lint_result.paragraphs), lint_result


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate and preview Tenglish scripts")
    parser.add_argument("--topic", required=True, help="Topic for the video")
    parser.add_argument("--hook-style", default="curiosity", help="Hook style (curiosity, contrarian, secret, story, fomo)")
    parser.add_argument("--address", default=None, help="Address term (meeru or nuvvu)")
    parser.add_argument("--min-words", type=int, default=None, help="Min words")
    parser.add_argument("--max-words", type=int, default=None, help="Max words")
    parser.add_argument("--print-only", action="store_true", help="Print script and lint report only")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    script, lint = generate_tenglish_script(
        topic=args.topic,
        hook_style=args.hook_style,
        address=args.address,
        min_words=args.min_words,
        max_words=args.max_words,
    )

    est_seconds = round(lint.word_count / 2.4, 1)

    print("=" * 80)
    print(f"TOPIC: {args.topic}")
    print("=" * 80)
    print(script)
    print("=" * 80)
    print("SCRIPT REPORT:")
    print(f"- Word count: {lint.word_count} words")
    print(f"- Estimated duration: {est_seconds}s (at 2.4 words/second)")
    print(f"- Paragraphs: {lint.paragraph_count} / 6")
    print(f"- Longest sentence: {lint.longest_sentence} words ('{lint.longest_sentence_text}')")
    print(f"- Lint status: {'PASSED' if lint.passed else 'FAILED'}")
    if lint.warnings:
        print("  Warnings:")
        for w in lint.warnings:
            print(f"    * {w}")
    if lint.errors:
        print("  Errors:")
        for e in lint.errors:
            print(f"    ! {e}")
    print("=" * 80)


if __name__ == "__main__":
    main()
