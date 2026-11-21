import argparse
import re
from datetime import datetime, time, timedelta, timezone
from pathlib import Path


ALLOWED_INTERVAL_HOURS = {1, 2, 3, 4, 6, 8, 12, 24}
SCHEDULE_MARKER = "# VIDEO_SCHEDULE"
START_TIME_MARKER = "# VIDEO_SCHEDULE_START_TIME"
INTERVAL_MARKER = "# VIDEO_SCHEDULE_INTERVAL_HOURS"


def build_cron(start_time_ist: str, interval_hours: int) -> str:
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", start_time_ist):
        raise ValueError("Start time must use 24-hour HH:MM format")
    if interval_hours not in ALLOWED_INTERVAL_HOURS:
        allowed = ", ".join(str(value) for value in sorted(ALLOWED_INTERVAL_HOURS))
        raise ValueError(f"Interval must be one of: {allowed}")

    hour, minute = (int(value) for value in start_time_ist.split(":"))
    ist = timezone(timedelta(hours=5, minutes=30))
    utc_times = set()
    for offset in range(0, 24, interval_hours):
        local_time = datetime.combine(
            datetime(2026, 1, 1).date(),
            time((hour + offset) % 24, minute),
            tzinfo=ist,
        )
        utc_time = local_time.astimezone(timezone.utc)
        utc_times.add((utc_time.hour, utc_time.minute))

    minutes = {minute_value for _, minute_value in utc_times}
    if len(minutes) != 1:
        raise ValueError("The selected interval cannot be represented by one daily cron")
    utc_minute = minutes.pop()
    utc_hours = ",".join(str(value) for value in sorted(hour_value for hour_value, _ in utc_times))
    return f"{utc_minute} {utc_hours} * * *"


def _replace_marked_line(content: str, marker: str, value: str, pattern: str) -> str:
    matches = list(re.finditer(pattern, content, re.MULTILINE))
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one line marked {marker}")
    match = matches[0]
    return content[: match.start()] + match.expand(value) + content[match.end() :]


def update_schedule_files(
    render_workflow: Path,
    configure_workflow: Path,
    start_time_ist: str,
    interval_hours: int,
) -> str:
    cron = build_cron(start_time_ist, interval_hours)
    render_content = render_workflow.read_text(encoding="utf-8")
    configure_content = configure_workflow.read_text(encoding="utf-8")

    render_pattern = (
        rf"(?m)^(\s*-\s*cron:\s*)['\"][^'\"]*['\"](\s+{re.escape(SCHEDULE_MARKER)}\s*)$"
    )
    updated_render = _replace_marked_line(
        render_content,
        SCHEDULE_MARKER,
        rf"\g<1>'{cron}'\g<2>",
        render_pattern,
    )

    start_pattern = (
        rf"(?m)^(\s*default:\s*)['\"][^'\"]*['\"](\s+{re.escape(START_TIME_MARKER)}\s*)$"
    )
    updated_configure = _replace_marked_line(
        configure_content,
        START_TIME_MARKER,
        rf"\g<1>'{start_time_ist}'\g<2>",
        start_pattern,
    )

    interval_pattern = (
        rf"(?m)^(\s*default:\s*)['\"][^'\"]*['\"](\s+{re.escape(INTERVAL_MARKER)}\s*)$"
    )
    updated_configure = _replace_marked_line(
        updated_configure,
        INTERVAL_MARKER,
        rf"\g<1>'{interval_hours}'\g<2>",
        interval_pattern,
    )

    if updated_render != render_content:
        render_workflow.write_text(updated_render, encoding="utf-8", newline="\n")
    if updated_configure != configure_content:
        configure_workflow.write_text(updated_configure, encoding="utf-8", newline="\n")
    return cron


def main() -> None:
    parser = argparse.ArgumentParser(description="Update the recurring video workflow schedule")
    parser.add_argument("--start-time-ist", required=True)
    parser.add_argument("--interval-hours", required=True, type=int)
    parser.add_argument(
        "--render-workflow",
        type=Path,
        default=Path(".github/workflows/render-video.yml"),
    )
    parser.add_argument(
        "--configure-workflow",
        type=Path,
        default=Path(".github/workflows/configure-video-schedule.yml"),
    )
    args = parser.parse_args()
    cron = update_schedule_files(
        args.render_workflow,
        args.configure_workflow,
        args.start_time_ist,
        args.interval_hours,
    )
    print(f"Configured {args.interval_hours}-hour schedule starting at {args.start_time_ist} IST")
    print(f"GitHub Actions cron (UTC): {cron}")


if __name__ == "__main__":
    main()
