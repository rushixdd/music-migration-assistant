import typer
from rich.console import Console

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
)

console = Console()


@app.command()
def doctor():
    """Check the local environment."""
    console.print("[green]Doctor command is working.[/green]")


@app.command()
def setup():
    """Initialize the project."""
    SetupService().run()


@app.command()
def scan():
    """Scan music library."""
    ScanService().run()

@app.command()
def authenticate():
    """Authenticate with YouTube Music."""
    AuthService().run()

@app.command()
def match():
    """Match songs with YouTube Music."""
    MatchService().run()

@app.command()
def select():
    """
    Auto select best matches.
    """
    SelectService().run()

@app.command()
def review():
    """
    Review songs requiring manual selection.
    """
    ReviewService().run()
    
app.add_typer(
    db_app,
    name="db",
)