"""Native API-key storage for the Gemini chat panel (via the keyring package)."""

SERVICE_NAME = "slip-gemini"
KEY_NAME = "api_key"


class KeyringUnavailableError(RuntimeError):
    """Raised when the keyring backend cannot be used (fail fast, explicit)."""


def _keyring():
    try:
        import keyring
    except ImportError as e:
        raise KeyringUnavailableError(
            "Native key storage requires the 'keyring' package. "
            "Install requirements.txt to enable the chat panel."
        ) from e
    return keyring


def load_api_key() -> str | None:
    """Return the stored API key, or None on first launch."""
    try:
        return _keyring().get_password(SERVICE_NAME, KEY_NAME)
    except Exception as e:
        raise KeyringUnavailableError(f"Could not read the API key: {e}") from e


def save_api_key(api_key: str) -> None:
    """Store the API key in the OS-native credential store."""
    key = str(api_key).strip()
    if not key:
        raise ValueError("API key must not be empty")
    try:
        _keyring().set_password(SERVICE_NAME, KEY_NAME, key)
    except Exception as e:
        raise KeyringUnavailableError(f"Could not save the API key: {e}") from e


def delete_api_key() -> None:
    """Remove the stored API key."""
    try:
        _keyring().delete_password(SERVICE_NAME, KEY_NAME)
    except Exception as e:
        raise KeyringUnavailableError(f"Could not delete the API key: {e}") from e
