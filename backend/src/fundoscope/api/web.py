"""The built web app (`frontend/dist`), served by the API in the Docker image.

`docker compose up` runs the API, the job worker, and the web app in one container, so the
browser talks to one origin, as it does through the Vite dev server's proxy in development.
A GET that no API route answers gets the file of the build at that path, or `index.html`: the
page reads the path itself (`/valle/<slug>` is the valley dashboard).
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

# Vite names the files in assets/ after their content, so a browser may keep them for a year.
HASHED_DIR = "assets/"
HASHED_CACHE = "public, max-age=31536000, immutable"
PAGE_CACHE = "no-cache"


def serve_web_app(app: FastAPI, folder: Path) -> bool:
    """Serve the build in `folder` for every GET that no route registered before answers.

    Call it after the API routes. Paths under `/api/` that match no route stay a 404.

    Returns:
        False, and nothing is served, when `folder` has no `index.html` (the API alone, as in
        development, where the Vite dev server serves the page).
    """
    root = folder.resolve()
    index = root / "index.html"
    if not index.is_file():
        return False

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            cache = HASHED_CACHE if path.startswith(HASHED_DIR) else PAGE_CACHE
            return FileResponse(file, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": PAGE_CACHE})

    return True
