"""Konfigurasi path, limit, dan keyword WHMCS."""

import os


def _load_dotenv(path: str = ".env") -> None:
    """Loader .env minimal (tanpa dependency python-dotenv) - cuma
    KEY=value per baris, # untuk komentar, baris kosong dilewati. Tidak
    menimpa environment variable yang sudah di-set lewat cara lain
    (shell/CI), itu selalu menang."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            if key and key not in os.environ:
                os.environ[key] = value.strip()


_load_dotenv()

# Concurrency & timeout (.env: SEMAPHORE_LIMIT, TIMEOUT_MS)
SEMAPHORE_LIMIT = int(os.environ.get("SEMAPHORE_LIMIT", "25"))
TIMEOUT_MS = int(os.environ.get("TIMEOUT_MS", "10000"))

# Direktori & file
LOG_DIR = "logs"
RESULTS_DIR = "results"
DATA_TELE_DIR = "data-folder"
SUCCESS_DIR_PREFIX = os.path.join(RESULTS_DIR, "SUCCESS")
SSIAPA_DIR_PREFIX = os.path.join(RESULTS_DIR, "SSIAPA")
WHMCS_DIR = os.path.join(RESULTS_DIR, "whmcs-result")
WHMCS_SUCCESS_FILE = os.path.join(WHMCS_DIR, "success.txt")
WHMCS_DATA_FILE = os.path.join(WHMCS_DIR, "data.txt")
HOST_FILE = os.path.join(LOG_DIR, "host_formatted.txt")
CHECKED_ACCOUNTS_FILE = os.path.join(LOG_DIR, "checked_accounts.txt")
KEYWORD_WHMCS_FILE = os.path.join(LOG_DIR, "keyword", "keyword-whmcs.txt")

# Screenshot sukses/SSIAPA (.env: SCREENSHOT_ENABLED - true/false)
SCREENSHOT_ENABLED = os.environ.get("SCREENSHOT_ENABLED", "true").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)

# Browser viewport (.env: VIEWPORT_WIDTH, VIEWPORT_HEIGHT)
VIEWPORT = {
    "width": int(os.environ.get("VIEWPORT_WIDTH", "1280")),
    "height": int(os.environ.get("VIEWPORT_HEIGHT", "800")),
}

# Jalankan browser headless atau tidak (.env: HEADLESS - true/false)
HEADLESS = os.environ.get("HEADLESS", "true").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)

# Chromium launch args
# --disable-blink-features=AutomationControlled: matikan navigator.webdriver
# di level Blink (lebih kuat dari override lewat JS) - sinyal otomasi paling
# klasik yang diperiksa anti-bot. Lihat app/browser.py::apply_stealth untuk
# evasions JS tambahan (plugins, chrome.runtime, dst) yang menutupi sisanya.
# Jangan tambah override User-Agent custom di sini/context - UA Chromium asli
# (bawaan Playwright) selalu konsisten dengan fingerprint-nya sendiri; UA
# hardcode basi justru jadi sinyal mismatch (riset: mr4sepgood-main/docs/
# logs/bot-detection-fixes.md).
BROWSER_ARGS = [
    "--disable-gpu",
    "--disable-dev-shm-usage",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-blink-features=AutomationControlled",
]

# Idle loop interval, detik (.env: IDLE_SLEEP_SECONDS)
IDLE_SLEEP_SECONDS = int(os.environ.get("IDLE_SLEEP_SECONDS", "15"))

# Worker MDCP (opsional) - tarik file kredensial dari Master Data Control
# Panel ke data-folder/ otomatis. Kosongkan MDCP_URL/MDCP_API_KEY (.env) untuk
# nonaktifkan total - jalur manual taruh file ke data-folder/ tetap berfungsi
# apa adanya, tidak terpengaruh (lihat app/mdcp_runner.py).
MDCP_URL = os.environ.get("MDCP_URL", "").strip()
MDCP_API_KEY = os.environ.get("MDCP_API_KEY", "").strip()
MDCP_CATEGORY = os.environ.get("MDCP_CATEGORY", "extracted").strip()
MDCP_FOLDER = os.environ.get("MDCP_FOLDER", "extract_target").strip()
MDCP_BATCH_SIZE = int(os.environ.get("MDCP_BATCH_SIZE", "10"))
MDCP_POLL_INTERVAL = int(os.environ.get("MDCP_POLL_INTERVAL", "10"))


def mdcp_configured() -> bool:
    return bool(MDCP_URL and MDCP_API_KEY)


# Tabel Data Host (opsional) - kirim tiap akun SUKSES/SSIAPA ke panel MDCP
# sebagai baris {"url", "user", "password"}, selain tetap ditulis ke data.txt
# lokal seperti biasa. SUCCESS dan SSIAPA punya tabel (dan API key) sendiri-
# sendiri di panel - key tabel terpisah total dari MDCP_API_KEY di atas (yang
# dipakai untuk Files API), tidak bisa dipakai saling tukar. Kosongkan salah
# satu/kedua MDCP_TABLE_KEY_* untuk nonaktifkan pengiriman kategori itu saja.
MDCP_TABLE_KEY_SUCCESS = os.environ.get("MDCP_TABLE_KEY_SUCCESS", "").strip()
MDCP_TABLE_KEY_SSIAPA = os.environ.get("MDCP_TABLE_KEY_SSIAPA", "").strip()


def mdcp_table_configured(category: str) -> bool:
    """category: 'success' atau 'ssiapa'."""
    if category == "success":
        return bool(MDCP_URL and MDCP_TABLE_KEY_SUCCESS)
    if category == "ssiapa":
        return bool(MDCP_URL and MDCP_TABLE_KEY_SSIAPA)
    return False


def load_whmcs_keywords() -> set[str]:
    """Muat keyword WHMCS admin dari file konfigurasi."""
    keywords: set[str] = set()
    if not os.path.exists(KEYWORD_WHMCS_FILE):
        return keywords

    with open(KEYWORD_WHMCS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                keywords.add(line.lower())
    return keywords
