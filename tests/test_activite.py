from datetime import date
from pathlib import Path

from donnees.demo import HONORAIRES_DEMO, creer_demo
from donnees.dossiers import NOM_FICHE, chemin, creer, emplacement, emplacement_annuaire, lister
from donnees.fiche_evenement import FicheEvenement
from metier.activite import activite, charge_par_mois, debut_de_mois, honoraires, mois_lisible, partenaires
from metier.galerie import Galerie
from metier.prestataires import Annuaire, Carnet


AUJOURD_HUI = date(2026, 11, 29)


def test_les_honoraires_encaisses_ne_depassent_pas_le_montant():
    assert honoraires({}) == (0, 0)
    assert honoraires({"honoraires": 1000, "honoraires_encaisses": 300}) == (1000, 300)
    assert honoraires({"honoraires": 1000, "honoraires_encaisses": 1500}) == (1000, 1000)
    assert honoraires({"honoraires_encaisses": 200}) == (0, 0)


def test_les_mois_passent_d_une_annee_a_l_autre():
    assert debut_de_mois(AUJOURD_HUI) == date(2026, 11, 1)
    assert debut_de_mois(AUJOURD_HUI, 2) == date(2027, 1, 1)
    assert mois_lisible(date(2027, 2, 1)) == "févr. 2027"

    charge = charge_par_mois([date(2026, 11, 30), date(2027, 1, 5), date(2027, 1, 20)], AUJOURD_HUI, nombre_mois=3)
    assert [ligne["evenements"] for ligne in charge] == [1, 0, 2]


def test_les_partenaires_sont_classes_par_reservations():
    carnets = [
        [{"nom": "DJ Max", "categorie": "DJ / Musiciens", "statut": "Réservé"},
         {"nom": "Fleurs", "categorie": "Fleuriste", "statut": "Refusé"}],
        [{"nom": "DJ Max", "categorie": "DJ / Musiciens", "statut": "Réservé"},
         {"nom": "Traiteur", "categorie": "Traiteur", "statut": "À contacter"}]
    ]
    resultat = partenaires(carnets)

    assert resultat["top"][0] == {"nom": "DJ Max", "categorie": "DJ / Musiciens", "reservations": 2}
    # 2 devis acceptés sur 3 devis traités ; « À contacter » ne compte pas
    assert (resultat["devis_traites"], resultat["taux_devis_acceptes"]) == (3, 67)
    assert partenaires([])["taux_devis_acceptes"] == 0


def test_l_activite_compte_honoraires_charge_et_bilan(tmp_path):
    passe = creer({"noms": "Zoé", "type_evenement": "Anniversaire", "date": "2026-11-01"}, tmp_path)
    proche = creer({"noms": "Max", "type_evenement": "Mariage", "date": "2026-12-10"}, tmp_path)
    creer({"noms": "Léo", "type_evenement": "Mariage", "date": "2027-03-01"}, tmp_path)
    FicheEvenement(emplacement(passe, NOM_FICHE, tmp_path)).definir_honoraires(800, 400)
    FicheEvenement(emplacement(proche, NOM_FICHE, tmp_path)).definir_honoraires(3000, 3000)
    Galerie(emplacement(passe, "galerie_data", tmp_path), Path(chemin(passe, "galerie", tmp_path))).ajouter_avis("Zoé", 4, "Super")
    carnet = Carnet(Annuaire(emplacement_annuaire(tmp_path)), emplacement(proche, "selection_prestataires", tmp_path))
    carnet.changer_statut(carnet.ajouter_prestataire("DJ Max", "DJ / Musiciens", "", "", "", "", 500, None, ""), "Réservé")

    donnees = activite(tmp_path, AUJOURD_HUI)

    assert (donnees["honoraires"], donnees["encaisse"], donnees["reste"], donnees["honoraires_moyens"]) == (3800, 3400, 400, 1900)
    assert donnees["sans_honoraires"] == ["Léo"]
    assert donnees["par_annee"] == {"2026": 3800}
    assert donnees["par_type"] == {"Mariage": 3000, "Anniversaire": 800}
    assert [client["noms"] for client in donnees["a_encaisser"]] == ["Zoé"]
    assert (donnees["dans_30_jours"], donnees["dans_90_jours"]) == (1, 1)
    assert sum(ligne["evenements"] for ligne in donnees["par_mois"]) == 2
    assert donnees["top"][0]["nom"] == "DJ Max"
    assert (donnees["realises"], donnees["avis"], donnees["note_moyenne"]) == (1, 1, 4.0)


def test_les_honoraires_ne_partent_ni_vers_l_ia_ni_par_le_formulaire(tmp_path):
    fiche = FicheEvenement(emplacement(creer({"noms": "Zoé"}, tmp_path), NOM_FICHE, tmp_path))
    fiche.definir_honoraires(1200, 300)
    fiche.remplacer({"honoraires": 1, "honoraires_encaisses": 1})
    fiche.mettre_a_jour({"honoraires": 2})

    assert (fiche.donnees["honoraires"], fiche.donnees["honoraires_encaisses"]) == (1200, 300)
    assert "honoraires" not in fiche.infos_sans_historique()
    assert "honoraires" not in fiche.infos_pour_prestataire()


def test_la_demo_a_des_honoraires(tmp_path):
    creer_demo(tmp_path, AUJOURD_HUI)
    donnees = activite(tmp_path, AUJOURD_HUI)
    noms = {dossier["noms"] for dossier in lister(tmp_path)}

    assert donnees["honoraires"] == sum(montant for nom, (montant, _) in HONORAIRES_DEMO.items() if nom in noms)
    assert donnees["reste"] > 0
    assert donnees["top"]
