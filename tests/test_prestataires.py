from donnees.stockage import Emplacement
from metier.prestataires import Annuaire, Carnet, meme_fiche, reservations_en_double


def test_un_prestataire_commun_garde_statut_et_tarif_propres_a_chaque_dossier(tmp_path):
    annuaire = Annuaire(Emplacement(tmp_path, "test", "annuaire"))
    mariage = Carnet(annuaire, Emplacement(tmp_path, "test", "mariage"))
    anniversaire = Carnet(annuaire, Emplacement(tmp_path, "test", "anniversaire"))

    traiteur = mariage.ajouter_prestataire("Saveurs d'Orient", "Traiteur", "", "0612345678", "", "", 9500, "Traiteur", "")
    anniversaire.selectionner(traiteur, 2000)
    mariage.changer_statut(traiteur, "Réservé")

    assert len(annuaire.prestataires) == 1
    assert mariage.trouver(traiteur)["statut"] == "Réservé"
    assert anniversaire.trouver(traiteur)["statut"] == "À contacter"
    assert anniversaire.trouver(traiteur)["tarif_indicatif"] == 2000
    assert anniversaire.disponibles() == []


def test_retirer_d_un_dossier_garde_le_prestataire_dans_le_carnet(tmp_path):
    annuaire = Annuaire(Emplacement(tmp_path, "test", "annuaire"))
    carnet = Carnet(annuaire, Emplacement(tmp_path, "test", "dossier"))
    prestataire_id = carnet.ajouter_prestataire("DJ Max", "DJ / Musiciens", "", "", "", "", 0, None, "")

    carnet.supprimer(prestataire_id)

    assert carnet.prestataires == []
    assert [fiche["nom"] for fiche in carnet.disponibles()] == ["DJ Max"]


def test_la_specialite_est_enregistree_et_vide_pour_les_anciennes_fiches(tmp_path):
    annuaire = Annuaire(Emplacement(tmp_path, "test", "annuaire"))
    carnet = Carnet(annuaire, Emplacement(tmp_path, "test", "dossier"))
    traiteur = carnet.ajouter_prestataire("Saveurs d'Orient", "Traiteur", "", "", "", "", 0, None, "", " Cuisine orientale ")
    magicien = carnet.ajouter_prestataire("Merlin", "Animation / Spectacle", "", "", "", "", 0, None, "", None)

    # Fiche enregistrée avant l'ajout du champ « specialite »
    annuaire.prestataires.append({"id": "ancien", "nom": "DJ Max", "categorie": "DJ / Musiciens", "telephone": "", "email": ""})
    carnet.selectionner("ancien")

    assert carnet.trouver(traiteur)["specialite"] == "Cuisine orientale"
    assert carnet.trouver(magicien)["specialite"] == ""
    assert carnet.trouver("ancien")["specialite"] == ""


def test_doublons_reconnus_par_nom_et_contacts():
    assert meme_fiche({"nom": "Saveurs d’Orient", "telephone": "06 12 34 56 78"}, {"nom": "saveurs d'orient", "telephone": "0612345678"})
    assert meme_fiche({"nom": "DJ Max", "email": "max@dj.fr"}, {"nom": "DJ Max", "telephone": "0600000000"})
    assert not meme_fiche({"nom": "DJ Max", "telephone": "0611111111"}, {"nom": "DJ Max", "telephone": "0622222222"})
    assert not meme_fiche({"nom": "DJ Max"}, {"nom": "DJ Maxime"})


def test_reservations_en_double_le_meme_jour():
    reservations = [
        {"prestataire_id": "dj", "nom": "DJ Groove", "date": "2026-12-20", "dossier_id": "a", "dossier": "Léa & Liam"},
        {"prestataire_id": "dj", "nom": "DJ Groove", "date": "2026-12-20", "dossier_id": "b", "dossier": "Tom"},
        {"prestataire_id": "dj", "nom": "DJ Groove", "date": "2026-12-27", "dossier_id": "c", "dossier": "Zoé"},
        {"prestataire_id": "traiteur", "nom": "Saveurs", "date": "2026-12-20", "dossier_id": "a", "dossier": "Léa & Liam"}
    ]

    assert reservations_en_double(reservations) == [
        {"prestataire": "DJ Groove", "date": "2026-12-20", "dossiers": ["Léa & Liam", "Tom"]}
    ]
