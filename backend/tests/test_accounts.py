"""Accounts: sign-in, games with invite links, per-game rooms, GDPR export and erasure."""

from fastapi.testclient import TestClient

from app import auth
from app.config import settings
from app.game import rooms
from tests.test_game import WS, recv

COLOR = "#a27dff"


def sign_in(client: TestClient, name: str) -> dict[str, str]:
    token = client.post("/api/auth/dev", json={"name": name}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def new_game(client: TestClient, headers: dict[str, str], name: str) -> dict:
    return client.post("/api/games", json={"name": name, "color": COLOR}, headers=headers).json()


def hello(ws, headers: dict[str, str], name: str = "Anyone", gm: bool = False) -> dict:
    token = headers["Authorization"][7:]
    ws.send_json(
        {"type": "hello", "token": token,
         "player": {"id": "ignored", "name": name, "color": COLOR, "is_gm": gm}}
    )  # fmt: skip
    return recv(ws, "welcome")


def test_dev_sign_in_and_me(client: TestClient) -> None:
    headers = sign_in(client, "Francis")
    assert client.get("/api/me", headers=headers).json()["name"] == "Francis"
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/auth/providers").json()["dev"] is True
    client.post("/api/auth/logout", headers=headers)
    assert client.get("/api/me", headers=headers).status_code == 401


def test_game_owner_is_gm_and_invited_players_join(client: TestClient) -> None:
    gm = sign_in(client, "Francis")
    created = new_game(client, gm, "Curse")
    game_id, code = created["id"], created["invite_code"]
    games = client.get("/api/games", headers=gm).json()
    assert any(g["id"] == game_id and g["is_gm"] for g in games)

    aria = sign_in(client, "Aria")
    info = client.get(f"/api/invite/{code}").json()
    assert info == {"game_id": game_id, "name": "Curse", "gm": "Francis"}
    joined = client.post(f"/api/invite/{code}/join", json={"color": COLOR}, headers=aria)
    assert joined.status_code == 200
    # Joining twice keeps one player.
    client.post(f"/api/invite/{code}/join", json={"color": COLOR}, headers=aria)

    with client.websocket_connect(f"{WS}?game={game_id}") as ws_gm:
        you = hello(ws_gm, gm, name="Pretender", gm=False)["you"]
        # Name and role come from the database, not from the hello.
        assert you["name"] == "Francis" and you["is_gm"] is True
        with client.websocket_connect(f"{WS}?game={game_id}") as ws_pl:
            you = hello(ws_pl, aria, gm=True)["you"]
            assert you["name"] == "Aria" and you["is_gm"] is False
    assert len(rooms.loaded(game_id).players) == 2

    # A new invite link revokes the old one.
    new = client.post(f"/api/games/{game_id}/invite", headers=gm).json()["invite_code"]
    assert new != code and client.get(f"/api/invite/{code}").status_code == 404


def test_rename_and_archive(client: TestClient) -> None:
    gm = sign_in(client, "Francis")
    created = new_game(client, gm, "Curse")
    game_id, code = created["id"], created["invite_code"]
    url = f"/api/games/{game_id}"
    renamed = client.patch(url, json={"name": "  Curse of Ash "}, headers=gm).json()
    assert renamed["name"] == "Curse of Ash"
    assert client.patch(url, json={"name": " "}, headers=gm).status_code == 422
    aria = sign_in(client, "Aria")
    assert client.patch(url, json={"archived": True}, headers=aria).status_code == 403

    client.patch(url, json={"archived": True}, headers=gm)
    entry = next(g for g in client.get("/api/games", headers=gm).json() if g["id"] == game_id)
    assert entry["archived"] is True and entry["name"] == "Curse of Ash"
    # Closed to new players, still open to its own.
    assert client.get(f"/api/invite/{code}").status_code == 410
    with client.websocket_connect(f"{WS}?game={game_id}") as ws:
        assert hello(ws, gm)["you"]["is_gm"] is True

    client.patch(url, json={"archived": False}, headers=gm)
    assert client.get(f"/api/invite/{code}").json()["name"] == "Curse of Ash"


def test_strangers_and_anonymous_are_refused(client: TestClient) -> None:
    gm = sign_in(client, "Francis")
    game_id = new_game(client, gm, "Curse")["id"]
    stranger = sign_in(client, "Mallory")
    with client.websocket_connect(f"{WS}?game={game_id}") as ws:
        player = {"id": "x", "name": "M", "color": COLOR, "is_gm": True}
        ws.send_json({"type": "hello", "token": stranger["Authorization"][7:], "player": player})
        assert "invite link" in recv(ws, "error")["detail"]
    with client.websocket_connect(f"{WS}?game={game_id}") as ws:
        ws.send_json({"type": "hello", "player": {"id": "x", "name": "M", "color": COLOR}})
        assert recv(ws, "error")["detail"] == "sign in first"
    assert client.delete(f"/api/games/{game_id}", headers=stranger).status_code == 403


def test_open_table_needs_dev_login_without_a_session(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "dev_login", False)
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "player": {"id": "p", "name": "A", "color": COLOR}})
        assert recv(ws, "error")["detail"] == "sign in first"


def test_oauth_callback_signs_in_with_a_cookie(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "discord_client_id", "id")
    monkeypatch.setattr(settings, "discord_client_secret", "secret")

    async def profile(provider, code):
        assert code == "abc"
        return "42", "Disco", "d@example.com", None

    monkeypatch.setattr(auth, "oauth_profile", profile)
    start = client.get("/api/auth/discord/start?next=/game/5", follow_redirects=False)
    assert start.status_code == 302 and "discord.com" in start.headers["location"]
    state = start.headers["location"].split("state=")[1].split("&")[0]
    back = client.get(f"/api/auth/discord/callback?code=abc&state={state}", follow_redirects=False)
    assert back.status_code == 302 and back.headers["location"].endswith("/game/5")
    assert client.get("/api/me").json()["name"] == "Disco"  # the cookie signs in
    bad = client.get("/api/auth/discord/callback?code=abc&state=forged", follow_redirects=False)
    assert bad.status_code == 400


def test_export_and_erasure(client: TestClient) -> None:
    gm = sign_in(client, "Francis")
    owned = new_game(client, gm, "Mine")
    other_gm = sign_in(client, "Bea")
    theirs = new_game(client, other_gm, "Theirs")
    client.post(f"/api/invite/{theirs['invite_code']}/join", json={"color": COLOR}, headers=gm)

    data = client.get("/api/me/export", headers=gm).json()
    assert {g["game"]["name"] for g in data["games"]} == {"Mine", "Theirs"}
    assert data["sign_ins"][0]["provider"] == "dev"

    assert client.delete("/api/me", headers=gm).json() == {"ok": True}
    assert client.get("/api/me", headers=gm).status_code == 401
    # My game is gone; in Bea's game my player stays, anonymised.
    assert client.get(f"/api/invite/{owned['invite_code']}").status_code == 404
    with client.websocket_connect(f"{WS}?game={theirs['id']}") as ws:
        welcome = hello(ws, other_gm)
        names = {p["name"] for p in welcome["players"]}
        assert "Former player" in names and "Francis" not in names
