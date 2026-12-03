"""Discover and index skills from one or more catalog roots.

A catalog is a directory tree where any `<division>/<skill>/SKILL.md` is a skill.
The skills repository and the shared agent catalog have the same shape, so both
can be indexed without special cases.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n?", re.DOTALL)


def parse_skill_md(text: str) -> tuple[dict, str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise ValueError("SKILL.md has no YAML front matter")
    meta = yaml.safe_load(match.group(1)) or {}
    body = text[match.end():]
    return meta, body


def loose_frontmatter(block: str) -> dict:
    """Fallback for SKILL.md files with invalid YAML (e.g. unquoted ': ')."""
    out: dict = {}
    for line in block.splitlines():
        match = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if match and match.group(2).strip():
            out[match.group(1)] = match.group(2).strip().strip("\"'")
    return out


def load_skill(skill_dir: Path) -> dict | None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return None
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    try:
        meta, body = parse_skill_md(text)
    except (ValueError, yaml.YAMLError):
        match = FRONTMATTER_RE.match(text)
        if not match:
            return None
        meta, body = loose_frontmatter(match.group(1)), text[match.end():]
        if not meta.get("name"):
            return None
    # Directory name is the stable identity; the catalog addresses skills by it.
    # Frontmatter `name` is display metadata and may differ in third-party skills.
    name = meta.get("name") or skill_dir.name
    meta_path = skill_dir / "metadata.yaml"
    metadata: dict = {}
    if meta_path.is_file():
        try:
            metadata = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            metadata = {}
    return {
        "id": skill_dir.name,
        "name": name,
        "division": metadata.get("division") or skill_dir.parent.name,
        "level": int(metadata.get("level", 0) or 0),
        "status": metadata.get("status") or "draft",
        "description": " ".join(str(meta.get("description", "")).split()),
        "path": str(skill_dir.resolve()),
        "taxonomy": ",".join(metadata.get("taxonomy_refs") or []),
        "body": body[:6000],
    }


def discover(catalogs: list[Path]) -> list[dict]:
    found: dict[str, dict] = {}
    for root in catalogs:
        if not root.is_dir():
            continue
        candidates = sorted(root.glob("*/SKILL.md")) + sorted(root.glob("*/*/SKILL.md"))
        for skill_md in candidates:
            skill = load_skill(skill_md.parent)
            if skill and skill["id"] not in found:
                found[skill["id"]] = skill
    return sorted(found.values(), key=lambda s: s["id"])


def load_taxonomy(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"taxonomy not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def index(conn, catalogs: list[Path], taxonomy_path: Path) -> dict:
    skills = discover(catalogs)
    taxonomy = load_taxonomy(taxonomy_path)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    conn.execute("DELETE FROM skills")
    conn.execute("DELETE FROM subdomains")
    conn.execute("DELETE FROM search")

    for skill in skills:
        conn.execute(
            "INSERT OR REPLACE INTO skills "
            "(id,name,division,level,status,description,path,taxonomy,indexed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (skill["id"], skill["name"], skill["division"], skill["level"],
             skill["status"], skill["description"], skill["path"],
             skill["taxonomy"], now),
        )
        conn.execute(
            "INSERT INTO search (kind,ref,title,body) VALUES ('skill',?,?,?)",
            (skill["id"], f"{skill['name']} — {skill['description'][:80]}",
             f"{skill['description']}\n{skill['body']}"),
        )

    count = 0
    for div in taxonomy.get("divisions", []):
        for sub in div["subdomains"]:
            levels = sub["levels"]
            conn.execute(
                "INSERT OR REPLACE INTO subdomains "
                "(id,division,division_title,title,basic,intermediate,advanced,expert,"
                "prerequisites,sources) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (sub["id"], f"{div['division']:02d}", div["title"], sub["title"],
                 levels["basic"], levels["intermediate"], levels["advanced"],
                 levels["expert"], ",".join(sub["prerequisites"]),
                 json.dumps(sub["sources"])),
            )
            conn.execute(
                "INSERT INTO search (kind,ref,title,body) VALUES ('subdomain',?,?,?)",
                (sub["id"], f"{sub['id']} — {sub['title']}",
                 " ".join(levels.values()) + " " + div["title"]),
            )
            count += 1

    conn.commit()
    return {"skills": len(skills), "subdomains": count,
            "divisions": len(taxonomy.get("divisions", []))}
