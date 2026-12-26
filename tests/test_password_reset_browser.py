import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect


def test_recovery_replaces_stale_login_prefill_and_clears_password():
    root = Path(__file__).parents[1]
    synthetic_token = "synthetic-password-reset-token-test-only"
    correct_account = "admin-sintetico@medficha.test"
    requests = []

    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        page = browser.new_page()

        def respond(route):
            request = route.request
            path = urlsplit(request.url).path
            if path in {"/", "/frontend.js", "/questionnaire-voice.js"}:
                route.fulfill(path=root / ("index.html" if path == "/" else path[1:]))
                return
            headers = {
                "access-control-allow-origin": "https://preview.example.test",
                "access-control-allow-methods": "POST, OPTIONS",
                "access-control-allow-headers": "content-type",
            }
            if request.method == "OPTIONS":
                route.fulfill(status=204, headers=headers)
            elif path == "/api/v1/auth/password-reset/confirm":
                requests.append(request.post_data_json)
                route.fulfill(headers=headers, json={"message": "Senha atualizada.", "email": correct_account})
            elif path == "/api/v1/auth/login":
                requests.append(request.post_data_json)
                route.fulfill(status=401, headers=headers, json={"detail": "E-mail ou senha inválidos."})
            else:
                route.abort()

        page.route("**/*", respond)
        page.goto("https://preview.example.test/#password-reset=" + synthetic_token)
        page.evaluate("""() => {
            document.querySelector("#loginUser").value = "outra-conta@medficha.test";
            document.querySelector("#loginPass").value = "senha-antiga-do-preenchimento";
        }""")
        page.locator("#resetAccountEmail").fill(correct_account.upper())
        page.locator("#resetNewPassword").fill("senha-sintetica-redefinida")
        page.locator("#resetConfirmPassword").fill("senha-sintetica-redefinida")
        page.get_by_role("button", name="Atualizar senha", exact=True).click()
        expect(page.locator("#loginUser")).to_have_value(correct_account)
        expect(page.locator("#loginPass")).to_have_value("")
        expect(page.locator("#loginPass")).to_be_focused()
        assert requests == [{
            "token": synthetic_token, "email": correct_account.upper(), "new_password": "senha-sintetica-redefinida"
        }]
        assert synthetic_token not in page.url
        page.locator("#loginPass").fill("senha-sintetica-redefinida")
        page.locator("#loginPass").press("Enter")
        expect(page.locator("#loginError")).to_have_text("E-mail ou senha inválidos.")
        assert requests[-1] == {"email": correct_account, "password": "senha-sintetica-redefinida"}
        browser.close()
