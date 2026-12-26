from types import SimpleNamespace

from app import accounts, api, config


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



def test_recovery_mail_identifies_the_login_even_when_destination_is_routed(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(
        public_app_url="https://medficha-preview.example.test/"
    ))
    monkeypatch.setattr(api, "send_transactional_email", lambda *parts: sent.append(parts) or True)
    assert api.send_password_reset_email("owner@medficha.test", "synthetic-example-token")
    assert sent[0][0] == "owner@medficha.test"
    assert "owner@medficha.test" in sent[0][2]
