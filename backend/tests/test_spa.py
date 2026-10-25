"""The built frontend served by the backend: files, the app for any route, cache headers."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.spa import SpaFiles


def test_spa_files(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "assets" / "index-abc.js").write_text("console.log(1)")
    app = FastAPI()
    app.mount("/", SpaFiles(directory=tmp_path, html=True))
    client = TestClient(app)

    js = client.get("/assets/index-abc.js")
    assert js.text == "console.log(1)" and "immutable" in js.headers["cache-control"]
    for path in ("/", "/game/3", "/join/abc"):
        page = client.get(path)
        assert page.text == "<html>app</html>" and page.headers["cache-control"] == "no-cache"
    # A missing API path or asset is an error, not the app.
    assert client.get("/api/nothing").status_code == 404
    assert client.get("/assets/gone.js").status_code == 404
