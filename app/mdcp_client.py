"""Client Master Data Control Panel (MDCP) — tarik file kredensial dari folder
antrian MDCP (kategori `extracted`, folder `extract_target` secara default)
ke `data-folder/` lokal. Dipakai hanya kalau MDCP_URL + MDCP_API_KEY diisi di
.env — kalau kosong, modul ini tidak dipanggil sama sekali (lihat
app/runner.py), checker tetap jalan murni lokal seperti sebelumnya.

Juga dipakai untuk arah sebaliknya: kirim tiap akun SUKSES/SSIAPA ke Tabel
Data Host di panel (lihat send_row_with_retry & app/checker.py) - fitur
terpisah, key API-nya sendiri (MDCP_TABLE_KEY_SUCCESS/MDCP_TABLE_KEY_SSIAPA),
tidak bisa dipakai saling tukar dengan MDCP_API_KEY (Files API) di atas.

Port dari MasterDataControlPanel/docs/examples/mdcp_client.py (requests),
dipangkas ke bagian yang dipakai di sini: list -> download -> confirm/fail.
Auto delete di sisi MDCP (toggle per-folder di panel) yang menentukan apakah
file sumbernya ikut terhapus di server - client ini tidak pernah menghapus
apa pun di MDCP sendiri.
"""

import hashlib
import os
import time
from pathlib import Path

import requests
from colorama import Fore

CHUNK = 1024 * 1024


class MdcpError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.status, self.code = status, code


class MdcpClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 300):
        self.base = base_url.rstrip("/") + "/api/v1"
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["X-API-Key"] = api_key

    def _request(self, method: str, path: str, **options) -> requests.Response:
        response = self.session.request(method, self.base + path, timeout=self.timeout, **options)
        if response.ok:
            return response
        try:
            error = response.json()["error"]
        except (ValueError, KeyError):
            error = {"code": "HTTP_ERROR", "message": f"Status {response.status_code}"}
        raise MdcpError(response.status_code, error["code"], error["message"])

    def list_files(self, category: str, folder: str | None, page_size: int = 100) -> list[dict]:
        """Satu halaman file tersedia, mulai dari yang paling lama."""
        print(Fore.CYAN + f"[*] MDCP: minta daftar file (category={category}, folder={folder})...")
        params = {"category": category, "folder": folder, "order": "oldest", "page_size": page_size}
        items = self._request("GET", "/files", params=params).json()["items"]
        print(Fore.CYAN + f"[*] MDCP: daftar file diterima ({len(items)} item)")
        return items

    def insert_rows(self, rows: list[dict]) -> list[dict]:
        """Titip data ke Tabel Data Host. Tabel ditentukan oleh API key-nya
        sendiri (key tabel, bukan key Files di atas)."""
        print(Fore.CYAN + f"[*] MDCP: kirim {len(rows)} baris ke Tabel Data Host...")
        result = self._request("POST", "/tables/rows", json={"rows": rows}).json()
        print(Fore.CYAN + "[*] MDCP: baris diterima panel")
        return result

    def download(self, file: dict, folder: str | Path) -> Path:
        """Download, verifikasi checksum, simpan, lalu confirm. Nama diberi
        awalan ID (8 karakter) supaya tidak saling menimpa antar file MDCP
        yang kebetulan punya nama sama."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{file['id'][:8]}_{Path(file['name']).name}"
        partial = target.with_name(target.name + ".part")
        digest = hashlib.sha256()

        print(Fore.CYAN + f"[*] MDCP: download {file.get('name')} (id={file['id'][:8]})...")
        with self._request("GET", f"/files/{file['id']}/download", stream=True) as response:
            transfer = response.headers["X-Transfer-ID"]
            try:
                with partial.open("wb") as out:
                    for chunk in response.iter_content(CHUNK):
                        out.write(chunk)
                        digest.update(chunk)
                    out.flush()
                    os.fsync(out.fileno())
                if digest.hexdigest() != response.headers["X-Checksum-SHA256"]:
                    raise OSError("Checksum tidak cocok, file rusak saat transfer")
                os.replace(partial, target)
            except Exception as error:
                partial.unlink(missing_ok=True)
                print(Fore.YELLOW + f"[!] MDCP: download gagal, lapor fail transfer {transfer}...")
                self._request("POST", f"/transfers/{transfer}/fail", json={"reason": str(error)[:300]})
                raise
        # File sudah aman di disk lokal sebelum server diizinkan menghapusnya.
        print(Fore.CYAN + f"[*] MDCP: file tersimpan di {target}, konfirmasi transfer {transfer}...")
        self._request("POST", f"/transfers/{transfer}/confirm", json={"sha256": digest.hexdigest()})
        print(Fore.GREEN + f"[*] MDCP: {file.get('name')} selesai (confirmed)")
        return target


def send_row_with_retry(
    client: MdcpClient,
    url: str,
    user: str,
    password: str,
    label: str = "",
    attempts: int = 3,
    delay: float = 2.0,
) -> bool:
    """Kirim satu baris {"url", "user", "password"} (tanpa nomor) ke Tabel
    Data Host milik `client`. Retry sampai `attempts` kali dengan jeda
    `delay` detik antar percobaan kalau gagal (network/panel down), lalu
    menyerah dan cuma print warning - tidak pernah melempar exception ke
    pemanggil, supaya kegagalan kirim ke panel tidak menggagalkan penulisan
    data.txt lokal atau menghentikan checker."""
    row = {"url": url, "user": user, "password": password}
    for attempt in range(1, attempts + 1):
        try:
            print(Fore.CYAN + f"[*] MDCP: kirim baris Tabel Data Host {label} (percobaan {attempt}/{attempts})...")
            client.insert_rows([row])
            print(Fore.GREEN + f"[*] MDCP: baris {label} terkirim ke Tabel Data Host")
            return True
        except Exception as exc:
            print(Fore.YELLOW + f"[!] MDCP: percobaan {attempt}/{attempts} gagal kirim baris {label}: {exc}")
            if attempt < attempts:
                time.sleep(delay)
            else:
                print(Fore.YELLOW + f"[!] MDCP: gagal kirim baris Tabel Data Host {label}: {exc}")
    return False


def pull_batch(client: MdcpClient, category: str, folder: str, dest_dir: str, batch_size: int) -> list[Path]:
    """Tarik sampai `batch_size` file dari folder antrian MDCP ke `dest_dir`
    lokal. File yang gagal didownload (lock/hilang di server) dilewati, tidak
    menghentikan batch - sisanya tetap dicoba. Return list path lokal yang
    berhasil disimpan (bisa kurang dari batch_size kalau antrian lebih
    sedikit atau sebagian gagal)."""
    try:
        items = client.list_files(category=category, folder=folder, page_size=batch_size)
    except Exception as exc:
        print(Fore.YELLOW + f"[!] MDCP: gagal ambil daftar file: {exc}")
        return []

    saved: list[Path] = []
    for item in items[:batch_size]:
        try:
            saved.append(client.download(item, dest_dir))
        except MdcpError as exc:
            if exc.code in ("FILE_LOCKED", "FILE_GONE"):
                print(Fore.YELLOW + f"[!] MDCP: lewati {item.get('name')} ({exc.code})")
                continue
            print(Fore.YELLOW + f"[!] MDCP: gagal download {item.get('name')}: {exc}")
        except Exception as exc:
            print(Fore.YELLOW + f"[!] MDCP: gagal download {item.get('name')}: {exc}")

    return saved
