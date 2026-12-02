from datetime import date, datetime

import pytest

from metier.direct import avancement, du_soir, en_cours, etapes_du_jour, minutes_restantes, rail, reperes, suivante
from metier.soleil import heures_du_soleil


JOUR = date(2026, 12, 31)

SOLEIL = heures_du_soleil(JOUR)


def ligne(heure, moment, lieu=""):
    return {"heure": heure, "moment": moment, "lieu": lieu, "intervenants": "", "details": ""}


DEROULE = [
    ligne("14:30", "Cérémonie"), ligne("16:05", "Photos de couple", "Dehors"), ligne("17:00", "Photos de groupe", "En intérieur"),
    ligne("20:30", "Dîner"), ligne("23:45", "Minuit", "Jardin"), ligne("00:15", "Soirée dansante"), ligne("", "Sans heure")
]


def test_la_fin_d_une_etape_est_le_debut_de_la_suivante_et_minuit_passe_au_lendemain():
    etapes = etapes_du_jour(DEROULE, JOUR)

    assert etapes[1].fin == datetime(2026, 12, 31, 17, 0)
    assert etapes[4].fin == datetime(2027, 1, 1, 0, 15)
    assert etapes[5].fin is None and etapes[6].debut is None


def test_sans_heure_courante_tout_est_a_venir():
    assert {etape.etat for etape in etapes_du_jour(DEROULE, JOUR)} == {"a_venir"}


def test_le_jour_j_chaque_etape_a_son_etat():
    maintenant = datetime(2026, 12, 31, 16, 20)
    etapes = etapes_du_jour(DEROULE, JOUR, maintenant)

    assert [etape.etat for etape in etapes[:3]] == ["faite", "en_cours", "a_venir"]
    assert en_cours(etapes).moment == "Photos de couple"
    assert suivante(etapes).moment == "Photos de groupe"
    assert minutes_restantes(etapes[1], maintenant) == 40
    assert avancement(etapes[1], maintenant) == pytest.approx(15 / 55)


def test_la_lumiere_de_chaque_etape_vient_du_soleil():
    etapes = etapes_du_jour(DEROULE, JOUR, soleil=SOLEIL)

    assert [etape.lumiere for etape in etapes[:5]] == ["", "doree", "coucher", "", "nuit_dehors"]
    assert etapes_du_jour([ligne("17:20", "Cocktail")], JOUR, soleil=SOLEIL)[0].lumiere == "crepuscule"


def test_les_reperes_du_soleil_tombent_dans_la_journee():
    assert [point.genre for point in reperes(etapes_du_jour(DEROULE, JOUR), SOLEIL)] == ["coucher", "nuit"]
    assert reperes(etapes_du_jour([ligne("20:00", "Dîner")], JOUR), SOLEIL) == []


def test_le_soir_commence_au_coucher_du_soleil():
    etapes = etapes_du_jour(DEROULE, JOUR)

    assert [etape.moment for etape in du_soir(etapes, JOUR, SOLEIL)] == ["Dîner", "Minuit", "Soirée dansante"]
    assert [etape.moment for etape in du_soir(etapes, JOUR, None)] == ["Dîner", "Minuit", "Soirée dansante"]


def test_le_rail_garde_le_soleil_le_moment_present_et_les_etapes_proches_du_coucher():
    maintenant = datetime(2026, 12, 31, 16, 20)
    points = rail(etapes_du_jour(DEROULE, JOUR, maintenant), SOLEIL, maintenant)

    assert len(points) == 7
    assert [point.quand for point in points] == sorted(point.quand for point in points)
    assert {"lever", "doree", "coucher", "nuit", "maintenant"} <= {point.genre for point in points}
    assert "Photos de groupe" in [point.libelle for point in points]
    assert next(point for point in points if point.genre == "maintenant").detail == "Photos de couple"
