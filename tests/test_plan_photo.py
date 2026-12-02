import itertools

import pytest

from donnees.stockage import Emplacement
from metier.jour_j import TABLE_HONNEUR, JourJ
from metier.plan_photo import (
    COTE_MAXIMAL_M,
    COTE_MINIMAL_M,
    PLACES_PAR_DEFAUT,
    ConsensusLectures,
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
        "alignable": False,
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


# Deux rangées qui fuient vers le fond, comme les lit une photo en perspective
PENCHEES = [
    (0.2, 0.85), (0.8, 0.86), (0.25, 0.65), (0.77, 0.71), (0.3, 0.5),
    (0.75, 0.53), (0.35, 0.35), (0.73, 0.35), (0.4, 0.2), (0.72, 0.17)
]


def test_rangees_penchees_redressees_en_grille():
    alignees = PlanDepuisPhoto.aligner(PENCHEES)

    assert {x for x, _ in alignees} == {0.3, 0.754}
    hauteurs = sorted({y for _, y in alignees})
    ecarts = [apres - avant for avant, apres in itertools.pairwise(hauteurs)]
    # Des rangées régulièrement espacées, aux arrondis près
    assert len(hauteurs) == 5 and max(ecarts) - min(ecarts) < 0.002


@pytest.mark.parametrize("points", [
    [(0.1, 0.1), (0.5, 0.3), (0.9, 0.8), (0.3, 0.9), (0.7, 0.5)],
    [(0.2, 0.2), (0.8, 0.8), (0.5, 0.5)],
    [(0.2, 0.2), (0.22, 0.21), (0.8, 0.8), (0.82, 0.79)]
])
def test_disposition_libre_laissee_telle_quelle(points):
    assert PlanDepuisPhoto.aligner(points) == points


def test_aligner_a_la_creation_du_plan():
    lecture = {
        "largeur_m": 20, "profondeur_m": 20,
        "tables": [{"forme": "Ronde", "places": 8, "x": x, "y": y} for x, y in PENCHEES]
    }
    plan = PlanDepuisPhoto(lecture)
    proposition = plan.proposition()
    brutes = plan.salle(proposition)["positions"]
    alignees = plan.salle({**proposition, "aligner": True})["positions"]

    assert proposition["alignable"]
    assert brutes["Table 1"] == [0.2 * 800, 0.85 * 800]
    assert alignees["Table 1"][0] == alignees["Table 3"][0] == 0.3 * 800


def lecture_de(tables, entree=None, elements=(), **autres):
    return {
        "tables": [{"forme": "Ronde", "places": 8, "x": 0.5, "y": 0.5}] * tables,
        "entree": entree, "elements": [{"nom": nom} for nom in elements], **autres
    }


def test_consensus_garde_la_majorite():
    consensus = ConsensusLectures([
        lecture_de(10, {"mur": "haut", "position": 0.4}, ["Bar"], largeur_m=20, type_image="photo"),
        lecture_de(10, {"mur": "haut", "position": 0.6}, ["Bar", "DJ"], largeur_m=30, type_image="photo"),
        lecture_de(8, {"mur": "bas"}, [], largeur_m=22, type_image="plan"),
        None, {}
    ])
    lecture = consensus.lecture()
    proposition = PlanDepuisPhoto(lecture).proposition()

    assert proposition["nombre_tables"] == 10
    assert proposition["largeur_m"] == 22
    assert proposition["entree"] == {"mur": "fond", "position": 0.5, "lue": True}
    # Le DJ n'a été vu qu'une fois sur trois : il est écarté
    assert proposition["elements"] == ["Bar"]
    assert proposition["type_image"] == "photo"
    assert consensus.accord() == pytest.approx(2 / 3)


def test_sans_majorite_le_nombre_du_milieu():
    consensus = ConsensusLectures([lecture_de(8), lecture_de(12), lecture_de(10)])

    assert len(consensus.lecture()["tables"]) == 10
    assert consensus.accord() == pytest.approx(1 / 3)


def test_entree_vue_par_une_minorite_ignoree():
    lecture = ConsensusLectures([
        lecture_de(4, {"mur": "gauche"}), lecture_de(4), lecture_de(4)
    ]).lecture()

    assert PlanDepuisPhoto(lecture).entree()["lue"] is False


def test_consensus_sans_lecture():
    consensus = ConsensusLectures([None, "texte"])

    assert consensus.lecture() == {} and consensus.accord() == 0


def test_lectures_concordantes_pas_besoin_d_une_troisieme():
    assert ConsensusLectures([
        lecture_de(10, {"mur": "bas"}), lecture_de(11, {"mur": "bas"})
    ]).concordantes()


@pytest.mark.parametrize("lectures", [
    [lecture_de(10, {"mur": "bas"})],
    [lecture_de(6, {"mur": "bas"}), lecture_de(12, {"mur": "bas"})],
    [lecture_de(10, {"mur": "bas"}), lecture_de(10, {"mur": "gauche"})],
    [lecture_de(10, {"mur": "bas"}), lecture_de(10)]
])
def test_lectures_en_desaccord(lectures):
    assert not ConsensusLectures(lectures).concordantes()


def test_entree_vue_sur_deux_murs_differents_ignoree():
    lecture = ConsensusLectures([
        lecture_de(4, {"mur": "gauche"}), lecture_de(4, {"mur": "bas"}), lecture_de(4)
    ]).lecture()

    assert PlanDepuisPhoto(lecture).entree()["lue"] is False


def test_redresser_avec_une_table_d_honneur():
    lecture = {
        "largeur_m": 20, "profondeur_m": 20, "table_honneur": {"places": 6, "x": 0.5, "y": 0.05},
        "tables": [{"forme": "Ronde", "places": 8, "x": x, "y": y} for x, y in PENCHEES]
    }
    plan = PlanDepuisPhoto(lecture)
    positions = plan.salle({**plan.proposition(), "aligner": True})["positions"]

    assert positions["Table d'honneur"] == [400.0, 40.0]
    assert len(positions) == 11
