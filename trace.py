"""Read-only support view of chat decisions and provider attempts."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def trace(directory: Path, conversation: str | None = None):
    with closing(sqlite3.connect(f"file:{directory}/chat.db?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute(
            "SELECT * FROM turns WHERE ? IS NULL OR conversation=? ORDER BY rowid",
            (conversation, conversation),
        ):
            request = json.loads(row["payload"])
            response = json.loads(row["response"] or "{}")
            if not conversation and not response.get("case"):
                continue
            event = {
                "time": row["created"],
                "conversation": row["conversation"],
                "turn": row["turn"],
                "text": request["text"],
                "response": response,
            }
            key = response.get("evidence", {}).get("key")
            if key:
                with closing(
                    sqlite3.connect(f"file:{directory}/claims.db?mode=ro", uri=True)
                ) as claims:
                    event["payments"] = claims.execute(
                        "SELECT created_at,event FROM events WHERE key=? ORDER BY rowid",
                        (key,),
                    ).fetchall()
                    event["settlement"] = claims.execute(
                        "SELECT status,receipt FROM claims WHERE key=?", (key,)
                    ).fetchone()
            yield event


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="List support cases or inspect one conversation."
    )
    parser.add_argument("conversation", nargs="?")
    args = parser.parse_args()
    for record in trace(Path("instance"), args.conversation):
        print(json.dumps(record, indent=2, ensure_ascii=False))
