"""Multiple channels/projects: each lives in projects/<name>/ with its own config, assets, inbox, output."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECTS = ROOT / "projects"
TEMPLATES = Path(__file__).resolve().parent / "templates"


def list_projects() -> list[str]:
    if not PROJECTS.exists():
        return []
    return sorted(p.name for p in PROJECTS.iterdir() if (p / "config.yaml").exists())


def resolve(name: str | None) -> Path:
    """Return the config.yaml for a project (by name, $VIDEOLAB_PROJECT, or the only one there is)."""
    name = name or os.environ.get("VIDEOLAB_PROJECT")
    names = list_projects()
    if not name:
        if len(names) == 1:
            name = names[0]
        else:
            raise SystemExit(f"Pick a project with -p NAME (available: {', '.join(names) or 'none'})")
    cfg = PROJECTS / name / "config.yaml"
    if not cfg.exists():
        raise SystemExit(f"No project '{name}'. Available: {', '.join(names) or 'none'}. "
                         f"Create one with: videolab new {name} --type game|360|story|tech|thumb|cricket")
    return cfg


def create(name: str, kind: str) -> Path:
    dest = PROJECTS / name
    if dest.exists():
        raise SystemExit(f"projects/{name} already exists")
    template = TEMPLATES / f"{kind}.yaml"
    if not template.exists():
        raise SystemExit(f"Unknown type '{kind}' (use: game, 360, story, tech, thumb, cricket)")
    for sub in ("assets", "inbox", "output") + (("music",) if kind in ("360", "story", "tech", "cricket") else ()):
        (dest / sub).mkdir(parents=True, exist_ok=True)
    shutil.copy(template, dest / "config.yaml")
    return dest
