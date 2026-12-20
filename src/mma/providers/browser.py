from pathlib import Path

from playwright.sync_api import (
    BrowserContext,
    Page,
    Playwright,
    sync_playwright,
)


class Browser:

    def __init__(self):

        self.playwright: Playwright | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None

    def start(self):

        if self.playwright:
            return

        self.playwright = sync_playwright().start()

        profile = Path("data") / "chrome-profile"

        profile.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.context = (
            self.playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile),
                channel="chrome",
                headless=False,
                viewport={
                    "width": 1600,
                    "height": 900,
                },
                args=[
                    "--start-maximized",
                    "--disable-blink-features=AutomationControlled",
                ],
                ignore_default_args=[
                    "--enable-automation",
                ],
            )
        )

        pages = self.context.pages

        if pages:

            self.page = pages[0]

        else:

            self.page = self.context.new_page()

        self.page.goto(
            "https://music.youtube.com",
            wait_until="networkidle",
        )

    def stop(self):

        if self.context:

            self.context.close()

            self.context = None

        if self.playwright:

            self.playwright.stop()

            self.playwright = None

    def ensure_login(self):

        self.page.goto(
            "https://music.youtube.com",
            wait_until="networkidle",
        )

        if "accounts.google.com" not in self.page.url:
            return

        print()
        print("=" * 80)
        print("You are not logged into YouTube Music.")
        print()
        print("Open this folder in Google Chrome:")
        print()
        print(Path("data") / "chrome-profile")
        print()
        print("Log into YouTube Music once.")
        print("Close Chrome.")
        print("Run the command again.")
        print("=" * 80)

        raise RuntimeError(
            "YouTube Music login required."
        )

    def goto(
        self,
        url: str,
    ):

        self.page.goto(
            url,
            wait_until="networkidle",
        )

    def locator(
        self,
        selector: str,
    ):

        return self.page.locator(selector)

    def click(
        self,
        selector: str,
    ):

        self.page.locator(selector).click()

    def fill(
        self,
        selector: str,
        value: str,
    ):

        self.page.locator(selector).fill(value)

    def press(
        self,
        key: str,
    ):

        self.page.keyboard.press(key)

    def wait(
        self,
        ms: int = 1000,
    ):

        self.page.wait_for_timeout(ms)

    @property
    def current_page(self):

        return self.page