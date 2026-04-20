"""
ClawHub scraper — https://clawhub.ai

Uses the public JSON API:
  GET /api/v1/packages?family=skill&sort=downloads   → paginated skill list
  GET /api/v1/skills/{slug}                          → detail with stats
"""

import json
from datetime import datetime, timezone
from typing import Optional

from loguru import logger

from scrapers.base import BaseScraper, RawSkill, RawSkillDetail

PAGE_SIZE = 100


class ClawHubScraper(BaseScraper):
    PLATFORM_NAME = "clawhub"
    BASE_URL = "https://clawhub.ai"

    # ------------------------------------------------------------------
    # fetch_all_skills
    # ------------------------------------------------------------------

    def fetch_all_skills(self, max_pages: Optional[int] = None) -> list[RawSkill]:
        self._log_start("fetch_all_skills")
        # In dry-run mode default to 3 pages so verification is fast
        if max_pages is None and self.dry_run:
            max_pages = 3

        skills: list[RawSkill] = []
        cursor: Optional[str] = None
        page = 0

        while True:
            if max_pages is not None and page >= max_pages:
                logger.info(f"[{self.PLATFORM_NAME}] reached max_pages={max_pages}, stopping")
                break

            params: dict = {"family": "skill", "sort": "downloads", "limit": PAGE_SIZE}
            if cursor:
                params["cursor"] = cursor

            resp = self._get(f"{self.BASE_URL}/api/v1/packages", params=params)
            if resp is None:
                logger.warning(f"[{self.PLATFORM_NAME}] page {page} failed, stopping")
                break

            try:
                data = resp.json()
            except Exception as exc:
                logger.warning(f"[{self.PLATFORM_NAME}] JSON parse error: {exc}")
                break

            items = data.get("items", [])
            if not items:
                logger.info(f"[{self.PLATFORM_NAME}] no more items on page {page}, done")
                break

            for item in items:
                raw = self._item_to_raw_skill(item)
                if raw:
                    skills.append(raw)

            logger.info(f"[{self.PLATFORM_NAME}] page {page}: {len(items)} items")
            page += 1

            next_cursor = data.get("nextCursor")
            if not next_cursor:
                break
            cursor = next_cursor

        self._log_done("fetch_all_skills", len(skills))
        if self.dry_run:
            self._print_dry_run(skills[:5])
        return skills

    # ------------------------------------------------------------------
    # fetch_trending
    # ------------------------------------------------------------------

    def fetch_trending(self) -> list[RawSkill]:
        self._log_start("fetch_trending")

        resp = self._get(
            f"{self.BASE_URL}/api/v1/packages",
            params={"family": "skill", "sort": "downloads", "limit": PAGE_SIZE},
        )
        if resp is None:
            return []

        try:
            items = resp.json().get("items", [])
        except Exception:
            return []

        skills = [s for s in (self._item_to_raw_skill(i) for i in items) if s]

        # Enrich trending skills with stats from the detail endpoint
        enriched: list[RawSkill] = []
        for skill in skills[:100]:
            detail = self.fetch_skill_detail(skill.platform_skill_id)
            if detail:
                skill.downloads = detail.downloads
                skill.installs = detail.installs
                skill.stars = detail.stars
            enriched.append(skill)

        self._log_done("fetch_trending", len(enriched))
        return enriched

    # ------------------------------------------------------------------
    # fetch_skill_detail
    # ------------------------------------------------------------------

    def fetch_skill_detail(self, skill_id: str) -> Optional[RawSkillDetail]:
        resp = self._get(f"{self.BASE_URL}/api/v1/skills/{skill_id}")
        if resp is None:
            return None

        try:
            data = resp.json()
        except Exception:
            return None

        skill = data.get("skill", {})
        stats = skill.get("stats", {})

        return RawSkillDetail(
            platform=self.PLATFORM_NAME,
            platform_skill_id=skill_id,
            downloads=stats.get("downloads"),
            installs=stats.get("installsAllTime"),
            stars=stats.get("stars"),
            version=skill.get("tags", {}).get("latest"),
            raw_data=data,
        )

    # ------------------------------------------------------------------
    # Parsing helper
    # ------------------------------------------------------------------

    def _item_to_raw_skill(self, item: dict) -> Optional[RawSkill]:
        slug = item.get("name")
        if not slug:
            return None

        created_ms = item.get("createdAt")
        listed_at = (
            datetime.fromtimestamp(created_ms / 1000, tz=timezone.utc)
            if created_ms else None
        )

        return RawSkill(
            platform=self.PLATFORM_NAME,
            platform_skill_id=slug,
            name=item.get("displayName") or slug,
            author=item.get("ownerHandle") or "",
            category=item.get("channel") or "",
            description=item.get("summary") or "",
            github_url=None,  # not exposed in packages API
            downloads=None,   # use fetch_skill_detail for stats
            installs=None,
            stars=None,
            listed_at=listed_at,
            raw_data=item,
        )

    def _print_dry_run(self, skills: list[RawSkill]) -> None:
        print(f"\n--- DRY RUN: {self.PLATFORM_NAME} (first {len(skills)}) ---")
        for s in skills:
            print(f"  slug={s.platform_skill_id!r}, name={s.name!r}, author={s.author!r}")
            print(f"  category={s.category!r}, listed_at={s.listed_at}")
        print("---\n")
