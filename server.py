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
    import getpass
    from pathlib import Path

    # Show INFO logs for our app, but silence noisy dependency loggers.
    logging.basicConfig(level=logging.INFO)

    logging.getLogger("azure").setLevel(logging.WARNING)
    logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)
    logging.getLogger("azure.identity").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    def _read_config_yaml() -> dict:
        """Best-effort YAML config loader.

        Reads config.yaml in the same directory as this file.
        Returns {} if the file doesn't exist.
        Raises SystemExit if the file exists but can't be parsed.
        """
        cfg_path = Path(__file__).with_name("config.yaml")
        if not cfg_path.exists():
            return {}

        try:
            import yaml  # PyYAML
        except Exception as e:  # pragma: no cover
            raise SystemExit(
                "config.yaml exists but PyYAML is not installed. Install dependencies."
            ) from e

        try:
            with cfg_path.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            if not isinstance(data, dict):
                raise TypeError("config root must be a mapping")
            return data
        except Exception as e:
            raise SystemExit(f"Failed to parse config.yaml: {e}") from e

    def _get_akv_pointer(cfg: dict) -> Optional[dict]:
        token_cfg = cfg.get("token") if isinstance(cfg, dict) else None
        if not isinstance(token_cfg, dict):
            return None
        akv = token_cfg.get("azure_key_vault")
        if not isinstance(akv, dict):
            return None
        return akv

    def _fetch_token_from_azure_key_vault(akv: dict) -> str:
        vault_name = akv.get("vault_name")
        secret_name = akv.get("secret_name")
        secret_version = akv.get("secret_version")
        authority_host = akv.get("authority_host")

        if not vault_name or not secret_name:
            raise SystemExit(
                "config.yaml token.azure_key_vault requires vault_name and secret_name"
            )

        # Log the pointer, not the secret.
        logger.info("Startup: reading token from vault %s/%s", vault_name, secret_name)

        try:
            from azure.identity import DefaultAzureCredential
            from azure.keyvault.secrets import SecretClient
        except Exception as e:
            logger.info("Failed to read token from vault (missing Azure dependencies): %s", e)
            raise SystemExit(
                "Azure Key Vault dependencies not installed. Install requirements.txt"
            ) from e

        vault_url = f"https://{vault_name}.vault.azure.net"

        # DefaultAzureCredential supports many auth methods (Azure CLI login,
        # managed identity, env vars). We do not print token/secret values.
        credential_kwargs = {}
        if authority_host:
            credential_kwargs["authority"] = authority_host
        credential = DefaultAzureCredential(**credential_kwargs)

        client = SecretClient(vault_url=vault_url, credential=credential)

        try:
            secret = client.get_secret(secret_name, secret_version)
            value = secret.value
            if not value:
                logger.info("Failed to read token from vault (empty secret)")
                raise SystemExit("Azure Key Vault secret is empty")
            logger.info("Successfully read token from vault")
            return value
        except Exception as e:
            logger.info("Failed to read token from vault: %s", e)
            raise SystemExit(f"Failed to read token from Azure Key Vault: {e}") from e

    # PASSWORD is a module-level variable used by the auth dependency.
    # Since we're at module scope here, no 'global' is needed.
    PASSWORD = os.getenv("PASSWORD")
    if not PASSWORD:
        raise SystemExit("PASSWORD env var must be set (server refuses to start)")

    cfg = _read_config_yaml()
    akv = _get_akv_pointer(cfg)

    if akv is not None:
        # If config points to Azure Key Vault, do NOT fall back to stdin.
        BOT_TOKEN = _fetch_token_from_azure_key_vault(akv)
    else:
        # Prompt on stderr so stdout stays clean for piping/logging.
        print("token: ", end="", flush=True)
        BOT_TOKEN = getpass.getpass("")
        if not BOT_TOKEN:
            raise SystemExit("No bot token provided")

    uvicorn.run(app, host="127.0.0.1", port=8000)

