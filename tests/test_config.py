from app.config import Settings


def test_allowed_origins_preserves_existing_origins_and_adds_preview_origin():
    settings = Settings(
        _env_file=None,
        CORS_ORIGINS="https://existing.example.test,http://localhost:5500/",
        CORS_PREVIEW_ORIGIN="https://medficha-preview.example.test/",
    )

    assert settings.allowed_origins == [
        "https://existing.example.test",
        "http://localhost:5500",
        "https://medficha-preview.example.test",
    ]


def test_allowed_origins_deduplicates_preview_origin():
    settings = Settings(
        _env_file=None,
        CORS_ORIGINS="https://medficha-preview.example.test",
        CORS_PREVIEW_ORIGIN="https://medficha-preview.example.test/",
    )

    assert settings.allowed_origins == ["https://medficha-preview.example.test"]

