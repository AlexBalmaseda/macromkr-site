"""Tiny HTTP helper built on the standard library, so the core has no dependencies."""

from __future__ import annotations

import gzip
import io
import json
import urllib.error
import urllib.parse
import urllib.request
import zipfile

USER_AGENT = "bellwether/0.1 (open-source conflict early warning; contact via repo)"
TIMEOUT = 60


class FetchError(RuntimeError):
    pass


def get(url: str, params: dict | None = None, headers: dict | None = None,
        timeout: int = TIMEOUT) -> bytes:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return raw
    except urllib.error.HTTPError as exc:
        raise FetchError(f"HTTP {exc.code} from {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(f"Could not reach {url}: {exc.reason}") from exc


def get_json(url: str, params: dict | None = None, headers: dict | None = None) -> dict:
    return json.loads(get(url, params, headers).decode("utf-8", "replace"))


def get_zipped_csv(url: str) -> str:
    """Download a .zip containing exactly one CSV and return its text."""
    raw = get(url)
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        if not names:
            raise FetchError(f"{url} contained no files")
        return zf.read(names[0]).decode("utf-8", "replace")
