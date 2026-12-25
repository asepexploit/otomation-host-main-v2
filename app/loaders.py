"""Helper I/O: muat history, target, dan antrean task."""

import os

import tldextract
from colorama import Fore

from app.config import (
    CHECKED_ACCOUNTS_FILE,
    DATA_TELE_DIR,
    HOST_FILE,
    LOG_DIR,
)
from app.credentials import parse_credential_line
from app.state import whmcs_saved_urls


def ensure_log_dir() -> None:
    os.makedirs(LOG_DIR, exist_ok=True)


def load_checked_accounts() -> set[str]:
    checked: set[str] = set()
    if not os.path.exists(CHECKED_ACCOUNTS_FILE):
        return checked

    with open(CHECKED_ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                checked.add(line)
    return checked


def load_targets() -> list[tuple[str, str]]:
    """Baca host_formatted.txt -> list (domain, url)."""
    targets: list[tuple[str, str]] = []
    with open(HOST_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if "->" not in line:
                continue
            try:
                domain_part, url_part = line.split("->", 1)
                targets.append((domain_part.strip(), url_part.strip()))
            except ValueError:
                continue
    return targets


def find_credential_files(base_domain: str) -> list[str]:
    """Cari SEMUA file kredensial di data-folder yang cocok dengan base
    domain (mis. "example" cocok untuk example_login_pass.txt,
    example_login_pass_001.txt, example_login_pass_002.txt, dst - satu
    domain boleh punya banyak file batch, semuanya ikut dibaca, bukan
    cuma yang pertama ketemu)."""
    matches: list[str] = []
    try:
        for fname in sorted(os.listdir(DATA_TELE_DIR)):
            if base_domain in fname.lower() and fname.endswith(".txt"):
                matches.append(os.path.join(DATA_TELE_DIR, fname))
    except Exception as e:
        print(Fore.RED + f"Gagal membaca folder {DATA_TELE_DIR}: {e}")
    return matches


def collect_tasks(
    targets: list[tuple[str, str]],
    checked_accounts: set[str],
    whmcs_keywords: set[str],
) -> tuple[list[tuple[str, str, str, str]], set[tuple[str, str, str, str]]]:
    """
    Mapping kredensial ke target dan identifikasi data baru.

    Returns:
        tasks_to_run: (domain, url, username, password)
        whmcs_check_urls: (domain, admin_url, username, password)
    """
    tasks_to_run: list[tuple[str, str, str, str]] = []
    whmcs_check_urls: set[tuple[str, str, str, str]] = set()

    for domain, url in targets:
        target_ext = tldextract.extract(domain)
        base_domain = target_ext.domain.lower() if target_ext.domain else domain.split(".")[0].lower()
        target_root = f"{target_ext.domain}.{target_ext.suffix}".lower()

        target_files = find_credential_files(base_domain)
        if not target_files:
            continue

        for target_file in target_files:
            try:
                with open(target_file, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        original_line = line.strip()
                        if not original_line:
                            continue

                        url_in_line, username, password = parse_credential_line(original_line)

                        if url_in_line and whmcs_keywords and username and password:
                            url_lower = url_in_line.lower()
                            if any(kw in url_lower for kw in whmcs_keywords):
                                if url_in_line not in whmcs_saved_urls:
                                    whmcs_check_urls.add((domain, url_in_line, username, password))

                        if not username or not password:
                            continue

                        if url_in_line:
                            line_ext = tldextract.extract(url_in_line)
                            if line_ext.domain and line_ext.suffix:
                                line_root = f"{line_ext.domain}.{line_ext.suffix}".lower()
                                if target_ext.domain and target_ext.suffix:
                                    if line_root != target_root:
                                        continue

                        combo_key = f"{url}|{username}|{password}"
                        if combo_key not in checked_accounts:
                            tasks_to_run.append((domain, url, username, password))
            except Exception as e:
                print(Fore.RED + f"[-] Error saat membaca kredensial dari {target_file}: {str(e)}")

    return tasks_to_run, whmcs_check_urls
