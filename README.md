# telegram_ping_server

Small FastAPI service that sends Telegram messages using a bot token.

## Endpoint

`/ping` requires a password (Bearer token) and accepts an optional `color`.

```bash
curl -X POST "http://127.0.0.1:8000/ping" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $PASSWORD" \
  -d '{"color":"blue"}'
```

Environment:
- `PING_DESTINATION`: Telegram `chat_id` (e.g. `123456789`) or channel username (e.g. `@mychannel`).
- `PASSWORD`: shared secret required to call `/ping` (server refuses to start without it).

## Token sources

### 1) Azure Key Vault (preferred)

Create `config.yaml` in the repository root (copy from `config.example.yaml`).

If `config.yaml` contains `token.azure_key_vault`, the server will:
- attempt to read the token from Azure Key Vault on startup
- **exit with an error** if it fails
- **not** fall back to stdin

Example `config.yaml`:

```yaml
token:
  azure_key_vault:
    vault_name: lutravault-pi-ai
    secret_name: telegram-bot-token
    authority_host: https://login.microsoftonline.com
    # secret_version: ""   # optional
```

Authentication uses `DefaultAzureCredential` (Azure CLI login, Managed Identity, env vars, etc.).

### 2) Stdin prompt fallback

If `config.yaml` does not exist or does not contain `token.azure_key_vault`, the server will prompt:

```
token:
```

and read the token silently (no echo).

## Install

```bash
python -m pip install -r requirements.txt
```

## Run

```bash
export PING_DESTINATION="123456789"
python -m src.server
```

> Note: Do not run with `uvicorn --reload` when using stdin prompting.
