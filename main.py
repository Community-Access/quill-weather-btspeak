from __future__ import annotations

import os

from bt_weather.application import run


if os.environ.get("BTSIM_ACTIVE") == "1":
    run(fixtures=True)
else:
    run(fixtures=False)
