from donnees.catalogue_demo import CATALOGUE
from donnees.demo import creer_demo, retirer_demo
from donnees.dossiers import creer, emplacement_annuaire
from donnees.stockage import Emplacement
from metier.prestataires import (
    CATEGORIES,
    Annuaire,
    Carnet,
    demarches_a_prevoir,
    meme_fiche,
    reservations_en_double,
    tarif_lisible,
    total_pour_dossier,
)


def test_un_artificier_rappelle_les_demarches_mais_pas_un_magicien():
    artificier = {"nom": "Ciel en Fête", "categorie": "Animation / Spectacle", "specialite": "Feux d'artifice"}
    dans_les_notes = {"nom": "Lumières du Sud", "categorie": "Autre", "notes": "Spectacle pyrotechnique"}
    magicien = {"nom": "Merlin", "categorie": "Animation / Spectacle", "specialite": "Magie pour enfants"}

    assert any("mairie" in demarche for demarche in demarches_a_prevoir(artificier))
    assert demarches_a_prevoir(dans_les_notes)
    assert demarches_a_prevoir(magicien) == []


def test_le_tarif_s_affiche_avec_son_unite():
    assert tarif_lisible({"tarif_indicatif": 65, "unite_tarif": "par personne"}) == "65 €/pers"
    assert tarif_lisible({"tarif_indicatif": 900, "unite_tarif": "forfait"}) == "900 € (forfait)"
    assert tarif_lisible({"tarif_indicatif": 3.5, "unite_tarif": "par pièce"}) == "3,50 €/pièce"
    # Fiche enregistrée avant l'ajout de l'unité : au forfait
    assert tarif_lisible({"tarif_indicatif": 1200}) == "1 200 € (forfait)"
    assert tarif_lisible({"tarif_indicatif": 0, "unite_tarif": "par personne"}) == ""


def test_le_total_pour_un_dossier_multiplie_par_le_nombre_d_invites():
    par_personne = {"tarif_indicatif": 65, "unite_tarif": "par personne"}

    assert total_pour_dossier(par_personne, 120) == 7800
    assert total_pour_dossier({"tarif_indicatif": 3, "unite_tarif": "par pièce"}, 100) == 300
    assert total_pour_dossier({"tarif_indicatif": 900, "unite_tarif": "forfait"}, 120) == 900
    # Nombre d'invités inconnu : pas de total inventé
    assert total_pour_dossier(par_personne, None) == 0
    assert total_pour_dossier(par_personne, 0) == 0


def test_choisir_un_traiteur_par_personne_preremplit_le_total(tmp_path):
    annuaire = Annuaire(Emplacement(tmp_path, "test", "annuaire"))
    carnet = Carnet(annuaire, Emplacement(tmp_path, "test", "dossier"))
    traiteur = carnet.ajouter_prestataire(
        "Verde & Co", "Traiteur", "", "", "", "", 55, None, "", "Vegan", "par personne", 40
    )
    fiche_dj = {"nom": "DJ Max", "categorie": "DJ / Musiciens", "tarif_indicatif": 900, "unite_tarif": "forfait"}
    dj = annuaire.ajouter(fiche_dj)
    carnet.selectionner(dj, nombre_invites=40)

    assert carnet.trouver(traiteur)["tarif_indicatif"] == 2200
    assert carnet.trouver(traiteur)["tarif_general"] == 55
    assert carnet.trouver(traiteur)["unite_tarif"] == "par personne"
    assert carnet.trouver(dj)["tarif_indicatif"] == 900


def test_le_catalogue_couvre_chaque_categorie_avec_des_fiches_completes():
    categories = {element["categorie"] for element in CATALOGUE}

    assert categories == set(CATEGORIES) - {"Autre"}
    assert len({element["nom"] for element in CATALOGUE}) == len(CATALOGUE)
    assert all(element["specialite"] and element["telephone"] and element["email"] and element["tarif_indicatif"] for element in CATALOGUE)


def test_le_catalogue_complete_une_fiche_faite_a_la_main_sans_la_dupliquer_ni_la_supprimer(tmp_path):
    creer({"noms": "Client réel"}, tmp_path)
    annuaire = Annuaire(emplacement_annuaire(tmp_path))
    # Fiche saisie à la main avant l'ajout de l'unité, sans téléphone ni email
    annuaire.prestataires.append({
        "id": "a_la_main", "nom": "Le Comptoir des Saveurs", "categorie": "Traiteur", "contact": "Laurent",
        "telephone": "", "email": "", "tarif_indicatif": 65, "notes": "Saisi à la main"
    })
    annuaire.sauvegarder()

    creer_demo(tmp_path)
    annuaire.charger()
    comptoir = [fiche for fiche in annuaire.prestataires if fiche["nom"] == "Le Comptoir des Saveurs"]

    assert len(comptoir) == 1
    assert comptoir[0]["contact"] == "Laurent"
    assert comptoir[0]["unite_tarif"] == "par personne"
    assert comptoir[0]["email"] == "comptoir.saveurs@exemple.fr"
    assert len(annuaire.prestataires) == len(CATALOGUE)

    retirer_demo(tmp_path)
    annuaire.charger()
    noms = [fiche["nom"] for fiche in annuaire.prestataires]

    assert "Le Comptoir des Saveurs" in noms
    assert "Merlin l'Enchanteur" not in noms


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
        {"prestataire": "DJ Groove", "date": "2026-12-20", "dossiers": ["Léa & Liam", "Tom"], "dossier_ids": ["a", "b"]}
    ]
