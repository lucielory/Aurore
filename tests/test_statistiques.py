from datetime import date

from donnees.demo import creer_demo
from donnees.dossiers import creer, emplacement, emplacement_annuaire, lister
from metier.budget import Budget
from metier.invites import ListeInvites, nouvel_invite
from metier.prestataires import Annuaire, Carnet
from metier.statistiques import (
    DANS_LES_TEMPS,
    EN_AVANCE,
    EN_RETARD,
    SANS_DATE,
    TERMINE,
    attendu,
    etat,
    statistiques,
    statistiques_du_client,
)


def test_l_avancement_attendu_monte_jusqu_au_jour_j():
    assert attendu(None) is None
    assert attendu(400) == 10
    assert attendu(30) == 93
    assert attendu(0) == 100
    assert attendu(-5) == 100


def test_l_etat_compare_l_avancement_au_delai():
    assert etat(50, None) == SANS_DATE
    assert etat(50, -1) == TERMINE
    assert etat(95, 180) == EN_AVANCE
    assert etat(55, 180) == DANS_LES_TEMPS
    assert etat(20, 30) == EN_RETARD


def test_le_score_compte_fiche_prestataires_invites_et_budget(tmp_path):
    jour = date(2026, 12, 1)
    dossier_id = creer({"noms": "Zoé", "type_evenement": "Anniversaire", "date": "2027-01-01", "lieu": "Salle", "nombre_invites": 2, "budget": 1000}, tmp_path)
    annuaire = Annuaire(emplacement_annuaire(tmp_path))
    carnet = Carnet(annuaire, emplacement(dossier_id, "selection_prestataires", tmp_path))
    dj = carnet.ajouter_prestataire("DJ Max", "DJ / Musiciens", "", "", "", "", 500, None, "")
    carnet.ajouter_prestataire("Fleurs", "Fleuriste", "", "", "", "", 300, None, "")
    carnet.changer_statut(dj, "Réservé")
    ListeInvites(emplacement(dossier_id, "invites_data", tmp_path)).remplacer([
        nouvel_invite("Paul", statut="Confirmé"), nouvel_invite("Léa", statut="Invité")
    ])
    budget = Budget(emplacement(dossier_id, "budget_data", tmp_path))
    budget.ajouter_poste("Musique", 500)
    budget.ajouter_facture("Musique", "Acompte", 1200, "2026-12-10", True)

    client = statistiques_du_client(dossier_id, annuaire, tmp_path, jour)

    # Fiche 25 + la moitié des prestataires (17,5) + la moitié des invités (12,5) + budget 15
    assert client["avancement"] == 70
    assert client["jours"] == 31
    # À un mois, on attend environ 92 % : 70 %, c'est en retard
    assert client["attendu"] == 92
    assert client["etat"] == EN_RETARD
    assert (client["prevu"], client["engage"], client["paye"], client["taux_engage"]) == (1000, 1200, 1200, 120)
    assert statistiques(tmp_path, jour)["depassements"] == ["Zoé"]


def test_la_demo_donne_des_statistiques_coherentes(tmp_path):
    creer_demo(tmp_path)
    donnees = statistiques(tmp_path, date.today())
    noms = {client["noms"]: client for client in donnees["clients"]}

    assert len(donnees["clients"]) == len(lister(tmp_path))
    assert donnees["a_venir"] == len(donnees["clients"]) - donnees["par_etat"].get(TERMINE, 0)
    assert 0 <= donnees["avancement_moyen"] <= 100
    assert all(0 <= client["avancement"] <= 100 for client in donnees["clients"])
    assert noms["Léa et Liam"]["jours"] == (date.fromisoformat(noms["Léa et Liam"]["date"]) - date.today()).days
    assert sum(donnees["par_type"].values()) == len(donnees["clients"])
