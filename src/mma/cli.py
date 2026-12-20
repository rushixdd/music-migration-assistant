from functools import wraps

import typer
import sqlite3

from mma.providers.youtube_music_provider import ServiceError
from mma.services.playlist_service import export_playlist

from mma.commands.db import app as db_app
from mma.services.auth_service import AuthService
from mma.services.match_service import MatchService
from mma.services.review_service import ReviewService
from mma.services.scan_service import ScanService
from mma.services.select_service import SelectService
from mma.services.setup_service import SetupService

app = typer.Typer(
    name="music",
    help="Music Migration Assistant",
    no_args_is_help=True,
    rich_markup_mode="rich",
    pretty_exceptions_show_locals=False,
)


def handled(func):
    @wraps(func)
    def run(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (ServiceError, FileNotFoundError) as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(1) from None
        except sqlite3.Error as exc:
            typer.echo(f"Database error ({exc}). Run music scan to initialize.", err=True)
            raise typer.Exit(1) from None
    return run


@app.command()
@handled
def playlist(name: str, apply: bool = typer.Option(False, "--apply"), playlist_id: str | None = None, assigned_only: bool = False):
    """Preview selected videos. Use --apply to create or resume a playlist."""
    export_playlist(name, apply, playlist_id, assigned_only=assigned_only)



@app.command()
@handled
def catalog():
    """Fetch public catalog years for selected music IDs."""
    from mma.services.catalog import refresh_catalog
    refresh_catalog()


@app.command()
@handled
def fingerprint(online: bool = typer.Option(False, "--online")):
    """Compare local audio. Use --online for unresolved AcoustID lookups."""
    from mma.services.fingerprint_service import run
    run(online)


@app.command()
@handled
def web(port: int = typer.Option(8765, min=1, max=65535)):
    """Review matches in a local browser."""
    from mma.web import serve
    serve(port)


@app.command()
@handled
def report():
    """Export selections and unresolved songs to a local CSV."""
    from mma.services.report_service import write_report
    typer.echo(str(write_report()))


@app.command()
@handled
def doctor():
    """Check the local environment."""
    from pathlib import Path
    from mma.config import load_config
    from mma.providers.youtube_music_provider import AUTH_FILE
    config = load_config()
    typer.echo(f"Library directory available: {Path(config.library_path).is_dir()}")
    typer.echo(f"Database present: {Path(config.database_path).is_file()}")
    typer.echo(f"Authentication file present: {AUTH_FILE.is_file()}")


@app.command()
@handled
def setup():
    """Initialize the project."""
    SetupService().run()


@app.command()
@handled
def scan():
    """Scan music library."""
    ScanService().run()

@app.command()
@handled
def authenticate(curl: bool = typer.Option(False, "--curl", help="Read a copied YouTube Music cURL request from standard input.")):
    """Authenticate with YouTube Music."""
    AuthService().run(curl)

@app.command()
@handled
def match(refresh: bool = False, expand: bool = False):
    """Match songs with YouTube Music."""
    MatchService().run(refresh, expand)

@app.command()
@handled
def select():
    """
    Auto select best matches.
    """
    SelectService().run()

@app.command()
@handled
def review():
    """
    Review songs requiring manual selection.
    """
    ReviewService().run()

app.add_typer(
    db_app,
    name="db",
)
