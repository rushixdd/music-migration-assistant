from pathlib import Path

from rich.console import Console
from ytmusicapi import setup

console = Console()


class AuthService:

    def run(self):

        auth_file = Path("config") / "headers_auth.json"
        auth_file.parent.mkdir(exist_ok=True)

        console.rule("[bold cyan]YouTube Music Authentication[/bold cyan]")

        console.print(
            """
1. Open https://music.youtube.com

2. Login.

3. Press F12.

4. Open Network tab.

5. Click a request like

   youtubei/v1/browse

   OR

   youtubei/v1/account/account_menu

6. Open the Headers tab.

7. Scroll to Request Headers.

8. Select ALL request headers.

9. Copy them as plain text.

10. Paste them below.

Finish with:

CTRL+Z
ENTER
"""
        )

        try:

            setup(
                filepath=str(auth_file),
                headers_raw=None,
            )

            console.print()

            console.print("[green]Authentication successful.[/green]")

            console.print(auth_file)

        except Exception as ex:

            console.print()

            console.print(f"[red]Authentication failed[/red]\n{ex}")