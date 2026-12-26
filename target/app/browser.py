"""Utilitas browser Playwright."""

from playwright_stealth import Stealth

# Instance tunggal, dipakai ulang untuk tiap context (bukan dibuat baru tiap
# panggilan) - evasions-nya (navigator.webdriver, plugins, dll) sama persis
# untuk semua sesi, tidak perlu konfigurasi per-akun.
_STEALTH = Stealth()


async def apply_stealth(context) -> None:
    """Terapkan evasions playwright-stealth ke satu BrowserContext (berlaku
    otomatis ke semua Page yang dibuat di dalamnya) - menutupi sinyal
    otomasi paling umum yang diperiksa anti-bot (navigator.webdriver,
    navigator.plugins, chrome.runtime, dsb) tanpa mengubah UA/versi Chrome
    (lihat catatan di app/config.py::BROWSER_ARGS kenapa UA tidak di-override)."""
    try:
        await _STEALTH.apply_stealth_async(context)
    except Exception:
        pass


async def block_resources(route) -> None:
    """
    Blokir gambar, font, dan media agar loading lebih cepat.
    Stylesheet (.css) tetap diload agar screenshot rapi.
    """
    if route.request.resource_type in ["image", "media", "font"]:
        await route.abort()
    else:
        await route.continue_()
