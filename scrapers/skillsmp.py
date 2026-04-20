"""SkillsMP scraper stub — Phase 2. Target: https://skillsmp.com"""
from scrapers.base import BaseScraper, RawSkill, RawSkillDetail
from typing import Optional


class SkillsMPScraper(BaseScraper):
    PLATFORM_NAME = "skillsmp"
    BASE_URL = "https://skillsmp.com"

    def fetch_all_skills(self) -> list[RawSkill]:
        raise NotImplementedError("SkillsMP scraper not yet implemented (Phase 2)")

    def fetch_skill_detail(self, skill_id: str) -> Optional[RawSkillDetail]:
        raise NotImplementedError

    def fetch_trending(self) -> list[RawSkill]:
        raise NotImplementedError
