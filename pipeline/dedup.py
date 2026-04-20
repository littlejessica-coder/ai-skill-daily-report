import re
from urllib.parse import urlparse
from typing import Optional
from sqlalchemy.orm import Session
from scrapers.base import RawSkill
from db.models import Skill
from db.queries import get_or_create_skill


# ------------------------------------------------------------------
# Name normalisation
# ------------------------------------------------------------------

def normalize_name(name: str) -> str:
    """Lowercase, split CamelCase, collapse separators and whitespace.

    Examples: MySkill → my skill, my-skill → my skill, my_skill → my skill
    """
    # Split CamelCase: "MySkill" → "My Skill"
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    name = name.lower()
    name = re.sub(r"[-_]", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name


# ------------------------------------------------------------------
# Fingerprint generation
# ------------------------------------------------------------------

def _extract_github_repo(url: str) -> Optional[str]:
    """Return 'owner/repo' from a GitHub URL, or None if not parseable."""
    try:
        parsed = urlparse(url.strip())
        if "github.com" not in parsed.netloc:
            return None
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2:
            return f"{parts[0]}/{parts[1]}".lower()
    except Exception:
        pass
    return None


def generate_fingerprint(raw_skill: RawSkill) -> str:
    """
    Priority:
      1. github:{owner}/{repo}  — most reliable cross-platform key
      2. name:{normalized_name} — fallback
    """
    if raw_skill.github_url:
        repo = _extract_github_repo(raw_skill.github_url)
        if repo:
            return f"github:{repo}"
    return f"name:{normalize_name(raw_skill.name)}"


# ------------------------------------------------------------------
# DB integration
# ------------------------------------------------------------------

def find_or_create_canonical(raw_skill: RawSkill, session: Session) -> tuple[Skill, bool]:
    """
    Look up or create a canonical Skill record.
    Returns (skill, created).
    """
    fingerprint = generate_fingerprint(raw_skill)
    skill, created = get_or_create_skill(
        session=session,
        fingerprint=fingerprint,
        canonical_name=raw_skill.name,
        github_url=raw_skill.github_url,
        author=raw_skill.author,
        category=raw_skill.category,
        description=raw_skill.description,
        first_seen_at=raw_skill.listed_at,
    )
    return skill, created
