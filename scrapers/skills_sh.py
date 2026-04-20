"""
skills.sh scraper — https://skills.sh

HTML structure (server-side rendered, confirmed 2026-04-19):

  <a class="group grid grid-cols-[auto_1fr_auto] lg:grid-cols-16 ..."
     href="/{owner}/{repo}/{skill-name}">
    <div class="lg:col-span-1 text-left">
      <span ...>{rank}</span>
    </div>
    <div class="lg:col-span-13 ...">
      <h3 class="font-semibold text-foreground truncate whitespace-nowrap">{skill-name}</h3>
      <p class="... font-mono ...">{owner}/{repo}</p>
    </div>
    <div class="lg:col-span-2 text-right">
      <span class="font-mono text-sm text-foreground">{installs e.g. "1.1M"}</span>
    </div>
  </a>

The root page / shows the full leaderboard (server-rendered, no /leaderboard path).
GitHub URL is derived as https://github.com/{owner}/{repo}.
"""

import re
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup
from loguru import logger

from scrapers.base import BaseScraper, RawSkill, RawSkillDetail


class SkillsShScraper(BaseScraper):
    PLATFORM_NAME = "skills_sh"
    BASE_URL = "https://skills.sh"

    # ------------------------------------------------------------------
    # fetch_all_skills
    # ------------------------------------------------------------------

    def fetch_all_skills(self) -> list[RawSkill]:
        self._log_start("fetch_all_skills")

        resp = self._get(self.BASE_URL)
        if resp is None:
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        skills = self._parse_leaderboard(soup)

        self._log_done("fetch_all_skills", len(skills))
        if self.dry_run:
            self._print_dry_run(skills[:5])
        return skills

    # ------------------------------------------------------------------
    # fetch_trending
    # ------------------------------------------------------------------

    def fetch_trending(self) -> list[RawSkill]:
        self._log_start("fetch_trending")

        resp = self._get(self.BASE_URL)
        if resp is None:
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        skills = self._parse_leaderboard(soup)

        self._log_done("fetch_trending", len(skills))
        return skills

    # ------------------------------------------------------------------
    # fetch_skill_detail
    # ------------------------------------------------------------------

    def fetch_skill_detail(self, skill_id: str) -> Optional[RawSkillDetail]:
        """
        skill_id format: "{owner}/{repo}/{skill-name}"
        """
        url = f"{self.BASE_URL}/{skill_id}"
        resp = self._get(url)
        if resp is None:
            return None

        soup = BeautifulSoup(resp.text, "lxml")

        # Weekly installs — look for the stat value near "Weekly Installs" label
        installs = self._parse_stat(soup, "weekly installs") or self._parse_stat(soup, "installs")
        stars = self._parse_stat(soup, "github stars") or self._parse_stat(soup, "stars")

        return RawSkillDetail(
            platform=self.PLATFORM_NAME,
            platform_skill_id=skill_id,
            downloads=None,
            installs=installs,
            stars=stars,
            version=None,
            raw_data={"url": url},
        )

    # ------------------------------------------------------------------
    # Leaderboard parsing
    # ------------------------------------------------------------------

    def _parse_leaderboard(self, soup: BeautifulSoup) -> list[RawSkill]:
        skills: list[RawSkill] = []

        # Each skill row is an <a> tag with "group grid" in its class string
        rows = soup.find_all("a", class_=lambda c: c and "group" in c and "grid" in c)

        for row in rows:
            try:
                skill = self._parse_row(row, rank=len(skills) + 1)
                if skill:
                    skills.append(skill)
            except Exception as exc:
                logger.warning(f"[{self.PLATFORM_NAME}] row parse error: {exc}")

        return skills

    def _parse_row(self, row, rank: int) -> Optional[RawSkill]:
        href = row.get("href", "")
        # href format: /{owner}/{repo}/{skill-name}
        parts = [p for p in href.strip("/").split("/") if p]
        if len(parts) < 3:
            return None

        owner, repo, skill_name = parts[0], parts[1], parts[2]
        github_url = f"https://github.com/{owner}/{repo}"

        # Skill display name: <h3 class="font-semibold ...">
        name_el = row.find("h3")
        name = name_el.get_text(strip=True) if name_el else skill_name

        # Owner/repo text: <p class="... font-mono ...">
        repo_el = row.find("p", class_=lambda c: c and "font-mono" in c)
        author = owner  # owner handle is the best we have

        # Installs: last <span class="font-mono text-sm text-foreground">
        install_spans = row.find_all("span", class_=lambda c: c and "font-mono" in c and "text-sm" in c)
        installs: Optional[int] = None
        for span in reversed(install_spans):
            text = span.get_text(strip=True)
            parsed = self._parse_formatted_int(text)
            if parsed is not None:
                installs = parsed
                break

        platform_skill_id = f"{owner}/{repo}/{skill_name}"

        return RawSkill(
            platform=self.PLATFORM_NAME,
            platform_skill_id=platform_skill_id,
            name=name,
            author=author,
            category="",
            description="",
            github_url=github_url,
            downloads=None,
            installs=installs,
            stars=None,
            listed_at=None,
            raw_data={"rank": rank, "owner": owner, "repo": repo},
        )

    # ------------------------------------------------------------------
    # Detail page parsing
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_stat(soup: BeautifulSoup, label: str) -> Optional[int]:
        """Find a stat value on the detail page by searching near its label text."""
        for el in soup.find_all(string=re.compile(label, re.IGNORECASE)):
            parent = el.parent
            if parent:
                # Value is usually in a sibling or nearby element
                container = parent.parent or parent
                for candidate in container.find_all(string=True):
                    val = SkillsShScraper._parse_formatted_int(candidate.strip())
                    if val is not None:
                        return val
        return None

    # ------------------------------------------------------------------
    # Number parsing
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_formatted_int(text: Optional[str]) -> Optional[int]:
        """Parse '1.1M' → 1_100_000, '329.4K' → 329_400, '18K' → 18_000."""
        if not text:
            return None
        text = text.strip().replace(",", "")
        m = re.match(r"^([\d.]+)([KMB]?)$", text, re.IGNORECASE)
        if not m:
            return None
        num = float(m.group(1))
        suffix = m.group(2).upper()
        multiplier = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get(suffix, 1)
        return int(num * multiplier)

    def _print_dry_run(self, skills: list[RawSkill]) -> None:
        print(f"\n--- DRY RUN: {self.PLATFORM_NAME} (first {len(skills)}) ---")
        for s in skills:
            print(f"  name={s.name!r}, author={s.author!r}, installs={s.installs}")
            print(f"  github={s.github_url}, id={s.platform_skill_id}")
        print("---\n")
