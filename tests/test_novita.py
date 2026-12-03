# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
import pytest

from eduwisp_devices.models import DevicePolicy

V0 = "/api/protocol/v0/"


@pytest.mark.django_db
def test_stessa_versione_della_policy(api, scuola, crea_token, richiesta, settings):
    settings.EDUWISP_POLICY_PROVIDERS = [
        "tests.providers.app_di_prova",
        "tests.providers.nessun_contributo",
    ]
    assert api.get(V0 + "news").status_code == 401
    _, raw = crea_token(scuola)
    dati = api.post(V0 + "enroll", richiesta(raw), format="json").json()
    api.credentials(HTTP_AUTHORIZATION="Bearer " + dati["device_token"])
    versione = api.get(V0 + "policy").json()["policy_version"]
    assert api.get(V0 + "news").json() == {"protocol_version": "0", "policy_version": versione}
    DevicePolicy.objects.get(organization=scuola).save()
    assert api.get(V0 + "news").json()["policy_version"] == versione + 1
