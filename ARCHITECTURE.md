# Architecture & Engineering Trade-Offs

This document captures the non-obvious invariants, external API quirks, and architectural trade-offs in `remotion-render-engine`. Read this before modifying the pipeline, Remotion scenes, dashboard, or workflows.

---

## 1. Remote Renderer Split (`USE_REMOTE_RENDERER`)
- **Primary repo (`Krishna-656/remotion-render-engine`):** Generates scripts, voiceover, captions, cheat sheets, and `generated/props.json`, then dispatches rendering.
- **Worker repo (`Krishna-656/remotion-render-worker`):** When `USE_REMOTE_RENDERER=true` (GitHub Repo Variable), [`remote_render.py`](my-video-pipeline/orchestrator/remote_render.py) packs **only** `generated/props.json`, `out/thumbnail.jpg`, `public/`, and `src/components/generated/` and triggers `repository_dispatch` (`render-video`) on `remotion-render-worker`.
- **Critical rule:** Any change to static Remotion source files (`GeneratedComp.tsx`, `types.ts`, `QuizScene.tsx`, `components/primitives/*`) **must also be synced** to `Krishna-656/remotion-render-worker`, otherwise the remote worker will ignore new `sceneType` values.
- When `USE_REMOTE_RENDERER=true`, `.github/workflows/render-video.yml` skips `setup-node` / `npm ci` on the primary runner (`ENABLE_DYNAMIC_SCENES` is `0`).

---

## 2. Gemini Multi-Model & Quota Strategy
- **Shared client:** All text generators (`generate_content.py`, `tenglish_script.py`, `dynamic_scenes.py`, `carousel_generator.py`, `cheat_sheet_generator.py`) route through [`gemini_client.py`](my-video-pipeline/orchestrator/gemini_client.py).
- **Model chain (`DEFAULT_GEMINI_TEXT_MODELS`):** `gemini-3.5-flash` → `gemini-3.8-flash` → `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-2.5-flash-lite`. (`gemini-3-flash` was removed because it returns `HTTP 404` on `v1beta`; Flash-Lite models carry 500 RPD vs 20 RPD on full Flash.)
- **Fast `503`/timeout rollover:** `5xx`/timeouts are model-wide overloads, not per-key limits. After `2` keys hit `5xx`/timeout on a model, `post_gemini_generate_content` immediately falls back to the next model instead of burning `5 × 8 = 40` retries (~40 minutes).
- **Lenient JSON & retry:** Lite models occasionally emit trailing commas or invalid JSON; `parse_json_lenient()` strips fences/trailing commas, and `generate_content.py` retries on remaining fallback models on `JSONDecodeError`.
- **Mocking contract:** Callers pass `post_fn=requests.post` from their own module namespace so unit tests patching `orchestrator.<module>.requests.post` continue to intercept calls.

---

## 3. Remotion Rendering, Primitives & QA Gate
- **Software rendering (`--gl swangle`):** Do **not** use `backdropFilter` or `filter: 'blur(...)'` in Remotion scenes or primitives (`src/components/primitives/`), as they severely slow down CPU software rendering.
- **No `0`-opacity black dips:** `VisualScene` in `GeneratedComp.tsx` floors entrance opacity at `Math.max(0.28, enter)` and `dynamic_scenes.py` requires Frame 0 visibility so dark-mode scenes don't trigger false blank-frame QA failures.
- **Hybrid QA (`qa_check.py`):**
  - Hard fail on sustained pitch-black sequences `>= 2.0s` (`blackdetect=d=2.0:pix_th=0.06`).
  - Short dark segments (`0.50s–2.0s`, `<= 3` occurrences, `< 15%` of duration) pass with a warning if midpoint & `+1.0s` recovery frames are rich (`>= 15 KB` JPEG).
  - Workflow `render-fallback` resets `generated/index.ts` to `STUB_INDEX_TS` (`DynamicSceneHost` falls back to built-in templates) and re-renders if QA fails while dynamic TSX scenes are active.
- **TypeScript check (`run_typecheck`):** Resolves `(project_dir / "node_modules/typescript/bin/tsc").resolve()` directly with `node` rather than `npx tsc` (which downloads a dummy `tsc` package if PATH resolution fails).
- **Anti-repetition:** `dynamic_scenes.py` records the last `15` visual metaphors in `data/recent_metaphors.json` and instructs Gemini not to repeat them.

---

## 4. Instagram Reels, Carousels & 60s Limit
- **60.0s Reels cap:** Meta rejects Reels `> 60.0s`. In `generate_content.py`, Shorts exceeding `58.0s` (e.g. slower `Pocket TTS` outputs) are fitted to `57.0s` via FFmpeg `atempo` **before** alignment so the closing `QuizScene` is never chopped off by `ensure_faststart` (`-t 59.9`).
- **GitHub Pages staging (`buildwithme-guides`):**
  - GitHub's Contents REST API (`PUT /contents`) rejects large base64 payloads with `HTTP 422`. [`instagram_uploader.py`](my-video-pipeline/orchestrator/instagram_uploader.py) uses a shallow `git clone --depth=1` + `git push` for files `> 20 MB` (or on `422`), up to `95 MB`.
- **Carousel rate-limit quirk (`code=4, subcode=2207051`):**
  - `upload_carousel` paces child container creation (`1.5s` delay) and pauses `2.5s` before `/media_publish`.
  - Meta occasionally commits a post live *and* returns `403 subcode=2207051`. `_verify_recent_publish()` checks `GET /{user_id}/media` for a matching caption within `180s` before failing the run.

---

## 5. Interactive Quiz Loop & Guides (`buildwithme-guides`)
- **Cheat sheets & quiz:** [`cheat_sheet_generator.py`](my-video-pipeline/orchestrator/cheat_sheet_generator.py) generates per-topic `docs/guides/<slug>.html` files (pushed to `Krishna-656/buildwithme-guides` by `sync_docs_to_guides.py`). Every guide renders an interactive `#quiz` card supporting both direct clicks and `?pick=A|B|C#quiz` query params.
- **Shorts closing beat:** On `video_mode == "short"`, `generate_content.py` converts `props_scenes[-1]` to `sceneType: "quiz"` within the existing duration budget and appends the `#quiz` URL to `youtubeMetadata.description`.
- **Instagram DM (`instagram_webhook.py`):** `ENABLE_DEVELOPER_DM` defaults to `false` (Meta Business Suite handles DMs natively). When enabled, `extract_quiz_pick()` detects `A`/`B`/`C` replies without false-matching `"a"` in prose and deep-links `?pick=<LETTER>#quiz`.

---

## 6. Dashboard & Keep-Alive (`dashboard/app.py`)
- **Cron keep-alive (`cron-job.org`):** Render's free tier spins down after 15 min of inactivity, and GitHub Actions `schedule` crons can be delayed/skipped. `cron-job.org` pings `/api/health` (2m) and `/api/cron/tick` (5m) using **`HEAD`** so Render's >64 KB cold-start HTML splash page never triggers `Failed (output too large)` and auto-disables the jobs.
- **Batch scheduling:** `BatchTopicCreate.topics` has no `max_length` cap; `index.html` unwraps FastAPI `422` validation arrays into readable strings (avoiding `[object Object]`).
