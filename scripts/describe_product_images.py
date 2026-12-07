#!/usr/bin/env python3
"""Generate catalogue descriptions for product images via Ollama Cloud vision.

For each distinct image_url in clockwise.products, sends the image to a
vision-capable model on Ollama Cloud and stores the returned description in
image_description. That column is internal-only: it is exposed only through
the concierge's dedicated appearance-search path, never through normal
storefront product payloads.

Requires data/input/migrate_add_image_description.sql to have been run first.

Usage:
    python scripts/describe_product_images.py [--force] [--start-after IMAGE_URL]

Environment variables (read from .env or the shell):
    POSTGRES_HOST       default: localhost
    POSTGRES_PORT       default: 5432
    POSTGRES_DB         default: clockwise
    POSTGRES_USER       default: clockwise_app
    POSTGRES_PASSWORD
    OLLAMA_BASE_URL     default: https://ollama.com
    OLLAMA_API_KEY
    OLLAMA_VISION_MODEL default: same value as OLLAMA_CHAT_MODEL. gemma4:31b
                        is multimodal and already pulled for agent reasoning
                        (see crewai_crew_builder.py), so no separate model
                        pull is needed. Override to use a different model.
"""

from __future__ import annotations

import argparse
import base64
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

import psycopg
import requests
from psycopg.rows import dict_row

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

PUBLIC_DIR = (
    REPO_ROOT / "apps" / "frontend-replit" / "artifacts" / "clockwise" / "public"
)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "https://ollama.com")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL") or os.getenv("OLLAMA_CHAT_MODEL", "gemma4:31b")
OLLAMA_TIMEOUT_SECONDS = int(os.getenv("OLLAMA_VISION_TIMEOUT_SECONDS") or os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
OLLAMA_VISION_MAX_ATTEMPTS = int(os.getenv("OLLAMA_VISION_MAX_ATTEMPTS", "2"))
_CONFIRMED_MODELS: set[str] = set()

if OLLAMA_TIMEOUT_SECONDS <= 0:
    raise ValueError("OLLAMA_VISION_TIMEOUT_SECONDS must be greater than zero")
if OLLAMA_VISION_MAX_ATTEMPTS <= 0:
    raise ValueError("OLLAMA_VISION_MAX_ATTEMPTS must be greater than zero")

DESCRIPTION_PROMPT = (
    "Return only a concise 2-3 sentence internal catalogue description of "
    "the complete watch visible in this product photo. Describe the case "
    "shape, material and color; dial color and style; visible complications; "
    "and the full strap or bracelet material, color and clasp when visible. "
    "Use only visible evidence. Do not infer an audience or gender. Do not "
    "mention brand names or logos. Do not include a preamble, analysis, "
    "search logic, uncertainty commentary, or recommendations."
)


def _conn_params() -> dict[str, Any]:
    params: dict[str, Any] = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "clockwise_app"),
        "row_factory": dict_row,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def _headers() -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if OLLAMA_API_KEY:
        headers["Authorization"] = f"Bearer {OLLAMA_API_KEY}"
    return headers


def _check(resp: requests.Response) -> None:
    if resp.ok:
        return
    try:
        detail = resp.json().get("error", resp.text[:200])
    except ValueError:
        detail = resp.text[:200]
    raise RuntimeError(f"Ollama HTTP {resp.status_code} — {detail}")


def _load_image_b64(image_url: str) -> str:
    image_path = PUBLIC_DIR / image_url.removeprefix("/")
    if not image_path.is_file():
        raise FileNotFoundError(f"Image not found on disk: {image_path}")
    data = image_path.read_bytes()
    if image_path.suffix.lower() == ".webp":
        # The catalogue is stored as WebP; vision models reliably accept PNG/JPEG, so convert in memory.
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.open(io.BytesIO(data)).convert("RGB").save(buf, format="PNG")
        data = buf.getvalue()
    return base64.b64encode(data).decode("ascii")


def describe_image(image_url: str) -> str:
    image_b64 = _load_image_b64(image_url)
    for attempt in range(1, OLLAMA_VISION_MAX_ATTEMPTS + 1):
        try:
            resp = requests.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={
                    "model": OLLAMA_VISION_MODEL,
                    "prompt": DESCRIPTION_PROMPT,
                    "images": [image_b64],
                    "stream": False,
                    "options": {"temperature": 0},
                },
                headers=_headers(),
                timeout=OLLAMA_TIMEOUT_SECONDS,
            )
            break
        except requests.RequestException as exc:
            if attempt == OLLAMA_VISION_MAX_ATTEMPTS:
                raise RuntimeError(
                    f"Ollama request failed after {attempt} attempt(s): {exc}"
                ) from exc
            delay_seconds = 2 ** (attempt - 1)
            logger.warning(
                "Ollama request failed for %s (%s); retrying in %ds (%d/%d)",
                image_url,
                exc,
                delay_seconds,
                attempt,
                OLLAMA_VISION_MAX_ATTEMPTS,
            )
            time.sleep(delay_seconds)

    _check(resp)
    try:
        payload = resp.json()
    except ValueError as exc:
        raise RuntimeError("Ollama returned a non-JSON response") from exc

    reported_model = payload.get("model")
    requested_family = OLLAMA_VISION_MODEL.removesuffix(":latest")
    model_matches = (
        reported_model == OLLAMA_VISION_MODEL
        or (
            OLLAMA_VISION_MODEL.endswith(":latest")
            and isinstance(reported_model, str)
            and reported_model.split(":", 1)[0] == requested_family
        )
    )
    if not model_matches:
        raise RuntimeError(
            "Ollama model mismatch: requested "
            f"{OLLAMA_VISION_MODEL!r}, response reported {reported_model!r}"
        )
    if reported_model not in _CONFIRMED_MODELS:
        logger.info("Ollama confirmed vision model %s", reported_model)
        _CONFIRMED_MODELS.add(reported_model)

    return payload.get("response", "").strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-describe images that already have a stored description.",
    )
    parser.add_argument(
        "--start-after",
        metavar="IMAGE_URL",
        help="Resume with image URLs sorted after this value.",
    )
    args = parser.parse_args()

    logger.info("Vision model: %s", OLLAMA_VISION_MODEL)
    logger.info("Ollama endpoint: %s", OLLAMA_BASE_URL)

    with psycopg.connect(**_conn_params()) as conn:
        if args.force:
            query = (
                "SELECT DISTINCT image_url FROM clockwise.products "
                "WHERE image_url IS NOT NULL ORDER BY image_url"
            )
        else:
            query = (
                "SELECT DISTINCT image_url FROM clockwise.products "
                "WHERE image_url IS NOT NULL AND image_description IS NULL "
                "ORDER BY image_url"
            )
        rows = conn.execute(query).fetchall()
        if args.start_after:
            rows = [row for row in rows if row["image_url"] > args.start_after]
            logger.info("Resuming after %s", args.start_after)

        if not rows:
            logger.info("No images need a description — nothing to do.")
            return

        described = 0
        for row in rows:
            image_url = row["image_url"]
            try:
                description = describe_image(image_url)
            except (RuntimeError, FileNotFoundError) as exc:
                logger.warning("Skipping %s: %s", image_url, exc)
                continue

            if not description:
                logger.warning(
                    "Skipping %s: model returned an empty description", image_url
                )
                continue

            conn.execute(
                "UPDATE clockwise.products SET image_description = %s "
                "WHERE image_url = %s",
                (description, image_url),
            )
            conn.commit()
            described += 1
            logger.info("Described %s (%d chars)", image_url, len(description))

    logger.info("Described %d of %d distinct images.", described, len(rows))


if __name__ == "__main__":
    main()
