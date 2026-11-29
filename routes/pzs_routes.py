"""ZooUI PZS builder endpoint for the chat ``pzs-outline`` download button.

The browser sends the compact JSON spec emitted in a ``pzs-outline`` fence;
this endpoint runs the same pure-stdlib builder as ``make_library_file`` and
returns the PZS text.  It does not write files or documents.
"""

from __future__ import annotations

import json
import logging
import re

from fastapi import APIRouter, HTTPException, Request

from src.auth_helpers import require_authenticated_request
from src.pzs_builder import SpecError, build_pzs, verify_pzs

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 200_000
_BAD_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._ -]+")


def _safe_filename(raw: object) -> str:
    name = str(raw or "board.pzs").strip().replace("\\", "/")
    name = name.rsplit("/", 1)[-1]
    name = _BAD_FILENAME_CHARS.sub("_", name).strip(" .") or "board.pzs"
    if not name.lower().endswith(".pzs"):
        name += ".pzs"
    return name[:120]


def setup_pzs_routes() -> APIRouter:
    router = APIRouter(prefix="/api/pzs", tags=["pzs"])

    @router.post("/build")
    async def build_pzs_endpoint(request: Request):
        require_authenticated_request(request)

        raw = await request.body()
        if len(raw) > MAX_BODY_BYTES:
            raise HTTPException(413, f"PZS spec too large (max {MAX_BODY_BYTES:,} bytes)")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
            raise HTTPException(400, "invalid JSON") from None
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected a JSON object")

        spec = payload.get("spec")
        if not isinstance(spec, dict):
            raise HTTPException(400, "spec must be a JSON object")
        filename = _safe_filename(payload.get("name"))

        try:
            content, warnings = build_pzs(spec)
        except SpecError as exc:
            raise HTTPException(400, str(exc)) from None
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("PZS build failed")
            raise HTTPException(500, f"could not build PZS: {exc}") from exc

        problems, _summary = verify_pzs(content)
        if problems:
            raise HTTPException(
                400,
                "generated PZS failed validation: " + "; ".join(problems[:5]),
            )

        overlap_warnings = [warning for warning in warnings if "overlaps" in warning]
        if overlap_warnings and not spec.get("allow_overlap"):
            shown = overlap_warnings[:3]
            more = len(overlap_warnings) - len(shown)
            raise HTTPException(
                400,
                "generated board has overlapping text; "
                + "; ".join(shown)
                + (f" (+{more} more)" if more else "")
                + ". Use column blocks, or set spec.allow_overlap=true if the "
                "overlap is intentional.",
            )

        return {"filename": filename, "content": content, "warnings": warnings}

    return router
