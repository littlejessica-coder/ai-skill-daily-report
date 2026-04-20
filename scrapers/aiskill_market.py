"""AI Skill Market scraper stub — Phase 2. Target: https://aiskill.market"""
from scrapers.base import BaseScraper, RawSkill, RawSkillDetail
from typing import Optional


class AISkillMarketScraper(BaseScraper):
    PLATFORM_NAME = "aiskill_market"
    BASE_URL = "https://aiskill.market"

    def fetch_all_skills(self) -> list[RawSkill]:
        raise NotImplementedError("AI Skill Market scraper not yet implemented (Phase 2)")

    def fetch_skill_detail(self, skill_id: str) -> Optional[RawSkillDetail]:
        raise NotImplementedError

    def fetch_trending(self) -> list[RawSkill]:
        raise NotImplementedError
