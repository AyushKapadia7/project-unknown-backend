"""Thin FastAPI layer over DesignService.

This module does ONE thing: expose the existing DesignService methods as
HTTP endpoints.  All logic — file loading, header parsing, bit decoding —
lives in DesignService.  The API layer only handles HTTP concerns
(query params, error codes, JSON responses).

Startup
-------
The EP file path and hook count are read from environment variables::

    EP_FILE=samples/PTD021-2688-1.ep
    HOOK_COUNT=2688
    uvicorn app:app --reload

Or inline::

    EP_FILE=samples/PTD021-2688-1.ep HOOK_COUNT=2688 uvicorn app:app --reload

On Windows (PowerShell)::

    $env:EP_FILE="samples/PTD021-2688-1.ep"; $env:HOOK_COUNT="2688"; uvicorn app:app --reload
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query

from jacquard.services.design_service import DesignService

# ------------------------------------------------------------------
# Load the design at import time (module-level singleton).
# ------------------------------------------------------------------

_ep_file = os.environ.get("EP_FILE", "")
_hook_count_raw = os.environ.get("HOOK_COUNT", "")

if not _ep_file or not _hook_count_raw:
    print(
        "ERROR: Set EP_FILE and HOOK_COUNT environment variables.\n"
        "  Example:\n"
        '    EP_FILE=samples/PTD021-2688-1.ep HOOK_COUNT=2688 uvicorn app:app --reload',
        file=sys.stderr,
    )
    sys.exit(1)

_hook_count = int(_hook_count_raw)
_service = DesignService.from_ep(_ep_file, hook_count=_hook_count)

_info = _service.get_design_info()
print(
    f"Loaded: {_info['metadata']['name']}  "
    f"({_info['warp_count']} warps × {_info['pick_count']} picks)"
)

# ------------------------------------------------------------------
# App
# ------------------------------------------------------------------

app = FastAPI(
    title="Jacquard CAD Backend",
    description="Read-only API for inspecting loaded Jacquard designs.",
)


@app.get("/design/info")
def design_info() -> dict[str, Any]:
    """Return warp_count, pick_count, and metadata for the loaded design."""
    return _service.get_design_info()


@app.get("/design/picks")
def design_picks(
    start: int = Query(ge=0, description="Zero-based index of the first pick."),
    count: int = Query(ge=1, le=1000, description="Number of picks (max 1000)."),
) -> dict[str, Any]:
    """Decode and return a range of picks from the loaded design.

    The ``count`` is clamped to the remaining picks — requesting beyond
    the end returns fewer rows, not an error.
    """
    pick_count = _service.get_design_info()["pick_count"]

    if start >= pick_count:
        raise HTTPException(
            status_code=400,
            detail=f"start ({start}) >= pick_count ({pick_count})",
        )

    rows = _service.get_picks(start_pick=start, count=count)

    return {
        "start": start,
        "count": len(rows),
        "rows": rows,
    }
