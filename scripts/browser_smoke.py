#!/usr/bin/env python3
"""Exercise the submission UI across the required responsive browser matrix."""

from __future__ import annotations

import json
import os

# This harness launches only the fixed local interpreter command below.
import subprocess  # nosec B404
import sys
import tempfile
from pathlib import Path

from capture_screenshots import ROOT, free_port, wait_ready

VIEWPORTS = [(360, 800), (390, 844), (430, 932), (768, 1024), (1440, 900)]
OUTPUT = ROOT / "metrics" / "browser_report.json"


def main() -> None:
    from playwright.sync_api import sync_playwright

    port = free_port()
    url = f"http://127.0.0.1:{port}"
    results: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory() as directory:
        environment = os.environ.copy()
        environment["FASAL_ENV"] = "test"
        environment["FASAL_DB_PATH"] = str(Path(directory) / "browser-smoke.db")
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
                for width, height in VIEWPORTS:
                    context = browser.new_context(
                        viewport={"width": width, "height": height},
                        reduced_motion="reduce",
                        service_workers="allow",
                    )
                    page = context.new_page()
                    console_problems: list[str] = []
                    page_errors: list[str] = []
                    page.on(
                        "console",
                        lambda message, problems=console_problems: problems.append(message.text)
                        if message.type in {"warning", "error"}
                        else None,
                    )
                    page.on(
                        "pageerror",
                        lambda error, errors=page_errors: errors.append(str(error)),
                    )
                    page.goto(url, wait_until="networkidle")
                    page.locator("#market-name").wait_for(state="visible")
                    overflow = page.evaluate(
                        "document.documentElement.scrollWidth > "
                        "document.documentElement.clientWidth"
                    )
                    undersized = page.locator(
                        "button, input, select, textarea, summary, a"
                    ).evaluate_all(
                        """elements => elements.filter(el => {
                          const r = el.getBoundingClientRect();
                          const s = getComputedStyle(el);
                          return s.visibility !== 'hidden' && s.display !== 'none' &&
                            r.width > 0 && r.height > 0 && (r.width < 44 || r.height < 44);
                        }).map(el => ({tag: el.tagName, id: el.id, text: el.textContent.trim()}))"""
                    )
                    assert not overflow, f"horizontal overflow at {width}x{height}"
                    assert not undersized, f"undersized controls at {width}x{height}: {undersized}"
                    assert not console_problems, console_problems
                    assert not page_errors, page_errors
                    results.append(
                        {
                            "viewport": f"{width}x{height}",
                            "horizontal_overflow": False,
                            "undersized_controls": 0,
                            "console_problems": 0,
                        }
                    )
                    context.close()

                context = browser.new_context(
                    viewport={"width": 390, "height": 844},
                    reduced_motion="reduce",
                    service_workers="allow",
                )
                page = context.new_page()
                page.goto(url, wait_until="networkidle")
                page.locator("#market-name").wait_for(state="visible")
                language = page.locator("#language-select")
                language.select_option("hi")
                assert page.locator("html").get_attribute("lang") == "hi"
                language.select_option("kn")
                assert page.locator("html").get_attribute("lang") == "kn"
                language.select_option("en")
                judge_button = page.locator("#judge-mode-button")
                judge_button.click()
                assert page.locator("#judge-timer").text_content() == "STEP"
                for control in ("pause", "restart", "skip", "prev", "next"):
                    page.locator(f"#judge-{control}").click()
                page.keyboard.press("Escape")
                assert page.locator("#judge-overlay").is_hidden()
                assert page.evaluate("document.activeElement.id") == "judge-mode-button"
                page.locator("#evidence-button").click()
                assert page.locator("#receipt-digest").text_content().startswith("SHA-256 ")
                page.locator("#compare-button").click()
                assert page.locator("#comparison-section").is_visible()
                context.close()
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
    report = {
        "classification": "local_engineering_measurement",
        "viewports": results,
        "interactive_contract": "passed",
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
