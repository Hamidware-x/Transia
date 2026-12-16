"""GitHub update check: SemVer comparison, stable-only selection, error mapping. No network."""
import pytest

from transia import __version__
from transia.core import updater as u
from transia.engines.errors import AuthError, EngineError, NetworkError, RateLimitError, ServerError


def rel(tag, pre=False, draft=False, url=None):
    return {"tag_name": tag, "prerelease": pre, "draft": draft, "name": f"Transia {tag}",
            "html_url": url or f"https://github.com/FarjadShp/Transia/releases/tag/{tag}"}


def test_current_version_parses():
    assert __version__ == "0.6.0" and u.parse_version(__version__) == u.SemVer(0, 6, 0)


@pytest.mark.parametrize("a,b", [("0.2.0", "0.1.0"), ("v0.10.0", "0.9.9"), ("1.0.0", "1.0.0-rc.1"), ("1.0.0-rc.2", "1.0.0-rc.1"),
                                 ("1.0.0-rc.1", "1.0.0-beta.11"), ("1.0.0-beta.11", "1.0.0-beta.2"), ("1.0.0-beta", "1.0.0-alpha"),
                                 ("Transia-0.2.1", "0.2.0")])
def test_semver_ordering(a, b):
    assert u.parse_version(a) > u.parse_version(b)


def test_garbage_versions_are_rejected():
    assert u.parse_version("nightly") is None and u.parse_version("") is None


def test_newer_stable_is_reported_with_both_versions():
    r = u.evaluate("0.2.0", [rel("v0.1.0"), rel("v0.3.0"), rel("v0.2.5")])
    assert r.status == "available" and r.latest == "0.3.0" and r.current == "0.2.0"
    assert "0.3.0" in r.message and "0.2.0" in r.message and r.url.startswith("https://github.com/FarjadShp/Transia/")


def test_same_or_older_means_up_to_date():
    assert u.evaluate("0.2.0", [rel("v0.2.0"), rel("v0.1.0")]).status == "up_to_date"
    assert u.evaluate("0.3.0", [rel("v0.2.0")]).status == "up_to_date"                  # a dev build ahead of the releases


def test_prereleases_and_drafts_are_never_offered():
    rels = [rel("v0.9.0", pre=True), rel("v0.8.0", draft=True), rel("v0.7.0-beta.1"), rel("v0.2.1")]
    assert u.evaluate("0.2.0", rels).latest == "0.2.1"
    assert u.evaluate("0.2.0", rels[:3]).status == "up_to_date" or u.evaluate("0.2.0", rels[:3]).status == "no_release"
    assert u.evaluate("0.2.0", rels[:3]).status == "no_release"


def test_foreign_release_url_is_replaced_by_the_official_page():
    r = u.evaluate("0.1.0", [rel("v0.2.0", url="https://evil.example/x")])
    assert r.url == u.RELEASES_URL


class FakeHttp:
    def __init__(self, out): self.out, self.urls = out, []
    def get_json(self, url, headers=None, timeout=None):
        self.urls.append(url)
        if isinstance(self.out, Exception):
            raise self.out
        return self.out


@pytest.mark.parametrize("exc,word", [(NetworkError("x"), "اتصال"), (RateLimitError("x"), "درخواست"), (AuthError("403 rate limit exceeded"), "درخواست"),
                                      (ServerError("x"), "سرور"), (EngineError("خطای درخواست (404)"), "پیدا نشد")])
def test_every_failure_becomes_a_readable_result(exc, word):
    r = u.check("0.2.0", FakeHttp(exc))
    assert r.status in ("error", "no_release") and word in r.message


def test_check_uses_only_the_official_repo_api():
    h = FakeHttp([rel("v0.3.0")])
    assert u.check("0.2.0", h).status == "available"
    assert h.urls == [u.API_URL] and "FarjadShp/Transia" in h.urls[0]
    assert u.check("0.2.0", FakeHttp({"not": "a list"})).status == "error"


def test_controller_is_asynchronous_and_auto_check_is_opt_in(tmp_path):
    pytest.importorskip("PySide6")
    import time

    from PySide6.QtCore import QCoreApplication
    from transia.core.config import Settings
    app = QCoreApplication.instance() or QCoreApplication([])
    s = Settings(tmp_path / "s.json")
    c = u.UpdateController(s, "0.2.0", http=FakeHttp([rel("v0.3.0")]))
    assert c.maybe_auto_check() is False and c.last is None                    # default: no automatic network traffic
    got = []
    c.finished.connect(got.append)
    s.set("updates.auto_check", True, save=False)
    assert c.maybe_auto_check() is True
    end = time.time() + 5
    while not got and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    assert got and got[0].status == "available" and not c.busy


def test_no_repository_yet_means_no_network_call():
    u.set_repo("")
    class Boom:
        def get_json(self, *a, **k):
            raise AssertionError("must not be called")
    r = u.check("0.3.0", Boom())
    assert r.status == "no_release" and r.message


def test_the_repository_may_be_given_as_a_web_address():
    u.set_repo("https://github.com/someone/Transia.git/")
    assert u.REPO == "someone/Transia" and u.API_URL == "https://api.github.com/repos/someone/Transia/releases?per_page=30"


def test_the_published_repository_is_configured():
    from transia import GITHUB_REPO
    assert GITHUB_REPO == "Hamidware-x/Transia"                                    # "nothing is configured" must never come back
    keep = u.REPO
    try:
        u.set_repo(GITHUB_REPO)
        assert u.REPO and u.RELEASES_URL == "https://github.com/Hamidware-x/Transia/releases"
    finally:
        u.set_repo(keep)


def test_a_newer_copy_than_the_newest_release_is_told_so():
    res = u.evaluate("0.6.0", [{"tag_name": "v0.3.0", "prerelease": False, "draft": False, "html_url": "https://github.com/x/y/releases/tag/v0.3.0"}])
    assert res.status == "up_to_date" and "0.6.0" in res.message and "0.3.0" in res.message
    same = u.evaluate("0.3.0", [{"tag_name": "v0.3.0", "prerelease": False, "draft": False}])
    assert same.status == "up_to_date" and "0.5" not in same.message
