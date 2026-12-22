import pytest

from app.questionnaire import QUESTIONNAIRE_V1, question_types, validate_answers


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
