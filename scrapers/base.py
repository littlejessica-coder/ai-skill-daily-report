import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import httpx
from loguru import logger


@dataclass
class RawSkill:
    platform: str
    platform_skill_id: str
    name: str
    author: str
    category: str
    description: str
    github_url: Optional[str]
    downloads: Optional[int]
    installs: Optional[int]
    stars: Optional[int]
    listed_at: Optional[datetime]
    raw_data: dict = field(default_factory=dict)


@dataclass
class RawSkillDetail:
    platform: str
    platform_skill_id: str
    downloads: Optional[int]
    installs: Optional[int]
    stars: Optional[int]
    version: Optional[str]
    raw_data: dict = field(default_factory=dict)


class BaseScraper(ABC):
    PLATFORM_NAME: str = ""
    BASE_URL: str = ""

    # Retry wait times for 429/503 responses (seconds)
    _RETRY_WAITS = [30, 60, 120]

    def __init__(self, request_delay: float = 2.0, max_retries: int = 3, dry_run: bool = False):
        self.request_delay = request_delay
        self.max_retries = max_retries
        self.dry_run = dry_run
        self._last_request_time: float = 0.0
        self._client = httpx.Client(
            headers={
                "User-Agent": "SkillReportBot/1.0 (daily aggregator; contact: your@email.com)"
            },
            timeout=30.0,
            follow_redirects=True,
        )

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    def fetch_all_skills(self) -> list[RawSkill]:
        """Full crawl — return all skills as a list of RawSkill."""

    @abstractmethod
    def fetch_skill_detail(self, skill_id: str) -> Optional[RawSkillDetail]:
        """Fetch detail for a single skill by platform_skill_id."""

    @abstractmethod
    def fetch_trending(self) -> list[RawSkill]:
        """Fetch the current trending / leaderboard list (top ~100)."""

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def _log_start(self, method: str) -> None:
        logger.info(f"[{self.PLATFORM_NAME}] {method} started")

    def _log_done(self, method: str, count: int) -> None:
        logger.info(f"[{self.PLATFORM_NAME}] {method} done — {count} items")

    # ------------------------------------------------------------------
    # HTTP + rate-limit
    # ------------------------------------------------------------------

    def _rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self.request_delay:
            time.sleep(self.request_delay - elapsed)

    def _get(self, url: str, params: Optional[dict] = None) -> Optional[httpx.Response]:
        """Rate-limited GET with exponential backoff on 429/503. Returns None on failure."""
        self._rate_limit()
        waits = [0] + self._RETRY_WAITS[: self.max_retries - 1]
        for attempt, wait in enumerate(waits):
            if wait:
                logger.warning(
                    f"[{self.PLATFORM_NAME}] retry {attempt}/{self.max_retries}, waiting {wait}s"
                )
                time.sleep(wait)
            try:
                resp = self._client.get(url, params=params)
                self._last_request_time = time.monotonic()
                if resp.status_code in (429, 503):
                    logger.warning(
                        f"[{self.PLATFORM_NAME}] HTTP {resp.status_code} on {url}"
                    )
                    if attempt >= len(waits) - 1:
                        return None
                    continue
                resp.raise_for_status()
                return resp
            except httpx.HTTPStatusError as exc:
                logger.warning(f"[{self.PLATFORM_NAME}] HTTP error {exc.response.status_code} on {url}")
                return None
            except httpx.RequestError as exc:
                logger.warning(f"[{self.PLATFORM_NAME}] Request error on {url}: {exc}")
                if attempt >= len(waits) - 1:
                    return None
        return None

    def close(self) -> None:
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
