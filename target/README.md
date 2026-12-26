# DataHost — Checker

Di mesin ini, semua isi checker ada di dalam folder `target/` (`app/`, `datahost.py`, `.env`,
`logs/`, dst). Jalankan semua perintah di bawah dari DALAM folder `target/` — path relatif seperti
`.env`, `logs/`, `data-folder/` dibaca relatif terhadap working directory saat script dijalankan.
Struktur `target/` ini cuma lokal; repo GitHub tetap flat seperti di bawah.

Repo GitHub **hanya checker ini** (flat: `app/`, `datahost.py` di root GitHub).

Di Laptop 2, folder ini bernama `laptop1/` di dalam workspace.  
Di Laptop 1, clone langsung ke `C:\DataHost\` — **tanpa** subfolder `laptop1/`.

## Laptop 1 — clone

```powershell
git clone https://github.com/thboskuhhhh/DataHost.git C:\DataHost
cd C:\DataHost
```

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
```

## Jalankan

```powershell
python datahost.py
```

## Update (Laptop 2)

```powershell
cd laptop1
git pull
```

## Update (Laptop 1) — error `checked_accounts.txt`

File itu **lokal saja**, tidak ikut GitHub. Kalau `git pull` gagal:

```powershell
cd C:\DataHost
git checkout -- logs/checked_accounts.txt
git pull
```

Atau simpan dulu lalu pull:

```powershell
git stash push -m "local" -- logs/checked_accounts.txt
git pull
git stash pop
```

Data `checked_accounts.txt` Anda tetap aman.
