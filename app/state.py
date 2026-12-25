"""State global async-safe: counter, lock, dedup WHMCS."""

import asyncio
import os

from app.config import WHMCS_DATA_FILE

counter_lock = asyncio.Lock()
screenshot_counter = 0
check_counter = 0
total_tasks = 0
whmcs_saved_urls: set[str] = set()


def init_whmcs_saved_urls() -> None:
    """Muat URL WHMCS yang sudah pernah disimpan ke data.txt."""
    if not os.path.exists(WHMCS_DATA_FILE):
        return

    with open(WHMCS_DATA_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                whmcs_saved_urls.add(line.split("|")[0])


def reset_round_counters(task_count: int) -> None:
    """Reset counter untuk satu putaran pengecekan."""
    global check_counter, total_tasks
    check_counter = 0
    total_tasks = task_count
