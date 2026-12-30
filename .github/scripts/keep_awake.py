#!/usr/bin/env python3
"""Open the Streamlit Community Cloud app in a real browser and wake it if needed.

Plain HTTP requests only fetch the static shell, so this uses Playwright.
Community Cloud currently renders the app inside the /~/+/ iframe; the sleep
screen and wake-up button can appear on the wrapper page or in a frame.
"""
from __future__ import annotations

import re
import sys
import time

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

APP_URL = "https://jasper-stock-risk.streamlit.app/"
WAKE_RE = re.compile(r"get this app back up", re.I)
SLEEP_RE = re.compile(r"gone to sleep|zzz+|get this app back up", re.I)
READY_MARKERS = ("J台股看盤", "我的最愛", "重新整理")
LOAD_TIMEOUT_S = 90
WAKE_TIMEOUT_S = 180


def frame_text(frame) -> str:
    try:
        return frame.inner_text("body") or ""
    except Exception:
        return ""


def find_wake_button(page):
    for frame in page.frames:
        for locator in (
            frame.get_by_role("button", name=WAKE_RE),
            frame.get_by_text(WAKE_RE),
        ):
            try:
                if locator.count() > 0 and locator.first.is_visible():
                    return locator.first
            except Exception:
                continue
    return None


def page_is_awake(page) -> bool:
    for frame in page.frames:
        text = frame_text(frame)
        if any(marker in text for marker in READY_MARKERS):
            return True
    return False


def page_is_sleeping(page) -> bool:
    if find_wake_button(page) is not None:
        return True
    for frame in page.frames:
        if SLEEP_RE.search(frame_text(frame)):
            return True
    return False


def wait_until(page, predicate, timeout_s: int) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if predicate(page):
            return True
        page.wait_for_timeout(1000)
    return predicate(page)


def main() -> int:
    print(f"Opening {APP_URL} in headless Chromium")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        try:
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=120_000)
        except PlaywrightTimeout:
            print("Timed out loading the app URL", file=sys.stderr)
            browser.close()
            return 1

        ready = wait_until(page, lambda p: page_is_sleeping(p) or page_is_awake(p), LOAD_TIMEOUT_S)
        if not ready:
            print("Neither the wake-up screen nor the app UI appeared", file=sys.stderr)
            browser.close()
            return 1

        if page_is_sleeping(page) and not page_is_awake(page):
            button = find_wake_button(page)
            if button is None:
                print("Sleep screen detected but wake-up button was not found", file=sys.stderr)
                browser.close()
                return 1
            print("App is sleeping; clicking the wake-up button")
            button.click()
            if not wait_until(page, page_is_awake, WAKE_TIMEOUT_S):
                print("Wake-up button was clicked but the app did not load", file=sys.stderr)
                browser.close()
                return 1
            print("App woke up and loaded")
        else:
            print("App was already awake")

        # Keep the browser session open briefly so the visit is a real websocket session.
        page.wait_for_timeout(15_000)
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
