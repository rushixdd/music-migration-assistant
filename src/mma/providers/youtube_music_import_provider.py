import re
from enum import Enum

from playwright.sync_api import TimeoutError

from mma.providers.browser import Browser


class PlaylistAddResult(Enum):

    ADDED = "ADDED"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    FAILED = "FAILED"


class YoutubeMusicImportProvider:

    def __init__(self):

        self.browser = Browser()

        self.browser.start()

        self.browser.ensure_login()

        self.page = self.browser.current_page

    def close(self):

        self.browser.stop()

    def open_song(
        self,
        video_id: str,
    ):

        self.page.goto(
            f"https://music.youtube.com/watch?v={video_id}",
            wait_until="networkidle",
        )

        self.page.wait_for_selector(
            "ytmusic-player-page",
            timeout=15000,
        )

    def open_action_menu(self):
        queue_item = self.page.locator(
            "ytmusic-player-queue-item"
        ).first

        queue_item.wait_for()

        # Make the 3-dot button visible
        queue_item.hover()

        button = queue_item.get_by_role(
            "button",
            name="Action menu",
        )

        button.wait_for()

        button.click()

        self.page.locator(
            "ytmusic-menu-popup-renderer"
        ).wait_for()

    def open_save_to_playlist(self):

        self.page.get_by_role(
            "menuitem",
            name="Save to playlist",
        ).click()

        self.page.wait_for_selector(
            "ytmusic-add-to-playlist-renderer",
            timeout=10000,
        )

    def choose_playlist(
        self,
        playlist_name: str,
    ):

        dialog = self.page.locator(
            "ytmusic-add-to-playlist-renderer"
        )

        playlist = dialog.locator(
            "ytmusic-playlist-add-to-option-renderer"
        ).filter(
            has_text=playlist_name,
        )

        playlist.click()

    def wait_for_toast(self):

        toast = self.page.locator(
            "tp-yt-paper-toast.paper-toast-open"
        )

        toast.wait_for(
            state="visible",
            timeout=10000,
        )

        return (
            toast.locator("#text")
            .inner_text()
            .strip()
        )

    def add_song(
        self,
        video_id: str,
        playlist_name: str,
    ):

        print("Opening song...")
        self.open_song(video_id)

        print("Opening action menu...")
        self.open_action_menu()

        print("Opening Save to playlist...")
        self.open_save_to_playlist()

        print("Selecting playlist...")
        self.choose_playlist(
            playlist_name,
        )

        print("Waiting for toast...")
        message = self.wait_for_toast()

        print(message)

        if message.startswith("Saved to"):

            return PlaylistAddResult.ADDED

        if "already in the playlist" in message:

            return PlaylistAddResult.ALREADY_EXISTS

        return PlaylistAddResult.FAILED

    def debug_import(
        self,
        video_id: str,
        playlist_name: str,
    ):

        result = self.add_song(
            video_id,
            playlist_name,
        )

        print(result)