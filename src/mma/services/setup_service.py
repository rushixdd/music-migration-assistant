from pathlib import Path

from rich.console import Console
from rich.prompt import Confirm
from rich.prompt import IntPrompt
from rich.prompt import Prompt

from mma.config import AppConfig
from mma.config import save_config
from mma.database.db import initialize_database


console = Console()


class SetupService:

    def run(self) -> None:

        console.rule("[bold cyan]Music Migration Assistant Setup[/bold cyan]")

        library = Prompt.ask("Music library path")

        archive = Prompt.ask(
            "Archive path",
            default="./archive",
        )

        confidence = IntPrompt.ask(
            "Minimum match confidence",
            default=95,
        )

        workers = IntPrompt.ask(
            "Parallel workers",
            default=8,
        )

        fingerprint = Confirm.ask(
            "Enable audio fingerprinting?",
            default=True,
        )

        config = AppConfig(
            library_path=str(Path(library)),
            archive_path=str(Path(archive)),
            minimum_match_confidence=confidence,
            parallel_workers=workers,
            enable_fingerprinting=fingerprint,
        )

        save_config(config)

        initialize_database(config.database_path)

        Path(config.logs_path).mkdir(exist_ok=True)

        Path(config.reports_path).mkdir(exist_ok=True)

        console.print()

        console.print("[green]✓ Configuration saved[/green]")

        console.print("[green]✓ Database initialized[/green]")

        console.print("[green]✓ Setup complete[/green]")