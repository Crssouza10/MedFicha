from types import SimpleNamespace

from app import accounts


def test_temporary_access_message_contains_synthetic_login(monkeypatch):
    sent = []
    monkeypatch.setattr(
        accounts,
        "get_settings",
        lambda: SimpleNamespace(public_app_url="https://medficha-preview.example.test/"),
    )
    monkeypatch.setattr(
        accounts,
        "send_transactional_email",
        lambda recipient, subject, body: sent.append((recipient, subject, body)) or True,
    )

    assert accounts.send_temporary_access_email(
        "cliente.dev@example.test",
        "012345678901",
        account_type="individual de cliente",
    )
    recipient, subject, body = sent[0]
    assert recipient == "cliente.dev@example.test"
    assert subject == "Acesso inicial ao MEDFICHA"
    assert "https://medficha-preview.example.test" in body
    assert "cliente.dev@example.test" in body
    assert "012345678901" in body

