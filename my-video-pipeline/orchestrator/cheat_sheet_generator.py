"""Technical Cheat Sheet Generator for video topics.

Generates high-density, beautifully formatted technical cheat sheets in Markdown
and responsive printable HTML/PDF format.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests


def slugify(text: str) -> str:
    """Creates a URL-safe lowercase slug from a topic string."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-") or "topic-guide"


def extract_topic_keyword(topic: str) -> str:
    """Extracts a short uppercase single-word keyword for the comment CTA (e.g. 'KAFKA', 'DOCKER')."""
    words = re.findall(r"\b[A-Za-z]{3,12}\b", topic)
    stopwords = {
        "how", "why", "the", "and", "for", "with", "from", "what", "when", "where",
        "into", "your", "explained", "guide", "deep", "dive", "video", "short"
    }
    keywords = [w.upper() for w in words if w.lower() not in stopwords]
    return keywords[0] if keywords else "DOCS"


def build_fallback_cheat_sheet(topic: str) -> dict[str, Any]:
    """Generates a structured fallback cheat sheet when Gemini API is unavailable."""
    slug = slugify(topic)
    keyword = extract_topic_keyword(topic)
    return {
        "topic": topic,
        "slug": slug,
        "keyword": keyword,
        "title": f"{topic} — Quick Engineering Reference",
        "subtitle": "Core architecture, cheat sheet commands, best practices, and interview takeaway.",
        "summary": f"A rapid technical breakdown of {topic} covering architecture principles, critical edge cases, and production guidelines.",
        "key_concepts": [
            {
                "name": "System Architecture & Flow",
                "detail": f"Decoupled components in {topic} communicate through well-defined protocol contracts, optimizing throughput and fault tolerance."
            },
            {
                "name": "Scalability & State Management",
                "detail": "Horizontally partitioned state with idempotent retries prevents split-brain conditions and backpressure bottlenecks."
            },
            {
                "name": "Observability & Fault Domains",
                "detail": "Health probes, structured latency percentiles (p99), and distributed tracing ensure rapid root-cause isolation."
            }
        ],
        "code_cheatsheet": [
            {
                "language": "bash",
                "code": f"# Quick start / inspect command\ncurl -fsSL https://api.local/status | jq .",
                "explanation": "Query cluster or process health state with formatted JSON output."
            },
            {
                "language": "python",
                "code": "# Production retry pattern with exponential backoff\nimport time\n\nfor attempt in range(3):\n    try:\n        response = execute_task()\n        break\n    except Exception as err:\n        time.sleep(2 ** attempt)",
                "explanation": "Standard exponential backoff loop prevents cascading thundering herds."
            }
        ],
        "best_practices": [
            "Always implement timeout boundaries on all outbound remote calls.",
            "Enforce idempotency tokens on state mutation endpoints.",
            "Monitor p99 latency rather than averages to detect cold-start outliers.",
            "Use structured logging with unified correlation IDs across service boundaries."
        ],
        "interview_qa": [
            {
                "question": f"How do you resolve bottlenecks in {topic}?",
                "answer": "Isolate the slow stage (I/O, CPU, or locks) using tracing, introduce caching or message buffering, and scale worker replicas horizontally."
            }
        ],
        "quiz": {
            "question": f"In production {topic}, what breaks first under a 10x traffic spike?",
            "options": [
                "Unbounded retries & lock contention",
                "CPU clock throttling",
                "Static DNS TTL caching"
            ],
            "correct_index": 0,
            "explanation": "Unbounded retries and lock contention amplify load exponentially during spikes, whereas CPU throttling and DNS caching are secondary or easily bounded."
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def generate_cheat_sheet_content(
    topic: str,
    api_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Generates cheat sheet content using Gemini or fallback."""
    from orchestrator.generate_content import get_gemini_api_keys, mask_key

    keys = api_keys or get_gemini_api_keys()
    if not keys:
        return build_fallback_cheat_sheet(topic)

    prompt = f"""
Create a comprehensive, high-density technical cheat sheet for: "{topic}"

Return ONLY valid JSON matching this schema:
{{
  "title": "{topic} — Engineering Cheat Sheet",
  "subtitle": "Short punchy subtitle explaining the core value in under 12 words",
  "summary": "2-3 sentences explaining what it is and why it matters to software engineers",
  "key_concepts": [
    {{"name": "Concept Name", "detail": "Concise high-density technical explanation (20-30 words)"}},
    {{"name": "Concept Name 2", "detail": "Concise high-density technical explanation"}},
    {{"name": "Concept Name 3", "detail": "Concise high-density technical explanation"}}
  ],
  "code_cheatsheet": [
    {{"language": "bash", "code": "# Shell command or config syntax", "explanation": "What this command does"}},
    {{"language": "python", "code": "# Key pattern or code example", "explanation": "Why this pattern is used"}}
  ],
  "best_practices": [
    "Rule 1 for production systems",
    "Rule 2 for fault tolerance and scaling",
    "Rule 3 for observability or security",
    "Rule 4 for performance optimization"
  ],
  "interview_qa": [
    {{"question": "Top technical interview question on this topic?", "answer": "Clear, senior-engineer level answer in 2-3 sentences."}}
  ],
  "quiz": {{
    "question": "Short, high-stakes production scenario question on this topic (under 18 words)?",
    "options": ["Option A (short, under 8 words)", "Option B (short, under 8 words)", "Option C (short, under 8 words)"],
    "correct_index": 0,
    "explanation": "2-3 sentences explaining why the correct answer wins in production and why the other two fail."
  }}
}}
"""

    from .gemini_client import get_gemini_text_models, post_gemini_generate_content

    try:
        res, _ = post_gemini_generate_content(
            {"contents": [{"parts": [{"text": prompt}]}]},
            keys,
            models=get_gemini_text_models(preferred="gemini-3.1-flash-lite"),
            timeout=30,
            max_attempts_per_key=2,
            label="Cheat sheet",
            post_fn=requests.post,
        )
        data = res.json()
        text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        # Strip markdown fence if present
        clean_json = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
        clean_json = re.sub(r"\s*```$", "", clean_json.strip(), flags=re.MULTILINE)
        parsed = json.loads(clean_json)
        parsed["topic"] = topic
        parsed["slug"] = slugify(topic)
        parsed["keyword"] = extract_topic_keyword(topic)
        parsed["created_at"] = datetime.now(timezone.utc).isoformat()
        return parsed
    except Exception as err:
        print(f"Gemini cheat sheet gen failed: {err}")

    return build_fallback_cheat_sheet(topic)


def render_cheat_sheet_html(data: dict[str, Any], library_url: str = "library.html") -> str:
    """Renders a standalone, dark-themed, mobile-first printable HTML document."""
    title = data.get("title", data.get("topic", "Cheat Sheet"))
    subtitle = data.get("subtitle", "")
    summary = data.get("summary", "")
    key_concepts = data.get("key_concepts", [])
    code_items = data.get("code_cheatsheet", [])
    best_practices = data.get("best_practices", [])
    interview_qa = data.get("interview_qa", [])
    date_str = datetime.now(timezone.utc).strftime("%b %d, %Y")

    def esc(text: Any) -> str:
        s = str(text or "")
        return (
            s.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    concepts_html = "".join(
        f"""
        <div class="concept-card">
          <h4>{esc(c.get('name'))}</h4>
          <p>{esc(c.get('detail'))}</p>
        </div>
        """
        for c in key_concepts
    )

    code_html = "".join(
        f"""
        <div class="code-card">
          <div class="code-header">
            <span class="code-lang">{esc(ci.get('language', 'code')).upper()}</span>
            <span class="code-desc">{esc(ci.get('explanation', ''))}</span>
          </div>
          <pre><code>{esc(ci.get('code', ''))}</code></pre>
        </div>
        """
        for ci in code_items
    )

    practices_html = "".join(
        f"<li><strong>✓</strong> <span>{esc(p)}</span></li>"
        for p in best_practices
    )

    qa_html = "".join(
        f"""
        <div class="qa-card">
          <div class="qa-q"><strong>Q:</strong> {esc(qa.get('question'))}</div>
          <div class="qa-a"><strong>A:</strong> {esc(qa.get('answer'))}</div>
        </div>
        """
        for qa in interview_qa
    )

    quiz_data = data.get("quiz") if isinstance(data.get("quiz"), dict) else None
    quiz_html = ""
    if quiz_data and quiz_data.get("question") and isinstance(quiz_data.get("options"), list) and len(quiz_data["options"]) >= 2:
        options = [str(o) for o in quiz_data["options"][:3]]
        try:
            correct_idx = int(quiz_data.get("correct_index", 0))
        except (TypeError, ValueError):
            correct_idx = 0
        if not (0 <= correct_idx < len(options)):
            correct_idx = 0
        letters = ["A", "B", "C"]
        opts_html = "".join(
            f'<button type="button" class="quiz-option" data-idx="{i}" data-letter="{letters[i]}">'
            f'<span class="quiz-letter">{letters[i]}</span><span>{esc(opt)}</span></button>'
            for i, opt in enumerate(options)
        )
        explanation = esc(quiz_data.get("explanation", ""))
        quiz_html = f"""
    <section id="quiz" class="quiz-card" data-correct="{correct_idx}">
      <div class="quiz-header">
        <span class="quiz-badge">⚡ Quick Check — Test Yourself</span>
        <span class="quiz-status" id="quiz-status">Pick an option to reveal the answer</span>
      </div>
      <div class="quiz-question">{esc(quiz_data.get("question", ""))}</div>
      <div class="quiz-options">{opts_html}</div>
      <div class="quiz-explain" id="quiz-explain">
        <strong>Production Breakdown:</strong> {explanation}
      </div>
    </section>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title)}</title>
  <style>
    :root {{
      --bg: #090d16;
      --card-bg: #111827;
      --border: #1f2937;
      --accent: #6366f1;
      --accent-light: #818cf8;
      --text: #f3f4f6;
      --text-muted: #9ca3af;
      --code-bg: #030712;
      --success: #10b981;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.6;
      padding: 1.5rem;
      min-height: 100vh;
    }}
    .container {{
      max-width: 860px;
      margin: 0 auto;
    }}
    .top-bar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 2rem;
      padding-bottom: 1rem;
      border-bottom: 1px solid var(--border);
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 0.5rem;
      font-weight: 700;
      font-size: 0.95rem;
      color: var(--accent-light);
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }}
    .btn-print {{
      background: linear-gradient(135deg, #4f46e5, #7c3aed);
      color: #fff;
      border: none;
      padding: 0.55rem 1.1rem;
      border-radius: 0.5rem;
      font-weight: 600;
      font-size: 0.85rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      box-shadow: 0 4px 14px rgba(79, 70, 229, 0.4);
      transition: all 0.2s ease;
    }}
    .btn-print:hover {{
      transform: translateY(-1px);
      box-shadow: 0 6px 18px rgba(79, 70, 229, 0.6);
    }}
    header {{
      margin-bottom: 2rem;
    }}
    .badge {{
      display: inline-block;
      background: rgba(99, 102, 241, 0.15);
      border: 1px solid rgba(99, 102, 241, 0.3);
      color: var(--accent-light);
      padding: 0.2rem 0.6rem;
      border-radius: 9999px;
      font-size: 0.75rem;
      font-weight: 600;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      margin-bottom: 0.75rem;
    }}
    h1 {{
      font-size: 2rem;
      font-weight: 800;
      color: #ffffff;
      line-height: 1.25;
      margin-bottom: 0.5rem;
    }}
    .subtitle {{
      color: var(--text-muted);
      font-size: 1.05rem;
      margin-bottom: 1rem;
    }}
    .summary-box {{
      background: rgba(17, 24, 39, 0.8);
      border: 1px solid var(--border);
      border-left: 4px solid var(--accent);
      padding: 1rem 1.25rem;
      border-radius: 0.5rem;
      color: #e5e7eb;
      font-size: 0.95rem;
      margin-bottom: 2rem;
    }}
    h2 {{
      font-size: 1.25rem;
      color: #fff;
      margin: 2rem 0 1rem;
      display: flex;
      align-items: center;
      gap: 0.5rem;
      border-bottom: 1px solid var(--border);
      padding-bottom: 0.5rem;
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 1rem;
    }}
    .concept-card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 0.6rem;
      padding: 1rem;
    }}
    .concept-card h4 {{
      color: var(--accent-light);
      font-size: 0.95rem;
      margin-bottom: 0.35rem;
    }}
    .concept-card p {{
      color: var(--text-muted);
      font-size: 0.85rem;
      line-height: 1.5;
    }}
    .code-card {{
      background: var(--code-bg);
      border: 1px solid var(--border);
      border-radius: 0.6rem;
      overflow: hidden;
      margin-bottom: 1rem;
    }}
    .code-header {{
      background: rgba(31, 41, 55, 0.6);
      padding: 0.4rem 0.8rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.75rem;
      border-bottom: 1px solid var(--border);
    }}
    .code-lang {{
      color: var(--accent-light);
      font-weight: 700;
    }}
    .code-desc {{
      color: var(--text-muted);
    }}
    pre {{
      padding: 0.85rem;
      overflow-x: auto;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.82rem;
      color: #e2e8f0;
      line-height: 1.5;
    }}
    ul.practices-list {{
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 0.6rem;
    }}
    ul.practices-list li {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      padding: 0.75rem 1rem;
      border-radius: 0.5rem;
      display: flex;
      align-items: flex-start;
      gap: 0.75rem;
      font-size: 0.9rem;
      color: #e5e7eb;
    }}
    ul.practices-list li strong {{
      color: var(--success);
      font-size: 1rem;
    }}
    .qa-card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 0.6rem;
      padding: 1rem 1.25rem;
      margin-bottom: 1rem;
    }}
    .qa-q {{
      color: #fff;
      font-weight: 600;
      font-size: 0.95rem;
      margin-bottom: 0.4rem;
    }}
    .qa-a {{
      color: var(--text-muted);
      font-size: 0.9rem;
      line-height: 1.5;
    }}
    .quiz-card {{
      background: linear-gradient(145deg, rgba(99, 102, 241, 0.12), rgba(17, 24, 39, 0.95));
      border: 1px solid rgba(99, 102, 241, 0.35);
      border-radius: 0.85rem;
      padding: 1.35rem 1.5rem;
      margin: 1.75rem 0 2rem;
    }}
    .quiz-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.5rem;
      margin-bottom: 0.85rem;
    }}
    .quiz-badge {{
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent-light);
    }}
    .quiz-status {{
      font-size: 0.8rem;
      color: var(--text-muted);
      font-weight: 600;
    }}
    .quiz-question {{
      font-size: 1.08rem;
      font-weight: 700;
      color: #fff;
      margin-bottom: 1rem;
    }}
    .quiz-options {{
      display: grid;
      gap: 0.65rem;
    }}
    .quiz-option {{
      display: flex;
      align-items: center;
      gap: 0.75rem;
      width: 100%;
      text-align: left;
      background: rgba(15, 23, 42, 0.85);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 0.75rem 1rem;
      border-radius: 0.6rem;
      font-size: 0.92rem;
      cursor: pointer;
      transition: border-color 0.15s, background 0.15s, transform 0.1s;
    }}
    .quiz-option:hover {{
      border-color: var(--accent-light);
      transform: translateY(-1px);
    }}
    .quiz-letter {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 1.65rem;
      height: 1.65rem;
      border-radius: 0.4rem;
      background: rgba(99, 102, 241, 0.2);
      color: var(--accent-light);
      font-weight: 700;
      flex-shrink: 0;
    }}
    .quiz-option.is-correct {{
      background: rgba(16, 185, 129, 0.16);
      border-color: #10b981;
      color: #ecfdf5;
    }}
    .quiz-option.is-correct .quiz-letter {{
      background: #10b981;
      color: #03261b;
    }}
    .quiz-option.is-wrong {{
      background: rgba(239, 68, 68, 0.14);
      border-color: #ef4444;
      color: #fef2f2;
    }}
    .quiz-option.is-wrong .quiz-letter {{
      background: #ef4444;
      color: #fff;
    }}
    .quiz-explain {{
      display: none;
      margin-top: 1rem;
      padding: 0.9rem 1rem;
      background: rgba(16, 185, 129, 0.08);
      border-left: 3px solid #10b981;
      border-radius: 0.4rem;
      font-size: 0.9rem;
      color: #d1d5db;
    }}
    .quiz-explain.is-visible {{
      display: block;
    }}
    footer {{
      margin-top: 3rem;
      padding-top: 1.5rem;
      border-top: 1px solid var(--border);
      text-align: center;
      font-size: 0.8rem;
      color: var(--text-muted);
    }}

    /* Print / PDF Styling */
    @media print {{
      body {{
        background: #ffffff !important;
        color: #111827 !important;
        padding: 0 !important;
        font-size: 10pt;
      }}
      .top-bar, .btn-print {{
        display: none !important;
      }}
      .badge {{
        border: 1px solid #4f46e5;
        color: #4f46e5;
      }}
      h1 {{
        color: #111827 !important;
        font-size: 1.6rem;
      }}
      .subtitle {{
        color: #4b5563 !important;
      }}
      .summary-box {{
        background: #f9fafb !important;
        border: 1px solid #e5e7eb !important;
        border-left: 4px solid #4f46e5 !important;
        color: #111827 !important;
      }}
      h2 {{
        color: #111827 !important;
        border-color: #e5e7eb !important;
      }}
      .concept-card, .qa-card, ul.practices-list li {{
        background: #f9fafb !important;
        border-color: #e5e7eb !important;
        color: #111827 !important;
        page-break-inside: avoid;
      }}
      .concept-card h4 {{
        color: #4338ca !important;
      }}
      .code-card {{
        background: #111827 !important;
        color: #f9fafb !important;
        page-break-inside: avoid;
      }}
      pre {{
        color: #f9fafb !important;
      }}
      footer {{
        border-color: #e5e7eb !important;
        color: #6b7280 !important;
      }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="top-bar">
      <div class="brand">
        <span>⚡</span>
        <a href="{library_url}" style="color: inherit; text-decoration: none;">Build With Me • Guide</a>
      </div>
      <div style="display: flex; gap: 0.6rem; align-items: center;">
        <a href="{library_url}" style="color: #94a3b8; text-decoration: none; font-size: 0.82rem; font-weight: 600; padding: 0.5rem 0.75rem; border: 1px solid var(--border); border-radius: 0.5rem; display: inline-flex; align-items: center; gap: 0.3rem;">
          <span>📚</span>
          <span>All Guides</span>
        </a>
        <button class="btn-print" onclick="window.print()">
          <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
          </svg>
          <span>Save as PDF / Print</span>
        </button>
      </div>
    </div>

    <header>
      <div class="badge">Technical Reference Cheat Sheet</div>
      <h1>{esc(title)}</h1>
      <p class="subtitle">{esc(subtitle)}</p>
      <div class="summary-box">
        {esc(summary)}
      </div>
    </header>

    {quiz_html}

    <h2>🏗️ Core Architecture & Flow</h2>
    <div class="grid-2">
      {concepts_html}
    </div>

    <h2>💻 Cheat Sheet & Key Commands</h2>
    {code_html}

    <h2>🛡️ Production Best Practices</h2>
    <ul class="practices-list">
      {practices_html}
    </ul>

    <h2>🎯 Interview Takeaway</h2>
    {qa_html}

    <footer>
      Generated for engineering teams • {date_str} • Save or print for offline reference
    </footer>
  </div>
  <script>
    (function() {{
      var card = document.getElementById('quiz');
      if (!card) return;
      var correctIdx = parseInt(card.getAttribute('data-correct') || '0', 10);
      var buttons = card.querySelectorAll('.quiz-option');
      var statusEl = document.getElementById('quiz-status');
      var explainEl = document.getElementById('quiz-explain');
      function reveal(pickedIdx) {{
        buttons.forEach(function(btn) {{
          var idx = parseInt(btn.getAttribute('data-idx') || '-1', 10);
          btn.classList.remove('is-correct', 'is-wrong');
          if (idx === correctIdx) {{
            btn.classList.add('is-correct');
          }} else if (idx === pickedIdx) {{
            btn.classList.add('is-wrong');
          }}
        }});
        if (statusEl) {{
          statusEl.textContent = pickedIdx === correctIdx ? '✅ Nailed it!' : '❌ Not quite — check the breakdown below';
          statusEl.style.color = pickedIdx === correctIdx ? '#10b981' : '#f87171';
        }}
        if (explainEl) explainEl.classList.add('is-visible');
      }}
      buttons.forEach(function(btn) {{
        btn.addEventListener('click', function() {{
          reveal(parseInt(btn.getAttribute('data-idx') || '0', 10));
        }});
      }});
      var params = new URLSearchParams(window.location.search);
      var pick = (params.get('pick') || '').trim().toUpperCase();
      var map = {{'A': 0, 'B': 1, 'C': 2}};
      if (pick in map && map[pick] < buttons.length) {{
        reveal(map[pick]);
      }}
    }})();
  </script>
</body>
</html>
"""


def build_github_pages_library(project_root: Path) -> Path:
    """Builds docs/library.html listing all cheat sheets for GitHub Pages."""
    docs_dir = project_root / "docs"
    guides_dir = docs_dir / "guides"
    docs_dir.mkdir(parents=True, exist_ok=True)
    guides_dir.mkdir(parents=True, exist_ok=True)

    sheets_dir = project_root / "data" / "cheat_sheets"
    json_files = []
    if sheets_dir.is_dir():
        json_files = sorted(sheets_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)

    cards_html = ""
    for f in json_files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            slug = d.get("slug", f.stem)
            title = d.get("title") or d.get("topic", slug)
            keyword = d.get("keyword", "DOCS")
            cards_html += f"""
        <div class="sheet-card">
          <div class="sheet-meta">
            <span class="badge">💬 Keyword: <strong>{keyword}</strong></span>
          </div>
          <h2>{title}</h2>
          <div class="actions">
            <a class="btn" href="guides/{slug}.html">📄 Open Cheat Sheet</a>
          </div>
        </div>
            """
        except Exception:
            continue

    if not cards_html:
        cards_html = "<p style='color: #94a3b8;'>No cheat sheets published yet.</p>"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Architecture Guides &amp; Cheat Sheets - Build With Me</title>
  <style>
    :root {{
      --bg: #090d16;
      --card-bg: #111827;
      --border: #1f2937;
      --accent: #6366f1;
      --text: #f3f4f6;
      --text-muted: #9ca3af;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 2rem 1rem;
      min-height: 100vh;
    }}
    .container {{
      max-width: 860px;
      margin: 0 auto;
    }}
    header {{
      margin-bottom: 2.5rem;
      text-align: center;
    }}
    h1 {{
      font-size: 2.2rem;
      font-weight: 800;
      background: linear-gradient(135deg, #818cf8, #c084fc);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      margin-bottom: 0.5rem;
    }}
    p.subtitle {{
      color: var(--text-muted);
      font-size: 1.05rem;
    }}
    .nav-link {{
      display: inline-block;
      margin-top: 1rem;
      color: #818cf8;
      text-decoration: none;
      font-weight: 600;
      font-size: 0.9rem;
    }}
    .grid {{
      display: grid;
      grid-template-columns: 1fr;
      gap: 1.25rem;
    }}
    .sheet-card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.5rem;
      transition: transform 0.15s ease, border-color 0.15s ease;
    }}
    .sheet-card:hover {{
      transform: translateY(-2px);
      border-color: var(--accent);
    }}
    .sheet-card h2 {{
      font-size: 1.25rem;
      margin: 0.75rem 0 1rem;
      color: #fff;
    }}
    .badge {{
      background: rgba(99, 102, 241, 0.15);
      color: #a5b4fc;
      padding: 0.25rem 0.6rem;
      border-radius: 6px;
      font-size: 0.75rem;
      font-weight: 600;
      border: 1px solid rgba(99, 102, 241, 0.3);
    }}
    .actions {{
      display: flex;
      gap: 0.75rem;
    }}
    .btn {{
      display: inline-block;
      text-decoration: none;
      padding: 0.55rem 1.1rem;
      border-radius: 6px;
      font-weight: 600;
      font-size: 0.85rem;
      background: linear-gradient(135deg, #4f46e5, #7c3aed);
      color: #fff;
      transition: all 0.2s ease;
    }}
    .btn:hover {{
      opacity: 0.95;
      transform: translateY(-1px);
    }}
  </style>
</head>
<body>
<div class="container">
  <header>
    <h1>⚡ Build With Me • Architecture Library</h1>
    <p class="subtitle">Free printable cheat sheets, distributed systems patterns, and engineering breakdowns.</p>
    <a href="index.html" class="nav-link">🔥 Open Latest Cheat Sheet →</a>
  </header>
  <div class="grid">
    {cards_html}
  </div>
</div>
</body>
</html>"""
    lib_path = docs_dir / "library.html"
    lib_path.write_text(html, encoding="utf-8")
    return lib_path


def save_cheat_sheet(data: dict[str, Any], base_dir: Path | None = None) -> Path:
    """Saves cheat sheet json and html to data/cheat_sheets and docs/ for GitHub Pages."""
    project_root = base_dir or Path(__file__).resolve().parent.parent.parent
    target_dir = project_root / "data" / "cheat_sheets"
    target_dir.mkdir(parents=True, exist_ok=True)

    slug = data.get("slug", slugify(data.get("topic", "cheat-sheet")))
    json_path = target_dir / f"{slug}.json"
    html_path = target_dir / f"{slug}.html"

    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    root_html_content = render_cheat_sheet_html(data, library_url="library.html")
    guide_html_content = render_cheat_sheet_html(data, library_url="../library.html")
    html_path.write_text(root_html_content, encoding="utf-8")

    # Sync to docs/ for GitHub Pages
    docs_dir = project_root / "docs"
    guides_dir = docs_dir / "guides"
    docs_dir.mkdir(parents=True, exist_ok=True)
    guides_dir.mkdir(parents=True, exist_ok=True)

    # Place .nojekyll in docs/
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    # Save individual guide
    (guides_dir / f"{slug}.html").write_text(guide_html_content, encoding="utf-8")
    (guides_dir / f"{slug}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    # Set as default latest index.html and cheat-sheet.html
    (docs_dir / "index.html").write_text(root_html_content, encoding="utf-8")
    (docs_dir / "cheat-sheet.html").write_text(root_html_content, encoding="utf-8")

    # Re-build docs/library.html
    build_github_pages_library(project_root)

    return html_path
