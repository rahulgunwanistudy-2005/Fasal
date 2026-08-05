#!/usr/bin/env python3
from __future__ import annotations

import os
import socket

# This harness launches only the fixed local interpreter command below.
import subprocess  # nosec B404
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "submission" / "assets" / "screenshots"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_ready(url: str, process: subprocess.Popen) -> None:
    for _ in range(80):
        if process.poll() is not None:
            raise RuntimeError("screenshot server exited before becoming ready")
        try:
            with urlopen(f"{url}/health", timeout=0.5) as response:  # nosec B310
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("screenshot server did not become ready")


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Install requirements-dev.txt and run 'python -m playwright install chromium'."
        ) from exc

    OUTPUT.mkdir(parents=True, exist_ok=True)
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as directory:
        environment = os.environ.copy()
        environment["FASAL_DB_PATH"] = str(Path(directory) / "screenshots.db")
        # The argument vector contains no user-controlled values.
        server = subprocess.Popen(  # nosec B603
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_ready(url, server)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, channel="chromium")
                context = browser.new_context(
                    viewport={"width": 1440, "height": 900},
                    color_scheme="light",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                page = context.new_page()
                page.goto(url, wait_until="networkidle")
                page.locator("#market-name").wait_for(state="visible")
                page.add_style_tag(
                    content="*,*::before,*::after{animation:none!important;transition:none!important}"
                )
                page.screenshot(path=OUTPUT / "01-farmer-input.png", full_page=False)
                page.locator("#receipt-panel").screenshot(path=OUTPUT / "02-decision-receipt.png")
                page.get_by_role("button", name="Compare all three plans").click()
                page.locator("#comparison-section").screenshot(
                    path=OUTPUT / "03-risk-comparison.png"
                )
                page.get_by_role("button", name="Run Judge Mode").click()
                page.locator("#judge-overlay").screenshot(path=OUTPUT / "04-judge-mode.png")
                page.get_by_role("button", name="Close judge mode").click()
                page.get_by_role("button", name="Open evidence drawer").click()
                page.locator("#evidence-section").screenshot(path=OUTPUT / "06-evidence-drawer.png")
                page.locator("#backtest-section").screenshot(path=OUTPUT / "07-evidence-chart.png")
                page.locator(".architecture-section").screenshot(
                    path=OUTPUT / "08-decision-flow.png"
                )
                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(url, wait_until="networkidle")
                page.locator("#market-name").wait_for(state="visible")
                page.add_style_tag(
                    content=(
                        "*,*::before,*::after{animation:none!important;transition:none!important}"
                        ".topbar,.toast{display:none!important}"
                    )
                )
                page.locator("#receipt-panel").screenshot(path=OUTPUT / "05-mobile-receipt.png")
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
    print(f"captured 8 screenshots in {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
