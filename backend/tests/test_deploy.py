from app.config import Settings


def test_local_settings_are_never_unsafe() -> None:
    assert Settings(dev_login=True, debug=True).unsafe() == []


def test_public_address_refuses_dev_login_and_plain_cookies() -> None:
    problems = Settings(public_url="https://frolls.example", dev_login=True, debug=False).unsafe()
    assert len(problems) == 2
    assert any("DEV_LOGIN" in p for p in problems)
    assert any("COOKIE_SECURE" in p for p in problems)


def test_public_address_with_production_settings_is_fine() -> None:
    prod = Settings(
        public_url="https://frolls.example", cookie_secure=True, dev_login=False, debug=False
    )
    assert prod.unsafe() == []


def test_playtest_hosting_may_keep_the_dev_login() -> None:
    playtest = Settings(
        public_url="https://frolls.example",
        dev_login=True,
        dev_login_public=True,
        cookie_secure=True,
        debug=False,
    )
    assert playtest.unsafe() == []


def test_host_database_urls_get_the_asyncpg_driver() -> None:
    for url in ("postgres://u:p@h/db", "postgresql://u:p@h/db"):
        assert Settings(database_url=url).database_url == "postgresql+asyncpg://u:p@h/db"
    same = "postgresql+asyncpg://u:p@h/db"
    assert Settings(database_url=same).database_url == same


def test_render_address_is_the_public_url(monkeypatch) -> None:
    monkeypatch.delenv("FROLLS_PUBLIC_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://frolls.onrender.com")
    assert Settings(_env_file=None).public_url == "https://frolls.onrender.com"
