from urllib.parse import parse_qs, urlparse

from donnees.stockage import Emplacement
from metier.achats_salle import ARTICLES, POSTE_BUDGET, ListeAchats
from metier.budget import Budget
from metier.jour_j import TABLE_HONNEUR, creer_tables
from metier.salle import TAILLES_ELEMENTS, disposer


def liste(tables=(10, 8, "Ronde", 6), elements=("Bar", "Piste de danse")):
    salle = {
        "tables": creer_tables(*tables), "elements": list(elements),
        "placement": {}, "positions": {}, "dimensions": {}, "entree": {}
    }

    return ListeAchats(disposer(salle, {}))


def test_les_quantites_se_comptent_sur_la_salle():
    achats = liste()
    honneur = next(objet for objet in achats.disposition["objets"] if objet["nom"] == TABLE_HONNEUR)

    assert achats.quantites() == {
        "chaise": 10 * 8 + 6,
        "table_ronde": 10,
        "table_rectangulaire": 1,
        "nappe": 11,
        "centre_de_table": 10 + ListeAchats.bouquets(honneur),
        "Bar": 1,
        "Piste de danse": 1
    }


def test_un_article_absent_de_la_salle_n_est_pas_dans_la_liste():
    quantites = liste(tables=(4, 8, "Ronde", 0), elements=()).quantites()

    assert "table_rectangulaire" not in quantites
    assert "Bar" not in quantites


def test_une_longue_table_a_plusieurs_centres_de_table():
    longue = {"forme": "Rectangulaire", "largeur": 9 * 40}

    assert ListeAchats.bouquets(longue) == 3
    assert ListeAchats.bouquets({"forme": "Rectangulaire", "largeur": 40}) == 1
    assert ListeAchats.bouquets({"forme": "Ronde", "largeur": 72}) == 1


def test_chaque_fiche_donne_le_prix_le_total_et_un_lien():
    fiches = liste().fiches()
    chaise = fiches["chaise"]

    assert chaise["nom"] == ARTICLES["chaise"]["nom"]
    assert chaise["total"] == chaise["prix"] * chaise["quantite"]
    assert parse_qs(urlparse(chaise["lien"]).query)["q"] == [ARTICLES["chaise"]["recherche"]]
    assert liste().total() == sum(fiche["total"] for fiche in fiches.values())


def test_chaque_element_de_la_salle_a_un_article():
    assert set(TAILLES_ELEMENTS) <= set(ARTICLES)


def test_le_mobilier_s_ajoute_au_budget_une_seule_fois(tmp_path):
    budget = Budget(Emplacement(tmp_path, "test", "budget"))
    achats = liste()

    assert achats.ajouter_au_budget(budget)
    assert not achats.ajouter_au_budget(budget)
    assert [poste["nom"] for poste in budget.postes] == [POSTE_BUDGET]
    assert budget.postes[0]["montant_prevu"] == round(achats.total())
