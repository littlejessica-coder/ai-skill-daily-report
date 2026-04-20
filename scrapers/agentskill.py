"""agentskill.sh scraper stub — Phase 2. Target: https://agentskill.sh"""
from scrapers.base import BaseScraper, RawSkill, RawSkillDetail
from typing import Optional


class AgentSkillScraper(BaseScraper):
    PLATFORM_NAME = "agentskill"
    BASE_URL = "https://agentskill.sh"

    def fetch_all_skills(self) -> list[RawSkill]:
        raise NotImplementedError("agentskill.sh scraper not yet implemented (Phase 2)")

    def fetch_skill_detail(self, skill_id: str) -> Optional[RawSkillDetail]:
        raise NotImplementedError

    def fetch_trending(self) -> list[RawSkill]:
        raise NotImplementedError
