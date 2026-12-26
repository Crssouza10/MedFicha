"""Exercise the authenticated attendant journey in Chromium against PostgreSQL."""

from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy import select

from app import access_api, config, functional_api
from app.models import (
    Anamnesis,
    Appointment,
    AuditEvent,
    Client,
    ClientAccount,
    ClinicMembership,
    Professional,
    PublicIntakeToken,
    QuestionnaireVersion,
    User,
    utc_now,
)
from app.questionnaire import QUESTIONNAIRE_V2
from app.security import hash_password
from tests.helpers import create_client, create_member
from tests.test_functional_api import auth_headers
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


def test_attendant_register_find_and_get_production_only_notice(chromium, dev_api, monkeypatch):
    api, db, clinic, staff = dev_api
    settings = config.Settings(_env_file=None, APP_ENV="development", WHATSAPP_ENABLED="true")
    monkeypatch.setattr(config, "get_settings", lambda: settings)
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

    page, _ = open_ficha(chromium, api, "/", open_public=False, observe=observe)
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
    row.get_by_role("button", name="Editar", exact=True).click()
    registry.locator("#openClientIntake").click()
    panel = page.locator("#modal-envio-ficha")
    expect(panel.locator(".abas")).to_have_count(0)
    expect(panel).to_be_visible()
    expect(panel.locator("#cliente-ficha")).to_have_value(str(client_id))
    expect(panel.locator("#intakePhone")).to_contain_text(normalized_phone)
    expect(panel.get_by_role("button", name="Copiar Link", exact=False)).to_have_count(0)
    expect(panel.get_by_role("link", name="Abrir WhatsApp")).to_have_count(0)
    panel.get_by_role("button", name="Criar e Enviar Ficha").click()
    expect(panel.locator("#intakeSendStatus")).to_have_text(
        "O envio da Ficha de Anamnese pelo WhatsApp será realizado exclusivamente no ambiente de Produção."
    )
    assert db.scalar(select(Anamnesis.id).where(Anamnesis.clinic_id == clinic.id)) is None
    assert db.scalar(select(PublicIntakeToken.id).where(PublicIntakeToken.clinic_id == clinic.id)) is None
    panel.locator("#cliente-ficha").select_option(str(other_client.id))
    expect(panel.locator("#intakePhone")).to_contain_text("Celular pendente")
    expect(panel.locator("#intakeSendStatus")).to_be_empty()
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

def test_attendant_readonly_history_is_scoped_to_registered_client(chromium, dev_api):
    api, db, clinic, staff = dev_api
    membership = db.scalar(select(ClinicMembership).where(ClinicMembership.user_id == staff.id))
    membership.role = "attendant"
    other_clinic, _ = create_member(db)
    with_history = create_client(db, clinic.id)
    empty = create_client(db, clinic.id)
    other_client = create_client(db, clinic.id)
    foreign = create_client(db, other_clinic.id)
    with_history.full_name = "Cliente Sintético com Histórico"
    empty.full_name = "Cliente Sintético sem Ficha"
    other_client.full_name = "Cliente Sintético vizinho"
    foreign.full_name = "Cliente Sintético de outra clínica"
    version_1 = db.scalar(select(QuestionnaireVersion).where(QuestionnaireVersion.clinic_id == clinic.id))
    version_2 = QuestionnaireVersion(
        clinic_id=clinic.id, version=2, title=QUESTIONNAIRE_V2["title"],
        schema_json=QUESTIONNAIRE_V2, is_published=True,
    )
    foreign_version = QuestionnaireVersion(
        clinic_id=other_clinic.id, version=2, title=QUESTIONNAIRE_V2["title"],
        schema_json=QUESTIONNAIRE_V2, is_published=True,
    )
    db.add_all([version_2, foreign_version])
    db.flush()

    def history_for(client, version, stamp, note):
        return Anamnesis(
            clinic_id=client.clinic_id, client_id=client.id, questionnaire_version_id=version.id,
            status="confirmed", created_at=stamp, confirmed_at=stamp,
            answers_json={"nome": client.full_name, "diabetes": False, "observacoes": note},
        )

    now = datetime.now(timezone.utc)
    previous = history_for(with_history, version_1, now - timedelta(days=1), "Observação sintética anterior")
    newest = history_for(with_history, version_2, now, "Observação sintética mais recente")
    neighbor = history_for(other_client, version_2, now, "Observação sintética vizinha")
    foreign_record = history_for(foreign, foreign_version, now, "Observação sintética externa")
    invitation = Anamnesis(
        clinic_id=clinic.id, client_id=with_history.id, questionnaire_version_id=version_2.id,
        status="sent", created_at=now + timedelta(seconds=1), answers_json={},
    )
    db.add_all([previous, newest, neighbor, foreign_record, invitation])
    db.commit()

    path = f"/api/v1/clinics/{clinic.id}/clients/{with_history.id}/anamneses"
    foreign_path = f"/api/v1/clinics/{other_clinic.id}/clients/{foreign.id}/anamneses"
    auth_result = api.post("/api/v1/auth/login", json={"email": staff.email, "password": "correct-horse-battery-staple"})
    headers = {"Authorization": f"Bearer {auth_result.json()['access_token']}"}
    assert api.get(path).status_code == 401
    denied_paths = [
        path + f"/{neighbor.id}",
        path + f"/{foreign_record.id}",
        f"/api/v1/clinics/{clinic.id}/clients/{foreign.id}/anamneses",
        foreign_path,
        foreign_path + f"/{foreign_record.id}",
    ]
    denial_statuses = [api.get(target, headers=headers).status_code for target in denied_paths]
    assert denial_statuses == [404] * len(denied_paths)
    update_status = api.put(path + f"/{newest.id}", headers=headers, json={"answers": {}}).status_code
    assert update_status == 405

    page, writes = open_ficha(chromium, api, "/", open_public=False)
    page.locator("#btnLoginNav").click()
    page.locator("#loginUser").fill(staff.email)
    page.locator("#loginPass").fill("correct-horse-battery-staple")
    page.locator("#loginPass").press("Enter")
    expect(page.locator("#btnSair")).to_be_visible()
    page.locator('[data-modal="clientes"]').click()
    registry = page.locator("#modal-clientes")
    assert registry.locator(".client-actions-grid button").all_text_contents() == [
        "➤ Enviar Ficha Anamnese", "♙ Cadastrar Cliente",
    ]
    search = registry.locator("#clienteBusca")
    search.fill("Cliente Sintético")
    search.press("Enter")
    row = registry.get_by_role("row").filter(has_text=with_history.full_name)
    expect(row).to_be_visible()
    assert row.get_by_role("button").all_text_contents() == ["Editar", "Visualizar Ficha", "Inativar"]
    row.get_by_role("button", name="Visualizar Ficha").click()
    view = page.get_by_role("dialog", name="Ficha de Anamnese")
    answers = view.locator("#clientAnamnesisAnswers")
    expect(view).to_be_visible()
    expect(view.locator("#clientAnamnesisName")).to_have_text(with_history.full_name)
    expect(answers.get_by_role("heading", name="Página 1 — Dados pessoais")).to_be_visible()
    expect(answers.get_by_role("heading", name="Página 2 — Anamnese pessoal")).to_be_visible()
    expect(answers.locator("dt").get_by_text("Diabetes", exact=True).locator("xpath=following-sibling::dd[1]")).to_have_text("Não")
    expect(answers).to_contain_text(newest.answers_json["observacoes"])
    expect(answers).not_to_contain_text(neighbor.answers_json["observacoes"])
    expect(view.locator("input,textarea,[contenteditable]")).to_have_count(0)
    expect(view.get_by_role("button")).to_have_count(1)
    choice = view.get_by_label("Histórico de fichas")
    expect(choice.locator("option")).to_have_count(3)
    expect(choice).to_have_value(str(newest.id))
    choice.select_option(str(previous.id))
    expect(answers).to_contain_text(previous.answers_json["observacoes"])
    expect(answers).not_to_contain_text(newest.answers_json["observacoes"])
    view.get_by_role("button", name="Fechar ficha de anamnese").click()
    expect(registry).to_be_visible()
    expect(search).to_have_value("Cliente Sintético")
    expect(row.get_by_role("button", name="Visualizar Ficha")).to_be_focused()

    registry.get_by_role("row").filter(has_text=empty.full_name).get_by_role("button", name="Visualizar Ficha").click()
    expect(view.get_by_role("status")).to_have_text("Este cliente ainda não possui ficha de anamnese disponível.")
    expect(choice).to_be_hidden()
    expect(answers).to_be_empty()
    view.get_by_role("button", name="Fechar ficha de anamnese").click()
    expect(registry).to_be_visible()
    expect(page.locator("#btnSair")).to_be_visible()
    assert not any(method in {"PUT", "PATCH", "DELETE"} for method, _ in writes)

    registry.locator(".fechar").click()
    page.locator("#btnPainelClinica").click()
    dashboard = page.locator("#modal-cadastro")
    dashboard.get_by_role("button", name="Agendamentos", exact=False).click()
    expect(dashboard.locator("#tabelaAgendamentosAdmin")).to_be_visible()
    dashboard.get_by_role("button", name="Enviar Ficha Anamnese").click()
    sender = page.get_by_role("dialog", name="Enviar Ficha Anamnese")
    expect(sender.get_by_role("button", name="Criar e Enviar Ficha")).to_be_visible()
    expect(sender.locator(".abas")).to_have_count(0)
    sender.get_by_role("button", name="Fechar envio de ficha").click()
    expect(dashboard.locator("#tabelaAgendamentosAdmin")).to_be_visible()


def sign_in_for_profiles(chromium, api, user):
    page, _ = open_ficha(chromium, api, "/", open_public=False)
    page.set_default_timeout(8000)
    page.evaluate("abrirModal('login')")
    page.locator("#loginUser").fill(user.email)
    page.locator("#loginPass").fill("correct-horse-battery-staple")
    page.locator("#loginPass").press("Enter")
    expect(page.locator("#modal-login")).to_be_hidden()
    return page


def test_profile_matrix_collaborators_and_portal_are_scoped(chromium, dev_api, monkeypatch):
    api, db, clinic, master = dev_api
    monkeypatch.setattr(access_api, "send_temporary_access_email", lambda *args, **kwargs: True)
    other_clinic, other_master = create_member(db)
    _, attendant = create_member(db, role="attendant")
    customer = User(
        email=f"os012-client-{uuid4().hex}@example.test", full_name="Cliente titular sintético",
        password_hash=hash_password("correct-horse-battery-staple"),
    )
    db.add(customer)
    db.add(ClinicMembership(clinic_id=clinic.id, user_id=attendant.id, role="attendant"))
    db.commit()
    customer_record = create_client(db, clinic.id)
    customer_record.full_name = "Cliente titular sintético"
    other_customer = create_client(db, clinic.id)
    questionnaire = db.scalar(select(QuestionnaireVersion).where(QuestionnaireVersion.clinic_id == clinic.id))
    professional = Professional(clinic_id=clinic.id, full_name="Profissional sintético")
    db.add_all([
        professional,
        ClientAccount(
            clinic_id=clinic.id, client_id=customer_record.id, user_id=customer.id, email_verified_at=utc_now(),
        ),
    ])
    db.flush()
    now = utc_now()
    own_form, foreign_form = [
        Anamnesis(
            clinic_id=clinic.id, client_id=record.id, questionnaire_version_id=questionnaire.id,
            status="confirmed", confirmed_at=now, answers_json={"motivo": marker},
        )
        for record, marker in [(customer_record, "Resposta sintética própria"), (other_customer, "Outra resposta")]
    ]
    db.add_all([own_form, foreign_form])
    for offset, record, marker in [(1, customer_record, "Visita sintética própria"), (2, other_customer, "Outra visita")]:
        start = now + timedelta(days=offset)
        db.add(Appointment(
            clinic_id=clinic.id, client_id=record.id, professional_id=professional.id, appointment_type=marker,
            starts_at=start, ends_at=start + timedelta(minutes=30), status="confirmed",
        ))
    db.commit()

    path = f"/api/v1/clinics/{clinic.id}"
    other_path = f"/api/v1/clinics/{other_clinic.id}"
    master_headers = auth_headers(api, master)
    attendant_headers = auth_headers(api, attendant)
    other_headers = auth_headers(api, other_master)
    profiles = api.get(path + "/profiles", headers=master_headers).json()
    assert [profile["code"] for profile in profiles] == ["master", "attendant", "client"]
    assert api.get(other_path + "/profiles", headers=master_headers).status_code == 404
    assert api.get(path + "/profiles", headers=attendant_headers).status_code == 403
    matrix = {"name": "Recepção sintética", "description": "Apenas consulta", "is_active": True}
    for resource, action in [("profiles", "administer"), ("future_module", "view")]:
        forbidden = {**matrix, "code": "forbidden", "permissions": [
            {"resource": resource, "action": action, "allowed": True},
        ]}
        assert api.post(path + "/profiles", headers=master_headers, json=forbidden).status_code == 422
    assert api.put(path + "/profiles/master", headers=master_headers, json={
        **matrix, "is_active": False,
    }).status_code == 409
    assert api.post(path + f"/collaborators/{master.id}/deactivate", headers=master_headers).status_code == 409
    assert api.put(path + "/profiles/attendant", headers=attendant_headers, json=matrix).status_code == 403

    master_page = sign_in_for_profiles(chromium, api, master)
    for module in ["clientes", "profissional", "colaboradores", "perfis"]:
        expect(master_page.locator(f'[data-modal="{module}"]')).to_be_visible()
    master_page.locator('[data-modal="perfis"]').click()
    select_profile = master_page.locator("#profileSelect")
    expect(select_profile.locator('option[value="master"]')).to_have_count(1)
    master_page.locator("#createProfile").click()
    master_page.locator("#profileCode").fill("recepcao")
    master_page.locator("#profileName").fill(matrix["name"])
    master_page.locator("#profileDescription").fill(matrix["description"])
    master_page.locator('#profileRules [data-resource="clients"][data-action="view"]').check()
    master_page.get_by_role("button", name="Salvar perfil e permissões").click()
    expect(master_page.locator("#profilesStatus")).to_have_text("Perfil e permissões salvos.")
    assert api.get(other_path + "/profiles", headers=other_headers).status_code == 200
    assert api.put(other_path + "/profiles/recepcao", headers=other_headers, json=matrix).status_code == 404

    payload = {"full_name": "Colaborador sintético", "email": f"os012-{uuid4().hex}@example.test", "role": "professional"}
    created = api.post(path + "/collaborators", headers=master_headers, json=payload)
    assert created.status_code == 201
    assert created.json()["profile_code"] == "attendant"
    assert api.post(path + "/collaborators", headers=attendant_headers, json={
        **payload, "email": f"os012-{uuid4().hex}@example.test", "role": "admin",
    }).status_code == 403
    assert api.post(path + "/collaborators", headers=attendant_headers, json={
        **payload, "email": f"os012-{uuid4().hex}@example.test",
    }).status_code == 201
    assert api.put(path + f"/collaborators/{attendant.id}", headers=attendant_headers, json={
        "full_name": attendant.full_name, "email": attendant.email, "role": "professional",
    }).status_code == 403
    assert api.post(path + f"/collaborators/{master.id}/deactivate", headers=attendant_headers).status_code == 403

    attendant_page = sign_in_for_profiles(chromium, api, attendant)
    expect(attendant_page.locator('[data-modal="colaboradores"]')).to_be_visible()
    expect(attendant_page.locator('[data-modal="perfis"]')).to_be_hidden()
    attendant_page.evaluate("abrirModal('perfis')")
    expect(attendant_page.locator("#modal-perfis")).to_be_hidden()
    assigned = api.put(path + f"/collaborators/{attendant.id}", headers=master_headers, json={
        "full_name": attendant.full_name, "email": attendant.email, "role": "attendant", "profile_code": "recepcao",
    })
    assert assigned.status_code == 200
    assert assigned.json()["profile_code"] == "recepcao"
    assert api.get(path + "/clients", headers=attendant_headers).status_code == 401
    restricted = auth_headers(api, attendant)
    assert api.get(path + "/clients", headers=restricted).status_code == 200
    assert api.get(path + "/collaborators", headers=restricted).status_code == 403
    assert api.put(path + "/profiles/recepcao", headers=master_headers, json={
        **matrix, "permissions": [{"resource": "clients", "action": "view", "allowed": False}],
    }).status_code == 200
    assert api.get(path + "/clients", headers=restricted).status_code == 401
    assert api.get(path + "/clients", headers=auth_headers(api, attendant)).status_code == 403
    assert api.get(other_path + "/clients", headers=other_headers).status_code == 200
    db.expire_all()
    actions = set(db.scalars(select(AuditEvent.action).where(AuditEvent.clinic_id == clinic.id)))
    assert {"access.profile_created", "access.profile_updated", "collaborator.updated"} <= actions

    client_headers = auth_headers(api, customer)
    portal = path + "/client-portal"
    assert api.get(portal + "/profile", headers=client_headers).json()["id"] == str(customer_record.id)
    assert api.get(portal + f"/anamneses/{foreign_form.id}", headers=client_headers).status_code == 404
    assert api.get(other_path + "/client-portal/profile", headers=client_headers).status_code == 404
    for endpoint in ("clients", "profiles", "collaborators", "appointments"):
        assert api.get(path + "/" + endpoint, headers=client_headers).status_code == 404
    customer_page = sign_in_for_profiles(chromium, api, customer)
    expect(customer_page.locator('[data-modal="clientes"]')).to_be_hidden()
    expect(customer_page.locator('[data-modal="perfis"]')).to_be_hidden()
    customer_page.locator('[data-modal="agenda-cliente"]').click()
    expect(customer_page.locator("#clientPortalProfile")).to_contain_text(customer_record.full_name)
    customer_page.get_by_role("button", name="Ver minha ficha").click()
    expect(customer_page.locator("#clientPortalAnamnesisDetail")).to_contain_text("Resposta sintética própria")
    expect(customer_page.get_by_role("button", name="Ver minha ficha")).to_have_count(1)
    customer_page.get_by_role("button", name="Meus agendamentos", exact=False).click()
    expect(customer_page.locator("#clientPortalAppointments")).to_contain_text("Visita sintética própria")
    expect(customer_page.locator("#clientPortalAppointments")).not_to_contain_text("Outra visita")
    customer_page.locator("#modal-agenda-cliente .fechar").click()
    customer_page.locator("#btnMinhaSenha").click()
    expect(customer_page.locator("#modal-password-change")).to_be_visible()
