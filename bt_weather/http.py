from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "QuillWeatherBTSpeak/1.0.1 (+https://github.com/Community-Access/quill-weather-btspeak)"


class HttpError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        temporary: bool = True,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.temporary = temporary


class HttpResponseTooLarge(HttpError):
    def __init__(self) -> None:
        super().__init__("The provider response is too large.", temporary=False)


def get_bytes(
    url: str,
    *,
    accept: str = "application/octet-stream",
    timeout: float = 12,
    max_bytes: int = 2_000_000,
) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise HttpResponseTooLarge()
            return data
    except urllib.error.HTTPError as error:
        permanent = 400 <= error.code < 500 and error.code != 429
        raise HttpError(
            f"The provider returned HTTP {error.code}.",
            status=error.code,
            temporary=not permanent,
        ) from error
    except urllib.error.URLError as error:
        raise HttpError("The provider could not be reached.") from error
    except TimeoutError as error:
        raise HttpError("The provider timed out.") from error


def get_json(url: str, *, timeout: float = 12) -> Any:
    data = get_bytes(
        url,
        accept="application/geo+json, application/json",
        timeout=timeout,
    )
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise HttpError("The provider returned invalid data.", temporary=False) from error


def query_url(base: str, values: dict[str, object]) -> str:
    return f"{base}?{urllib.parse.urlencode(values)}"
