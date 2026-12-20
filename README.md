# Music Migration Assistant

Use Python 3.13+ and run the commands from the project root. Install with
`uv sync --locked` and activate the virtual environment, or prefix each command with `uv run`.

```sh
music setup
music scan
music match --refresh
music select
music review
music report
music playlist "Local favourites"
```

Skip setup if already configured. Scan again after upgrading or changing the library.
The scanner reads audio recursively and tracks the latest scan in SQLite.
It uses tags first, then assumes filenames like `01 Artist - Title.mp3` or
`01_Artist_-_Title.mp3`. Unreadable files are reported and excluded.
Search sends song information to YouTube Music. Audio files stay local.

Use plain `music match` to resume. Use `music match --expand` to refresh
unresolved results while retaining earlier options. If the best catalog match
scores below 80, the app also searches videos. Use the Music and Videos
filters above the suggestions to compare results and duration differences.
Videos remain manual choices. Refresh replaces unselected results on successful
searches. Older unselected results initially score zero until refreshed.
Existing selections survive refresh and unchanged rescans, including old automatic
choices. Inspect the preview before applying. The confidence threshold defaults
to 95 with a safety floor of 80. Gaps under three points require review.
Scores are heuristics. Use `r` to supply a different query for unclear or missing results.

The report command saves one row per active file in the reports directory. Review rows show only the leading candidate. The CSV includes local paths and should be kept private.

## Audio identification

Run `music fingerprint` after scanning. FFmpeg must include the Chromaprint
muxer. The command reads up to 120 seconds of each active recording except
set-aside tracks, caches the fingerprint in SQLite and never edits the file.
Refresh the browser and open Audio matches to compare tracks with matching
fingerprints and durations within three seconds. Shared intros can be misleading.
Different encodings or edits can also cause missed matches.

Optional online identification uses your own AcoustID application key. Enter it in the hidden terminal prompt or set the
ACOUSTID_API_KEY environment variable. See https://acoustid.org/webservice
for registration and usage terms. Run `music fingerprint --online` to send
fingerprints and durations of unresolved tracks to AcoustID over HTTPS.
No audio, file names or local paths are uploaded. MusicBrainz credits come
from the lookup result. Only results scoring at least 0.90 and leading other
identities by at least 0.05 are used. Open a track and click Search identified
track to preview suggestions, or run `music match --refresh` to rerun all
unresolved searches. Existing selections are preserved. Successful lookups,
including uncertain and empty responses, are cached until the file changes.

## Review in a browser

Run `music web` and visit http://127.0.0.1:8765 on the same computer.
Use `music web --port 8766` if that port is occupied. Stop the server with Ctrl+C.
The local player reads MP3s from the configured library. Listen opens YouTube
Music in another tab. Search again sends the edited query to YouTube Music.
Catalog tracks are labeled Music and ranked ahead of videos. Confidence orders
each group. Saved choices stay pinned. Videos and unknown types require a
manual decision. The labels use YouTube Music metadata, not the URL hostname.
Pasted links show Unknown if the metadata lookup cannot identify the type.
To correct a match, open the track under Selected or To review, paste a public
YouTube or YouTube Music video URL, and click Preview link. Check the title
and channel, then click Use this link. Preview alone leaves the selection unchanged.
Choosing a result saves it immediately to the same SQLite database as the CLI.
Next navigates without saving. Skip, Reject track and Unavailable move unselected
tracks to Set aside and exclude them from automatic selection until restored.
Reject video hides a single suggestion for that track across searches. Restore
suggestions brings them back. The browser remembers the last track, tab and sort.
Play loads a YouTube embed on demand. If embedding is unavailable, use Listen.
Space toggles local audio, 1-9 select the displayed matches in order, S skips,
the arrow keys navigate and U undoes the last selection or track status change.

Exact files compares equal-sized files using SHA-256. Differences in tags or
encoding change the hash. In Duplicates, groups marked ! have local durations
more than ten seconds apart. This is a review flag, not evidence of a wrong match.
No files are removed or merged.

Undo reverses the last selection
change until the page reloads. Use Selected to revisit previous decisions.
Back up progress writes a verified SQLite snapshot to the backups folder beside
your database. Duplicates groups local files sharing a video. Compare recordings
and change only incorrect links. Repeated IDs count once in a playlist.

### Classify tracks

Run `music catalog` to cache missing catalog years using selected YouTube Music IDs.
Open Classify tracks from track review. It shows one row per unassigned ID.
The local playlist samples beside the database are snapshots. Some playlists
are partial or missing. An exact ID match in an eligible destination or a
Bollywood marker with agreeing album and year evidence can qualify for High.
Release dates can refer to reissues. Soundtrack-only and conflicting clues
require manual review. These are rules, not calibrated probabilities.

Filter by playlist or confidence and inspect the evidence. Approve visible
high-confidence tracks saves only unedited high suggestions in the filter.
Editing a destination checks its row. Save checked includes checked rows across
filters. Both actions back up SQLite and save local assignments only. Existing
plans are excluded. Return to track review to change approved plans.
Original bollywood songs, rare gems and Truck driver core are source collections.
Suggestions do not create, link, move or remove YouTube playlists. Review the
destination ID before importing to avoid creating a second playlist with the
same name.

### Local migration dashboard

Select a dashboard count to open that queue. Use No destination to plan
playlists for selected tracks. Add locally saves an assignment for the YouTube
ID, shared by all local copies. You can add multiple destinations. Changing
the selected ID switches to that recording's plan. Removing an assignment
does not change anything on YouTube.

Playlist import defaults to assigned tracks once any assignments exist.
Check the exact name and scope. Queue filters never restrict the import.
For CLI previews use music playlist "Name" --assigned-only. A name alone
does not discover an existing YouTube playlist. To link an existing owned
playlist, use the CLI with --playlist-id and --assigned-only on the first import.
The app's authenticated API session is separate from your signed-in Edge tab.

Membership checked counts files whose selected video was found in every
assigned playlist on its last API check. Browser-only imports do not provide
this evidence. The CSV report includes destination names and check times.
This is historical membership information. It does not prove the recording
is correct or still playable. The application never deletes local audio.
Database backups protect review data only. Back up your music separately.

Run music authenticate first for writes. Confirm creation makes a private
playlist. Confirm update adds missing videos to the saved playlist. A verified
local backup runs before each import. Closing the dialog keeps the job running.
After an interruption, preview the same name again and confirm to resume.
Progress counts processed selections, including videos already present. The
final check verifies remote membership. Correcting a match locally does not
remove a previously imported video from YouTube.

## Write a playlist

In Chrome or Edge, sign in at music.youtube.com, open F12 > Network, reload,
and right-click a request to music.youtube.com/youtubei/v1/browse. Choose
Copy > Copy as cURL (bash). Copy as cURL (cmd) also works for Chrome's
standard quoted format. Keep this clipboard content private. In PowerShell
from the project root, use the following command without pasting the request.

```powershell
Get-Clipboard -Raw | .venv\Scripts\python.exe main.py authenticate --curl
```

The app parses the headers locally and validates the session before replacing
the saved login. It does not execute the copied command. Clear the sensitive
clipboard entry and any clipboard history afterwards.

Alternatively run `music authenticate` in a private terminal and follow the prompt.
The signed-in browser request headers are sensitive and visible during paste.
Keep the local config directory private. Reauthenticate when the session expires.

```sh
music playlist "Local favourites" --apply
```

Only --apply enables writes. The preview is local and lists all selected video IDs,
including any already present remotely. A new playlist is private. The same name
in the same database resumes the saved playlist ID. To target an existing owned
playlist, supply `--playlist-id PL...` on first use. The app adds missing IDs only
and never removes existing entries. Different videos of the same recording can
still appear twice. Avoid concurrent imports.

After an interrupted add, rerun the same command. After uncertain creation,
check YouTube and attach the playlist with --playlist-id. If no playlist exists,
use a new name. The integration uses the unofficial ytmusicapi client and can
break when YouTube changes its responses.

Run offline tests with `python -m unittest discover -s tests -v`.

### Batch import from signed-in Edge on Windows

Run `python main.py web` and open **Edge import**. Use the default Microsoft Edge
profile signed in to the intended YouTube Music account with the English UI.
The local Python and PowerShell scripts use Windows accessibility controls.
No AI service, copied cookies or cURL commands are needed.

1. Choose **Preview in Edge**. This reads remote playlists and writes a local CSV.
   Check the account, exact destination names, aliases and counts. A missing
   playlist could also mean the library did not load fully. If a playlist already
   exists, refresh the library and preview again before allowing creation.
2. Review skipped destinations. If the number of readable video links differs
   from the displayed track count, that playlist is excluded. Resolve unavailable
   entries or loading issues in YouTube Music and preview again.
3. Confirm private creation if needed and click **Import** to start live writes.
   Leave the desktop unlocked, keep the server running and avoid editing the
   playlists or assignments during the job. Dedicated windows open repeatedly
   and may play audio briefly. Large imports can take hours.
4. Use **Pause** to stop between operations. After a pause, error or rate limit,
   wait for YouTube Music to recover and preview again. The importer checks
   current membership before adding missing video IDs. It never retries an
   uncertain save automatically. If creation was interrupted, confirm the exact
   playlist exists in the account before resuming.

A database backup is saved before live changes. See `reports/edge-*.csv`
for attempts and verification results. A submitted save is provisional until
the playlist is read back (every ten saves or at the end of a playlist).
Membership does not verify playback or the exact recording. Original files
are never deleted. YouTube Music interface changes can interrupt automation.
