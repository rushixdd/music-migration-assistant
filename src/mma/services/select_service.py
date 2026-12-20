from rich.console import Console

from mma.config import load_config
from mma.database.db import get_connection
from mma.repositories.match_repository import MatchRepository


class SelectService:

    def __init__(self):

        config = load_config()

        self.threshold = config.minimum_match_confidence
        connection = get_connection(
            config.database_path,
        )

        self.repository = MatchRepository(
            connection,
        )

        self.console = Console()

    def run(self):

        selected, review = self.repository.auto_select(
            threshold=self.threshold,
        )

        self.repository.connection.close()
        self.console.print()

        self.console.print(
            f"Selected : {selected}"
        )

        self.console.print(
            f"Review   : {review}"
        )