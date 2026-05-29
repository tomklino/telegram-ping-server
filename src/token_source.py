"""Token sourcing module.

This module defines a seam for how we obtain the Telegram bot token.

Rules:
- If config contains token.azure_key_vault, we MUST fetch from Azure Key Vault
  and MUST NOT fall back to stdin.
- If config doesn't contain token.azure_key_vault, we prompt on stdin (no echo).

Important:
- Modules must not call sys.exit()/raise SystemExit. Exceptions only.
- Modules must not read config files. They operate on config data passed in.
"""


from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional


class TokenSourceError(Exception):
    """Base error for token sourcing failures."""


class ConfigError(TokenSourceError):
    """Raised when config.yaml exists but cannot be read/parsed/validated."""


class DependencyError(TokenSourceError):
    """Raised when optional dependencies for the chosen adapter are missing."""


class TokenFetchError(TokenSourceError):
    """Raised when a token source fails to fetch a token."""


def _get_akv_pointer(cfg: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    token_cfg = cfg.get("token") if isinstance(cfg, Mapping) else None
    if not isinstance(token_cfg, Mapping):
        return None

    akv = token_cfg.get("azure_key_vault")
    if not isinstance(akv, Mapping):
        return None

    return dict(akv)


class TokenSource:
    """Interface for token sources."""

    def get(self) -> str:  # pragma: no cover (interface)
        raise NotImplementedError


@dataclass(frozen=True)
class AzureKeyVaultTokenSource(TokenSource):
    vault_name: str
    secret_name: str
    secret_version: Optional[str] = None
    authority_host: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.vault_name or not self.secret_name:
            raise ConfigError(
                "config.yaml token.azure_key_vault requires vault_name and secret_name"
            )

    def get(self) -> str:

        try:
            from azure.identity import DefaultAzureCredential
            from azure.keyvault.secrets import SecretClient
        except Exception as e:
            raise DependencyError(
                "Azure Key Vault dependencies not installed. Install requirements.txt"
            ) from e

        vault_url = f"https://{self.vault_name}.vault.azure.net"

        credential_kwargs: dict[str, Any] = {}
        if self.authority_host:
            # DefaultAzureCredential expects 'authority'.
            credential_kwargs["authority"] = self.authority_host
        credential = DefaultAzureCredential(**credential_kwargs)

        client = SecretClient(vault_url=vault_url, credential=credential)

        try:
            secret = client.get_secret(self.secret_name, self.secret_version)
            value = secret.value
        except Exception as e:
            raise TokenFetchError(f"Failed to read token from Azure Key Vault: {e}") from e

        if not value:
            raise TokenFetchError("Azure Key Vault secret is empty")

        return value


@dataclass(frozen=True)
class StdinTokenSource(TokenSource):
    prompt: str = "token: "

    def get(self) -> str:
        import getpass

        print(self.prompt, end="", flush=True)
        token = getpass.getpass("")
        if not token:
            raise TokenFetchError("No bot token provided")
        return token


class TokenSourceFactory:
    """Selects a token source adapter based on loaded config data."""

    @staticmethod
    def from_config(cfg: Mapping[str, Any]) -> TokenSource:
        akv = _get_akv_pointer(cfg)

        if akv is not None:
            return AzureKeyVaultTokenSource(
                vault_name=str(akv.get("vault_name") or ""),
                secret_name=str(akv.get("secret_name") or ""),
                secret_version=(akv.get("secret_version") or None),
                authority_host=(akv.get("authority_host") or None),
            )

        return StdinTokenSource()
