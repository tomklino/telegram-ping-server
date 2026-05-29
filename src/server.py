import os
import logging
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

logger = logging.getLogger("telegram_ping_server")

app = FastAPI()

BOT_TOKEN: Optional[str] = None
PASSWORD: Optional[str] = None

VALID_COLORS = {
    "aliceblue", "aqua", "aquamarine", "azure", "beige", "bisque", "black",
    "blue", "blueviolet", "brown", "burlywood", "cadetblue",
    "chocolate", "coral", "cornsilk", "crimson",
    "cyan", "darkblue", "darkcyan", "deeppink",
    "dodgerblue", "firebrick", "forestgreen", "fuchsia",
    "ghostwhite", "gold", "goldenrod", "gray", "webgray", "green",
    "webgreen", "greenyellow", "honeydew", "hotpink", "indianred", "indigo",
    "ivory", "khaki", "lavender", "lavenderblush", "lawngreen", "lemonchiffon",
    "lime", "limegreen", "linen", "magenta", "maroon", "webmaroon",
    "midnightblue", "mintcream", "mistyrose", "moccasin", "navajowhite",
    "navyblue", "oldlace", "olive", "olivedrab", "orange", "orangered", "orchid",
    "papayawhip",
    "peachpuff", "peru", "pink", "plum", "powderblue", "purple",
    "red", "rosybrown", "royalblue", "saddlebrown", "salmon",
    "sandybrown", "seagreen", "seashell", "sienna", "silver", "skyblue",
    "slateblue", "slategray", "snow", "springgreen", "steelblue", "tan", "teal",
    "thistle", "tomato", "turquoise", "violet", "wheat", "white", "whitesmoke",
    "yellow", "yellowgreen",
}

security = HTTPBearer(auto_error=False)


def require_password(
    creds: HTTPAuthorizationCredentials | None = Depends(security),
) -> None:
    # Expect: Authorization: Bearer <PASSWORD>
    if not PASSWORD:
        raise HTTPException(status_code=500, detail="Server PASSWORD not configured")

    if creds is None or creds.scheme.lower() != "bearer" or creds.credentials != PASSWORD:
        raise HTTPException(status_code=401, detail="Unauthorized")


class PingRequest(BaseModel):
    color: Optional[str] = None


@app.post("/ping")
async def ping(req: PingRequest, _: None = Depends(require_password)):
    if not BOT_TOKEN:
        raise HTTPException(status_code=500, detail="Bot token not initialized")

    destination = os.getenv("PING_DESTINATION")
    if not destination:
        raise HTTPException(
            status_code=500,
            detail="PING_DESTINATION is not set (should be chat_id or @channelusername)",
        )

    if req.color is not None and req.color not in VALID_COLORS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid color. Must be one of {sorted(VALID_COLORS)}",
        )

    # Minimal message; if color provided, include it.
    text = "ping" if not req.color else f"ping ({req.color})"

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": destination, "text": text}

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(url, data=payload)
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Telegram request failed: {e}") from e

    if r.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Telegram error: {r.text}")

    data = r.json()
    if not data.get("ok"):
        raise HTTPException(status_code=502, detail=f"Telegram error: {data}")

    return {"ok": True, "result": data.get("result")}


if __name__ == "__main__":
    import uvicorn
    from pathlib import Path

    from .config_loader import ConfigLoaderError, load_config_yaml
    from .token_source import TokenSourceError, TokenSourceFactory

    # Show INFO logs for our app, but silence noisy dependency loggers.
    logging.basicConfig(level=logging.INFO)

    logging.getLogger("azure").setLevel(logging.WARNING)
    logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)
    logging.getLogger("azure.identity").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


    # PASSWORD is a module-level variable used by the auth dependency.
    # Since we're at module scope here, no 'global' is needed.
    PASSWORD = os.getenv("PASSWORD")
    if not PASSWORD:
        raise SystemExit("PASSWORD env var must be set (server refuses to start)")

    # Load config from repo root (not from src/).
    cfg_path = Path(__file__).resolve().parents[1] / "config.yaml"

    try:
        cfg = load_config_yaml(cfg_path)
    except ConfigLoaderError as e:
        # main file may exit; modules should raise exceptions.
        raise SystemExit(str(e)) from e

    try:
        token_source = TokenSourceFactory.from_config(cfg)
        BOT_TOKEN = token_source.get()
    except TokenSourceError as e:
        # main file may exit; modules should raise exceptions.
        raise SystemExit(str(e)) from e

    uvicorn.run(app, host="127.0.0.1", port=8000)

