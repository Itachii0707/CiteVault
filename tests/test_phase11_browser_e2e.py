"""Phase 11 real headless-Chrome Playwright E2E verification on D: drive."""

from __future__ import annotations

import os
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
DIST_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.skipif(not CHROME_EXE.is_file() or not DIST_DIR.is_dir(), reason="Chrome or built frontend/dist missing")
def test_browser_e2e_navigation_theme_palette_upload_and_mobile(tmp_path):
    from playwright.sync_api import sync_playwright

    # Isolate SQLite + Chroma + workspaces strictly inside tmp_path (on D: drive)
    os.environ["SQLITE_DB_PATH"] = str(tmp_path / "e2e.db")
    os.environ["CHROMA_PERSIST_DIR"] = str(tmp_path / "chroma")
    os.environ["WORKSPACES_DIR"] = str(tmp_path / "workspaces")
    os.environ["APP_OFFLINE_MODE"] = "true"

    from src.api.main import app as api_app

    spa = FastAPI()
    for route in api_app.routes:
        spa.router.routes.append(route)
    spa.router.lifespan_context = api_app.router.lifespan_context

    assets_dir = DIST_DIR / "assets"
    if assets_dir.is_dir():
        spa.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @spa.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        candidate = DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(DIST_DIR / "index.html")

    port = _free_port()
    config = uvicorn.Config(spa, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "Uvicorn E2E server did not start in time"

    base_url = f"http://127.0.0.1:{port}"
    console_errors: list[str] = []
    failed_requests: list[str] = []

    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(tmp_path / "chrome_profile"),
                executable_path=str(CHROME_EXE),
                headless=True,
                viewport={"width": 1440, "height": 900},
                args=[
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on(
                "response",
                lambda res: failed_requests.append(f"{res.status} {res.url}") if res.status >= 400 else None,
            )

            # 1. Overview dashboard + system diagnostics
            page.goto(f"{base_url}/overview", wait_until="networkidle")
            page.get_by_role("heading", name="Overview").wait_for()
            page.get_by_text("Local AI & Offline Diagnostics").wait_for()

            # 2. Settings theme switch Light -> Dark -> Light
            page.goto(f"{base_url}/settings", wait_until="networkidle")
            page.get_by_role("heading", name="Settings").wait_for()
            page.get_by_role("button", name="Dark").click()
            assert "dark" in (page.locator("html").get_attribute("class") or "")
            page.get_by_role("button", name="Light").click()
            assert "dark" not in (page.locator("html").get_attribute("class") or "")

            # 3. Command Palette via Ctrl+K
            page.keyboard.press("Control+k")
            palette_input = page.get_by_placeholder("Jump to screen, workspace, repository, document, or chat...")
            palette_input.wait_for()
            palette_input.fill("Product Showcase")
            page.keyboard.press("Enter")
            page.get_by_text("Offline-First Local Execution").wait_for()

            # 4. Upload document via API/UI and inspect full chunks in Documents page
            sample_file = tmp_path / "e2e_notes.md"
            sample_file.write_text("# E2E Heading\nCiteVault verifies uploads and chunks end-to-end.\n", encoding="utf-8")
            page.goto(f"{base_url}/upload", wait_until="networkidle")
            page.locator('input[type="file"]').set_input_files(str(sample_file))
            page.get_by_text("e2e_notes.md").wait_for()
            page.get_by_text("chunks").first.wait_for()

            page.goto(f"{base_url}/documents", wait_until="networkidle")
            page.get_by_text("e2e_notes.md").wait_for()
            page.get_by_role("button", name="Inspect chunks for e2e_notes.md").click()
            page.get_by_role("button", name="Show Full Chunks").click()
            page.get_by_text("CiteVault verifies uploads and chunks end-to-end.").wait_for()

            # 5. Chat scope pills & responsive mobile check
            page.goto(f"{base_url}/chat", wait_until="networkidle")
            for mode in ("All", "Docs", "Code", "Auto"):
                page.get_by_role("button", name=mode, exact=True).wait_for()
            page.get_by_role("button", name="Auto", exact=True).click()

            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(f"{base_url}/chat", wait_until="networkidle")
            chat_overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            assert chat_overflow is False, "Horizontal overflow detected on mobile /chat viewport"

            page.goto(f"{base_url}/overview", wait_until="networkidle")
            overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            assert overflow is False, "Horizontal overflow detected on mobile viewport"

            # 6. Repositories modal + AST symbols & outgoing imports inspector
            page.set_viewport_size({"width": 1280, "height": 800})
            sample_repo = tmp_path / "e2e_repo"
            sample_repo.mkdir()
            (sample_repo / "helper.py").write_text("def greet() -> str:\n    return 'hi'\n", encoding="utf-8")
            (sample_repo / "main.py").write_text("from helper import greet\n\ndef run() -> str:\n    return greet()\n", encoding="utf-8")
            page.goto(f"{base_url}/repositories", wait_until="networkidle")
            page.get_by_role("button", name="Add Repository").first.click()
            page.get_by_placeholder("D:\\path\\to\\local\\repository").fill(str(sample_repo))
            page.get_by_role("button", name="Index Codebase").click()
            page.get_by_text("e2e_repo", exact=True).wait_for()
            page.locator("button", has_text="main.py").first.click()
            page.get_by_text("Symbols & Imports").wait_for()
            page.get_by_text("helper.py").first.wait_for()

            context.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)

    assert console_errors == [], f"Console errors observed: {console_errors}"
    assert failed_requests == [], f"HTTP >=400 responses observed: {failed_requests}"
