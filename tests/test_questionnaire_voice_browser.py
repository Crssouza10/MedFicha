"""Browser regressions against the real API and a disposable PostgreSQL database."""

import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import Anamnesis, Client, QuestionnaireVersion
from app.questionnaire import QUESTIONNAIRE_V1
from tests.helpers import create_client, create_member
from tests.test_public_booking import synthetic_cpf

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect

ROOT = Path(__file__).parents[1]
ORIGIN = "https://medficha-git-development-carlos-roberto1.vercel.app"
POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="Disposable PostgreSQL is required.")

RECOGNITION = """
window.recognitionStarts = 0;
window.recognitionAborts = 0;
class LocalRecognition {
  get processLocally() { return this.local; }
  set processLocally(value) { this.local = value; }
  static async available(options) {
    if (!options.processLocally || options.langs.join() !== "pt-BR") throw Error("Invalid availability check");
    return window.localAvailability ?? "available";
  }
  static async install(options) {
    if (!options.processLocally || options.langs.join() !== "pt-BR") throw Error("Invalid install");
    window.localAvailability = "available";
    return true;
  }
  start() {
    if (this.processLocally !== true || this.lang !== "pt-BR") throw Error("Remote recognition prohibited");
    window.recognitionStarts++;
    window.recognition = this;
    this.onstart();
  }
  abort() { window.recognitionAborts++; }
  speak(...alternatives) {
    const result = alternatives.map(transcript => ({transcript}));
    result.isFinal = true;
    this.onresult?.({resultIndex: 0, results: [result]});
  }
}
window.SpeechRecognition = LocalRecognition;
"""


@pytest.fixture
def dev_api():
    engine = create_engine(POSTGRES_URL)

    def get_test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    try:
        with TestClient(app) as client, Session(engine) as db:
            clinic, owner = create_member(db)
            clinic.public_booking_enabled = True
            db.add(QuestionnaireVersion(
                clinic_id=clinic.id, version=1, title=QUESTIONNAIRE_V1["title"],
                schema_json=QUESTIONNAIRE_V1, is_published=True,
            ))
            db.commit()
            yield client, db, clinic, owner
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.fixture
def chromium():
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        yield browser, driver.devices["Pixel 7"]
        browser.close()


def open_ficha(
    chromium, api, path, *, mobile=False, origin=ORIGIN, recognizer=RECOGNITION, open_public=True, observe=None
):
    browser, phone = chromium
    page = browser.new_page(**(phone if mobile else {"viewport": {"width": 1366, "height": 900}}))
    page.add_init_script(recognizer)
    writes = []

    def serve(route):
        request = route.request
        url = urlsplit(request.url)
        if url.path.startswith("/api/"):
            headers = {
                "access-control-allow-origin": origin,
                "access-control-allow-methods": "GET, POST, PUT, OPTIONS",
                "access-control-allow-headers": "authorization, content-type",
            }
            if request.method == "OPTIONS":
                route.fulfill(status=204, headers=headers)
                return
            if request.method != "GET":
                writes.append((request.method, url.path))
            response = api.request(
                request.method, url.path + ("?" + url.query if url.query else ""),
                content=request.post_data_buffer,
                headers={key: value for key, value in request.headers.items()
                         if key in {"authorization", "content-type"}},
            )
            if observe:
                observe(request, response)
            headers["content-type"] = response.headers.get("content-type", "application/json")
            route.fulfill(status=response.status_code, headers=headers, body=response.content)
            return
        assets = {"/": "index.html", "/frontend.js": "frontend.js", "/questionnaire-voice.js": "questionnaire-voice.js"}
        if url.path in assets and url.netloc == urlsplit(origin).netloc:
            route.fulfill(path=ROOT / assets[url.path])
        else:
            route.abort()

    page.route("**/*", serve)
    page.goto(origin + path)
    if open_public and "#intake=" not in path:
        page.get_by_role("button", name="Acessar Ficha de Anamnese").click()
    return page, writes


def dictate(page, field, *alternatives):
    input_field = page.locator(f"#q-{field}")
    input_field.locator("..").get_by_role("button", name="Ditar resposta:", exact=False).click()
    expect(input_field.locator("..").get_by_role("status")).to_have_text("Ouvindo uma resposta…")
    page.evaluate("values => window.recognition.speak(...values)", list(alternatives))
    return input_field


def complete_required(page, phone):
    cpf = synthetic_cpf(phone)
    for field, value in {
        "nome": "Pessoa Sintética OS008",
        "telefone": phone,
        "cpf": cpf,
        "cep": "01000-000",
        "data_nascimento": "1990-01-01",
        "endereco": "Rua de teste",
        "email": "sintetico-os008@example.test",
        "cidade": "Cidade Sintética",
    }.items():
        page.locator(f"#q-{field}").fill(value)
    return cpf


def test_voice_public_desktop_and_confirmation(dev_api, chromium):
    api, db, clinic, _ = dev_api
    page, writes = open_ficha(chromium, api, f"/?clinic={clinic.id}")
    fields = page.locator("#publicQuestionnaireFields")
    expect(fields.locator("[data-question-id]")).to_have_count(50)
    expect(fields.get_by_role("button", name="Ditar resposta:", exact=False)).to_have_count(49)
    expect(fields.locator("#q-data_ficha")).to_be_disabled()
    assert page.evaluate("window.recognitionStarts") == 0

    phone = f"11 9{uuid4().int % 100000000:08d}"
    cpf = complete_required(page, phone)
    expect(dictate(page, "cpf", "99 " + cpf)).to_have_value(cpf)
    expect(dictate(page, "cpf", cpf.replace(".", " ").replace("-", " "))).to_have_value(cpf)
    expect(dictate(page, "telefone", "11 9 oito oito oito oito 8 zero quatro um")).to_have_value("+55(11)98888-8041")
    expect(dictate(page, "cep", "zero um zero zero zero zero zero zero")).to_have_value("01000-000")
    expect(dictate(page, "email", "sintetico arroba exemplo ponto test")).to_have_value("sintetico@exemplo.test")
    expect(dictate(page, "data_nascimento", "31/02/1991")).to_have_value("1990-01-01")
    expect(dictate(page, "data_nascimento", "10 de maio de 1990")).to_have_value("1990-05-10")
    expect(dictate(page, "diabetes", "Sim", "Não")).to_have_value("")
    expect(fields.get_by_text("Resposta ambígua.", exact=False)).to_be_visible()
    expect(dictate(page, "diabetes", "Não sei")).to_have_value("")
    expect(dictate(page, "diabetes", "Sim.")).to_have_value("true")
    expect(dictate(page, "hepatite", "Não.")).to_have_value("false")
    expect(dictate(page, "observacoes", "Primeiro texto sintético.")).to_have_value("Primeiro texto sintético.")

    page.get_by_role("button", name="Revisar respostas").click()
    review = page.locator("#publicClientReviewSummary")
    expect(review.get_by_text("Primeiro texto sintético.")).to_be_visible()
    review.get_by_role("button", name="Corrigir Observações", exact=False).click()
    expect(page.locator("#q-observacoes")).to_be_focused()
    expect(dictate(page, "observacoes", "Texto corrigido por voz.")).to_have_value("Texto corrigido por voz.")
    page.locator("#q-observacoes").fill("")
    page.get_by_role("button", name="Revisar respostas").click()
    expect(review.get_by_text("Texto corrigido por voz.")).to_have_count(0)
    assert writes == []
    assert db.scalar(select(Anamnesis).where(Anamnesis.clinic_id == clinic.id)) is None

    page.get_by_role("button", name="Confirmar e salvar ficha").click()
    page.wait_for_function("document.querySelector('#publicClientSaved').style.display === 'block'")
    assert len(writes) == 1 and writes[0][0] == "POST"
    db.expire_all()
    saved = db.scalars(select(Anamnesis).where(Anamnesis.clinic_id == clinic.id)).one()
    assert saved.confirmed_at and saved.answers_json["diabetes"] is True and saved.answers_json["hepatite"] is False
    assert saved.answers_json["observacoes"] is None
    assert saved.answers_json["data_nascimento"] == "1990-05-10"
    assert db.get(Client, saved.client_id).cpf == cpf
    page.close()


def test_voice_intake_mobile_cancellation_failures_and_navigation(dev_api, chromium):
    api, db, clinic, owner = dev_api
    customer = create_client(db, clinic.id)
    login = api.post("/api/v1/auth/login", json={"email": owner.email, "password": "correct-horse-battery-staple"})
    auth = {"Authorization": f"Bearer {login.json()['access_token']}"}
    invite = api.post(f"/api/v1/clinics/{clinic.id}/intake-links", headers=auth, json={"client_id": str(customer.id)})
    assert invite.status_code == 201
    page, writes = open_ficha(chromium, api, "/#intake=" + invite.json()["token"], mobile=True)
    expect(page.locator("#q-nome")).to_be_visible()
    complete_required(page, f"11 9{uuid4().int % 100000000:08d}")
    group = page.locator("#q-observacoes").locator("..")
    status = group.get_by_role("status")
    dictate_button = group.get_by_role("button", name="Ditar resposta:", exact=False)
    interrupt = group.get_by_role("button", name="Interromper ditado:", exact=False)
    page.evaluate("window.localAvailability = 'downloadable'")
    dictate_button.click()
    expect(status).to_contain_text("Pacote local pt-BR indisponível")
    assert page.evaluate("window.recognitionStarts") == 0
    page.get_by_role("button", name="Preparar português").click()
    expect(page.get_by_text("Português disponível.", exact=False)).to_be_visible()
    assert page.evaluate("window.recognitionStarts") == 0

    for code, expected in [
        ("not-allowed", "Permissão do microfone negada"),
        ("audio-capture", "Microfone indisponível"),
        ("no-speech", "Nenhuma fala reconhecida"),
        ("network", "interrompeu o reconhecimento"),
    ]:
        dictate_button.click()
        expect(status).to_have_text("Ouvindo uma resposta…")
        page.evaluate("code => window.recognition.onerror({error: code})", code)
        expect(status).to_contain_text(expected)

    dictate_button.click()
    expect(status).to_have_text("Ouvindo uma resposta…")
    page.evaluate("window.dispatchEvent(new Event('offline'))")
    expect(status).to_contain_text("Conexão interrompida")
    dictate_button.click()
    expect(interrupt).to_be_visible()
    interrupt.click()
    expect(status).to_have_text("Ditado interrompido.")
    dictate_button.click()
    expect(status).to_have_text("Ouvindo uma resposta…")
    page.locator("#q-observacoes").fill("Entrada manual")
    page.evaluate("window.recognition.speak('atribuição tardia')")
    expect(page.locator("#q-observacoes")).to_have_value("Entrada manual")

    dictate_button.click()
    expect(status).to_have_text("Ouvindo uma resposta…")
    page.get_by_role("button", name="Revisar e confirmar").click()
    page.evaluate("window.recognition.speak('fora da edição')")
    expect(page.locator("#intakeReviewSummary").get_by_text("Entrada manual")).to_be_visible()
    assert writes == []
    page.locator("#intakeReviewSummary").get_by_role("button", name="Corrigir Observações", exact=False).click()
    expect(dictate(page, "observacoes", "Resposta revista.")).to_have_value("Resposta revista.")
    page.get_by_role("button", name="Revisar e confirmar").click()
    page.get_by_role("button", name="Confirmar ficha").click()
    expect(page.locator("#publicIntakeStatus")).to_contain_text("Ficha confirmada")
    assert writes == [("PUT", "/api/v1/public/intake/answers"), ("POST", "/api/v1/public/intake/confirm")]
    saved = db.scalars(select(Anamnesis).where(Anamnesis.client_id == customer.id)).one()
    assert saved.confirmed_at and saved.answers_json["observacoes"] == "Resposta revista."
    page.close()


@pytest.mark.parametrize("native,origin", [(False, ORIGIN), (True, "https://example.test")])
def test_manual_fallback_when_recognition_is_unsafe_or_outside_dev(dev_api, chromium, native, origin):
    api, _, clinic, _ = dev_api
    recognizer = RECOGNITION if native else "window.SpeechRecognition = undefined;"
    page, writes = open_ficha(chromium, api, f"/?clinic={clinic.id}", origin=origin, recognizer=recognizer)
    expect(page.locator("#q-nome")).to_be_editable()
    expect(page.get_by_role("button", name="Ditar resposta:", exact=False)).to_have_count(0)
    if origin == ORIGIN:
        expect(page.get_by_text("Ditado local indisponível", exact=False)).to_be_visible()
    complete_required(page, "11 98888-8043")
    page.get_by_role("button", name="Revisar respostas").click()
    expect(page.locator("#publicClientReviewSummary").get_by_text("Pessoa Sintética OS008")).to_be_visible()
    assert writes == []
    page.close()
