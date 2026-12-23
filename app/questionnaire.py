import re
from copy import deepcopy
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.normalization import (
    normalize_cpf,
    normalize_email,
    normalize_phone_br,
    normalize_postal_code,
)


PERSONAL_REQUIRED_IDS = frozenset(
    {
        "data_ficha",
        "nome",
        "endereco",
        "telefone",
        "email",
        "cpf",
        "cep",
        "cidade",
        "data_nascimento",
    }
)


def _question(
    question_id: str,
    text: str,
    answer_type: str = "text",
    options: list[str] | None = None,
    *,
    required: bool = False,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": question_id,
        "text": text,
        "type": answer_type,
        "required": required,
    }
    if options:
        result["options"] = options
    return result


YES_NO = ["Sim", "Não"]

QUESTIONNAIRE_V1: dict[str, Any] = {
    "version": 1,
    "title": "Ficha de Anamnese",
    "source_note": "Transcrição fornecida pelo proprietário, páginas 1 e 2.",
    "privacy_note": (
        "A transcrição de origem afirma que as informações são estritamente confidenciais "
        "e usadas apenas pelos profissionais da clínica. Validar este aviso com a clínica "
        "e com a política de privacidade antes de publicá-lo."
    ),
    "footer_note": "Nos siga nas redes sociais para dicas e novidades!",
    "sections": [
        {
            "id": "identificacao",
            "title": "Página 1 — Dados pessoais",
            "questions": [
                _question("data_ficha", "Data", "date"),
                _question("nome", "Nome"),
                _question("endereco", "Endereço"),
                _question("telefone", "Telefone", "phone"),
                _question("email", "E-mail", "email"),
                _question("cpf", "CPF"),
                _question("cep", "CEP"),
                _question("cidade", "Cidade"),
                _question("data_nascimento", "Data de nascimento", "date"),
                _question("trouxe_raio_x", "Trouxe Raio x?", "yes_no", YES_NO),
            ],
        },
        {
            "id": "saude_geral",
            "title": "Página 1 — Dados de saúde geral",
            "questions": [
                _question("febre_reumatica", "Febre reumática", "yes_no", YES_NO),
                _question("hepatite", "Hepatite", "yes_no", YES_NO),
                _question("diabetes", "Diabetes", "yes_no", YES_NO),
                _question("pressao_alta", "Pressão alta", "yes_no", YES_NO),
                _question("pressao_baixa", "Pressão baixa", "yes_no", YES_NO),
                _question("hiv", "Portador do vírus HIV", "yes_no", YES_NO),
                _question(
                    "alteracao_coagulacao",
                    "Alteração na coagulação sanguínea",
                    "yes_no",
                    YES_NO,
                ),
                _question("problemas_cicatrizacao", "Problemas com cicatrização", "yes_no", YES_NO),
                _question("fumante", "Fumante", "yes_no", YES_NO),
                _question("drogas", "Drogas", "yes_no", YES_NO),
                _question("gravidez", "Gravidez", "yes_no", YES_NO),
                _question("bebidas_alcoolicas", "Bebidas alcoólicas", "yes_no", YES_NO),
                _question("problemas_cardiacos", "Problemas cardíacos", "yes_no", YES_NO),
                _question("problemas_renais", "Problemas renais", "yes_no", YES_NO),
                _question("problemas_respiratorios", "Problemas respiratórios", "yes_no", YES_NO),
                _question("problemas_gastricos", "Problemas gástricos", "yes_no", YES_NO),
                _question("tratamento_medico_atual", "Está em tratamento médico atualmente?", "yes_no", YES_NO),
                _question("internacao_recente", "Internação recente?", "yes_no", YES_NO),
                _question("motivo_internacao", "Motivo da internação"),
                _question("usa_medicacao", "Faz uso de alguma medicação?", "yes_no", YES_NO),
                _question("medicacoes", "Quais medicações?"),
                _question("alergias", "Já teve ou tem alergias?", "yes_no", YES_NO),
                _question("alergias_quais", "Quais alergias?"),
                _question("problemas_anestesia", "Já teve problemas com anestesia?", "yes_no", YES_NO),
                _question("problemas_hemorragia", "Já teve problemas com hemorragia?", "yes_no", YES_NO),
                _question(
                    "outras_doencas",
                    "Tem ou já teve alguma doença ou complicação não listada?",
                    "yes_no",
                    YES_NO,
                ),
                _question("outras_doencas_quais", "Qual doença ou complicação?"),
            ],
        },
        {
            "id": "preferencias",
            "title": "Página 2 — Anamnese pessoal",
            "questions": [
                _question("ultima_visita_dentista", "Qual a última vez que você foi ao dentista?"),
                _question("como_conheceu", "Como nos conheceu?"),
                _question("medo_dentista", "Tem medo de dentista?", "yes_no", YES_NO),
                _question("tratamento_buscado", "Qual tratamento você está buscando?"),
                _question(
                    "satisfeito_estetica",
                    "Você está satisfeito com a estética do seu sorriso?",
                    "yes_no",
                    YES_NO,
                ),
                _question("ritmo_musica", "Música ambiente — qual ritmo ou gênero?"),
                _question("programa_tv", "Televisão — que tipo de programa?"),
                _question("genero_filmes", "Filmes — que gênero?"),
                _question("gosta_esportes", "Você gosta de esportes?", "yes_no", YES_NO),
                _question("esportes_quais", "Qual esporte?"),
                _question("time", "Qual time você torce?"),
                _question("instagram", "Você tem Instagram? Qual?"),
                _question("observacoes", "Observações"),
            ],
        },
    ],
}


QUESTIONNAIRE_V2 = deepcopy(QUESTIONNAIRE_V1)
QUESTIONNAIRE_V2["version"] = 2
for section in QUESTIONNAIRE_V2["sections"]:
    for question in section["questions"]:
        if question["id"] in PERSONAL_REQUIRED_IDS:
            question["required"] = True
        else:
            question["required"] = False


def clinic_today(timezone_name: str) -> date:
    try:
        zone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Fuso horário da clínica inválido.") from exc
    return datetime.now(zone).date()


def normalize_personal_answers(
    answers: dict[str, Any], *, clinic_date: date, require_all: bool = False
) -> dict[str, Any]:
    normalized = dict(answers)
    normalized["data_ficha"] = clinic_date.isoformat()
    normalizers = {
        "telefone": normalize_phone_br,
        "email": normalize_email,
        "cpf": normalize_cpf,
        "cep": normalize_postal_code,
    }
    limits = {"nome": 160, "endereco": 240, "cidade": 120}
    for question_id, normalizer in normalizers.items():
        if question_id in normalized or require_all:
            value = normalized.get(question_id)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"A resposta {question_id} precisa ser texto.")
            normalized[question_id] = normalizer(value)
    for question_id in limits:
        if question_id in normalized or require_all:
            value = normalized.get(question_id)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"A resposta {question_id} precisa ser texto.")
            cleaned = value.strip() if isinstance(value, str) else None
            if cleaned and len(cleaned) > limits[question_id]:
                raise ValueError(f"A resposta {question_id} excede o tamanho permitido.")
            normalized[question_id] = cleaned or None
    birth_value = normalized.get("data_nascimento")
    if birth_value is not None:
        if not isinstance(birth_value, str):
            raise ValueError("A resposta data_nascimento precisa ser texto.")
        try:
            birth_date = date.fromisoformat(birth_value)
        except ValueError as exc:
            raise ValueError("Informe uma data de nascimento válida.") from exc
        if birth_date > clinic_date:
            raise ValueError("A data de nascimento não pode estar no futuro.")
        normalized["data_nascimento"] = birth_date.isoformat()
    elif require_all:
        normalized["data_nascimento"] = None
    return normalized


def question_types(schema: dict[str, Any]) -> dict[str, str]:
    return {
        question["id"]: question["type"]
        for section in schema["sections"]
        for question in section["questions"]
    }


def validate_answers(
    schema: dict[str, Any], answers: dict[str, Any], *, require_personal: bool = False
) -> None:
    questions = {
        question["id"]: question
        for section in schema["sections"]
        for question in section["questions"]
    }
    known_types = {question_id: question["type"] for question_id, question in questions.items()}
    unknown = set(answers) - set(known_types)
    if unknown:
        raise ValueError("A resposta contém campos que não pertencem a esta versão da ficha.")
    for question_id, question in questions.items():
        required = question.get("required", False) or (
            require_personal and question_id in PERSONAL_REQUIRED_IDS
        )
        value = answers.get(question_id)
        if required and (value is None or isinstance(value, str) and not value.strip()):
            raise ValueError(f"O campo {question.get('text', question_id)} é obrigatório.")
    for question_id, value in answers.items():
        if value is None:
            continue
        answer_type = known_types[question_id]
        if answer_type == "yes_no":
            if not isinstance(value, bool):
                raise ValueError(f"A resposta {question_id} precisa ser booleana.")
        elif not isinstance(value, str):
            raise ValueError(f"A resposta {question_id} precisa ser texto.")
        elif len(value) > 10_000:
            raise ValueError(f"A resposta {question_id} excede o tamanho permitido.")
        elif answer_type == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value.strip()):
            raise ValueError(f"A resposta {question_id} precisa ser um e-mail válido.")
        elif answer_type == "phone" and not _is_valid_phone(value):
            raise ValueError(f"A resposta {question_id} precisa ser um telefone válido.")
        elif answer_type == "date" and not _is_valid_date(value):
            raise ValueError(f"A resposta {question_id} precisa ser uma data ISO válida.")
        elif answer_type != "text" and answer_type not in {"email", "phone", "date"}:
            raise ValueError(f"O tipo de resposta {question_id} não é suportado.")


def _is_valid_phone(value: str) -> bool:
    normalized = value.strip()
    digits = sum(character.isdigit() for character in normalized)
    return bool(
        re.fullmatch(r"\+?[0-9\s().-]{7,32}", normalized)
        and 7 <= digits <= 15
    )


def _is_valid_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True
