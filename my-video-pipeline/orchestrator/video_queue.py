import json
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any

import requests


QUEUE_MARKER = "<!-- video-queue-item:v1 -->"
STATUS_START = "<!-- video-queue-status:start -->"
STATUS_END = "<!-- video-queue-status:end -->"
STATUS_FIELDS = (
    "Automation status",
    "Render",
    "YouTube",
    "Instagram",
    "Last successful render run",
    "Latest error",
)
GITHUB_API_URL = "https://api.github.com"
ALLOWED_AUTHOR_ASSOCIATIONS = {"OWNER", "COLLABORATOR", "MEMBER"}


class GitHubIssues:
    def __init__(self, token: str, repository: str) -> None:
        if not token:
            raise ValueError("GITHUB_TOKEN is required")
        if not re.fullmatch(r"[^/]+/[^/]+", repository):
            raise ValueError("GITHUB_REPOSITORY must be in owner/repository format")
        self.repository = repository
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.session.request(
            method,
            f"{GITHUB_API_URL}/repos/{self.repository}/{path}",
            timeout=30,
            **kwargs,
        )
        if not response.ok:
            detail = response.text[:500].replace("\n", " ")
            raise RuntimeError(
                f"GitHub issue API request failed with HTTP {response.status_code}: {detail}"
            )
        if response.status_code == 204:
            return None
        return response.json()

    def get_issue(self, issue_number: int) -> dict[str, Any]:
        return self.request("GET", f"issues/{issue_number}")

    def update_issue(self, issue_number: int, body: str) -> None:
        self.request("PATCH", f"issues/{issue_number}", json={"body": body})

    def add_comment(self, issue_number: int, body: str) -> None:
        self.request("POST", f"issues/{issue_number}/comments", json={"body": body})

    def list_open_issues(self) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        page = 1
        while True:
            page_items = self.request(
                "GET",
                "issues",
                params={"state": "open", "per_page": 100, "page": page},
            )
            if not isinstance(page_items, list):
                raise RuntimeError("GitHub returned an invalid issue list")
            issues.extend(
                item
                for item in page_items
                if isinstance(item, dict) and "pull_request" not in item
            )
            if len(page_items) < 100:
                return issues
            page += 1


def parse_status_block(body: str) -> dict[str, str]:
    block = _status_block(body)
    values: dict[str, str] = {}
    for field in STATUS_FIELDS:
        match = re.search(
            rf"(?m)^### {re.escape(field)}\s*\n([^\n]*)",
            block,
        )
        values[field] = match.group(1).strip() if match else ""
    render_run = values["Last successful render run"]
    values["Last successful render run"] = (
        render_run if render_run.isdigit() else ""
    )
    return values


def _status_block(body: str) -> str:
    match = re.search(
        rf"{re.escape(STATUS_START)}(.*?){re.escape(STATUS_END)}",
        body,
        re.DOTALL,
    )
    return match.group(1) if match else ""


def _replace_status_block(body: str, status_block: str) -> str:
    replacement = f"{STATUS_START}\n{status_block.strip()}\n{STATUS_END}"
    pattern = rf"{re.escape(STATUS_START)}.*?{re.escape(STATUS_END)}"
    if re.search(pattern, body, re.DOTALL):
        return re.sub(pattern, lambda _: replacement, body, count=1, flags=re.DOTALL)
    separator = "\n\n" if body.strip() else ""
    return f"{body.rstrip()}{separator}{replacement}\n"


def _field_value(body: str, name: str) -> str:
    source = body.split(STATUS_START, 1)[0]
    match = re.search(
        rf"(?ms)^### {re.escape(name)}\s*\n(.*?)(?=^### |\Z)",
        source,
    )
    return match.group(1).strip() if match else ""


def _issue_details(issue: dict[str, Any]) -> tuple[str, str, str]:
    body = issue.get("body")
    if not isinstance(body, str) or (QUEUE_MARKER not in body and "### Video mode" not in body):
        raise ValueError("Issue is not a video queue topic")
    title = issue.get("title")
    topic = title.strip() if isinstance(title, str) else ""
    mode_text = _field_value(body, "Video mode").lower()
    if not topic or len(topic) > 300:
        raise ValueError("Queue issue must include a topic of 1–300 characters")
    if "long" in mode_text:
        return topic, "long", "16:9"
    if "short" in mode_text:
        return topic, "short", "9:16"
    raise ValueError("Queue issue video mode must be Short (9:16) or Long (16:9)")


def _set_status(
    body: str,
    *,
    overall: str,
    render: str,
    youtube: str,
    instagram: str,
    render_run_id: str,
    latest_error: str,
    retry_youtube: bool = False,
    retry_instagram: bool = False,
) -> str:
    status_block = "\n".join(
        (
            "### Automation status",
            overall,
            "### Render",
            render,
            "### YouTube",
            youtube,
            "### Instagram",
            instagram,
            "### Last successful render run",
            render_run_id or "None",
            "### Latest error",
            latest_error or "None",
            "### Retry",
            f"- [{'x' if retry_youtube else ' '}] Retry YouTube",
            f"- [{'x' if retry_instagram else ' '}] Retry Instagram",
        )
    )
    return _replace_status_block(body, status_block)


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _write_outputs(values: dict[str, str]) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        raise ValueError("GITHUB_OUTPUT is required")
    with Path(output_path).open("a", encoding="utf-8", newline="\n") as output:
        for key, value in values.items():
            delimiter = f"END_{uuid.uuid4().hex}"
            output.write(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")


def _common_outputs(
    *,
    topic: str = "",
    aspect_ratio: str = "",
    video_mode: str = "",
    hook_style: str = "curiosity",
    voice: str = "Sadaltager",
    speech_rate: str = "+12%",
    speech_pitch: str = "+2Hz",
    voiceover_path: str = "",
    bgm_path: str = "",
    sfx_path: str = "",
    sfx_whoosh_path: str = "",
    sfx_pop_path: str = "",
    sfx_riser_path: str = "",
    bgm_volume: str = "0.12",
    sfx_volume: str = "0.35",
    upload_to_youtube: bool = False,
    upload_to_instagram: bool = False,
    issue_number: str = "",
    is_queue: bool = False,
    is_retry: bool = False,
    render_required: bool = True,
    last_render_run_id: str = "",
    skip: bool = False,
    youtube_title: str = "",
    youtube_description: str = "",
    youtube_tags: str = "",
    instagram_caption: str = "",
    youtube_privacy_status: str = "public",
    language: str = "english",
    elevenlabs_voice: str = "JBFqnCBsd6RMkjVDRZzb",
) -> dict[str, str]:
    return {
        "topic": topic,
        "aspect_ratio": aspect_ratio,
        "video_mode": video_mode,
        "hook_style": hook_style,
        "voice": voice,
        "speech_rate": speech_rate,
        "speech_pitch": speech_pitch,
        "voiceover_path": voiceover_path,
        "bgm_path": bgm_path,
        "sfx_path": sfx_path,
        "sfx_whoosh_path": sfx_whoosh_path,
        "sfx_pop_path": sfx_pop_path,
        "sfx_riser_path": sfx_riser_path,
        "bgm_volume": bgm_volume,
        "sfx_volume": sfx_volume,
        "upload_to_youtube": str(upload_to_youtube).lower(),
        "upload_to_instagram": str(upload_to_instagram).lower(),
        "issue_number": issue_number,
        "is_queue": str(is_queue).lower(),
        "is_retry": str(is_retry).lower(),
        "render_required": str(render_required).lower(),
        "last_render_run_id": last_render_run_id,
        "skip": str(skip).lower(),
        "youtube_title": youtube_title,
        "youtube_description": youtube_description,
        "youtube_tags": youtube_tags,
        "instagram_caption": instagram_caption,
        "youtube_privacy_status": youtube_privacy_status,
        "language": language,
        "elevenlabs_voice": elevenlabs_voice,
    }


def _get_github() -> GitHubIssues:
    return GitHubIssues(
        os.environ.get("GITHUB_TOKEN", ""),
        os.environ.get("GITHUB_REPOSITORY", ""),
    )


def resolve_request() -> None:
    event_name = os.environ.get("GITHUB_EVENT_NAME", "")
    if event_name == "workflow_dispatch":
        retry_run_id = os.environ.get("INPUT_RETRY_RUN_ID", "").strip()
        topic_input = os.environ.get("INPUT_TOPIC", "").strip()
        if not retry_run_id and topic_input:
            match = re.search(r"Re-upload (?:from|for) [rR]un #?(\d+)", topic_input)
            if match:
                retry_run_id = match.group(1)
        is_retry = bool(retry_run_id)
        raw_sfx_path = os.environ.get("INPUT_SFX_PATH", "").strip()
        sfx_path = raw_sfx_path
        sfx_whoosh_path = os.environ.get("INPUT_SFX_WHOOSH_PATH", "").strip()
        sfx_pop_path = os.environ.get("INPUT_SFX_POP_PATH", "").strip()
        sfx_riser_path = os.environ.get("INPUT_SFX_RISER_PATH", "").strip()
        if raw_sfx_path.startswith("{"):
            try:
                sfx_map = json.loads(raw_sfx_path)
            except json.JSONDecodeError:
                sfx_map = None
            if isinstance(sfx_map, dict):
                sfx_path = str(sfx_map.get("sfx", "") or "").strip()
                sfx_whoosh_path = sfx_whoosh_path or str(sfx_map.get("whoosh", "") or "").strip()
                sfx_pop_path = sfx_pop_path or str(sfx_map.get("pop", "") or "").strip()
                sfx_riser_path = sfx_riser_path or str(sfx_map.get("riser", "") or "").strip()
        _write_outputs(
            _common_outputs(
                topic=topic_input
                or (f"Retry upload from run #{retry_run_id}" if is_retry else ""),
                aspect_ratio=os.environ.get("INPUT_ASPECT_RATIO", "9:16"),
                video_mode=os.environ.get("INPUT_VIDEO_MODE", "short"),
                hook_style=os.environ.get("INPUT_HOOK_STYLE", "curiosity"),
                voice=os.environ.get("INPUT_VOICE", "Sadaltager"),
                speech_rate=os.environ.get("INPUT_SPEECH_RATE", "+12%"),
                speech_pitch=os.environ.get("INPUT_SPEECH_PITCH", "+2Hz"),
                voiceover_path=os.environ.get("INPUT_VOICEOVER_PATH", ""),
                bgm_path=os.environ.get("INPUT_BGM_PATH", ""),
                sfx_path=sfx_path,
                sfx_whoosh_path=sfx_whoosh_path,
                sfx_pop_path=sfx_pop_path,
                sfx_riser_path=sfx_riser_path,
                bgm_volume=os.environ.get("INPUT_BGM_VOLUME", "0.12"),
                sfx_volume=os.environ.get("INPUT_SFX_VOLUME", "0.35"),
                upload_to_youtube=_truthy(os.environ.get("INPUT_UPLOAD_TO_YOUTUBE", "")),
                upload_to_instagram=_truthy(os.environ.get("INPUT_UPLOAD_TO_INSTAGRAM", "")),
                youtube_title=os.environ.get("INPUT_YOUTUBE_TITLE", ""),
                youtube_description=os.environ.get("INPUT_YOUTUBE_DESCRIPTION", ""),
                youtube_tags=os.environ.get("INPUT_YOUTUBE_TAGS", ""),
                instagram_caption=os.environ.get("INPUT_INSTAGRAM_CAPTION", ""),
                youtube_privacy_status=os.environ.get(
                    "INPUT_YOUTUBE_PRIVACY_STATUS", "private"
                ),
                language=os.environ.get("INPUT_LANGUAGE", "english"),
                elevenlabs_voice=os.environ.get(
                    "INPUT_ELEVENLABS_VOICE", "JBFqnCBsd6RMkjVDRZzb"
                ),
                is_retry=is_retry,
                render_required=not is_retry,
                last_render_run_id=retry_run_id,
            )
        )
        return

    github = _get_github()
    if event_name == "schedule":
        candidates = []
        for issue in github.list_open_issues():
            body = issue.get("body")
            if not isinstance(body, str) or issue.get("author_association") not in ALLOWED_AUTHOR_ASSOCIATIONS:
                continue
            if QUEUE_MARKER not in body and "### Video mode" not in body:
                continue
            status_val = parse_status_block(body).get("Automation status", "").lower()
            if status_val == "pending" or (not status_val and "### Video mode" in body):
                candidates.append(issue)
        if not candidates:
            _write_outputs(_common_outputs(skip=True, render_required=False))
            summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary_path:
                Path(summary_path).write_text(
                    "No pending video topics were found; this scheduled run did no work.\n",
                    encoding="utf-8",
                )
            return
        candidates.sort(key=lambda issue: (issue.get("created_at", ""), issue.get("number", 0)))
        issue = candidates[0]
        topic, video_mode, aspect_ratio = _issue_details(issue)
        issue_number = int(issue["number"])
        body = str(issue["body"])
        if QUEUE_MARKER not in body:
            body = f"{QUEUE_MARKER}\n\n{body}"
        previous = parse_status_block(body)
        github.update_issue(
            issue_number,
            _set_status(
                body,
                overall="Processing",
                render=previous["Render"] or "Pending",
                youtube=previous["YouTube"] or "Pending",
                instagram=previous["Instagram"] or "Pending",
                render_run_id=previous["Last successful render run"],
                latest_error=previous["Latest error"],
            ),
        )
        _write_outputs(
            _common_outputs(
                topic=topic,
                aspect_ratio=aspect_ratio,
                video_mode=video_mode,
                upload_to_youtube=True,
                upload_to_instagram=True,
                issue_number=str(issue_number),
                is_queue=True,
            )
        )
        return

    if event_name == "issues":
        event_path = os.environ.get("GITHUB_EVENT_PATH")
        if not event_path:
            raise ValueError("GITHUB_EVENT_PATH is required for issue retry events")
        event_data = json.loads(Path(event_path).read_text(encoding="utf-8"))
        issue_data = event_data.get("issue", {})
        issue_number = issue_data.get("number")
        if not isinstance(issue_number, int):
            raise ValueError("Issue edit event did not include an issue number")
        current_issue = github.get_issue(issue_number)
        body = current_issue.get("body")
        if not isinstance(body, str) or QUEUE_MARKER not in body:
            _write_outputs(_common_outputs(skip=True, render_required=False))
            return
        if current_issue.get("author_association") not in ALLOWED_AUTHOR_ASSOCIATIONS:
            _write_outputs(_common_outputs(skip=True, render_required=False))
            return
        retry_youtube = bool(
            re.search(r"(?im)^\s*-\s*\[x\]\s*Retry YouTube\s*$", body)
        )
        retry_instagram = bool(
            re.search(r"(?im)^\s*-\s*\[x\]\s*Retry Instagram\s*$", body)
        )
        if not retry_youtube and not retry_instagram:
            _write_outputs(_common_outputs(skip=True, render_required=False))
            return

        topic, video_mode, aspect_ratio = _issue_details(current_issue)
        previous = parse_status_block(body)
        github.update_issue(
            issue_number,
            _set_status(
                body,
                overall="Retrying selected uploader(s)",
                render=previous["Render"],
                youtube=previous["YouTube"],
                instagram=previous["Instagram"],
                render_run_id=previous["Last successful render run"],
                latest_error=previous["Latest error"],
            ),
        )
        _write_outputs(
            _common_outputs(
                topic=topic,
                aspect_ratio=aspect_ratio,
                video_mode=video_mode,
                upload_to_youtube=retry_youtube,
                upload_to_instagram=retry_instagram,
                issue_number=str(issue_number),
                is_queue=True,
                is_retry=True,
                render_required=not bool(previous["Last successful render run"]),
                last_render_run_id=previous["Last successful render run"],
            )
        )
        return

    raise ValueError(f"Unsupported workflow event: {event_name}")


def _step_error(runner_temp: Path, step: str) -> str:
    log_path = runner_temp / f"{step}.log"
    if not log_path.is_file():
        return ""
    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    if not lines:
        return ""
    error = lines[-1]
    error = re.sub(r"(?i)Bearer\s+\S+", "Bearer [redacted]", error)
    error = re.sub(r"(?i)(access_token[=:]\s*)\S+", r"\1[redacted]", error)
    error = error.replace("[", "(").replace("]", ")")
    return error[:500]


def _read_step_result(runner_temp: Path, step: str, outcome: str) -> tuple[str, str]:
    if outcome == "success":
        log_path = runner_temp / f"{step}.log"
        if log_path.is_file():
            for line in reversed(log_path.read_text(encoding="utf-8", errors="replace").splitlines()):
                try:
                    payload = json.loads(line.strip())
                except json.JSONDecodeError:
                    continue
                if isinstance(payload, dict):
                    link = payload.get("url")
                    media_id = payload.get("mediaId")
                    if isinstance(link, str):
                        return "Published", link
                    if isinstance(media_id, str):
                        return "Published", f"Instagram media ID: {media_id}"
        return "Published", ""
    if outcome == "failure":
        return "Failed", _step_error(runner_temp, step)
    return "", ""


def finalize_request() -> None:
    issue_number_text = os.environ.get("ISSUE_NUMBER", "")
    if not issue_number_text:
        return
    issue_number = int(issue_number_text)
    github = _get_github()
    issue = github.get_issue(issue_number)
    body = issue.get("body")
    if not isinstance(body, str) or (QUEUE_MARKER not in body and "### Video mode" not in body):
        raise ValueError("Queue issue was removed or modified before status update")
    if QUEUE_MARKER not in body:
        body = f"{QUEUE_MARKER}\n\n{body}"

    previous = parse_status_block(body)
    runner_temp = Path(os.environ["RUNNER_TEMP"])
    need_render = _truthy(os.environ.get("NEED_RENDER", ""))
    video_ready = _truthy(os.environ.get("VIDEO_READY", ""))
    errors: list[str] = []
    render_run_id = previous["Last successful render run"]

    if need_render:
        generate_outcome = os.environ.get("GENERATE_OUTCOME", "")
        render_outcome = os.environ.get("RENDER_OUTCOME", "")
        validate_outcome = os.environ.get("VALIDATE_OUTCOME", "")
        if video_ready:
            render_status = "Succeeded"
            render_run_id = os.environ["GITHUB_RUN_ID"]
        else:
            render_status = "Failed"
            for step, outcome in (
                ("generate", generate_outcome),
                ("render", render_outcome),
                ("validate", validate_outcome),
            ):
                if outcome == "failure":
                    detail = _step_error(runner_temp, step)
                    errors.append(f"{step.title()}: {detail or 'See the linked workflow run'}")
            if not errors:
                errors.append(
                    "Render pipeline did not produce a validated video; inspect the linked workflow run."
                )
    else:
        render_status = "Reused" if video_ready else "Failed"
        if not video_ready:
            errors.append("Render artifact: unavailable; render could not be reused")

    youtube_status = previous["YouTube"]
    instagram_status = previous["Instagram"]
    result_links: list[str] = []
    if _truthy(os.environ.get("UPLOAD_TO_YOUTUBE", "")):
        youtube_outcome = os.environ.get("YOUTUBE_OUTCOME", "")
        youtube_status, link = _read_step_result(runner_temp, "youtube", youtube_outcome)
        if link:
            result_links.append(f"YouTube: {link}")
        if youtube_status == "Failed":
            errors.append(f"YouTube: {_step_error(runner_temp, 'youtube') or 'See the linked workflow run'}")
        elif not youtube_status:
            youtube_status = previous["YouTube"] or "Not run"
            errors.append("YouTube: uploader did not run; inspect earlier workflow steps.")
    if _truthy(os.environ.get("UPLOAD_TO_INSTAGRAM", "")):
        instagram_outcome = os.environ.get("INSTAGRAM_OUTCOME", "")
        instagram_status, link = _read_step_result(runner_temp, "instagram", instagram_outcome)
        if link:
            result_links.append(link)
        if instagram_status == "Failed":
            errors.append(
                f"Instagram: {_step_error(runner_temp, 'instagram') or 'See the linked workflow run'}"
            )
        elif not instagram_status:
            instagram_status = previous["Instagram"] or "Not run"
            errors.append("Instagram: uploader did not run; inspect earlier workflow steps.")

    statuses = (youtube_status, instagram_status)
    if render_status == "Failed":
        overall = "Failed"
    elif "Failed" in statuses:
        overall = "Partially failed" if "Published" in statuses else "Failed"
    elif all(status in {"Published", "Not requested"} for status in statuses):
        overall = "Completed"
    else:
        overall = "Partially completed"

    latest_error = " | ".join(errors)[:1000]
    updated_body = _set_status(
        body,
        overall=overall,
        render=render_status,
        youtube=youtube_status or "Not run",
        instagram=instagram_status or "Not run",
        render_run_id=render_run_id,
        latest_error=latest_error,
    )
    github.update_issue(issue_number, updated_body)

    run_url = (
        f"https://github.com/{os.environ['GITHUB_REPOSITORY']}"
        f"/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    )
    attempt_lines = [
        f"### Attempt #{os.environ.get('GITHUB_RUN_NUMBER', '')}",
        f"- Overall: **{overall}**",
        f"- Render: {render_status}",
        f"- YouTube: {youtube_status or 'not retried'}",
        f"- Instagram: {instagram_status or 'not retried'}",
    ]
    if errors:
        attempt_lines.append(f"- Error: {' | '.join(errors)[:1000]}")
    attempt_lines.extend(result_links)
    attempt_lines.append(f"- [Workflow run]({run_url})")
    github.add_comment(issue_number, "\n".join(attempt_lines))


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"resolve", "finalize"}:
        raise ValueError("Usage: python -m orchestrator.video_queue resolve|finalize")
    if sys.argv[1] == "resolve":
        resolve_request()
    else:
        finalize_request()


if __name__ == "__main__":
    main()
