from app.config import Settings


def test_local_settings_are_never_unsafe() -> None:
    assert Settings(dev_login=True, debug=True).unsafe() == []


def test_public_address_refuses_dev_login_and_plain_cookies() -> None:
    problems = Settings(public_url="https://frolls.example", dev_login=True, debug=False).unsafe()
    assert len(problems) == 2
    assert any("DEV_LOGIN" in p for p in problems)
    assert any("COOKIE_SECURE" in p for p in problems)


def test_public_address_with_production_settings_is_fine() -> None:
    prod = Settings(public_url="https://frolls.example", cookie_secure=True, dev_login=False,
                    debug=False)
    assert prod.unsafe() == []
