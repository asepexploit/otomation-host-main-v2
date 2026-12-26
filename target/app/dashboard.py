"""Deteksi dashboard hosting panel & hitung stat Services/Domains.

4 lapis fallback berurutan, dicoba satu-satu sampai ada yang berhasil
(tidak saling menggantikan - tiap lapis cuma dicoba kalau lapis
sebelumnya gagal total):

1. Link WHMCS klasik (`a[href*='action=services']` / `action=domains`).
2. Scan tile/section lewat judulnya (`.tile`, `.service-section`, dst),
   cocokkan ke SERVICE_TITLE_KEYWORDS/DOMAIN_TITLE_KEYWORDS (26 lokal
   WHMCS + sinonim regional - app.selectors).
3. Card tema modern WHMCS (Lagom next-gen, shadcn-style).
4. Fallback generik ala tile-finder umum (.rounded-2xl, .hosting-panal,
   dst) - dipakai kalau 3 lapis di atas sama sekali tidak ketemu apa-apa.
"""

import re

from app.selectors import (
    ACTIVE_STAT_SELECTOR,
    COMBINED_STAT_SELECTOR,
    DOMAIN_TITLE_KEYWORDS,
    SERVICE_TITLE_KEYWORDS,
    STAT_SELECTOR,
    TILE_SELECTOR,
    TITLE_SELECTOR,
    WHMCS_MODERN_CARD_SELECTORS,
    WHMCS_MODERN_LABEL_SELECTORS,
    WHMCS_MODERN_STAT_SELECTORS,
)


def _extract_int(text: str) -> int | None:
    match = re.search(r"\d+", text)
    return int(match.group()) if match else None


_PRICE_MARKERS = (
    "rp", "idr", "usd", "$", "€", "£",
    "/bln", "/thn", "/mo", "/yr", "/month", "/year",
    "sekali bayar",
)


async def _first_nonempty_text(locator, max_candidates: int = 6, skip_pure_digits: bool = False) -> str:
    """TITLE_SELECTOR/STAT_SELECTOR SENGAJA gabungan banyak tag beda (h2,
    h3, h4, h5, h6, dst) via OR - cocok buat macam-macam tema, tapi
    akibatnya kalau 1 tile punya BEBERAPA elemen yang cocok selector itu,
    `.first` Playwright ambil yang PALING AWAL di urutan DOM, BUKAN yang
    paling masuk akal. Nyata ditemukan: tile pakai <h2><i class="ikon">
    </i></h2> (cuma ikon, teks KOSONG) SEBELUM <h6>Services</h6> (judul
    asli) - `.first` ambil <h2> yang kosong, title_text jadi "" dan tile
    itu ke-skip padahal datanya ada. Ambil kandidat pertama yang teksnya
    TIDAK KOSONG, bukan cuma yang pertama muncul di DOM.

    skip_pure_digits=True (dipakai buat ambil JUDUL, bukan angka) - lewati
    dulu kandidat yang isinya angka MURNI. Nyata ditemukan: tema lain
    pakai TAG SAMA (<h6>) buat angka DAN label-nya (beda cuma di class),
    mis. <h6>10</h6><h6>Domains</h6> - keduanya sama-sama cocok
    TITLE_SELECTOR (h6). Tanpa guard ini, "10" (angka asli) kepilih
    duluan dikira judul, "Domains" (judul asli) tidak pernah kebaca."""
    try:
        count = await locator.count()
    except Exception:
        return ""
    first_digit_fallback = ""
    for i in range(min(count, max_candidates)):
        try:
            text = (await locator.nth(i).text_content() or "").strip()
        except Exception:
            continue
        if not text:
            continue
        if skip_pure_digits and text.isdigit():
            if not first_digit_fallback:
                first_digit_fallback = text
            continue
        return text
    return first_digit_fallback


async def _first_digit_text(locator, max_candidates: int = 6) -> str:
    """Kebalikan dari skip_pure_digits=True di atas - cari kandidat yang
    isinya angka MURNI. Dipakai sebagai fallback kalau STAT_SELECTOR
    tidak ketemu APA PUN dalam tile (tema yang pakai TAG SAMA buat angka
    & label, mis. <h6>10</h6><h6>Domains</h6> - keduanya cuma match
    TITLE_SELECTOR, STAT_SELECTOR tidak match h6 sama sekali)."""
    try:
        count = await locator.count()
    except Exception:
        return ""
    for i in range(min(count, max_candidates)):
        try:
            text = (await locator.nth(i).text_content() or "").strip()
        except Exception:
            continue
        if text.isdigit():
            return text
    return ""


def _looks_like_price(text: str) -> bool:
    """True kalau teks lebih mirip harga paket (mis. "Rp240.000", "Rp8.800
    /bln") daripada angka stat dashboard (mis. "3", "Active: 2") - supaya
    harga produk di sidebar/katalog publik tidak ke-anggap stat dashboard
    yang valid (lihat has_generic_dashboard_stats)."""
    lowered = text.lower()
    if any(marker in lowered for marker in _PRICE_MARKERS):
        return True
    # Angka berformat ribuan (titik/koma tiap 3 digit, mis. "240.000") khas
    # harga, bukan stat dashboard yang biasanya angka polos kecil.
    if re.search(r"\d{1,3}[.,]\d{3}", text):
        return True
    return False


async def _read_active_stat(container) -> int | None:
    """Pola WHMCS Portugis dkk: judul & angka total digabung di <h4>/.title
    ("Serviços 1"), tapi angka yang BENERAN dipakai ada di baris terpisah
    "Ativo"/"Aktif" (<p>Ativo <span class="badge">0</span></p>). Dicoba
    DULUAN sebelum .stat/.title biasa, supaya angka "Ativo" yang dipakai,
    bukan angka total kepemilikan."""
    try:
        active_loc = container.locator(ACTIVE_STAT_SELECTOR)
        if await active_loc.count() > 0:
            active_text = (await active_loc.first.text_content() or "").strip()
            return _extract_int(active_text)
    except Exception:
        pass
    return None


async def _detect_via_action_links(page) -> tuple[bool, int | None, int | None]:
    """Lapis 1: link WHMCS klasik `a[href*='action=services']` / 'domains'."""
    services_count: int | None = None
    domains_count: int | None = None
    detected = False

    for href_key, label in (("action=services", "services"), ("action=domains", "domains")):
        # "div[class*='col...']" SENGAJA DIHAPUS dari daftar di bawah -
        # 2x kejadian nyata selector itu salah tangkap container yang
        # kelewat BESAR (bukan 1 tile spesifik): pertama "grid-cols-2"
        # (util grid Tailwind, pembungkus SELURUH grid), lalu "col-"
        # ternyata JUGA kena "xl:col-span-8" (util lebar kolom Tailwind,
        # nempel di section/widget BESAR lain di halaman yang sama -
        # bukan tile kecil). Lapis 4 (_find_tile_stat, generic tile scan)
        # sudah cukup akurat jadi fallback-nya, tanpa perlu heuristik ini.
        container = None
        for sel in (
            f"a.tile[href*='{href_key}']",
            f".tile:has(a[href*='{href_key}'])",
            f".service-section:has(a[href*='{href_key}'])",
        ):
            loc = page.locator(sel)
            if await loc.count() > 0:
                container = loc.first
                break

        if not container:
            continue

        stat_val = await _read_active_stat(container)
        if stat_val is None:
            stat_el = container.locator(".stat")
            if await stat_el.count() > 0:
                stat_text = (await stat_el.first.inner_text()).strip()
                stat_val = _extract_int(stat_text)
            if stat_val is None:
                title_el = container.locator(".title")
                if await title_el.count() > 0:
                    title_text = (await title_el.first.inner_text()).strip()
                    stat_val = _extract_int(title_text)

        # Container KETEMU tapi angkanya tidak ketemu di mana pun -
        # JANGAN nebak 0 (bahaya kalau akun sebenarnya tidak kosong).
        # Lewati href_key ini (biarkan None), lapis lain (tile scan,
        # modern cards, generic tiles) masih punya kesempatan.
        if stat_val is None:
            continue

        detected = True
        if label == "services":
            services_count = stat_val
        else:
            domains_count = stat_val

    return detected, services_count, domains_count


async def _detect_via_tile_scan(page) -> tuple[bool, int | None, int | None]:
    """Lapis 2: scan semua `.tile`/`.service-section` (+ varian lain),
    cocokkan judulnya ke keyword Services/Domains 26-lokal."""
    services_count: int | None = None
    domains_count: int | None = None
    detected = False

    for tile in await page.locator(".tile, .service-section, .a1-tile, .dash-tile").all():
        try:
            if not await tile.is_visible():
                continue
            title_el = tile.locator(TITLE_SELECTOR)
            if await title_el.count() == 0:
                continue
            title_text = (await title_el.first.inner_text()).strip().lower()
            if not title_text:
                continue

            is_service = any(k in title_text for k in SERVICE_TITLE_KEYWORDS)
            is_domain = any(k in title_text for k in DOMAIN_TITLE_KEYWORDS)
            if not is_service and not is_domain:
                continue

            stat_val = await _read_active_stat(tile)
            if stat_val is None:
                stat_el = tile.locator(STAT_SELECTOR)
                if await stat_el.count() > 0:
                    st = (await stat_el.first.inner_text()).strip()
                    stat_val = _extract_int(st)
                if stat_val is None:
                    stat_val = _extract_int(title_text)

            # Judul cocok tapi angkanya tidak ketemu di mana pun - JANGAN
            # nebak 0 (bahaya kalau akun sebenarnya tidak kosong). Lewati
            # tile ini, coba tile lain / lapis lain.
            if stat_val is None:
                continue

            if is_service:
                detected = True
                services_count = stat_val
            elif is_domain:
                detected = True
                domains_count = stat_val
        except Exception:
            continue

    return detected, services_count, domains_count


async def _parse_modern_card_label(card) -> str:
    for label_sel in WHMCS_MODERN_LABEL_SELECTORS:
        loc = card.locator(label_sel).first
        if await loc.count() == 0:
            continue
        try:
            text = (await loc.inner_text()).strip()
            if text and len(text) < 80:
                return text.lower()
        except Exception:
            continue
    return ""


async def _parse_modern_card_stat(card) -> int | None:
    for stat_sel in WHMCS_MODERN_STAT_SELECTORS:
        loc = card.locator(stat_sel).first
        if await loc.count() == 0:
            continue
        try:
            stat_text = (await loc.inner_text()).strip()
            digits = _extract_int(stat_text)
            if digits is not None:
                return digits
        except Exception:
            continue
    # Label cocok tapi angkanya tidak ketemu - None (tidak tahu), JANGAN
    # nebak 0 (bahaya kalau akun sebenarnya tidak kosong).
    return None


async def _detect_via_modern_cards(page) -> tuple[bool, int | None, int | None]:
    """Lapis 3: tema WHMCS modern (Lagom next-gen, shadcn-style) - grid
    card dengan label + angka (tabular-nums), bukan struktur .tile/.title
    klasik."""
    cards = None
    for card_sel in WHMCS_MODERN_CARD_SELECTORS:
        loc = page.locator(card_sel)
        if await loc.count() >= 2:
            cards = loc
            break
    if not cards:
        return False, 0, 0

    services_count: int | None = None
    domains_count: int | None = None
    detected = False

    card_count = await cards.count()
    for i in range(card_count):
        card = cards.nth(i)
        try:
            if not await card.is_visible():
                continue
            label_text = await _parse_modern_card_label(card)
            if not label_text:
                continue
            stat_val = await _parse_modern_card_stat(card)
            if stat_val is None:
                continue

            if any(k in label_text for k in SERVICE_TITLE_KEYWORDS):
                detected = True
                services_count = stat_val
            elif any(k in label_text for k in DOMAIN_TITLE_KEYWORDS):
                detected = True
                domains_count = stat_val
        except Exception:
            continue

    return detected, services_count, domains_count


async def _find_tile_stat(page, keywords: tuple[str, ...]) -> int | None:
    """Lapis 4 (fallback generik): cari SATU tile lewat judulnya di
    selector tile paling umum (TILE_SELECTOR - .rounded-2xl, .hosting-panal,
    dst), lalu ambil angka stat-nya. Dipakai cuma kalau lapis 1-3 sama
    sekali tidak ketemu apa-apa."""
    tiles = page.locator(TILE_SELECTOR)
    try:
        tile_count = await tiles.count()
    except Exception:
        return None

    # Tile yang judulnya cocok TAPI tidak ketemu angka stat apa pun di
    # dalamnya di-skip (coba tile lain) alih-alih langsung dipakai apa
    # adanya. Keyword judul sengaja luas (match "product"/"produk" dkk
    # sebagai sinonim "service"), jadi di halaman yang JUGA punya konten
    # promosi/marketing (mis. kartu CTA "Browse Products" tanpa angka
    # apa pun), tile PROMOSI itu bisa KEBETULAN cocok judulnya DULUAN
    # (urutan DOM) sebelum tile STAT ASLI ("Services" beneran, isinya
    # angka).
    #
    # Kalau SELURUH tile yang judulnya cocok ternyata tidak ada SATU PUN
    # yang punya angka, function ini balikin None di akhir - JANGAN
    # nebak 0. Nebak 0 itu tebakan, bukan data asli, dan kalau akun itu
    # SEBENARNYA tidak kosong, nebak 0 bikin akun aktif disangka kosong
    # (bahaya). None (tidak diketahui) lebih aman - caller (DashboardStats
    # .has_stats) sudah menganggap None = JANGAN anggap kosong.

    for i in range(tile_count):
        tile = tiles.nth(i)
        try:
            if not await tile.is_visible():
                continue
            title_el = tile.locator(TITLE_SELECTOR)
            # WAJIB cek count() dulu - Locator.text_content() Playwright
            # NUNGGU elemen itu ADA di DOM sampai habis timeout default
            # (30 detik) kalau count-nya 0, bukan langsung balikin "".
            # TILE_SELECTOR sengaja generik (.card, .box, .panel, dst)
            # supaya luas jangkauannya - banyak elemen yang cocok itu
            # TIDAK PUNYA judul sama sekali di dalamnya, dan tanpa guard
            # ini tiap tile begitu bikin seluruh proses macet puluhan
            # detik SENDIRIAN (nyata: ditemukan bikin 1 akun macet
            # berpuluh detik di halaman dashboard tertentu).
            if await title_el.count() == 0:
                continue
            title_text = (
                await _first_nonempty_text(title_el, skip_pure_digits=True)
            ).lower()
        except Exception:
            continue

        if not title_text or not any(keyword in title_text for keyword in keywords):
            continue

        stat_val = await _read_active_stat(tile)
        if stat_val is not None:
            return stat_val

        try:
            stat_el = tile.locator(STAT_SELECTOR)
            if await stat_el.count() == 0:
                title_digit = _extract_int(title_text)
                if title_digit is not None:
                    return title_digit
                # Tema yang angka & labelnya pakai TAG SAMA (mis.
                # <h6>10</h6><h6>Domains</h6> - keduanya cuma match
                # TITLE_SELECTOR, STAT_SELECTOR sama sekali tidak match
                # h6) - cari angka di antara kandidat title_el.
                sibling_digit = await _first_digit_text(title_el)
                if sibling_digit:
                    return int(sibling_digit)
                continue
            stat_text = await _first_nonempty_text(stat_el)
        except Exception:
            continue

        digits = _extract_int(stat_text)
        if digits is not None:
            return digits
        title_digit = _extract_int(title_text)
        if title_digit is not None:
            return title_digit

    return None


async def _detect_via_generic_tiles(page) -> tuple[bool, int | None, int | None]:
    services = await _find_tile_stat(page, SERVICE_TITLE_KEYWORDS)
    domains = await _find_tile_stat(page, DOMAIN_TITLE_KEYWORDS)
    if services is None and domains is None:
        return False, 0, 0
    # SENGAJA tidak "services or 0"/"domains or 0" - None (tidak
    # diketahui) WAJIB tetap None, bukan dipaksa jadi 0. "or 0" dulu
    # pernah diam-diam buang informasi "tidak tahu" jadi "0 pasti",
    # bikin DashboardStats.has_stats salah anggap akun aktif sebagai
    # kosong kalau salah satu stat-nya genuinely tidak terbaca.
    return True, services, domains


class DashboardStats:
    """Hasil deteksi dashboard: terdeteksi atau tidak, plus stat yang
    ketemu. services/domains None = genuinely tidak terbaca (BUKAN 0) -
    lihat has_stats di bawah soal kenapa ini dibedakan dengan sengaja."""

    def __init__(
        self, panel_detected: bool, services: int | None, domains: int | None
    ):
        self.panel_detected = panel_detected
        self.services = services
        self.domains = domains

    @property
    def has_stats(self) -> bool:
        # None = tidak diketahui, BUKAN 0 - JANGAN anggap kosong kalau
        # genuinely tidak terbaca (bahaya: akun yang sebenarnya aktif
        # bisa disangka kosong gara-gara nebak 0 yang keliru). Konsisten
        # dengan stats_are_empty() di Host/modules/dashboard.py.
        if self.services is None:
            return True
        if self.domains is None:
            return self.services != 0
        return self.services != 0 or self.domains != 0


async def detect_dashboard_stats(page) -> DashboardStats:
    """Jalankan ke-4 lapis berurutan, berhenti di lapis pertama yang
    berhasil mendeteksi panel (lihat docstring modul)."""
    try:
        for detector in (
            _detect_via_action_links,
            _detect_via_tile_scan,
            _detect_via_modern_cards,
            _detect_via_generic_tiles,
        ):
            detected, services, domains = await detector(page)
            if detected:
                return DashboardStats(True, services, domains)
    except Exception:
        pass

    return DashboardStats(False, 0, 0)


async def has_generic_dashboard_stats(page, limit: int = 2) -> bool:
    """Fallback paling umum: ada angka > 0 di selector stat generik mana
    pun (dipakai kalau panel bukan WHMCS dan tile Services/Domains tidak
    ketemu sama sekali)."""
    try:
        elements = await page.locator(COMBINED_STAT_SELECTOR).all()
    except Exception:
        return False

    checked = 0
    for el in elements:
        try:
            if not await el.is_visible():
                continue
        except Exception:
            continue
        checked += 1
        if checked > limit:
            break
        try:
            text = await el.inner_text()
        except Exception:
            continue
        if _looks_like_price(text):
            continue
        digits = _extract_int(text)
        if digits:
            return True
    return False
