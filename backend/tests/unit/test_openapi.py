from app.cli.__main__ import DEFAULT_OPENAPI_PATH, openapi_document


def test_committed_openapi_snapshot_is_current() -> None:
    """The frontend client is generated from backend/openapi.json; regenerate with
    `make openapi` when the API changes."""
    assert DEFAULT_OPENAPI_PATH.read_text(encoding="utf-8") == openapi_document()


def test_openapi_is_deterministic() -> None:
    assert openapi_document() == openapi_document()
