import sqlite3

import typer
from rich.console import Console
from rich.table import Table

from mma.config import load_config

console = Console()


app = typer.Typer()


@app.command()
def stats():

    config = load_config()

    conn = sqlite3.connect(config.database_path)

    songs = conn.execute(
        "SELECT COUNT(*) FROM songs WHERE active=1"
    ).fetchone()[0]

    matched = conn.execute(
        """
        SELECT COUNT(DISTINCT song_id)
        FROM youtube_matches WHERE song_id IN (SELECT id FROM songs WHERE active=1)
        """
    ).fetchone()[0]

    candidates = conn.execute(
        """
        SELECT COUNT(*)
        FROM youtube_matches WHERE song_id IN (SELECT id FROM songs WHERE active=1)
        """
    ).fetchone()[0]

    table = Table(title="Database Statistics")

    table.add_column("Metric")
    table.add_column("Value")

    table.add_row("Songs", str(songs))
    table.add_row("Matched Songs", str(matched))
    table.add_row("Candidate Rows", str(candidates))
    table.add_row("Unmatched Songs", str(songs - matched))

    console.print(table)
    conn.commit()
    conn.close()


@app.command()
def tables():

    config = load_config()

    conn = sqlite3.connect(config.database_path)

    rows = conn.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type='table'
        ORDER BY name
        """
    ).fetchall()

    for row in rows:

        console.print(row[0])
    conn.commit()
    conn.close()


@app.command()
def query(sql: str):

    config = load_config()

    conn = sqlite3.connect(config.database_path)
    conn.row_factory = sqlite3.Row

    cursor = conn.execute(sql)

    conn.commit()

    try:
        rows = cursor.fetchall()
    except sqlite3.ProgrammingError:
        rows = []

    if rows:

        table = Table()

        for col in rows[0].keys():
            table.add_column(col)

        for row in rows:
            table.add_row(
                *[str(v) for v in row]
            )

        console.print(table)

    else:

        console.print("[green]Query executed successfully.[/green]")

    conn.close()