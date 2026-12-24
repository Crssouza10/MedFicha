import base64
import json
from email import policy
from email.parser import BytesParser
from types import SimpleNamespace
from urllib.parse import parse_qs

from app import email_service


class FakeResponse:
    def __init__(self, value, status=200):
        self.value = value
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.value).encode("utf-8")


def settings(**overrides):
    values = {
        "app_env": "development",
        "gmail_sender_email": "sender@example.test",
        "gmail_client_id": "real-client-id",
        "gmail_client_secret": "real-client-secret",
        "gmail_refresh_token": "real-refresh-token",
        "email_test_recipient": "owner@example.test",
        "public_app_url": "https://medficha-preview.example.test",
        "gmail_delivery_configured": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_gmail_api_refreshes_access_token_and_routes_only_to_approved_development_inbox(
    monkeypatch,
):
    requests = []

    def fake_urlopen(request, timeout):
        assert timeout == 10
        requests.append(request)
        if request.full_url == email_service.TOKEN_URL:
            values = parse_qs(request.data.decode("ascii"))
            assert values == {
                "client_id": ["real-client-id"],
                "client_secret": ["real-client-secret"],
                "refresh_token": ["real-refresh-token"],
                "grant_type": ["refresh_token"],
            }
            return FakeResponse(
                {
                    "access_token": "fresh-access-token",
                    "expires_in": 3600,
                    "scope": email_service.GMAIL_SEND_SCOPE,
                    "token_type": "Bearer",
                }
            )

        assert request.full_url == email_service.GMAIL_SEND_URL
        assert request.method == "POST"
        assert request.get_header("Authorization") == "Bearer fresh-access-token"
        payload = json.loads(request.data.decode("utf-8"))
        raw = payload["raw"]
        decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        message = BytesParser(policy=policy.default).parsebytes(decoded)
        assert message["From"] == "sender@example.test"
        assert message["To"] == "owner@example.test"
        assert message["Subject"] == "Acesso sintético"
        assert "cliente.dev@example.test" in message.get_content()
        return FakeResponse({"id": "gmail-message-id", "threadId": "gmail-thread-id"})

    monkeypatch.setattr(email_service, "get_settings", lambda: settings())
    monkeypatch.setattr(email_service, "urlopen", fake_urlopen)

    assert email_service.send_transactional_email(
        "cliente.dev@example.test",
        "Acesso sintético",
        "Login de teste: cliente.dev@example.test",
    )
    assert [request.full_url for request in requests] == [
        email_service.TOKEN_URL,
        email_service.GMAIL_SEND_URL,
    ]


def test_development_refuses_non_allowlisted_non_synthetic_recipient(monkeypatch):
    monkeypatch.setattr(email_service, "get_settings", lambda: settings())
    monkeypatch.setattr(
        email_service,
        "urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("No Gmail request should be sent")
        ),
    )

    assert not email_service.send_transactional_email(
        "unclassified-person@example.com", "Teste", "Mensagem sintética"
    )


def test_development_requires_a_configured_test_recipient(monkeypatch):
    monkeypatch.setattr(
        email_service,
        "get_settings",
        lambda: settings(email_test_recipient=" ", gmail_delivery_configured=False),
    )
    monkeypatch.setattr(
        email_service,
        "urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("No Gmail request should be sent")
        ),
    )

    assert not email_service.send_transactional_email(
        "cliente.dev@example.test", "Teste", "Mensagem sintética"
    )


def test_wrong_oauth_scope_blocks_gmail_send_api_call(monkeypatch):
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request)
        return FakeResponse(
            {
                "access_token": "access-token-with-too-many-scopes",
                "scope": f"{email_service.GMAIL_SEND_SCOPE} https://www.googleapis.com/auth/gmail.readonly",
            }
        )

    monkeypatch.setattr(email_service, "get_settings", lambda: settings())
    monkeypatch.setattr(email_service, "urlopen", fake_urlopen)

    assert not email_service.send_transactional_email(
        "cliente.dev@example.test", "Teste", "Mensagem sintética"
    )
    assert len(requests) == 1
    assert requests[0].full_url == email_service.TOKEN_URL


def test_gmail_placeholder_values_do_not_enable_delivery(monkeypatch):
    monkeypatch.setattr(
        email_service,
        "get_settings",
        lambda: settings(
            gmail_client_id="seu_client_id_gmail",
            gmail_client_secret="seu_client_secret_gmail",
            gmail_refresh_token="seu_refresh_token_gmail",
            gmail_delivery_configured=False,
        ),
    )
    monkeypatch.setattr(
        email_service,
        "urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("OAuth must remain disabled")
        ),
    )

    assert not email_service.send_transactional_email(
        "cliente.dev@example.test", "Teste", "Mensagem sintética"
    )
