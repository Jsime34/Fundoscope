import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fundoscope.api.web import HASHED_CACHE, PAGE_CACHE, serve_web_app

INDEX = "<!doctype html><title>Fundoscope</title>"


@pytest.fixture
def build(tmp_path):
    """A small web app build: the page, a hashed script, and a file at the root."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX, encoding="utf-8")
    (dist / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not for the web", encoding="utf-8")
    return dist


def client_for(folder):
    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"pong": True}

    served = serve_web_app(app, folder)
    return served, TestClient(app)


@pytest.mark.parametrize("path", ["/", "/valle/majes", "/some/page"])
def test_the_page_answers_every_path_that_is_not_a_file(build, path):
    served, client = client_for(build)

    response = client.get(path)

    assert served
    assert response.status_code == 200
    assert response.text == INDEX
    assert response.headers["cache-control"] == PAGE_CACHE


def test_files_of_the_build_are_served_and_hashed_ones_kept_for_a_year(build):
    _, client = client_for(build)

    script = client.get("/assets/index-abc123.js")
    icon = client.get("/favicon.svg")

    assert script.text == "console.log(1)"
    assert script.headers["cache-control"] == HASHED_CACHE
    assert icon.text == "<svg/>"
    assert icon.headers["cache-control"] == PAGE_CACHE


def test_api_routes_still_answer_and_unknown_ones_stay_a_404(build):
    _, client = client_for(build)

    assert client.get("/api/ping").json() == {"pong": True}
    assert client.get("/api/nothing").status_code == 404
    assert client.get("/api").status_code == 404


def test_a_path_outside_the_build_gets_the_page(build):
    _, client = client_for(build)

    response = client.get("/..%2Fsecret.txt")

    assert response.text == INDEX


def test_without_a_build_nothing_is_served(tmp_path):
    served, client = client_for(tmp_path / "missing")

    assert not served
    assert client.get("/").status_code == 404
    assert client.get("/api/ping").json() == {"pong": True}
