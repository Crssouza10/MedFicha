import re

CLIENT_PROFILE_ANSWER_TO_FIELD = {
    "nome": "full_name",
    "endereco": "address",
    "telefone": "phone",
    "email": "email",
    "cpf": "cpf",
    "cep": "postal_code",
    "cidade": "city",
    "data_nascimento": "birth_date",
}
CLIENT_PROFILE_REQUIRED_FIELDS = frozenset(CLIENT_PROFILE_ANSWER_TO_FIELD.values())


def _digits(value: str) -> str:
    return "".join(character for character in value if character.isdigit())


def normalize_phone_br(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if not re.fullmatch(r"\+?[0-9\s().-]+", value.strip()):
        raise ValueError("Informe telefone celular com DDD e 11 dígitos.")
    digits = _digits(value)
    if digits.startswith("55") and len(digits) == 13:
        digits = digits[2:]
    if len(digits) != 11:
        raise ValueError("Informe telefone celular com DDD e 11 dígitos.")
    return f"+55({digits[:2]}){digits[2:7]}-{digits[7:]}"


def is_valid_cpf(value: str) -> bool:
    digits = _digits(value)
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    numbers = [int(character) for character in digits]
    first = (
        sum(number * weight for number, weight in zip(numbers[:9], range(10, 1, -1), strict=True)) * 10
    ) % 11
    first = 0 if first == 10 else first
    second = (
        sum(number * weight for number, weight in zip(numbers[:10], range(11, 1, -1), strict=True)) * 10
    ) % 11
    second = 0 if second == 10 else second
    return numbers[9:] == [first, second]


def normalize_cpf(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if not re.fullmatch(r"[0-9.\-\s]+", value.strip()):
        raise ValueError("Informe um CPF válido com 11 dígitos.")
    digits = _digits(value)
    if not is_valid_cpf(digits):
        raise ValueError("Informe um CPF válido com 11 dígitos.")
    return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"


def normalize_postal_code(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if not re.fullmatch(r"[0-9\-\s]+", value.strip()):
        raise ValueError("Informe um CEP válido com 8 dígitos.")
    digits = _digits(value)
    if len(digits) != 8:
        raise ValueError("Informe um CEP válido com 8 dígitos.")
    return f"{digits[:5]}-{digits[5:]}"


def normalize_email(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    normalized = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
        raise ValueError("Informe um e-mail válido.")
    return normalized

