from types import SimpleNamespace

from app import email_service


class FakeSMTP:
    instances = []

    def __init__(self, *args, **kwargs):
        self.messages = []
        self.auth_mechanism = None
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def ehlo(self):
        return None

    def starttls(self, *, context):
        assert context is not None

    def auth(self, mechanism, callback):
        self.auth_mechanism = mechanism
        assert callback(None).startswith(b"user=approved@example.test\x01auth=Bearer ")

    def send_message(self, message):
        self.messages.append(message)


def test_development_email_is_limited_to_approved_mailbox(monkeypatch):
    settings = SimpleNamespace(
        app_env="development",
        smtp_username="approved@example.test",
        gmail_client_id="real-client-id",
        gmail_client_secret="real-client-secret",
        gmail_refresh_token="real-refresh-token",
        email_test_recipient="approved@example.test",
        public_app_url="https://medficha-preview.example.test",
        gmail_delivery_configured=True,
    )
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)
    monkeypatch.setattr(email_service, "_gmail_access_token", lambda: "access-token")
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    FakeSMTP.instances.clear()

    assert not email_service.send_transactional_email(
        "other@example.test", "Teste", "Mensagem sintética"
    )
    assert FakeSMTP.instances == []
    assert email_service.send_transactional_email(
        "APPROVED@example.test", "Teste", "Mensagem sintética"
    )
    assert len(FakeSMTP.instances) == 1
    assert FakeSMTP.instances[0].auth_mechanism == "XOAUTH2"
    message = FakeSMTP.instances[0].messages[0]
    assert message["From"] == "approved@example.test"
    assert message["To"] == "approved@example.test"


def test_gmail_placeholder_values_do_not_enable_delivery(monkeypatch):
    settings = SimpleNamespace(
        app_env="development",
        smtp_username="approved@example.test",
        gmail_client_id="seu_client_id_gmail",
        gmail_client_secret="seu_client_secret_gmail",
        gmail_refresh_token="seu_refresh_token_gmail",
        email_test_recipient="approved@example.test",
        public_app_url="https://medficha-preview.example.test",
        gmail_delivery_configured=False,
    )
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)
    monkeypatch.setattr(
        email_service,
        "_gmail_access_token",
        lambda: (_ for _ in ()).throw(AssertionError("OAuth must remain disabled")),
    )

    assert not email_service.send_transactional_email(
        "approved@example.test", "Teste", "Mensagem sintética"
    )
