from collections import defaultdict
from hashlib import file_digest
from pathlib import Path


def identical_files(db, library):
    root = Path(library).expanduser().resolve()
    groups = defaultdict(list)
    failed = []
    rows = db.execute("""
        SELECT id,path,size FROM songs WHERE active=1 AND size IN (
            SELECT size FROM songs WHERE active=1 GROUP BY size HAVING count(*)>1
        )
    """)
    for row in rows:
        try:
            path = Path(row["path"]).resolve()
            if not path.is_relative_to(root) or path.stat().st_size != row["size"]:
                failed.append(row["id"])
                continue
            with path.open("rb") as audio:
                digest = file_digest(audio, "sha256").digest()
            groups[digest].append(row["id"])
        except OSError:
            failed.append(row["id"])
    return {"groups": [ids for ids in groups.values() if len(ids)>1], "failed": failed}
