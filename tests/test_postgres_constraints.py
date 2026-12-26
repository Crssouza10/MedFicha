import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Anamnesis,
    Appointment,
    Client,
    Clinic,
    Professional,
    PublicIntakeToken,
    QuestionnaireVersion,
)

TEST_POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")


@pytest.mark.skipif(not TEST_POSTGRES_URL, reason="PostgreSQL integration database is not configured.")
def test_postgres_rejects_overlapping_professional_and_client_appointments():
    engine = create_engine(TEST_POSTGRES_URL, pool_pre_ping=True)
    clinic_id = uuid.uuid4()
    client_one_id = uuid.uuid4()
    client_two_id = uuid.uuid4()
    professional_id = uuid.uuid4()
    start = datetime(2030, 1, 2, 10, 0, tzinfo=timezone.utc)

    with Session(engine) as db:
        db.add(Clinic(id=clinic_id, name="Clínica Sintética"))
        db.flush()
        db.add(Client(id=client_one_id, clinic_id=clinic_id, full_name="Cliente Sintético A"))
        db.add(Client(id=client_two_id, clinic_id=clinic_id, full_name="Cliente Sintético B"))
        db.add(
            Professional(
                id=professional_id,
                clinic_id=clinic_id,
                full_name="Profissional Sintético",
            )
        )
        db.commit()

        db.add(
            Appointment(
                clinic_id=clinic_id,
                client_id=client_one_id,
                professional_id=professional_id,
                appointment_type="avaliacao",
                starts_at=start,
                ends_at=start + timedelta(hours=1),
                status="confirmed",
            )
        )
        db.commit()

        db.add(
            Appointment(
                clinic_id=clinic_id,
                client_id=client_two_id,
                professional_id=professional_id,
                appointment_type="retorno",
                starts_at=start + timedelta(minutes=30),
                ends_at=start + timedelta(minutes=90),
                status="pending",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        second_professional_id = uuid.uuid4()
        db.add(
            Professional(
                id=second_professional_id,
                clinic_id=clinic_id,
                full_name="Profissional Sintético B",
            )
        )
        db.commit()
        db.add(
            Appointment(
                clinic_id=clinic_id,
                client_id=client_one_id,
                professional_id=second_professional_id,
                appointment_type="retorno",
                starts_at=start + timedelta(minutes=15),
                ends_at=start + timedelta(minutes=45),
                status="pending",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.delete(db.get(Clinic, clinic_id))
        db.commit()

    engine.dispose()


@pytest.mark.skipif(not TEST_POSTGRES_URL, reason="PostgreSQL integration database is not configured.")
def test_postgres_token_row_lock_serializes_consumption_updates():
    engine = create_engine(TEST_POSTGRES_URL, pool_pre_ping=True)
    clinic_id = uuid.uuid4()
    client_id = uuid.uuid4()
    questionnaire_id = uuid.uuid4()
    anamnesis_id = uuid.uuid4()
    token_id = uuid.uuid4()

    with Session(engine) as setup:
        setup.add(Clinic(id=clinic_id, name="Clínica Sintética"))
        setup.flush()
        setup.add(Client(id=client_id, clinic_id=clinic_id, full_name="Cliente Sintético"))
        setup.add(
            QuestionnaireVersion(
                id=questionnaire_id,
                clinic_id=clinic_id,
                version=1,
                title="Questionário sintético",
                schema_json={},
                is_published=True,
            )
        )
        setup.flush()
        setup.add(
            Anamnesis(
                id=anamnesis_id,
                clinic_id=clinic_id,
                client_id=client_id,
                questionnaire_version_id=questionnaire_id,
                status="sent",
                answers_json={},
            )
        )
        setup.flush()
        setup.add(
            PublicIntakeToken(
                id=token_id,
                clinic_id=clinic_id,
                anamnesis_id=anamnesis_id,
                token_hash="a" * 64,
                expires_at=datetime(2030, 1, 2, 10, 0, tzinfo=timezone.utc),
            )
        )
        setup.commit()

    with Session(engine) as consumer, Session(engine) as revoker:
        locked_token = consumer.scalar(
            select(PublicIntakeToken)
            .where(PublicIntakeToken.id == token_id)
            .with_for_update()
        )
        assert locked_token is not None
        revoker.execute(text("SET LOCAL lock_timeout = '100ms'"))
        with pytest.raises(DBAPIError):
            revoker.scalar(
                select(PublicIntakeToken)
                .where(PublicIntakeToken.id == token_id)
                .with_for_update()
            )
        revoker.rollback()
        consumer.rollback()

    with Session(engine) as cleanup:
        cleanup.delete(cleanup.get(Clinic, clinic_id))
        cleanup.commit()
    engine.dispose()
