"""Tests for dedup logic — no DB required."""

from pipeline.dedup import normalize_name, generate_fingerprint, _extract_github_repo
from scrapers.base import RawSkill


def _make_skill(name: str, github_url=None) -> RawSkill:
    return RawSkill(
        platform="test",
        platform_skill_id="x",
        name=name,
        author="",
        category="",
        description="",
        github_url=github_url,
        downloads=None,
        installs=None,
        stars=None,
        listed_at=None,
        raw_data={},
    )


class TestNormalizeName:
    def test_lowercase(self):
        assert normalize_name("MySkill") == "my skill"

    def test_dashes_to_spaces(self):
        assert normalize_name("my-skill") == "my skill"

    def test_underscores_to_spaces(self):
        assert normalize_name("my_skill") == "my skill"

    def test_mixed_separators(self):
        assert normalize_name("my-awesome_Skill") == "my awesome skill"

    def test_equivalent_names(self):
        assert normalize_name("my-skill") == normalize_name("my_skill")
        assert normalize_name("my_skill") == normalize_name("MySkill")
        assert normalize_name("my-skill") == normalize_name("MySkill")

    def test_extra_spaces_collapsed(self):
        assert normalize_name("  my   skill  ") == "my skill"


class TestExtractGithubRepo:
    def test_standard_url(self):
        assert _extract_github_repo("https://github.com/alice/my-skill") == "alice/my-skill"

    def test_trailing_slash(self):
        assert _extract_github_repo("https://github.com/alice/my-skill/") == "alice/my-skill"

    def test_with_subpath(self):
        assert _extract_github_repo("https://github.com/alice/my-skill/tree/main") == "alice/my-skill"

    def test_uppercase_normalised(self):
        assert _extract_github_repo("https://github.com/Alice/My-Skill") == "alice/my-skill"

    def test_non_github_returns_none(self):
        assert _extract_github_repo("https://gitlab.com/alice/skill") is None

    def test_invalid_url_returns_none(self):
        assert _extract_github_repo("not-a-url") is None


class TestGenerateFingerprint:
    def test_prefers_github_url(self):
        skill = _make_skill("My Skill", github_url="https://github.com/alice/my-skill")
        assert generate_fingerprint(skill) == "github:alice/my-skill"

    def test_falls_back_to_name(self):
        skill = _make_skill("My Skill")
        assert generate_fingerprint(skill) == "name:my skill"

    def test_github_url_normalised(self):
        s1 = _make_skill("A", github_url="https://github.com/Alice/Skill/tree/main")
        s2 = _make_skill("B", github_url="https://github.com/alice/skill/")
        assert generate_fingerprint(s1) == generate_fingerprint(s2)

    def test_name_fingerprint_normalised(self):
        s1 = _make_skill("my-skill")
        s2 = _make_skill("my_skill")
        s3 = _make_skill("MySkill")
        assert generate_fingerprint(s1) == generate_fingerprint(s2) == generate_fingerprint(s3)

    def test_different_names_differ(self):
        s1 = _make_skill("skill-a")
        s2 = _make_skill("skill-b")
        assert generate_fingerprint(s1) != generate_fingerprint(s2)
