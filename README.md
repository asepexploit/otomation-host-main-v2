# DataHost — Checker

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
