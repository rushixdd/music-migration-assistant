from mma.providers.youtube_music_provider import YoutubeMusicProvider
from mma.utils.metadata_cleaner import clean_title

provider = YoutubeMusicProvider()

provider.debug_search("Tum Mile")

provider.close()