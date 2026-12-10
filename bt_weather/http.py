from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


USER_AGENT = "QuillWeatherBTSpeak/0.1"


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


def get_json(url: str, *, timeout: float = 12) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/geo+json, application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise HttpError("The provider response is too large.", temporary=False)
            return json.loads(data.decode("utf-8"))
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
    except (UnicodeError, json.JSONDecodeError) as error:
        raise HttpError("The provider returned invalid data.", temporary=False) from error


def query_url(base: str, values: dict[str, object]) -> str:
    return f"{base}?{urllib.parse.urlencode(values)}"
