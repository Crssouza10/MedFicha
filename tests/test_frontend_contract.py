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
    assert "Procurar Cliente" in html
    assert "Alterar Cliente" not in html
    assert html.count('class="client-action ') == 3
    assert "Preenchimento por voz — etapa posterior" in html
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
    assert html.count('type="password"') == 3
    assert html.count("alternarSenha(") == 3
    assert "Histórico e fichas serão preservados, sem exclusão física." in script
    assert "group.appendChild(input);" in script
    assert '"Booking "+bookingToken' in script
    assert 'if(id==="agendar-publico"&&!publicBookingToken)' in script
    assert 'if(id==="cadastro"){loadData().catch' in script
    assert "localStorage" not in combined
    assert "sessionStorage" not in combined
    assert "admin</code> / <code>medficha" not in combined
    assert "Eliane Amorzinho" not in combined
    assert "João da Silva" not in combined
