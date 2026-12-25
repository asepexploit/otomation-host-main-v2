"""Orkestrasi Worker MDCP: tarik batch file -> tunggu diproses checker ->
hapus file lokal -> tarik batch berikutnya. Loop 24/7 terpisah dari loop
utama di app/runner.py, tapi SATU PUTARAN penuh (tarik -> proses -> hapus)
dijalankan sinkron di dalam loop utama - tidak ada tarikan baru selama
batch yang sedang berjalan belum tuntas semua akunnya."""

import os

from colorama import Fore

from app.config import (
    DATA_TELE_DIR,
    MDCP_API_KEY,
    MDCP_BATCH_SIZE,
    MDCP_CATEGORY,
    MDCP_FOLDER,
    MDCP_TABLE_KEY_SSIAPA,
    MDCP_TABLE_KEY_SUCCESS,
    MDCP_URL,
    mdcp_table_configured,
)
from app.mdcp_client import MdcpClient, pull_batch, send_row_with_retry

_client: MdcpClient | None = None
_table_client_success: MdcpClient | None = None
_table_client_ssiapa: MdcpClient | None = None


def _get_client() -> MdcpClient:
    global _client
    if _client is None:
        _client = MdcpClient(MDCP_URL, MDCP_API_KEY)
    return _client


def _get_table_client(category: str) -> MdcpClient:
    """category: 'success' atau 'ssiapa' - masing-masing pakai API key tabel
    sendiri, jadi mengarah ke tabel panel yang berbeda."""
    global _table_client_success, _table_client_ssiapa
    if category == "success":
        if _table_client_success is None:
            # Timeout pendek (beda dari default 300s MdcpClient, yang dibuat
            # untuk transfer file besar) - baris tabel kecil, dan ini dipakai
            # tiap akun SUKSES/SSIAPA, jadi network lambat/hang tidak boleh
            # menahan lama meski sudah dilempar ke thread terpisah.
            _table_client_success = MdcpClient(MDCP_URL, MDCP_TABLE_KEY_SUCCESS, timeout=10)
        return _table_client_success
    if _table_client_ssiapa is None:
        _table_client_ssiapa = MdcpClient(MDCP_URL, MDCP_TABLE_KEY_SSIAPA, timeout=10)
    return _table_client_ssiapa


def send_to_table(category: str, url: str, user: str, password: str, label: str = "") -> bool:
    """Kirim satu akun SUKSES/SSIAPA ke Tabel Data Host kategori terkait.
    Tidak melakukan apa-apa (return False) kalau key tabel kategori itu
    kosong di .env - fitur ini sepenuhnya opsional per kategori."""
    if not mdcp_table_configured(category):
        return False
    return send_row_with_retry(_get_table_client(category), url, user, password, label=label)


def pull_mdcp_batch() -> list[str]:
    """Tarik sampai MDCP_BATCH_SIZE file dari folder antrian MDCP ke
    data-folder/. Return list path lokal yang berhasil ditarik (kosong
    kalau antrian MDCP sedang kosong atau semua gagal)."""
    os.makedirs(DATA_TELE_DIR, exist_ok=True)
    saved = pull_batch(_get_client(), MDCP_CATEGORY, MDCP_FOLDER, DATA_TELE_DIR, MDCP_BATCH_SIZE)
    if saved:
        print(Fore.CYAN + f"[*] MDCP: {len(saved)} file ditarik ke {DATA_TELE_DIR}/")
    return [str(p) for p in saved]


def cleanup_local_batch(paths: list[str]) -> None:
    """Hapus file lokal (data-folder/) yang barusan ditarik dari MDCP,
    SETELAH semua akun di dalamnya selesai diproses checker. File di sisi
    MDCP sendiri tidak pernah disentuh di sini - auto delete-nya diatur dari
    panel MDCP (toggle per folder)."""
    removed = 0
    for path in paths:
        try:
            os.remove(path)
            removed += 1
        except FileNotFoundError:
            pass
        except Exception as exc:
            print(Fore.YELLOW + f"[!] MDCP: gagal hapus file lokal {path}: {exc}")

    if removed:
        print(Fore.CYAN + f"[*] MDCP: {removed} file lokal dibersihkan dari {DATA_TELE_DIR}/")
