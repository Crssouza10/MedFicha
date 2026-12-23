from datetime import date, datetime, timezone

import pytest

from app.normalization import normalize_cpf, normalize_phone_br, normalize_postal_code
from app.questionnaire import (
    PERSONAL_REQUIRED_IDS,
    QUESTIONNAIRE_V1,
    QUESTIONNAIRE_V2,
    clinic_today,
    normalize_personal_answers,
    question_types,
    validate_answers,
)


def test_questionnaire_v1_contains_transcribed_sections():
    sections = {section["id"]: section for section in QUESTIONNAIRE_V1["sections"]}
    assert set(sections) == {"identificacao", "saude_geral", "preferencias"}
    all_questions = [
        question
        for section in QUESTIONNAIRE_V1["sections"]
        for question in section["questions"]
    ]
    ids = [question["id"] for question in all_questions]
    assert len(ids) == len(set(ids))
    assert "data_ficha" in ids
    assert "hiv" in ids
    assert "problemas_anestesia" in ids
    assert "ritmo_musica" in ids
    assert "instagram" in ids
    assert QUESTIONNAIRE_V1["footer_note"] == "Nos siga nas redes sociais para dicas e novidades!"


def test_questionnaire_v2_marks_only_personal_fields_required():
    questions = {
        question["id"]: question
        for section in QUESTIONNAIRE_V2["sections"]
        for question in section["questions"]
    }
    assert QUESTIONNAIRE_V2["version"] == 2
    assert all(questions[field]["required"] for field in PERSONAL_REQUIRED_IDS)
    assert questions["hiv"]["required"] is False
    assert questions["observacoes"]["required"] is False


def test_personal_answers_are_normalized_and_date_is_clinic_controlled():
    normalized = normalize_personal_answers(
        {
            "data_ficha": "1900-01-01",
            "nome": "  Cliente Sintético  ",
            "endereco": " Rua Sintética, 100 ",
            "telefone": "(11) 98888-1201",
            "email": " Cliente.Sintetico@EXAMPLE.TEST ",
            "cpf": "12345678909",
            "cep": "01000000",
            "cidade": " São Paulo ",
            "data_nascimento": "1990-01-01",
        },
        clinic_date=clinic_today("America/Sao_Paulo"),
        require_all=True,
    )
    assert normalized["data_ficha"] == clinic_today("America/Sao_Paulo").isoformat()
    assert normalized["telefone"] == "+55(11)98888-1201"
    assert normalized["email"] == "cliente.sintetico@example.test"
    assert normalized["cpf"] == "123.456.789-09"
    assert normalized["cep"] == "01000-000"
    assert normalized["nome"] == "Cliente Sintético"
    validate_answers(QUESTIONNAIRE_V2, normalized, require_personal=True)


def test_clinic_date_uses_the_clinic_timezone_at_day_boundary(monkeypatch):
    class FrozenDateTime:
        @classmethod
        def now(cls, zone):
            return datetime(2026, 12, 23, 1, 30, tzinfo=timezone.utc).astimezone(zone)

    monkeypatch.setattr("app.questionnaire.datetime", FrozenDateTime)
    assert clinic_today("America/Sao_Paulo") == date(2026, 12, 22)


def test_personal_answer_validation_rejects_missing_and_invalid_fields():
    with pytest.raises(ValueError, match="obrigatório"):
        validate_answers(QUESTIONNAIRE_V1, {"nome": "Cliente Sintético"}, require_personal=True)
    with pytest.raises(ValueError):
        normalize_phone_br("(11) 9999-1201")
    with pytest.raises(ValueError):
        normalize_phone_br("(11) 9ABC-1201")
    with pytest.raises(ValueError):
        normalize_cpf("123.456.789-00")
    with pytest.raises(ValueError):
        normalize_cpf("abc123.456.789-09")
    with pytest.raises(ValueError):
        normalize_postal_code("12345-67")
    with pytest.raises(ValueError):
        normalize_postal_code("abc01.000-000")


def test_answer_validation_checks_question_type_and_unknown_fields():
    validate_answers(QUESTIONNAIRE_V1, {"hiv": False, "nome": "Cliente Sintético"})
    assert question_types(QUESTIONNAIRE_V1)["hiv"] == "yes_no"

    try:
        validate_answers(QUESTIONNAIRE_V1, {"hiv": "Não"})
    except ValueError as exc:
        assert "booleana" in str(exc)
    else:
        raise AssertionError("Expected a validation error for a non-boolean yes/no answer.")

    try:
        validate_answers(QUESTIONNAIRE_V1, {"not_in_form": "value"})
    except ValueError as exc:
        assert "não pertencem" in str(exc)
    else:
        raise AssertionError("Expected a validation error for an unknown field.")


@pytest.mark.parametrize(
    "answers",
    [
        {"email": "nao-e-email"},
        {"telefone": "123"},
        {"data_nascimento": "31/12/2000"},
    ],
)
def test_answer_validation_rejects_invalid_contact_and_date_formats(answers):
    with pytest.raises(ValueError):
        validate_answers(QUESTIONNAIRE_V1, answers)


def test_answer_validation_accepts_iso_date_email_and_phone():
    validate_answers(
        QUESTIONNAIRE_V1,
        {
            "email": "cliente@example.test",
            "telefone": "+55 (11) 99999-9999",
            "data_nascimento": "2000-12-31",
        },
    )
