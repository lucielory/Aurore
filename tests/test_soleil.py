from datetime import date, datetime, timedelta

import pytest

from metier.soleil import heures_du_soleil


def proche(calcul, attendu):
    return abs(calcul - attendu) <= timedelta(minutes=2)


@pytest.mark.parametrize(("jour", "lever", "coucher"), [
    (date(2026, 12, 31), "08:44", "17:03"),
    (date(2026, 6, 21), "05:47", "21:58"),
    (date(2026, 3, 29), "07:37", "20:15")
])
def test_lever_et_coucher_a_paris_a_l_heure_locale(jour, lever, coucher):
    heures = heures_du_soleil(jour)

    assert proche(heures.lever, datetime.combine(jour, datetime.strptime(lever, "%H:%M").time()))
    assert proche(heures.coucher, datetime.combine(jour, datetime.strptime(coucher, "%H:%M").time()))


@pytest.mark.parametrize("jour", [date(2026, 1, 15), date(2026, 6, 21), date(2026, 10, 25), date(2026, 12, 31)])
def test_la_journee_suit_l_ordre_du_soleil(jour):
    heures = heures_du_soleil(jour)

    assert heures.lever < heures.doree < heures.coucher < heures.nuit
    assert timedelta(minutes=25) < heures.nuit - heures.coucher < timedelta(minutes=60)


def test_un_autre_lieu_decale_les_heures():
    paris, brest = heures_du_soleil(date(2026, 12, 31)), heures_du_soleil(date(2026, 12, 31), 48.39, -4.49)

    assert brest.coucher - paris.coucher > timedelta(minutes=20)
