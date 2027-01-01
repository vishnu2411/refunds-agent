"""Run once with the local demo stopped. Keep all backups outside Git."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from refunds.policy import SEED, load_orders


def reset(directory: Path) -> Path:
    orders = json.loads(SEED.read_text(encoding="utf-8"))
    for order in orders["orders"]:
        order["refunds"] = []
    directory.mkdir(exist_ok=True)
    backup = directory / "backups" / datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True)
    staged = backup / "fresh.json"
    staged.write_text(
        json.dumps(orders, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    fresh = load_orders(staged)
    if fresh != {
        key: replace(order, refunds=()) for key, order in load_orders().items()
    }:
        raise ValueError("Unexpected change to order data")
    moved = []
    try:
        for name in ("claims.db", "provider.db", "chat.db", "orders.json"):
            for suffix in ("", "-wal", "-shm", "-journal"):
                source = directory / (name + suffix)
                if source.exists():
                    source.rename(backup / source.name)
                    moved.append(source)
        staged.rename(directory / "orders.json")
    except OSError:
        for source in reversed(moved):
            (backup / source.name).rename(source)
        raise
    return backup


if __name__ == "__main__":
    print("Reset complete. Backup:", reset(SEED.parent / "instance"))
