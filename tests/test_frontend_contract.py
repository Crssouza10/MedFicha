from pathlib import Path


def test_frontend_uses_api_without_demo_records_or_browser_persistence():
    root = Path(__file__).parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    script = (root / "frontend.js").read_text(encoding="utf-8")
    combined = html + script

    assert 'src="frontend.js"' in html
    assert 'id="btnPainelClinica"' in html
    assert "abrirModal('cadastro')" in html
    assert 'btnPainelClinica' in script
    assert "/api/v1/auth/login" in script
    assert "/professionals" in script
    assert "/appointments" in script
    assert "/api/v1/public/intake/answers" in script
    assert "Authorization" in script
    assert 'id="publicClientRegistrationForm"' in html
    assert 'id="publicClientReviewSummary"' in html
    assert 'id="resetEmail"' in html
    assert 'id="resetNewPassword"' in html
    assert "Acessar Ficha de Anamnese" in html
    assert "Enviar Ficha Anamnese" in html
    assert "Cadastrar Cliente" in html
    assert "Procurar Cliente" not in html
    assert 'id="clienteBusca"' in html
    assert 'onclick="procurarClientes()"' in html
    assert "Alterar Cliente" not in html
    assert html.count('class="client-action ') == 2
    assert 'src="questionnaire-voice.js"' in html
    assert "Esqueci minha senha" in html
    assert "+55(DD)99999-9999" in script
    assert "999.999.999-99" in script
    assert "window.MEDFICHA_CEP_LOOKUP" in script
    assert "A data da ficha é preenchida automaticamente no fuso da clínica." in html
    assert 'id="intakeReviewPanel"' in html
    assert "Revisar e confirmar" in html
    assert 'id="publicBookingWebsite"' in html
    assert "client-registration" in script
    assert "/questionnaire" in script
    assert 'response.schema,"publicQuestionnaireFields",response.clinic_date' in script
    assert "response.clinic_date" in script
    assert 'answers:answers' in script
    assert "public/clinics/" in script
    assert script.count("function chooseSlot(") == 1
    assert "function editPublicClientReview(" in script
    assert "publicRegistrationReview" in script
    assert "values[input.dataset.questionId]" in script
    assert "clientSearchResults" in script
    assert "function clearClientSearch()" in script
    assert '"/api/v1/auth/password-reset/request"' in script
    assert '"/api/v1/auth/password-reset/confirm"' in script
    assert "function showQuestionReview(" in script
    assert "window.MEDFICHA_CEP_LOOKUP" in script
    assert "const result=await lookup(digits)" in script
    assert "if(street&&!address.value.trim())" in script
    assert html.count('type="password"') >= 6
    assert html.count("alternarSenha(") >= 6
    assert 'data-modal="colaboradores"' in html
    assert 'id="modal-colaboradores"' in html
    assert "/client-portal/" in script and 'request(path + "profile")' in script
    assert 'id="modal-password-change"' in html
    assert "changeTemporaryPassword" in script
    assert "O cadastro, as fichas e o histórico foram preservados." in script
    assert "group.appendChild(input);" in script
    assert '"Booking "+bookingToken' in script
    assert 'if (id === "agendar-publico" && !publicBookingToken)' in script
    assert 'cadastro:loadData, clientes:renderClients' in script
    assert "localStorage" not in combined
    assert "sessionStorage" not in combined
    assert "admin</code> / <code>medficha" not in combined
    assert "Eliane Amorzinho" not in combined
    assert "João da Silva" not in combined


def test_client_form_reports_api_field_errors_and_preserves_profile_inputs():
    root = Path(__file__).parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    script = (root / "frontend.js").read_text(encoding="utf-8")

    assert 'id="clientFormErrors"' in html
    assert 'id="cliNome"' in html and 'id="cliTel"' in html
    assert 'id="cliEmail"' in html and 'id="cliCpf"' in html
    assert html.count('aria-required="true"') >= 8
    assert "function apiError(body,fallback)" in script
    assert "error.fieldErrors=fieldErrors" in script
    assert "function showClientFieldErrors(fieldErrors,messages)" in script
    assert "function validateClientForm()" in script
    assert "if(e.fieldErrors)showClientFieldErrors(e.fieldErrors,e.validationMessages)" in script
    save_function = script.split("async function saveClient()", 1)[1].split("async function searchClients()", 1)[0]
    assert "clearClientForm()" not in save_function


def test_client_deactivation_uses_branded_confirmation_and_cancel_has_no_api_call():
    root = Path(__file__).parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    script = (root / "frontend.js").read_text(encoding="utf-8")

    assert 'id="modal-inativar-cliente"' in html
    assert 'role="dialog" aria-modal="true"' in html
    assert "O cliente ficará indisponível para novos agendamentos." in html
    assert "O cadastro será preservado." in html
    assert "As fichas de anamnese serão preservadas." in html
    assert "O histórico de consultas será mantido." in html
    assert ">Cancelar</button>" in html
    assert ">Inativar Cliente</button>" in html
    deactivate_function = script.split("function deactivateClient(id)", 1)[1].split("function closeClientDeactivation()", 1)[0]
    assert "confirm(" not in deactivate_function
    cancel_function = script.split("function cancelClientDeactivation()", 1)[1].split("async function confirmClientDeactivation()", 1)[0]
    assert "/clients/" not in cancel_function and "request(" not in cancel_function
    assert "async function confirmClientDeactivation()" in script
    assert "confirmClientDeactivate" in script


def test_legacy_profile_completeness_is_identified_without_autofill():
    root = Path(__file__).parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    script = (root / "frontend.js").read_text(encoding="utf-8")

    assert "clientCompletenessMarkup(client)" in script
    assert "client.missing_required_fields" in script
    assert "Cadastro pendente. Revise:" in script
    assert "profile_complete" in script
    assert "Cadastro pendente" in html or "Cadastro pendente" in script
    assert "window.MEDFICHA_CEP_LOOKUP" in script


def test_login_recovery_and_collaborator_permissions_are_explicit():
    root = Path(__file__).parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    script = (root / "frontend.js").read_text(encoding="utf-8")

    assert 'id="loginUser"' in html and 'id="loginUser" autocomplete="username"' in html
    assert 'id="loginPass"' in html and 'required aria-required="true"' in html
    assert 'id="resetEmailError"' in html
    assert "E-mail é obrigatório." in script
    assert "Informe um e-mail válido." in script
    assert 'colaboradores: [["collaborators", "view"]]' in script
    assert '"agenda-cliente": [["own_profile", "view"]' in script
    assert "/collaborators" in script
    assert "/reactivate" in script and "/deactivate" in script


