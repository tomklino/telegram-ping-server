from __future__ import annotations

from unittest.mock import Mock

from src.token_source import (
    AzureKeyVaultTokenSource,
    TokenSourceFactory,
    StdinTokenSource,
)


def test_token_source_factory_selects_stdin_when_no_akv_config(monkeypatch):
    # Arrange: empty config should select stdin adapter.
    cfg = {}

    # Avoid any actual prompting.
    fake = Mock(spec=StdinTokenSource)
    fake.get.return_value = "fake-token"
    monkeypatch.setattr("src.token_source.StdinTokenSource", lambda: fake)

    # Act
    token_source = TokenSourceFactory.from_config(cfg)

    # Assert
    assert token_source.get() == "fake-token"
    fake.get.assert_called_once_with()


def test_token_source_factory_selects_azure_key_vault_and_fetches(monkeypatch):
    cfg = {
        "token": {
            "azure_key_vault": {
                "vault_name": "myvault",
                "secret_name": "telegram-bot-token",
            }
        }
    }

    # Replace AzureKeyVaultTokenSource with a fake that returns a known token.
    fake = Mock(spec=AzureKeyVaultTokenSource)
    fake.get.return_value = "akv-token"

    def _fake_ctor(*, vault_name, secret_name, secret_version=None, authority_host=None):
        assert vault_name == "myvault"
        assert secret_name == "telegram-bot-token"
        assert secret_version is None
        assert authority_host is None
        return fake

    monkeypatch.setattr("src.token_source.AzureKeyVaultTokenSource", _fake_ctor)

    token_source = TokenSourceFactory.from_config(cfg)

    assert token_source.get() == "akv-token"
    fake.get.assert_called_once_with()

