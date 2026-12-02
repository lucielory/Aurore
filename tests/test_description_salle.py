import pytest

from donnees.stockage import Emplacement
from metier.description_salle import DescriptionSalle
from metier.jour_j import JourJ, creer_tables
from metier.salle import disposer
from ui.habillage import plan_salle_html


def salle(entree=None, positions=None, tables=None, elements=None):
    return {
        "tables": creer_tables(*(tables or (8, 10, "Ronde", 8))),
        "elements": elements or ["Bar", "Buffet", "Piste de danse"],
        "placement": {},
        "positions": positions or {},
        "dimensions": {"largeur": 800, "profondeur": 520},
        "entree": entree or {}
    }


# La table d'honneur posée en haut du plan, le bar à droite
POSITIONS = {"Table d'honneur": [400, 60], "Bar": [770, 260]}


@pytest.mark.parametrize(("mur", "honneur", "bar"), [
    ("devant", "au fond, face à l'entrée", "sur le côté droit, au milieu de la salle"),
    ("fond", "juste devant l'entrée", "sur le côté gauche, au milieu de la salle"),
    ("gauche", "sur le côté gauche, au milieu de la salle", "au fond, face à l'entrée"),
    ("droite", "sur le côté droit, au milieu de la salle", "juste devant l'entrée")
])
def test_la_salle_se_decrit_depuis_l_entree(mur, honneur, bar):
    disposition = disposer(salle({"mur": mur, "position": 0.5}, POSITIONS), {})
    phrases = DescriptionSalle(disposition).phrases()

    assert f"La table d'honneur est {honneur}." in phrases
    assert f"Le bar est {bar}." in phrases


def test_tables_regroupees_en_rangees():
    positions = {
        f"Table {numero}": [150 + 160 * (index % 4), 280 + 160 * (index // 4)]
        for index, numero in enumerate(range(1, 9))
    }
    disposition = disposer(salle({"mur": "devant"}, positions), {})
    texte = DescriptionSalle(disposition).texte()

    assert texte.startswith("L'entrée est en bas du plan.")
    assert "Les 8 tables rondes sont regroupées" in texte
    assert "en 2 rangées de 4" in texte
    assert "Les plus proches de l'entrée : Table 5 et Table 6." in texte


def test_une_seule_table_sans_rangees():
    disposition = disposer(salle(tables=(1, 8, "Rectangulaire", 0), elements=["Bar"]), {})
    phrases = DescriptionSalle(disposition).phrases()

    assert any(phrase.startswith("La table est ") for phrase in phrases)
    assert not any("plus proches" in phrase for phrase in phrases)


@pytest.mark.parametrize("mur", ["devant", "fond", "gauche", "droite"])
def test_l_entree_est_dessinee_sur_son_mur(mur):
    disposition = disposer(salle({"mur": mur, "position": 0.2}), {})
    html = plan_salle_html(disposition)
    entree = disposition["entree"]

    assert 'class="plan-entree"' in html and ">Entrée</text>" in html
    assert (entree["x"] in (0, 800)) == (mur in ("gauche", "droite"))
    assert (entree["y"] in (0, 520)) == (mur in ("devant", "fond"))


def test_entree_jamais_dans_un_coin():
    disposition = disposer(salle({"mur": "devant", "position": 0}), {})

    assert disposition["entree"]["x"] > disposition["entree"]["largeur"] / 2


def test_placer_l_entree_a_la_main(tmp_path):
    jour_j = JourJ(Emplacement(tmp_path, "test", "jour_j"))
    jour_j.placer_entree("droite", 0.7)

    assert JourJ(jour_j.emplacement).salle["entree"] == {"mur": "droite", "position": 0.7}

    with pytest.raises(ValueError):
        jour_j.placer_entree("plafond", 0.5)
