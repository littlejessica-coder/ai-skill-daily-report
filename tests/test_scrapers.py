"""Tests for ClawHub and skills.sh scrapers — all HTTP is mocked."""

import re
import json
import pytest
import httpx
from pytest_httpx import HTTPXMock
from scrapers.clawhub import ClawHubScraper
from scrapers.skills_sh import SkillsShScraper


# ------------------------------------------------------------------
# ClawHub  (JSON API)
# ------------------------------------------------------------------

CLAWHUB_PACKAGES_PAGE1 = {
    "items": [
        {
            "name": "my-skill",
            "displayName": "My Skill",
            "ownerHandle": "alice",
            "summary": "Does awesome things",
            "channel": "community",
            "family": "skill",
            "createdAt": 1770000000000,
            "updatedAt": 1770000000000,
            "latestVersion": "1.0.0",
            "capabilityTags": [],
            "executesCode": False,
            "isOfficial": False,
            "verificationTier": None,
            "runtimeId": None,
        },
        {
            "name": "another-skill",
            "displayName": "Another Skill",
            "ownerHandle": "bob",
            "summary": "Another skill",
            "channel": "official",
            "family": "skill",
            "createdAt": 1771000000000,
            "updatedAt": 1771000000000,
            "latestVersion": "2.0.0",
            "capabilityTags": [],
            "executesCode": False,
            "isOfficial": True,
            "verificationTier": None,
            "runtimeId": None,
        },
    ],
    "nextCursor": None,
}

CLAWHUB_SKILL_DETAIL = {
    "skill": {
        "slug": "my-skill",
        "displayName": "My Skill",
        "summary": "Does awesome things",
        "tags": {"latest": "1.0.0"},
        "stats": {
            "comments": 2,
            "downloads": 1234,
            "installsAllTime": 567,
            "installsCurrent": 89,
            "stars": 42,
            "versions": 1,
        },
        "createdAt": 1770000000000,
        "updatedAt": 1770000000000,
    },
    "latestVersion": {"version": "1.0.0", "createdAt": 1770000000000, "changelog": "", "license": None},
    "metadata": None,
    "owner": {"handle": "alice", "userId": "uid123", "displayName": "Alice", "image": None},
    "moderation": None,
}


class TestClawHubScraper:
    def test_fetch_all_skills_returns_skills(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(
            url=re.compile(r".*clawhub\.ai/api/v1/packages.*"),
            json=CLAWHUB_PACKAGES_PAGE1,
        )
        with ClawHubScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()

        assert len(skills) == 2
        s = skills[0]
        assert s.name == "My Skill"
        assert s.author == "alice"
        assert s.platform_skill_id == "my-skill"
        assert s.platform == "clawhub"
        assert s.category == "community"
        assert s.description == "Does awesome things"
        assert s.listed_at is not None

    def test_fetch_all_skills_cursor_pagination(self, httpx_mock: HTTPXMock):
        page1 = {
            "items": [{"name": "skill-a", "displayName": "Skill A", "ownerHandle": "x",
                        "summary": "", "channel": "", "family": "skill",
                        "createdAt": 0, "updatedAt": 0, "latestVersion": None,
                        "capabilityTags": [], "executesCode": False,
                        "isOfficial": False, "verificationTier": None, "runtimeId": None}],
            "nextCursor": "cursor-abc",
        }
        page2 = {
            "items": [{"name": "skill-b", "displayName": "Skill B", "ownerHandle": "y",
                        "summary": "", "channel": "", "family": "skill",
                        "createdAt": 0, "updatedAt": 0, "latestVersion": None,
                        "capabilityTags": [], "executesCode": False,
                        "isOfficial": False, "verificationTier": None, "runtimeId": None}],
            "nextCursor": None,
        }
        httpx_mock.add_response(url=re.compile(r".*clawhub\.ai/api/v1/packages.*"), json=page1)
        httpx_mock.add_response(url=re.compile(r".*clawhub\.ai/api/v1/packages.*"), json=page2)

        with ClawHubScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        assert len(skills) == 2
        assert skills[0].platform_skill_id == "skill-a"
        assert skills[1].platform_skill_id == "skill-b"

    def test_fetch_all_skills_empty_returns_empty(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*clawhub\.ai/api/v1/packages.*"),
                                 json={"items": [], "nextCursor": None})
        with ClawHubScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        assert skills == []

    def test_fetch_all_skills_http_error_returns_empty(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*clawhub\.ai.*"), status_code=500)
        with ClawHubScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        assert skills == []

    def test_missing_stats_are_none_not_zero(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*clawhub\.ai/api/v1/packages.*"),
                                 json=CLAWHUB_PACKAGES_PAGE1)
        with ClawHubScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        for s in skills:
            assert s.downloads is None
            assert s.installs is None
            assert s.stars is None

    def test_fetch_skill_detail(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*clawhub\.ai/api/v1/skills/my-skill.*"),
                                 json=CLAWHUB_SKILL_DETAIL)
        with ClawHubScraper(request_delay=0, max_retries=1) as scraper:
            detail = scraper.fetch_skill_detail("my-skill")

        assert detail is not None
        assert detail.downloads == 1234
        assert detail.installs == 567
        assert detail.stars == 42
        assert detail.version == "1.0.0"

    def test_fetch_skill_detail_returns_none_on_error(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*clawhub\.ai.*"), status_code=404)
        with ClawHubScraper(request_delay=0, max_retries=1) as scraper:
            detail = scraper.fetch_skill_detail("nonexistent")
        assert detail is None


# ------------------------------------------------------------------
# skills.sh  (HTML scraping)
# ------------------------------------------------------------------

SKILLS_SH_HTML = """
<!DOCTYPE html>
<html>
<body>
  <div>
    <a class="group grid grid-cols-[auto_1fr_auto] lg:grid-cols-16 items-start py-3 hover:bg-gray-100 border-b"
       href="/vercel-labs/skills/find-skills">
      <div class="lg:col-span-1 text-left">
        <span class="text-sm text-gray-600 font-mono">1</span>
      </div>
      <div class="lg:col-span-13">
        <h3 class="font-semibold text-foreground truncate whitespace-nowrap">find-skills</h3>
        <p class="text-xs font-mono">vercel-labs/skills</p>
      </div>
      <div class="lg:col-span-2 text-right">
        <span class="font-mono text-sm text-foreground">1.1M</span>
      </div>
    </a>

    <a class="group grid grid-cols-[auto_1fr_auto] lg:grid-cols-16 items-start py-3 hover:bg-gray-100 border-b"
       href="/anthropics/agent-skills/frontend-design">
      <div class="lg:col-span-1 text-left">
        <span class="text-sm text-gray-600 font-mono">2</span>
      </div>
      <div class="lg:col-span-13">
        <h3 class="font-semibold text-foreground truncate whitespace-nowrap">frontend-design</h3>
        <p class="text-xs font-mono">anthropics/agent-skills</p>
      </div>
      <div class="lg:col-span-2 text-right">
        <span class="font-mono text-sm text-foreground">311.7K</span>
      </div>
    </a>
  </div>
</body>
</html>
"""

SKILLS_SH_EMPTY_HTML = "<html><body></body></html>"


class TestSkillsShScraper:
    def test_fetch_all_skills(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*skills\.sh.*"), text=SKILLS_SH_HTML)
        with SkillsShScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()

        assert len(skills) == 2
        s = skills[0]
        assert s.name == "find-skills"
        assert s.author == "vercel-labs"
        assert s.installs == 1_100_000
        assert s.github_url == "https://github.com/vercel-labs/skills"
        assert s.platform_skill_id == "vercel-labs/skills/find-skills"
        assert s.platform == "skills_sh"
        assert s.raw_data["rank"] == 1

    def test_second_skill_parsed(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*skills\.sh.*"), text=SKILLS_SH_HTML)
        with SkillsShScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        s2 = skills[1]
        assert s2.name == "frontend-design"
        assert s2.installs == 311_700
        assert s2.github_url == "https://github.com/anthropics/agent-skills"

    def test_empty_page_returns_empty_list(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=re.compile(r".*skills\.sh.*"), text=SKILLS_SH_EMPTY_HTML)
        with SkillsShScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        assert skills == []

    def test_network_error_returns_empty_list(self, httpx_mock: HTTPXMock):
        httpx_mock.add_exception(httpx.ConnectError("refused"), url=re.compile(r".*skills\.sh.*"))
        with SkillsShScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        assert skills == []

    def test_installs_none_when_no_number(self, httpx_mock: HTTPXMock):
        html = """<html><body>
          <a class="group grid" href="/x/y/z">
            <h3 class="font-semibold text-foreground">z</h3>
          </a>
        </body></html>"""
        httpx_mock.add_response(url=re.compile(r".*skills\.sh.*"), text=html)
        with SkillsShScraper(request_delay=0, max_retries=1) as scraper:
            skills = scraper.fetch_all_skills()
        assert skills[0].installs is None


class TestParseFormattedInt:
    def test_millions(self):
        assert SkillsShScraper._parse_formatted_int("1.1M") == 1_100_000

    def test_hundreds_k(self):
        assert SkillsShScraper._parse_formatted_int("329.4K") == 329_400

    def test_plain_k(self):
        assert SkillsShScraper._parse_formatted_int("18K") == 18_000

    def test_plain_number(self):
        assert SkillsShScraper._parse_formatted_int("5678") == 5678

    def test_none_input(self):
        assert SkillsShScraper._parse_formatted_int(None) is None

    def test_non_numeric_returns_none(self):
        assert SkillsShScraper._parse_formatted_int("N/A") is None
