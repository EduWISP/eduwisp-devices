# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Il tablet appena registrato si assegna da solo: solo dati fittizi."""

from datetime import date, timedelta

import pytest
from django.utils import timezone
from eduwisp_school.models import (
    SchoolClass,
    SchoolLevel,
    SchoolYear,
    Section,
    Site,
    Student,
    StudentEnrollment,
)

from eduwisp_devices.models import Device, DeviceAssignment

V0 = "/api/protocol/v0/"
pytestmark = pytest.mark.django_db


@pytest.fixture
def classe(scuola):
    anno = SchoolYear.objects.create(
        organization=scuola,
        label="2026/2027",
        start_date=date(2026, 9, 1),
        end_date=date(2027, 8, 31),
        is_current=True,
    )
    sede = Site.objects.create(organization=scuola, name="Centro", level=SchoolLevel.SECONDARIA_1)
    sezione = Section.objects.create(organization=scuola, site=sede, name="A")
    return SchoolClass.objects.create(
        organization=scuola, school_year=anno, section=sezione, year_number=1
    )


def studente(scuola, classe, nome, codice="", nato=date(2012, 5, 10)):
    s = Student.objects.create(
        organization=scuola, display_name=nome, internal_code=codice, birth_date=nato
    )
    StudentEnrollment.objects.create(organization=scuola, student=s, school_class=classe)
    return s


@pytest.fixture
def tablet(api, scuola, crea_token, richiesta):
    def _tablet():
        _, raw = crea_token(scuola)
        corpo = richiesta(raw) | {"capabilities": ["assignment:student"]}
        dati = api.post(V0 + "enroll", corpo, format="json").json()
        api.credentials(HTTP_AUTHORIZATION="Bearer " + dati["device_token"])
        return Device.objects.get(pk=dati["device_id"])

    return _tablet


def chiedi(api, **dati):
    corpo = {"protocol_version": "0", "birth_date": "2012-05-10"} | dati
    return api.post(V0 + "assignment", corpo, format="json")


def test_matricola_e_data_di_nascita(api, scuola, classe, tablet):
    s = studente(scuola, classe, "Miky Tux", "A123")
    d = tablet()
    assert api.get(V0 + "policy").json()["assignment_requested"] is True
    assert chiedi(api, internal_code="A123", birth_date="2012-05-11").status_code == 404
    r = chiedi(api, internal_code="a123")
    assert r.status_code == 200 and r.json()["student"] == "Miky Tux"
    a = DeviceAssignment.objects.get(device=d)
    assert a.student == s and a.school_class == classe and a.from_device
    assert "assignment_requested" not in api.get(V0 + "policy").json()
    assert chiedi(api, internal_code="A123").status_code == 409


def test_nome_in_qualsiasi_ordine_ma_mai_ambiguo(api, scuola, classe, tablet):
    studente(scuola, classe, "Niccolò D'Àmico")
    tablet()
    assert chiedi(api, name="d'amico NICCOLO").status_code == 200
    studente(scuola, classe, "Mario Rossi")
    studente(scuola, classe, "Rossi Mario")
    tablet()
    assert chiedi(api, name="Mario Rossi").status_code == 404


def test_chi_ha_gia_un_tablet_e_altre_scuole(api, scuola, altra_scuola, classe, tablet):
    studente(scuola, classe, "Miky Tux", "A123")
    Student.objects.create(
        organization=altra_scuola,
        display_name="Altro Studente",
        internal_code="B1",
        birth_date=date(2012, 5, 10),
    )
    tablet()
    assert chiedi(api, internal_code="A123").status_code == 200
    tablet()
    risposte = [chiedi(api, internal_code=c) for c in ("A123", "B1", "INESISTENTE")]
    assert [r.status_code for r in risposte] == [404] * 3
    assert len({r.content for r in risposte}) == 1  # sempre la stessa risposta


def test_pochi_tentativi_e_finestra_breve(api, scuola, classe, tablet):
    studente(scuola, classe, "Miky Tux", "A123")
    tablet()
    for _ in range(5):
        assert chiedi(api, internal_code="X").status_code == 404
    assert chiedi(api, internal_code="A123").status_code == 409
    d = tablet()
    Device.objects.filter(pk=d.pk).update(enrolled_at=timezone.now() - timedelta(hours=25))
    assert chiedi(api, internal_code="A123").status_code == 409
    assert "assignment_requested" not in api.get(V0 + "policy").json()
