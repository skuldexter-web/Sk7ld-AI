"""
skills.py - SK7LD-AI's knowledge engine (local "skills").

A skill is a plain-markdown file with trigger phrases and a short methodology.
SK7LD-AI loads the most relevant skill for a question and injects a
context-sized excerpt into the local model - so the model answers with your
red-team methodology in hand, without any cloud, embeddings or extra packages.

Skill file format (lean SK7LD format)::

    # SKILL: Wi-Fi Recon & War-Driving

    ## Trigger
    wifi, wi-fi, wireless, war driving, wardriving, airodump, monitor mode, ssid

    ## Summary
    One line describing when to use this.

    ## Methodology
    - step one
    - step two

The parser is lenient and also reads the richer third-party format
(``## Trigger Phrases`` / ``## Description`` / ``## Full Methodology``), so you
can drop outside skill libraries into your user knowledge folder too.

Skills live in two places (user files win on a name clash):
  * bundled : <package>/knowledge/**.md    (ships with SK7LD-AI)
  * user    : <config-dir>/knowledge/**.md  (yours; created on demand)
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

BUNDLED_DIR = Path(__file__).resolve().parent / "knowledge"

# confidence: a multi-word trigger = +3, a single keyword = +1; auto-load >= this.
# 2 = two on-topic keyword hits, or one multi-word phrase - a solid signal while
# still ignoring vague/off-topic questions.
AUTO_THRESHOLD = 2
STOPWORDS = {"the", "and", "for", "with", "how", "what", "can", "you", "scot",
             "attack", "attacks", "offensive", "security", "skill", "test"}


def user_dir() -> Path:
    base = os.environ.get("SK7LD_AI_CONFIG_DIR") or \
        os.path.join(os.path.expanduser("~"), ".config", "sk7ld-ai")
    return Path(base) / "knowledge"


@dataclass
class Skill:
    id: str                       # slug (unique key, == file stem normalised)
    name: str                     # human title
    path: Path
    triggers: List[str] = field(default_factory=list)
    description: str = ""
    body: str = ""
    source: str = "bundled"       # bundled | user

    @property
    def words(self) -> int:
        return len(self.body.split())


# ── parsing ─────────────────────────────────────────────────────────────
def _section(md: str, *names: str) -> str:
    """Return the text under the first heading whose title matches any name."""
    pat = r"^#{1,6}\s*(?:%s)\b.*$" % "|".join(names)
    m = re.search(pat, md, re.I | re.M)
    if not m:
        return ""
    start = m.end()
    nxt = re.search(r"^#{1,6}\s+\S", md[start:], re.M)
    return md[start:start + (nxt.start() if nxt else len(md) - start)].strip()


def _title(md: str, fallback: str) -> str:
    m = re.search(r"^#\s*(?:SKILL:)?\s*(.+)$", md, re.M)
    if m:
        return m.group(1).strip()
    m = re.search(r"Skill Name\**\s*[:=]\s*(.+)", md, re.I)
    return m.group(1).strip() if m else fallback


def _triggers(md: str) -> List[str]:
    raw = _section(md, "trigger phrases", "trigger", "triggers")
    raw = raw.replace("`", "")
    raw = re.sub(r"(?i)^use this skill when.*?:", "", raw).strip()
    parts = re.split(r"[,\n]", raw)
    out = []
    for p in parts:
        p = p.strip(" .-•\t").lower()
        if p and len(p) >= 2:
            out.append(p)
    return out[:60]


def parse_skill(path: Path, source: str) -> Optional[Skill]:
    try:
        md = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    slug = re.sub(r"[^a-z0-9]+", "-", path.stem.lower()).strip("-")
    name = _title(md, path.stem.replace("-", " ").title())
    desc = _section(md, "summary", "description") or ""
    desc = " ".join(desc.split())[:300]
    body = _section(md, "methodology", "full methodology") or md
    return Skill(id=slug, name=name, path=path, triggers=_triggers(md),
                 description=desc, body=body.strip(), source=source)


# ── loading ─────────────────────────────────────────────────────────────
_CACHE: Optional[List[Skill]] = None


def load_all(reload: bool = False) -> List[Skill]:
    global _CACHE
    if _CACHE is not None and not reload:
        return _CACHE
    by_id = {}
    for base, src in ((BUNDLED_DIR, "bundled"), (user_dir(), "user")):
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            if p.name.startswith("."):
                continue
            sk = parse_skill(p, src)
            if sk:
                by_id[sk.id] = sk        # user files overwrite bundled on clash
    _CACHE = sorted(by_id.values(), key=lambda s: s.name.lower())
    return _CACHE


def list_skills() -> List[Skill]:
    return load_all()


def by_name(query: str) -> Optional[Skill]:
    """Find a skill by (fuzzy) name or id - for 'use the wifi skill'."""
    q = re.sub(r"[^a-z0-9 ]+", " ", (query or "").lower()).strip()
    if not q:
        return None
    skills = load_all()
    for s in skills:                                   # exact id / name
        if q == s.id or q == s.name.lower():
            return s
    best, best_hits = None, 0
    qwords = [w for w in q.split() if w not in STOPWORDS and len(w) > 2]
    for s in skills:
        hay = (s.id + " " + s.name + " " + " ".join(s.triggers)).lower()
        hits = sum(1 for w in qwords if w in hay)
        if hits > best_hits:
            best, best_hits = s, hits
    return best if best_hits else None


# ── matching ────────────────────────────────────────────────────────────
def score(query: str, skill: Skill) -> int:
    q = " " + (query or "").lower() + " "
    sc = 0
    for t in skill.triggers:
        if " " in t:
            if t in q:
                sc += 3
        elif re.search(r"\b" + re.escape(t) + r"\b", q):
            sc += 1
    for w in re.split(r"[^a-z0-9]+", skill.name.lower()):
        if len(w) > 3 and w not in STOPWORDS and re.search(r"\b" + re.escape(w) + r"\b", q):
            sc += 1
    return sc


def best_match(query: str, threshold: int = AUTO_THRESHOLD) -> Optional[Skill]:
    ranked = rank(query)
    if ranked and ranked[0][0] >= threshold:
        return ranked[0][1]
    return None


def rank(query: str) -> List[Tuple[int, Skill]]:
    out = [(score(query, s), s) for s in load_all()]
    out = [(sc, s) for sc, s in out if sc > 0]
    out.sort(key=lambda x: (-x[0], x[1].name.lower()))
    return out


# ── injection ───────────────────────────────────────────────────────────
def excerpt(skill: Skill, budget_chars: int) -> str:
    """Trim the methodology to a character budget on a line boundary."""
    body = skill.body.strip()
    if len(body) <= budget_chars:
        return body
    cut = body[:budget_chars]
    nl = cut.rfind("\n")
    if nl > budget_chars * 0.5:
        cut = cut[:nl]
    return cut.rstrip() + "\n...(truncated - open the full skill to read the rest)"


def context_block(skill: Skill, budget_chars: int = 1800) -> str:
    """A compact reference block to prepend to the model's prompt."""
    lines = [f"[SK7LD KNOWLEDGE: {skill.name}]"]
    if skill.description:
        lines.append(skill.description)
    lines.append("Methodology (reference for authorised, in-scope work):")
    lines.append(excerpt(skill, budget_chars))
    lines.append("[END KNOWLEDGE]")
    return "\n".join(lines)


def budget_for_model(model: str) -> int:
    """Bigger models get a bigger knowledge excerpt."""
    m = (model or "").lower()
    if "14b" in m:
        return 5000
    if "3b" in m:
        return 2600
    return 1500          # 1.5b default


# ── authoring ───────────────────────────────────────────────────────────
def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-") or "skill"


def create_skill(name: str, triggers, summary: str, methodology: str,
                 category: str = "custom") -> Path:
    """Write a new SK7LD skill into the user knowledge folder. Returns its path."""
    if isinstance(triggers, (list, tuple)):
        trig = ", ".join(str(t).strip() for t in triggers if str(t).strip())
    else:
        trig = str(triggers or "").strip()
    slug = _slugify(name)
    folder = user_dir() / _slugify(category)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{slug}.md"
    md = (f"# SKILL: {name.strip()}\n\n"
          f"## Trigger\n{trig}\n\n"
          f"## Summary\n{summary.strip()}\n\n"
          f"## Methodology\n{methodology.strip()}\n")
    path.write_text(md, encoding="utf-8")
    load_all(reload=True)
    return path


def import_dir(src: Path) -> int:
    """Copy all .md skills from a folder into the user knowledge dir. Count added."""
    src = Path(src)
    if not src.is_dir():
        return 0
    dst_base = user_dir()
    n = 0
    for p in src.rglob("*.md"):
        if p.name.startswith("."):
            continue
        rel = p.relative_to(src)
        dst = dst_base / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            dst.write_text(p.read_text(encoding="utf-8", errors="replace"),
                           encoding="utf-8")
            n += 1
        except Exception:
            pass
    if n:
        load_all(reload=True)
    return n
