"""Cricket highlights written by Claude Code: VideoLab gathers the match facts, asks the `claude` command (the user's
claude.ai plan, never the paid API) to write the recap script, then renders it like any recap.

Same quality as asking Claude Code by hand ("make highlights for X"), started from a VideoLab button."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # the videolab repo (Claude Code works from here)


def _claude() -> str:
    exe = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
    if not Path(exe).exists():
        raise SystemExit("Claude Code isn't installed (the `claude` command), so it can't write the highlights.")
    return exe


def write_plan(facts: Path, plan_out: Path, cfg: dict, log=print, fix: str = "", rules: str | None = None) -> None:
    """Ask Claude Code to write the recap plan (MatchPlan JSON) for the facts file into plan_out."""
    from .cricket import SYSTEM, MatchPlan
    c = cfg.get("cricket", {})
    rules = rules or SYSTEM.format(name=cfg["channel"]["name"], style=cfg["channel"]["style"],
                                   minutes=c.get("minutes", "2-3"), shorts=c.get("shorts", 1))
    schema = plan_out.with_name("plan.schema.json")
    schema.write_text(json.dumps(MatchPlan.model_json_schema(), indent=1), encoding="utf-8")
    prompt = (f"{rules}\n\n---\nTASK: read the match facts in {facts} and write the recap as ONE JSON object that "
              f"matches the JSON schema in {schema} exactly. Save it with the Write tool to {plan_out}. "
              f"Write nothing else, change no other file, and don't run commands. For the style, a finished example "
              f"of the final format is projects/cricket/inbox/nz-vs-ind-2nd-test-day3.json (its shape differs a "
              f"little from the schema: follow the schema).")
    if fix:
        prompt += f"\n\nYour last attempt at {plan_out} didn't validate: {fix}\nFix it and save the file again."
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}   # never the paid API key
    log("  Claude Code is writing the highlights script (a few minutes)…")
    r = subprocess.run([_claude(), "-p", prompt, "--allowedTools", "Read", "Write", "--permission-mode", "acceptEdits",
                        "--output-format", "text"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=1500)
    if r.returncode != 0:
        raise SystemExit("Claude Code couldn't write the script: " + (r.stderr or r.stdout).strip()[-400:])


def make_plan(facts: Path, out: Path, cfg: dict, log=print, rules: str | None = None) -> Path:
    """facts text -> out/match.json via Claude Code (one retry if the JSON doesn't validate)."""
    from .cricket import MatchPlan, finish_plan
    out.mkdir(parents=True, exist_ok=True)
    plan_file = out / ".work" / "plan.json"
    plan_file.parent.mkdir(parents=True, exist_ok=True)
    plan_file.unlink(missing_ok=True)
    err = ""
    for attempt in range(2):
        write_plan(facts, plan_file, cfg, log, fix=err, rules=rules)
        try:
            plan = MatchPlan.model_validate_json(plan_file.read_text(encoding="utf-8"))
            break
        except FileNotFoundError:
            err = "the file wasn't written"
        except Exception as e:  # noqa: BLE001 - pydantic's message goes back to Claude Code
            err = str(e)[:1500]
        log(f"  ! the script didn't check out ({err[:120]}…){' trying once more' if attempt == 0 else ''}")
    else:
        raise SystemExit("Claude Code's script didn't validate twice: " + err[:300])
    match = finish_plan(plan, log)
    (out / "match.json").write_text(json.dumps(match, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"  script ready: {len(match['scenes'])} scenes")
    return out / "match.json"
