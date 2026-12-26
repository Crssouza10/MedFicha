"""Exercise the authenticated attendant journey in Chromium against PostgreSQL."""

from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy import select

from app import functional_api
from app.models import Anamnesis, Client, ClinicMembership, PublicIntakeToken
from app.security import hash_token
from tests.helpers import create_client
from tests.test_public_booking import synthetic_cpf
from tests.test_questionnaire_voice_browser import ORIGIN, expect, open_ficha
from tests.test_questionnaire_voice_browser import chromium as chromium
from tests.test_questionnaire_voice_browser import dev_api as dev_api
from tests.test_questionnaire_voice_browser import pytestmark as pytestmark


def paste(page, field, text):
    page.evaluate("(text) => navigator.clipboard.writeText(text)", text)
    field.press("Control+a")
    field.press("Control+v")


def digits(value):
    return "".join(character for character in value if character.isdigit())


def test_attendant_register_find_return_and_transfer_intake(chromium, dev_api, monkeypatch):
    api, db, clinic, staff = dev_api
    membership = db.scalar(select(ClinicMembership).where(ClinicMembership.user_id == staff.id))
    membership.role = "attendant"
    db.commit()
    other_client = create_client(db, clinic.id)
    monkeypatch.setattr(functional_api, "send_temporary_access_email", lambda *a, **kw: False)
    sent = {}

    def observe(request, response):
        path = urlsplit(request.url).path
        if request.method == "POST" and path.endswith("/clients") and response.status_code == 201:
            sent.update(request.post_data_json)
            sent["id"] = response.json()["id"]

    page, _ = open_ficha(
        chromium, api, "/", open_public=False, observe=observe,
        recognizer="window.MEDFICHA_PUBLIC_BASE = 'https://outro-projeto.example.test';",
    )
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=ORIGIN)
    page.evaluate("abrirModal('login')")
    page.locator("#loginUser").fill(staff.email)
    page.locator("#loginPass").fill("correct-horse-battery-staple")
    page.locator("#loginPass").press("Enter")
    expect(page.locator("#modal-login")).to_be_hidden()
    page.evaluate("abrirModal('clientes')")
    registry = page.locator("#modal-clientes")
    expect(registry).to_be_visible()
    registry.get_by_role("button", name="Cadastrar Cliente", exact=False).click()

    suffix = uuid4().hex[:12]
    national = "55" + "9" + str(int(suffix, 16) % 100_000_000).zfill(8)
    normalized_phone = f"+55({national[:2]}){national[2:7]}-{national[7:]}"
    cpf = synthetic_cpf(int(suffix, 16))
    synthetic_name = "Cliente Sintético OS009 " + suffix
    fields = {
        "cliNome": synthetic_name, "cliEmail": f"os009-{suffix}@example.test",
        "cliEndereco": "Rua Sintética, 42", "cliCep": "00000000", "cliCidade": "Cidade Sintética",
        "cliNasc": "1995-01-01",
    }
    for element, value in fields.items():
        page.locator("#" + element).fill(value)

    tel, doc = page.locator("#cliTel"), page.locator("#cliCpf")
    for index, digit in enumerate(national, 1):
        tel.press_sequentially(digit)
        assert digits(tel.input_value()) == national[:index]
    expect(tel).to_have_value(f"({national[:2]}){national[2:7]}-{national[7:]}")
    tel.press("Home")
    tel.press("Delete")
    tel.press_sequentially(national[0])
    assert digits(tel.input_value()) == national
    tel.press("End")
    tel.press("Backspace")
    tel.press_sequentially(national[-1])
    paste(page, tel, "55" + national)
    expect(tel).to_have_value(normalized_phone)
    tel.press("Control+a")
    tel.press_sequentially("+55" + national)
    expect(tel).to_have_value(normalized_phone)
    tel.press("Home")
    tel.press("Delete")
    assert digits(tel.input_value()) == "55" + national[1:]
    tel.press("Home")
    tel.press_sequentially(national[0])
    expect(tel).to_have_value(normalized_phone)
    page.evaluate("document.querySelector('#cliTel').setSelectionRange(13, 13)")
    tel.press("Backspace")
    assert digits(tel.input_value())[2:] == national[:6] + national[7:]
    tel.press_sequentially(national[6])
    expect(tel).to_have_value(normalized_phone)
    page.evaluate("document.querySelector('#cliTel').setSelectionRange(9, 10)")
    tel.press_sequentially(normalized_phone[9])
    expect(tel).to_have_value(normalized_phone)

    raw_cpf = digits(cpf)
    for index, digit in enumerate(raw_cpf, 1):
        doc.press_sequentially(digit)
        assert digits(doc.input_value()) == raw_cpf[:index]
    expect(doc).to_have_value(cpf)
    page.evaluate("document.querySelector('#cliCpf').setSelectionRange(4, 4)")
    doc.press("Backspace")
    assert digits(doc.input_value()) == raw_cpf[:2] + raw_cpf[3:]
    doc.press_sequentially(raw_cpf[2])
    expect(doc).to_have_value(cpf)
    doc.press("Home")
    doc.press("Delete")
    doc.press_sequentially(raw_cpf[0])
    page.evaluate("document.querySelector('#cliCpf').setSelectionRange(4, 5)")
    doc.press_sequentially(cpf[4])
    doc.press("End")
    doc.press("Backspace")
    doc.press_sequentially(raw_cpf[-1])
    expect(doc).to_have_value(cpf)
    paste(page, doc, raw_cpf)
    expect(doc).to_have_value(cpf)
    expect(tel).to_have_value(normalized_phone)

    registry.get_by_role("button", name="Salvar Cliente", exact=False).click()
    expect(registry.locator("#formCli")).to_be_hidden()
    assert sent["phone"] == normalized_phone and sent["cpf"] == cpf
    client_id = UUID(sent["id"])
    db.expire_all()
    record = db.get(Client, client_id)
    assert record.phone == sent["phone"] and record.cpf == sent["cpf"]

    page.locator("#clienteBusca").fill(synthetic_name)
    registry.get_by_role("button", name="Procurar", exact=True).click()
    row = registry.get_by_role("row").filter(has_text=synthetic_name)
    expect(row).to_be_visible()
    row.get_by_role("button", name="Enviar ficha", exact=True).click()
    panel = page.locator("#modal-cadastro")
    expect(panel).to_be_visible()
    expect(panel.locator("#cliente-ficha")).to_have_value(str(client_id))
    expect(panel.locator("#intakePhone")).to_contain_text(normalized_phone)
    panel.get_by_role("button", name="Criar link individual", exact=False).click()

    whatsapp = panel.get_by_role("link", name="Abrir WhatsApp")
    expect(whatsapp).to_have_attribute("href", "https://wa.me/55" + national)
    panel.get_by_role("button", name="Copiar Link", exact=False).click()
    expect(page.locator("#toast")).to_contain_text("Link copiado")
    link = page.evaluate("navigator.clipboard.readText()")
    parts = urlsplit(link)
    assert parts.scheme + "://" + parts.netloc == ORIGIN and parts.path == "/" and not parts.query
    assert parts.fragment.startswith("intake=")
    token_hash = hash_token(parts.fragment.removeprefix("intake="))
    anamnese_id = db.scalar(select(PublicIntakeToken.anamnesis_id).where(PublicIntakeToken.token_hash == token_hash))
    ficha = db.get(Anamnesis, anamnese_id)
    assert ficha is not None and ficha.client_id == client_id and ficha.clinic_id == clinic.id

    destinations = []

    def intercept_whatsapp(route):
        destinations.append(urlsplit(route.request.url))
        route.fulfill(status=200, body="Synthetic WhatsApp destination intercepted")

    page.context.route("https://wa.me/**", intercept_whatsapp)
    with page.expect_popup() as popup_info:
        whatsapp.click()
    message_tab = popup_info.value
    message_tab.wait_for_load_state()
    assert len(destinations) == 1
    assert destinations[0].path == "/55" + national
    assert not destinations[0].query and not destinations[0].fragment
    message_tab.close()

    panel.locator("#cliente-ficha").select_option(str(other_client.id))
    expect(panel.locator("#intakePhone")).to_contain_text("Celular pendente")
    expect(panel.locator("#linkFicha-cad")).to_have_text("")
    expect(whatsapp).to_be_hidden()
    panel.locator(".fechar").click()
    expect(registry).to_be_visible()
    expect(page.locator("#clienteBusca")).to_have_value(synthetic_name)
    expect(row).to_be_visible()
    expect(page.locator("#modal-login")).to_be_hidden()
    row.get_by_role("button", name="Editar", exact=True).click()
    expect(registry.locator("#cliTel")).to_have_value(normalized_phone)
    expect(registry.locator("#cliCpf")).to_have_value(cpf)
    registry.locator("#openClientIntake").click()
    panel.locator(".fechar").click()
    expect(registry.locator("#cliCpf")).to_have_value(cpf)

    recipient, _ = open_ficha(chromium, api, "/#" + parts.fragment)
    expect(recipient.locator("#publicIntakeForm")).to_be_visible()
    expect(recipient.locator("#publicClientRegistrationForm")).to_be_hidden()
    assert not urlsplit(recipient.url).fragment
