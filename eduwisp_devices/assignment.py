# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Il tablet appena registrato si assegna da solo allo studente.

Matricola oppure nome e cognome, **sempre** con la data di nascita. Un errore non dice quale dato
è sbagliato, i tentativi sono pochi e la finestra è breve: chi trova un tablet non può cercare
altri studenti.
"""

import unicodedata
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from eduwisp_school.models import Student, StudentEnrollment

from .models import Device, DeviceAssignment

FINESTRA = timedelta(hours=24)
TENTATIVI = 5


class AssignmentClosed(Exception):
    """Già assegnato, troppo tardi o troppi tentativi: ci pensa il reparto IT."""


class StudentNotFound(Exception):
    """Dati non riconosciuti, ambigui o studente che ha già un tablet."""


def is_open(device, now=None):
    now = now or timezone.now()
    return (
        device.assignment_attempts < TENTATIVI
        and now - device.enrolled_at < FINESTRA
        and not DeviceAssignment.objects.filter(device=device).exists()
    )


def _nome(testo):
    """Senza accenti, maiuscole né ordine: «Tux Miky» è «miky tux»."""
    piano = unicodedata.normalize("NFKD", testo.casefold())
    piano = "".join(c for c in piano if not unicodedata.combining(c))
    return sorted("".join(c if c.isalnum() else " " for c in piano).split())


def _trova(device, data):
    try:
        nascita = date.fromisoformat(data["birth_date"])
    except ValueError:
        return None
    studenti = Student.objects.filter(organization=device.organization, birth_date=nascita)
    codice = data.get("internal_code", "").strip()
    if codice:
        trovati = list(studenti.filter(internal_code__iexact=codice)[:2])
    else:
        cercato = _nome(data.get("name", ""))
        trovati = [s for s in studenti if cercato and _nome(s.display_name) == cercato]
    if len(trovati) != 1:
        return None
    iscrizione = (
        StudentEnrollment.objects.filter(
            student=trovati[0], school_class__school_year__is_current=True
        )
        .select_related("student", "school_class")
        .first()
    )
    occupato = DeviceAssignment.objects.filter(student=trovati[0], ended_at__isnull=True).exists()
    return None if occupato else iscrizione


def assign(device, data):
    """Assegna il tablet e restituisce l'assegnazione; ogni tentativo conta."""
    with transaction.atomic():
        device = Device.objects.select_for_update().get(pk=device.pk)
        if not is_open(device):
            raise AssignmentClosed
        device.assignment_attempts += 1
        device.save(update_fields=["assignment_attempts"])
        iscrizione = _trova(device, data)
        if iscrizione is not None:
            assegnazione = DeviceAssignment(
                organization=device.organization,
                device=device,
                school_class=iscrizione.school_class,
                student=iscrizione.student,
                from_device=True,
            )
            assegnazione.full_clean()
            assegnazione.save()
            return assegnazione
    # Fuori dalla transazione: il tentativo fallito resta contato.
    raise StudentNotFound
