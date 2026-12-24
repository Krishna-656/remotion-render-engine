"""Generate, typecheck, and wire script-specific 2D+3D Remotion TSX scenes."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import requests

GEMINI_DYNAMIC_SCENE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-3.5-flash:generateContent"
)
MAX_DYNAMIC_SCENES_DEFAULT = 3
GEMINI_DYNAMIC_TIMEOUT = (10, 60)

STUB_INDEX_TS = """import type React from 'react';
import type {SceneComponentProps} from '../types';

export type DynamicSceneComponent = React.FC<SceneComponentProps>;

export const DYNAMIC_SCENES: Record<string, DynamicSceneComponent> = {};
"""

FORBIDDEN_CODE_PATTERNS = (
    r"\beval\s*\(",
    r"\bFunction\s*\(",
    r"dangerouslySetInnerHTML",
    r"\bfetch\s*\(",
    r"\brequire\s*\(",
    r"\bprocess\.env\b",
    r"\bchild_process\b",
    r"\bstaticFile\s*\(",
    r"<Audio\b",
    r"<video\b",
    r"<img\b",
)

ALLOWED_IMPORT_SOURCES = {"react", "remotion", "../types", "../primitives"}
MAX_RECENT_METAPHORS = 15


def _ledger_path(project_dir: Path) -> Path:
    return project_dir.parent.parent / "data" / "recent_metaphors.json"


def _load_recent_metaphors(project_dir: Path) -> list[str]:
    path = _ledger_path(project_dir)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data[-MAX_RECENT_METAPHORS:]]
    except Exception:
        pass
    return []


def _record_metaphors(project_dir: Path, topic: str, metaphors: list[str]) -> None:
    if not metaphors:
        return
    path = _ledger_path(project_dir)
    try:
        existing = _load_recent_metaphors(project_dir)
        combined = existing + [f"{topic[:40]}: {m}" for m in metaphors if m]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(combined[-MAX_RECENT_METAPHORS:], indent=2), encoding="utf-8")
    except Exception:
        pass


def is_dynamic_scenes_enabled() -> bool:
    """Return True unless DYNAMIC_REMOTION_SCENES is explicitly disabled."""
    raw = os.getenv("DYNAMIC_REMOTION_SCENES", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def generated_dir(project_dir: Path) -> Path:
    return project_dir / "src" / "components" / "generated"


def reset_generated_scenes(project_dir: Path) -> None:
    """Remove generated Scene_*.tsx files and restore the clean empty index.ts stub."""
    gen_dir = generated_dir(project_dir)
    gen_dir.mkdir(parents=True, exist_ok=True)
    for tsx_file in gen_dir.glob("Scene_*.tsx"):
        try:
            tsx_file.unlink()
        except OSError:
            pass
    (gen_dir / "index.ts").write_text(STUB_INDEX_TS, encoding="utf-8")


def select_dynamic_scene_indices(
    scenes: list[dict[str, Any]],
    max_scenes: int = MAX_DYNAMIC_SCENES_DEFAULT,
) -> list[int]:
    """Pick up to max_scenes non-hook scenes, prioritizing repeating hardcoded 3D/tech templates."""
    if max_scenes <= 0 or len(scenes) <= 1:
        return []

    repeating_types = {"3d-hologram", "isometric-circuit", "neural-synapse", "code-terminal"}
    secondary_types = {"diagram", "visual", "comparison"}

    chosen: list[int] = []
    for idx, scene in enumerate(scenes):
        if idx == 0:
            continue
        if scene.get("sceneType") in repeating_types:
            chosen.append(idx)
            if len(chosen) >= max_scenes:
                return chosen

    # Keep at least some B-roll/visual scenes untouched for pacing variety
    for idx, scene in enumerate(scenes):
        if idx == 0 or idx in chosen:
            continue
        if scene.get("sceneType") in secondary_types:
            # Space them out so consecutive scenes alternate between B-roll/cards and custom motion
            if (idx - 1) in chosen and len(scenes) > 4:
                continue
            chosen.append(idx)
            if len(chosen) >= max_scenes:
                return chosen

    return chosen


def sanitize_tsx_code(raw_code: str, component_id: str) -> str | None:
    """Validate and clean LLM-generated TSX so only safe Remotion/React code is written."""
    if not isinstance(raw_code, str):
        return None
    code = raw_code.strip()
    if code.startswith("```"):
        code = re.sub(r"^```(?:tsx?|typescript|javascript)?\s*", "", code)
        code = re.sub(r"\s*```$", "", code).strip()

    if not code or len(code) > 25_000:
        return None
    if f"export const {component_id}" not in code:
        return None

    for pattern in FORBIDDEN_CODE_PATTERNS:
        if re.search(pattern, code):
            return None

    import_matches = re.findall(r"""from\s+['"]([^'"]+)['"]""", code)
    if any(src not in ALLOWED_IMPORT_SOURCES for src in import_matches):
        return None

    return code + "\n"


def _build_prompt(
    topic: str,
    visual_style: str,
    candidates: list[tuple[int, str, dict[str, Any]]],
    recent_metaphors: list[str] | None = None,
) -> str:
    scene_specs = []
    for idx, comp_id, scene in candidates:
        scene_specs.append(
            {
                "componentId": comp_id,
                "sceneIndex": idx,
                "title": scene.get("title", ""),
                "narration": scene.get("narration", ""),
                "labels": scene.get("labels", []),
                "keywords": scene.get("keywords", []),
                "visualCue": scene.get("visualCue", ""),
            }
        )

    avoid_block = ""
    if recent_metaphors:
        avoid_block = (
            "\nRECENT METAPHORS TO AVOID REPEATING:\n"
            + "\n".join(f"- {m}" for m in recent_metaphors[-10:])
            + "\nUse fresh, distinct visual metaphors.\n"
        )

    return f"""You are a senior Remotion motion-graphics designer creating bespoke 2D + CSS 3D animated React scenes for a tech explainer video.

TOPIC: {topic}
VISUAL STYLE: {visual_style}
{avoid_block}
SCENES TO GENERATE:
{json.dumps(scene_specs, ensure_ascii=False, indent=2)}

Return ONLY valid JSON with this exact shape:
{{
  "scenes": [
    {{
      "componentId": "Scene_2",
      "metaphor": "short 3-6 word summary of visual metaphor",
      "code": "...full TSX file content..."
    }}
  ]
}}

STRICT RULES FOR EVERY TSX FILE:
1. Allowed imports ONLY:
   - `import React from 'react';`
   - `import {{AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig}} from 'remotion';`
   - `import type {{SceneComponentProps}} from '../types';`
   - Optional reusable motion primitives from `'../primitives'`:
     `import {{FlowPipe, LiveMetricBar, TimelineSequence, NodeGraph}} from '../primitives';`
     Signatures:
     - `<FlowPipe x1={{number}} y1={{number}} x2={{number}} y2={{number}} color={{string}} packets={{number}} curved={{boolean}} />` (inside `<svg>`)
     - `<LiveMetricBar label={{string}} value={{number}} maxValue={{number}} unit={{string}} color={{string}} delayFrames={{number}} />`
     - `<TimelineSequence steps={{Array<{{title: string; detail?: string; badge?: string}}>}} accentColor={{string}} durationInFrames={{durationInFrames}} />`
     - `<NodeGraph nodes={{Array<{{id: string; label: string}}>}} accentColor={{string}} secondaryColor={{string}} />`
   NO other imports (no lucide-react, no external libs, no staticFile, no Audio).
2. Export signature MUST be exact:
   `export const <componentId>: React.FC<SceneComponentProps> = ({{palette, panelColor, surfaceColor, cardRadius, portrait, durationInFrames, keywords}}) => {{ ... }};`
   Use `palette[0]`, `palette[1]`, `palette[2]`, `palette[3]` (with fallbacks like `palette[0] ?? '#38bdf8'`), `panelColor`, `surfaceColor`, `cardRadius`, and `portrait`.
3. VISUAL DESIGN (High-retention 2D + CSS 3D motion graphics):
   - Build a UNIQUE visual metaphor tailored specifically to that scene's narration (never generic rotating chips unless the scene is about chips).
   - Combine crisp animated 2D SVGs (moving data packets, animated Bezier paths, glowing nodes, live waveform/progress bars, custom vector icons, UI mockups) WITH CSS 3D depth (`perspective: 1100`, `transformStyle: 'preserve-3d'`, subtle `rotateX(...) rotateY(...)`, floating layered badges, glow shadows).
   - Use `spring({{frame, fps, config: {{damping: 14, stiffness: 130}}}})` for snappy dopamine entrances and `Math.sin(frame / 14)` for smooth continuous motion.
   - Safe zones: Keep all main graphics and labels comfortably inside the middle band (`paddingTop: portrait ? 200 : 90`, `paddingBottom: portrait ? 420 : 190`, `paddingLeft: portrait ? 56 : 100`, `paddingRight: portrait ? 56 : 100`) so nothing overlaps bottom subtitles.
   - Frame 0 visibility: Always render the scene backdrop/container cards/subtle grid/glow at `opacity: 1` from `frame === 0` (never fade the entire root `<AbsoluteFill>` from `opacity: 0` or delay all elements past frame 6, so QA never sees a black screen).
   - Performance: Do NOT use `backdropFilter` or `filter: 'blur(...)'` (use solid/semi-transparent backgrounds and soft `radial-gradient` instead so software rendering stays fast).
4. TYPESCRIPT & REMOTION SAFETY:
   - Strict TypeScript: type all helper parameters and array callbacks explicitly (no implicit `any`).
   - React CSS `style={{...}}` MUST use valid React `CSSProperties` keys: use `justifyContent` (NEVER `justify`), `alignItems` (NEVER `align`), `flexDirection`, `backgroundColor`.
   - `keywords` is optional (`string[] | undefined`) — ALWAYS guard it as `const safeKeywords = keywords ?? [];` before accessing `.length`, `[0]`, or `.map(...)`.
   - Every `interpolate(frame, [a, b], [x, y], {{extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}})` MUST have strictly increasing `inputRange` (`a < b`). Never use `[0, Math.max(0, ...)]` where two values could be equal! Use `Math.max(1, durationInFrames - 1)`.
   - Never use `eval`, `fetch`, `require`, `dangerouslySetInnerHTML`, `<img>`, `<video>`, or `<Audio>`.
"""


def run_typecheck(project_dir: Path) -> tuple[bool, str]:
    """Run TypeScript typecheck in the Remotion project directory."""
    # Resolve absolute path to local tsc binary: cwd=project_dir would double relative paths,
    # and `npx tsc` falls back to a dummy npm placeholder package when PATH lacks .bin/tsc.
    tsc_js = (project_dir / "node_modules" / "typescript" / "bin" / "tsc").resolve()
    node = shutil.which("node")
    if tsc_js.is_file() and node:
        cmd = [node, str(tsc_js), "--noEmit"]
        use_shell = False
    else:
        npm = shutil.which("npm")
        if npm:
            cmd = [npm, "run", "build"]
            use_shell = os.name == "nt"
        else:
            npx = shutil.which("npx")
            if not npx:
                return False, "node/npm/npx executable not found"
            cmd = [npx, "--no-install", "tsc", "--noEmit"]
            use_shell = os.name == "nt"
    try:
        res = subprocess.run(
            cmd,
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=60,
            shell=use_shell,
        )
        output = (res.stdout + "\n" + res.stderr).strip()
        return res.returncode == 0, output
    except Exception as exc:
        return False, str(exc)


def _write_generated_files(
    project_dir: Path,
    valid_components: list[tuple[int, str, str]],
) -> None:
    gen_dir = generated_dir(project_dir)
    gen_dir.mkdir(parents=True, exist_ok=True)
    imports = []
    entries = []
    for _, comp_id, code in valid_components:
        (gen_dir / f"{comp_id}.tsx").write_text(code, encoding="utf-8")
        imports.append(f"import {{{comp_id}}} from './{comp_id}';")
        entries.append(f"  {comp_id},")

    index_content = (
        "import type React from 'react';\n"
        "import type {SceneComponentProps} from '../types';\n"
        + "\n".join(imports)
        + "\n\nexport type DynamicSceneComponent = React.FC<SceneComponentProps>;\n\n"
        + "export const DYNAMIC_SCENES: Record<string, DynamicSceneComponent> = {\n"
        + "\n".join(entries)
        + "\n};\n"
    )
    (gen_dir / "index.ts").write_text(index_content, encoding="utf-8")


def _call_gemini_scenes(prompt: str, api_keys: list[str], temperature: float = 0.85) -> dict[str, Any] | None:
    from .gemini_client import post_gemini_generate_content

    try:
        resp, used_model = post_gemini_generate_content(
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": temperature,
                },
            },
            api_keys,
            timeout=GEMINI_DYNAMIC_TIMEOUT,
            max_attempts_per_key=2,
            label="Dynamic scene",
            post_fn=requests.post,
        )
        raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw_text, strict=False)
        if isinstance(parsed, dict):
            print(f"Dynamic scenes generated using model: {used_model}")
            return parsed
    except Exception as exc:
        print(f"Notice: Dynamic scene Gemini call failed ({exc}); using standard scenes.")
    return None


def _extract_valid_components(
    payload: dict[str, Any] | None,
    candidates: list[tuple[int, str, dict[str, Any]]],
) -> list[tuple[int, str, str]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("scenes"), list):
        return []
    code_by_id: dict[str, str] = {}
    for item in payload["scenes"]:
        if isinstance(item, dict):
            cid = item.get("componentId")
            raw_code = item.get("code")
            if isinstance(cid, str) and isinstance(raw_code, str):
                cleaned = sanitize_tsx_code(raw_code, cid)
                if cleaned:
                    code_by_id[cid] = cleaned
    return [
        (idx, comp_id, code_by_id[comp_id])
        for idx, comp_id, _ in candidates
        if comp_id in code_by_id
    ]


def apply_dynamic_scenes(
    scenes: list[dict[str, Any]],
    *,
    topic: str,
    visual_style: str,
    project_dir: Path,
    api_keys: list[str],
    max_scenes: int = MAX_DYNAMIC_SCENES_DEFAULT,
) -> list[int]:
    """Generate script-specific Remotion TSX scenes, typecheck them, or fall back cleanly."""
    reset_generated_scenes(project_dir)

    if not is_dynamic_scenes_enabled() or not api_keys:
        return []

    indices = select_dynamic_scene_indices(scenes, max_scenes=max_scenes)
    if not indices:
        return []

    candidates = [(idx, f"Scene_{idx}", scenes[idx]) for idx in indices]
    recent_metaphors = _load_recent_metaphors(project_dir)
    prompt = _build_prompt(topic, visual_style, candidates, recent_metaphors=recent_metaphors)
    payload = _call_gemini_scenes(prompt, api_keys, temperature=0.85)

    valid_components = _extract_valid_components(payload, candidates)
    if not valid_components:
        print("Notice: No generated TSX scenes passed sanitization; keeping standard scenes.")
        return []

    _write_generated_files(project_dir, valid_components)
    ok, tsc_output = run_typecheck(project_dir)
    if not ok:
        print(f"Notice: Generated TSX failed `tsc --noEmit`; attempting 1 repair pass...\n{tsc_output[:400]}")
        repair_prompt = (
            "Fix ONLY the TypeScript errors reported by `tsc --noEmit` in these Remotion TSX files. "
            "Keep all animations and visuals intact. Return ONLY JSON {\"scenes\": [{\"componentId\": ..., \"code\": ...}]}.\n\n"
            f"TSC ERRORS:\n{tsc_output[:1500]}\n\n"
            f"CURRENT FILES:\n{json.dumps([{'componentId': cid, 'code': code} for _, cid, code in valid_components])}"
        )
        repaired_payload = _call_gemini_scenes(repair_prompt, api_keys, temperature=0.2)
        repaired_components = _extract_valid_components(repaired_payload, candidates)
        if repaired_components:
            _write_generated_files(project_dir, repaired_components)
            ok, tsc_output = run_typecheck(project_dir)
            if ok:
                valid_components = repaired_components

    if not ok:
        print(
            f"Notice: Generated TSX failed `tsc --noEmit` after repair; falling back to standard scenes.\n"
            f"{tsc_output[:500]}"
        )
        reset_generated_scenes(project_dir)
        return []

    upgraded: list[int] = []
    for idx, comp_id, _ in valid_components:
        orig_type = scenes[idx].get("sceneType", "diagram")
        orig_data = scenes[idx].get("visualData", {})
        scenes[idx]["sceneType"] = "dynamic"
        scenes[idx]["visualData"] = {
            "componentId": comp_id,
            "title": scenes[idx].get("title", ""),
            "fallbackType": orig_type if orig_type in {"diagram", "stat", "comparison", "visual"} else "diagram",
            "fallbackData": orig_data if isinstance(orig_data, dict) else {},
        }
        upgraded.append(idx)

    metaphors = [
        str(item.get("metaphor") or "").strip()
        for item in (payload or {}).get("scenes", [])
        if isinstance(item, dict) and str(item.get("metaphor") or "").strip()
    ]
    _record_metaphors(project_dir, topic, metaphors)
    print(f"Dynamic Remotion scenes compiled cleanly (`tsc` OK): {[f'Scene_{i}' for i in upgraded]}")
    return upgraded
