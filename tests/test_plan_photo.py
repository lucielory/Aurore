import pytest

from donnees.stockage import Emplacement
from metier.jour_j import TABLE_HONNEUR, JourJ
from metier.plan_photo import (
    COTE_MAXIMAL_M,
    COTE_MINIMAL_M,
    PLACES_PAR_DEFAUT,
    PlanDepuisPhoto,
)
from metier.salle import (
    LARGEUR_SALLE,
    MARGE,
    UNITES_PAR_METRE,
    chevauchements,
    disposer,
)


LECTURE = {
    "type_image": "Plan",
    "largeur_m": 20,
    "profondeur_m": 14,
    "tables": [
        {"forme": "ronde", "places": 10, "x": 0.25, "y": 0.5},
        {"forme": "Ronde", "places": 10, "x": 0.75, "y": 0.5},
        {"forme": "rectangulaire", "places": 8, "x": 0.5, "y": 0.8}
    ],
    "table_honneur": {"places": 6, "x": 0.5, "y": 0.1},
    "elements": [
        {"nom": "piste de danse", "x": 0.5, "y": 0.3},
        {"nom": "Bar", "x": 0.95, "y": 0.5},
        {"nom": "Scène", "x": 0.5, "y": 0.0},
        {"nom": "comptoir", "x": 0.1, "y": 0.1}
    ],
    "entree": {"mur": "en bas", "position": 0.4},
    "couleurs": {"nappe": "#ffffff", "accent": "#aa3355"},
    "remarques": "Plan coté, salle rectangulaire."
}


@pytest.fixture
def jour_j(tmp_path):
    return JourJ(Emplacement(tmp_path, "test", "jour_j"))


def test_proposition_lue_sur_un_plan():
    proposition = PlanDepuisPhoto(LECTURE).proposition()

    assert proposition == {
        "type_image": "plan",
        "largeur_m": 20.0,
        "profondeur_m": 14.0,
        "nombre_tables": 3,
        "forme": "Ronde",
        "places": 10,
        "places_honneur": 6,
        "elements": ["Piste de danse", "Bar"],
        "tables_situees": 3,
        "entree": {"mur": "devant", "position": 0.4, "lue": True},
        # Un plan n'a pas de vraies couleurs : on garde celles du moodboard
        "couleurs": {},
        "remarques": "Plan coté, salle rectangulaire."
    }


def test_la_salle_garde_les_dimensions_et_les_places_de_la_photo():
    plan = PlanDepuisPhoto(LECTURE)
    salle = plan.salle(plan.proposition())

    largeur, profondeur = 20 * UNITES_PAR_METRE, 14 * UNITES_PAR_METRE
    assert salle["dimensions"] == {"largeur": largeur, "profondeur": profondeur}
    assert [table["nom"] for table in salle["tables"]] == [
        TABLE_HONNEUR, "Table 1", "Table 2", "Table 3"
    ]
    assert salle["positions"]["Table 1"] == [0.25 * largeur, 0.5 * profondeur]
    assert salle["positions"][TABLE_HONNEUR] == [0.5 * largeur, 0.1 * profondeur]
    assert salle["positions"]["Bar"] == [0.95 * largeur, 0.5 * profondeur]
    assert "Scène" not in salle["positions"]


def test_sans_garder_la_photo_la_disposition_est_automatique():
    plan = PlanDepuisPhoto(LECTURE)

    assert plan.salle(plan.proposition(), garder_positions=False)[
        "positions"
    ] == {}


def test_moins_de_tables_que_sur_la_photo():
    plan = PlanDepuisPhoto(LECTURE)
    reglages = {**plan.proposition(), "nombre_tables": 1, "places_honneur": 0}
    salle = plan.salle(reglages)

    assert set(salle["positions"]) == {
        "Table 1", "Piste de danse", "Bar"
    }


@pytest.mark.parametrize("lecture", [None, "texte", [], {}, {
    "largeur_m": "vingt", "profondeur_m": -3, "tables": "trois",
    "elements": [None, 4, {"nom": "licorne"}], "table_honneur": "oui",
    "type_image": "radio"
}])
def test_une_lecture_absurde_donne_une_salle_par_defaut(lecture):
    proposition = PlanDepuisPhoto(lecture, nombre_invites=80).proposition()

    assert proposition["type_image"] == "photo"
    assert proposition["largeur_m"] == 25
    assert proposition["profondeur_m"] == 16
    assert proposition["places"] == PLACES_PAR_DEFAUT
    assert proposition["places_honneur"] == 0
    assert proposition["nombre_tables"] == 10
    assert proposition["elements"] == []


def test_dimensions_ramenees_dans_les_limites():
    proposition = PlanDepuisPhoto({
        "largeur_m": 2, "profondeur_m": 500,
        "tables": [{"forme": "Ronde", "places": 99, "x": 3, "y": -1}]
    }).proposition()

    assert proposition["largeur_m"] == COTE_MINIMAL_M
    assert proposition["profondeur_m"] == COTE_MAXIMAL_M
    assert proposition["places"] == 20


def test_position_hors_de_la_photo_ramenee_au_bord():
    plan = PlanDepuisPhoto({
        "largeur_m": 10, "profondeur_m": 10,
        "tables": [{"forme": "Ronde", "places": 8, "x": 3, "y": -1}]
    })

    assert plan.salle(plan.proposition())["positions"]["Table 1"] == [
        400.0, 0.0
    ]


def test_salle_vide_autant_de_tables_que_d_invites():
    plan = PlanDepuisPhoto({"tables": [], "largeur_m": 30}, 45)

    assert plan.proposition()["nombre_tables"] == 6


def test_surface_trop_petite_signalee():
    petite = {
        "largeur_m": 8, "profondeur_m": 6, "nombre_tables": 10,
        "places": 10, "places_honneur": 0
    }

    assert not PlanDepuisPhoto.surface_suffisante(petite)
    assert PlanDepuisPhoto.surface_suffisante({
        **petite, "largeur_m": 20, "profondeur_m": 12
    })


def test_la_salle_lue_est_enregistree_et_affichee(jour_j):
    plan = PlanDepuisPhoto(LECTURE)
    jour_j.amenager_depuis_photo(plan.salle(plan.proposition()))
    disposition = disposer(JourJ(jour_j.emplacement).salle, {})

    assert disposition["largeur"] == 20 * UNITES_PAR_METRE
    assert disposition["profondeur"] == 14 * UNITES_PAR_METRE

    for objet in disposition["objets"]:
        assert objet["x"] - objet["largeur"] / 2 >= MARGE
        assert objet["x"] + objet["largeur"] / 2 <= disposition["largeur"] - MARGE
        assert objet["y"] + objet["profondeur"] / 2 <= (
            disposition["profondeur"] - MARGE
        )


def test_revenir_a_la_salle_standard(jour_j):
    plan = PlanDepuisPhoto(LECTURE)
    jour_j.amenager_depuis_photo(plan.salle(plan.proposition()))
    jour_j.revenir_a_la_salle_standard()
    disposition = disposer(JourJ(jour_j.emplacement).salle, {})

    assert disposition["largeur"] == LARGEUR_SALLE
    assert chevauchements(disposition) == []


def test_reamenager_a_la_main_garde_les_dimensions(jour_j):
    plan = PlanDepuisPhoto(LECTURE)
    jour_j.amenager_depuis_photo(plan.salle(plan.proposition()))
    jour_j.amenager(jour_j.salle["tables"][:2], ["Bar"])

    assert jour_j.salle["dimensions"]["largeur"] == 20 * UNITES_PAR_METRE
    assert set(jour_j.salle["positions"]) == {TABLE_HONNEUR, "Table 1", "Bar"}


@pytest.mark.parametrize(("mur", "attendu"), [
    ("en haut", "fond"), ("Bas", "devant"), ("mur de gauche", "gauche"),
    ("droite", "droite"), ("ouest", "gauche")
])
def test_mur_de_l_entree_reconnu(mur, attendu):
    entree = PlanDepuisPhoto({"entree": {"mur": mur}}).entree()

    assert entree == {"mur": attendu, "position": 0.5, "lue": True}


@pytest.mark.parametrize("entree", [None, "porte", {"mur": "plafond"}, {}])
def test_entree_introuvable_par_defaut_en_bas(entree):
    assert PlanDepuisPhoto({"entree": entree}).entree() == {
        "mur": "devant", "position": 0.5, "lue": False
    }


def test_couleurs_lues_seulement_sur_une_photo():
    photo = {**LECTURE, "type_image": "photo", "couleurs": {
        "nappe": "#f5e6d3", "accent": "rouge", "sol": "#000000"
    }}

    assert PlanDepuisPhoto(photo).proposition()["couleurs"] == {
        "nappe": "#F5E6D3"
    }


def test_entree_et_couleurs_enregistrees(jour_j):
    plan = PlanDepuisPhoto(LECTURE)
    reglages = {
        **plan.proposition(),
        "entree": {"mur": "gauche", "position": 0.3, "lue": True},
        "couleurs": {"nappe": "#F5E6D3", "accent": "pas une couleur"}
    }
    jour_j.amenager_depuis_photo(plan.salle(reglages))
    salle = JourJ(jour_j.emplacement).salle

    assert salle["entree"] == {"mur": "gauche", "position": 0.3}
    assert salle["couleurs"] == {"nappe": "#F5E6D3"}
    assert disposer(salle, {})["entree"]["x"] == 0
