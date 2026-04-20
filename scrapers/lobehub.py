"""LobeHub Skills scraper stub — Phase 2. Target: https://lobehub.com/skills"""
from scrapers.base import BaseScraper, RawSkill, RawSkillDetail
from typing import Optional


class LobeHubScraper(BaseScraper):
    PLATFORM_NAME = "lobehub"
    BASE_URL = "https://lobehub.com/skills"

    def fetch_all_skills(self) -> list[RawSkill]:
        raise NotImplementedError("LobeHub scraper not yet implemented (Phase 2)")

    def fetch_skill_detail(self, skill_id: str) -> Optional[RawSkillDetail]:
        raise NotImplementedError

    def fetch_trending(self) -> list[RawSkill]:
        raise NotImplementedError
