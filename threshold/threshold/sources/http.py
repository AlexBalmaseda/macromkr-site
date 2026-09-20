"""Standard-library HTTP. No third-party client, no telemetry, no cookies."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

# Deliberately generic. A custom agent string identifying this tool would tell
# every server you touch that someone is running a departure-planning tool.
USER_AGENT = "Mozilla/5.0 (compatible; python-urllib)"
TIMEOUT = 60


class FetchError(RuntimeError):
    pass


def get_json(url: str, params: list[tuple[str, str]] | dict | None = None,
             timeout: int = TIMEOUT) -> dict:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raise FetchError(f"HTTP {exc.code} from {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(f"Could not reach {url}: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise FetchError(f"{url} did not return JSON: {exc}") from exc
