"""Parser baris kredensial dari berbagai format."""

import re

import tldextract


def parse_credential_line(line: str) -> tuple[str | None, str | None, str | None]:
    """
    Parse baris kredensial.

    Format yang didukung:
    - url|user|pass
    - url:user:pass
    - domain.com:user:pass
    - user:pass
    """
    line = line.strip()
    if not line:
        return None, None, None

    url = None
    user = None
    password = None

    if "|" in line:
        parts = line.split("|")
        if len(parts) >= 3:
            url = parts[0].strip()
            user = parts[1].strip()
            password = "|".join(parts[2:]).strip()
            return url, user, password
        if len(parts) == 2:
            return None, parts[0].strip(), parts[1].strip()

    if ":" in line:
        if line.lower().startswith(("http://", "https://")):
            match = re.match(
                r"^(https?://[^:]+(?::\d{1,5})?(?:/[^:]*)?):([^:]+):(.*)$",
                line,
                re.IGNORECASE,
            )
            if match:
                url = match.group(1).strip()
                user = match.group(2).strip()
                password = match.group(3).strip()
                return url, user, password
            return None, None, None

        parts = line.split(":")
        if len(parts) >= 3:
            first = parts[0].strip()
            if "@" not in first:
                ext = tldextract.extract(first)
                is_ip = re.match(r"^\d+\.\d+\.\d+\.\d+$", first)
                if (ext.domain and ext.suffix) or is_ip or first.lower() == "localhost":
                    if parts[1].strip().isdigit() and len(parts[1].strip()) <= 5 and len(parts) >= 4:
                        url = first + ":" + parts[1].strip()
                        user = parts[2].strip()
                        password = ":".join(parts[3:]).strip()
                        return url, user, password

                    url = first
                    user = parts[1].strip()
                    password = ":".join(parts[2:]).strip()
                    return url, user, password

        if len(parts) >= 2:
            user = parts[0].strip()
            password = ":".join(parts[1:]).strip()
            return None, user, password

    return None, None, None
