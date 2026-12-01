from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from donnees.catalogue_demo import ajouter_catalogue
from donnees.dossiers import (
    NOM_FICHE,
    NOM_SELECTION,
    RACINE,
    chemin,
    creer,
    ecrire_etat,
    emplacement,
    emplacement_agenda,
    emplacement_annuaire,
    lire_etat,
    lister,
    supprimer,
)
from donnees.fiche_evenement import FicheEvenement
from donnees.stockage import charger_donnees, sauvegarder_donnees
from metier.agenda import Agenda
from metier.budget import Budget
from metier.devis import CarnetDevis
from metier.galerie import Galerie
from metier.invites import ListeInvites, nouvel_invite
from metier.messages import Messagerie, destinataire_prestataire, suggestion
from metier.prestataires import Annuaire, Carnet, meme_nom, total_pour_dossier
from metier.rgpd import consentement


if TYPE_CHECKING:
    from metier.budget import Budget
    from metier.prestataires import Annuaire, Carnet


NOMS_MARIAGE = "Léa et Liam"

NOMS_MARQUES = ["budget_data", "messages_data", "devis_data", NOM_SELECTION]

# Honoraires de l'organisatrice (convenus, déjà encaissés), par nom de client : un acompte de 30 % en général,
# le solde après l'événement. La famille Lopez doit encore son solde : il apparaît « À encaisser ».
HONORAIRES_DEMO = {
    NOMS_MARIAGE: (3500, 1050),
    "Tom": (600, 180),
    "Inès et Malik": (450, 450),
    "Claire Dubois": (4000, 1200),
    "Chloé et Hugo": (3800, 1140),
    "Jade": (250, 250),
    "Sarah": (300, 90),
    "Emma et Noé": (400, 0),
    "Mamadou et Aïcha": (900, 270),
    "Famille Lopez": (750, 375)
}


def a_heure(jour: date, heure: int, minute: int = 0) -> str:
    return datetime.combine(jour, time(heure, minute)).isoformat()


def marquer(element: dict) -> dict:
    element["demo"] = True
    return element


def nouveau_dossier(fiche: dict, racine: Path) -> str:
    dossier_id = creer({**fiche, "demo": True}, racine)
    fiche_evenement = FicheEvenement(emplacement(dossier_id, NOM_FICHE, racine))
    fiche_evenement.remplacer(fiche)

    if fiche.get("noms") in HONORAIRES_DEMO:
        fiche_evenement.definir_honoraires(*HONORAIRES_DEMO[fiche["noms"]])

    return dossier_id


def ajouter_rdvs(racine: Path, dossier_id: str, rdvs: list[tuple]) -> None:
    agenda = Agenda(emplacement_agenda(racine), dossier_id)

    for titre, debut, duree, lieu, avec, confirme in rdvs:
        agenda.tous.append(marquer({
            "titre": titre, "date_heure": debut, "duree_minutes": duree, "lieu": lieu, "avec": avec,
            "dossier_id": dossier_id, "type": None, "confirme": confirme
        }))

    agenda.sauvegarder()


def choisir(carnet: "Carnet", fiche: dict, statut: str, tarif: float = 0, poste: str | None = None, depuis: str | None = None) -> dict:
    prestataire_id = carnet.annuaire.ajouter(fiche)
    nouveau = not carnet.choix(prestataire_id)
    carnet.selectionner(prestataire_id, tarif, poste)
    choix = carnet.choix(prestataire_id)

    if nouveau and choix:
        marquer(choix)
        carnet.changer_statut(prestataire_id, statut, depuis)

    prestataire = carnet.trouver(prestataire_id)

    if prestataire is None:
        raise ValueError(f"Prestataire introuvable : {prestataire_id}")

    return prestataire


def dossier_mariage(racine: Path, aujourd_hui: date) -> str:
    for dossier in lister(racine):
        if meme_nom(dossier.get("noms") or "", NOMS_MARIAGE):
            return dossier["id"]

    return nouveau_dossier({
        "type_evenement": "Mariage", "noms": NOMS_MARIAGE, "date": str(aujourd_hui + timedelta(days=32)),
        "budget": 15000, "nombre_invites": 25, "allergies_interdits": ["fruits à coque"], "preferences_musicales": ["soul"]
    }, racine)


def poste(budget: "Budget", nom: str, montant: float) -> str:
    for existant in budget.postes:
        if meme_nom(existant["nom"].split(" (")[0], nom):
            return existant["nom"]

    budget.ajouter_poste(nom, montant)
    marquer(budget.postes[-1])
    budget.sauvegarder()

    return nom


def mariage(racine: Path, annuaire: "Annuaire", aujourd_hui: date) -> str:
    dossier_id = dossier_mariage(racine, aujourd_hui)
    carnet = Carnet(annuaire, emplacement(dossier_id, NOM_SELECTION, racine))
    traiteur = choisir(carnet, {"nom": "Saveurs d'Orient", "categorie": "Traiteur"}, "Réservé", 9500, "Traiteur")
    choisir(carnet, {"nom": "DJ Groove", "categorie": "DJ / Musiciens", "contact": "Yanis", "telephone": "06 45 67 89 10"}, "Réservé", 1200, "Musique")
    photographe = {"nom": "Studio Lumière", "categorie": "Photographe", "contact": "Julien", "telephone": "06 98 76 54 32"}
    choisir(carnet, photographe, "Devis demandé", 2400, "Photographe", str(aujourd_hui - timedelta(days=8)))
    fiche_fleuriste = {"nom": "Fleurs de Lune", "categorie": "Fleuriste", "contact": "Léna", "telephone": "06 11 22 33 44"}
    fleuriste = choisir(carnet, fiche_fleuriste, "Devis reçu", 1500, "Fleuriste")

    budget = Budget(emplacement(dossier_id, "budget_data", racine))
    poste_traiteur = poste(budget, "Traiteur", 9500)
    poste(budget, "Fleuriste", 1500)
    budget.ajouter_facture(poste_traiteur, "Acompte Saveurs d'Orient", 2850, str(aujourd_hui - timedelta(days=3)), False)
    marquer(next(element for element in budget.postes if element["nom"] == poste_traiteur)["factures"][-1])
    budget.sauvegarder()

    devis = CarnetDevis(emplacement(dossier_id, "devis_data", racine))
    devis.ajouter_devis(
        "Fleurs de Lune", fleuriste["id"], NOMS_MARIAGE,
        [{"designation": "Arche de cérémonie", "quantite": 1, "prix_unitaire": 650},
         {"designation": "Centres de table", "quantite": 12, "prix_unitaire": 55}],
        20.0, 30, 30, "Acompte à la signature, solde le jour de l'événement."
    )
    marquer(devis.devis[-1])
    devis.changer_statut(devis.devis[-1]["numero"], "Envoyé")

    messagerie = Messagerie(emplacement(dossier_id, "messages_data", racine))
    messagerie.ajouter(
        suggestion("demo_menu", "libre", destinataire_prestataire(traiteur), {}),
        "Bonjour Nadia, pourriez-vous nous envoyer la version finale du menu ? Merci !"
    )
    marquer(messagerie.messages[-1])
    messagerie.sauvegarder()

    ajouter_rdvs(racine, dossier_id, [
        ("Dégustation du menu", a_heure(aujourd_hui, 10), 90, "Saveurs d'Orient", "Saveurs d'Orient", True),
        ("Essayage robe", a_heure(aujourd_hui, 15), 60, "Atelier Blanche", "Léa", False)
    ])

    return FicheEvenement(emplacement(dossier_id, NOM_FICHE, racine)).donnees["date"]


def anniversaire(racine: Path, annuaire: "Annuaire", date_mariage: str) -> None:
    dossier_id = nouveau_dossier({
        "type_evenement": "Anniversaire", "noms": "Tom", "date": date_mariage,
        "lieu": "Rooftop Les Étoiles", "budget": 4000, "nombre_invites": 60,
        "personne_fetee": "Tom", "age": 40, "surprise": True
    }, racine)
    carnet = Carnet(annuaire, emplacement(dossier_id, NOM_SELECTION, racine))
    choisir(carnet, {"nom": "DJ Groove", "categorie": "DJ / Musiciens"}, "Réservé", 800, "Musique")
    du_catalogue(carnet, "Rooftop Les Étoiles", "Réservé", 60)


def baby_shower(racine: Path, aujourd_hui: date) -> None:
    dossier_id = nouveau_dossier({
        "type_evenement": "Baby shower", "noms": "Inès et Malik", "date": str(aujourd_hui + timedelta(days=20)),
        "nombre_invites": 25, "allergies_interdits": ["lactose"], "gender_reveal": True,
        "date_naissance": str(aujourd_hui + timedelta(days=60))
    }, racine)
    FicheEvenement(emplacement(dossier_id, NOM_FICHE, racine)).definir_consentement("consentement_sante", consentement(True))
    ajouter_rdvs(racine, dossier_id, [
        ("Visite de salle", a_heure(aujourd_hui, 15, 30), 60, "Salle des Tilleuls", "Inès", False)
    ])


def seminaire(racine: Path, annuaire: "Annuaire", aujourd_hui: date) -> None:
    dossier_id = nouveau_dossier({
        "type_evenement": "Entreprise", "noms": "Claire Dubois",
        "date": str(aujourd_hui + timedelta(days=60)),
        "lieu": "Château de Grandvaux", "budget": 25000,
        "nombre_invites": 80, "entreprise": "Nova Tech",
        "format_entreprise": "Séminaire annuel et soirée de gala",
        "materiel_technique": ["vidéoprojecteur", "micros sans fil", "wifi"],
        "facturation": "Nova Tech SAS, bon de commande à recevoir"
    }, racine)
    carnet = Carnet(annuaire, emplacement(dossier_id, NOM_SELECTION, racine))
    choisir(
        carnet,
        {"nom": "Studio Lumen", "categorie": "Audiovisuel / Technique"},
        "Devis demandé", 3200, "Technique"
    )


def du_catalogue(carnet: "Carnet", nom: str, statut: str, nombre_invites: int, poste: str | None = None) -> dict:
    """Choisit un prestataire du catalogue ; un tarif par personne ou par pièce est multiplié par le nombre d'invités."""
    fiche = next(fiche for fiche in carnet.annuaire.prestataires if meme_nom(fiche["nom"], nom))
    return choisir(carnet, {"nom": fiche["nom"], "categorie": fiche["categorie"]}, statut, total_pour_dossier(fiche, nombre_invites), poste)


def clients_demo(racine: Path, annuaire: "Annuaire", aujourd_hui: date) -> None:
    """Six clients qui font chacun réagir une partie de l'application."""

    def jour(decalage: int) -> str:
        return str(aujourd_hui + timedelta(days=decalage))

    def carnet_de(dossier_id: str) -> "Carnet":
        return Carnet(annuaire, emplacement(dossier_id, NOM_SELECTION, racine))

    # Dossier complet : allergie avec accord, pâtissier, artificier (rappel des démarches), matériel technique
    chloe = nouveau_dossier({
        "type_evenement": "Mariage", "noms": "Chloé et Hugo", "date": jour(196), "lieu": "Domaine des Tilleuls",
        "budget": 25000, "nombre_invites": 120, "allergies_interdits": ["fruits à coque"],
        "preferences_musicales": ["jazz", "années 80"],
        "materiel_technique": ["vidéoprojecteur pour le diaporama", "micros pour les discours"]
    }, racine)
    FicheEvenement(emplacement(chloe, NOM_FICHE, racine)).definir_consentement("consentement_sante", consentement(True))
    carnet = carnet_de(chloe)
    du_catalogue(carnet, "Domaine des Tilleuls", "Réservé", 120)
    du_catalogue(carnet, "Le Comptoir des Saveurs", "Devis reçu", 120)
    du_catalogue(carnet, "Maison Cacao", "Devis demandé", 120)
    du_catalogue(carnet, "Ciel en Fête", "Devis reçu", 120)
    du_catalogue(carnet, "Écran Magique", "À contacter", 120)

    # Anniversaire d'enfant à J-20 sans lieu : alerte « À définir » sur l'accueil
    jade = nouveau_dossier({
        "type_evenement": "Anniversaire", "noms": "Jade", "date": jour(20), "budget": 800, "nombre_invites": 15,
        "personne_fetee": "Jade", "age": 7, "surprise": False
    }, racine)
    du_catalogue(carnet_de(jade), "Merlin l'Enchanteur", "Réservé", 15)
    du_catalogue(carnet_de(jade), "Sucre d'Art", "Devis demandé", 15)
    ajouter_rdvs(racine, jade, [
        ("Appel avec Merlin", a_heure(aujourd_hui + timedelta(days=3), 18), 30, "", "Merlin l'Enchanteur", False)
    ])

    # EVJF et baby shower le même jour avec le même photobooth : double réservation sur l'accueil
    sarah = nouveau_dossier({
        "type_evenement": "Autre", "sous_type": "EVJF", "noms": "Sarah", "date": jour(69), "lieu": "Bordeaux",
        "budget": 1500, "nombre_invites": 12
    }, racine)
    du_catalogue(carnet_de(sarah), "Clic & Sourire", "Réservé", 12)
    du_catalogue(carnet_de(sarah), "Belle Heure", "Devis demandé", 12)

    emma = nouveau_dossier({
        "type_evenement": "Baby shower", "noms": "Emma et Noé", "date": jour(69), "lieu": "La Grange Bleue",
        "nombre_invites": 30, "gender_reveal": True, "date_naissance": jour(120)
    }, racine)
    du_catalogue(carnet_de(emma), "Clic & Sourire", "Réservé", 30)
    du_catalogue(carnet_de(emma), "Petits Bonheurs", "Devis reçu", 30)

    # Régimes halal, donnée sensible : sans accord du client, le traiteur ne les reçoit pas
    fiancailles = nouveau_dossier({
        "type_evenement": "Autre", "sous_type": "Fiançailles", "noms": "Mamadou et Aïcha", "date": jour(111),
        "lieu": "Salon Andalou", "budget": 6000, "nombre_invites": 60
    }, racine)
    du_catalogue(carnet_de(fiancailles), "Les Délices du Levant", "Réservé", 60)
    ListeInvites(emplacement(fiancailles, "invites_data", racine)).remplacer([
        nouvel_invite("Fatou Diallo", "Famille", accompagnants=1, regime="Halal", statut="Confirmé"),
        nouvel_invite("Youssef Benali", "Amis", regime="Halal", statut="Invité"),
        nouvel_invite("Claire Martin", "Amis", regime="Végétarien", allergies="sésame", statut="Confirmé")
    ])

    # Événement passé : filtre « Passés » de la page Clients et avis reçu
    lopez = nouveau_dossier({
        "type_evenement": "Anniversaire", "noms": "Famille Lopez", "date": jour(-14), "lieu": "La Grange Bleue",
        "budget": 5000, "nombre_invites": 70, "personne_fetee": "Carmen Lopez", "age": 50
    }, racine)
    du_catalogue(carnet_de(lopez), "DJ Groove", "Réservé", 70)
    Galerie(emplacement(lopez, "galerie_data", racine), Path(chemin(lopez, "galerie", racine))).ajouter_avis(
        "Carmen Lopez", 5, "Une soirée magique, merci pour toute l'organisation !"
    )
    # Accord de droit à l'image pour les réseaux sociaux : l'avis peut devenir un post Instagram
    FicheEvenement(emplacement(lopez, NOM_FICHE, racine)).definir_consentement(
        "droit_image", [{"personne": "Carmen Lopez", "perimetre": "Réseaux sociaux et portfolio", "date": jour(-10)}]
    )

    completer_clients_demo(racine, aujourd_hui, {
        "chloe": chloe, "jade": jade, "sarah": sarah, "emma": emma, "fiancailles": fiancailles, "lopez": lopez
    })


def invite(
    nom: str, groupe: str, statut: str, telephone: str = "", email: str = "", accompagnants: int = 0,
    regime: str = "Aucun", allergies: str = "", adresse: str = ""
) -> dict:
    # L'adresse postale est enregistrée dès maintenant ; elle s'affichera avec la fonctionnalité « adresse des invités »
    fiche = nouvel_invite(nom, groupe, telephone, email, accompagnants, regime, allergies, statut)
    return {**fiche, "adresse": adresse} if adresse else fiche


def remplir_budget(racine: Path, dossier_id: str, postes: list[tuple[str, float, list[tuple[str, float, str, bool]]]]) -> None:
    budget = Budget(emplacement(dossier_id, "budget_data", racine))

    for nom, prevu, factures in postes:
        budget.ajouter_poste(nom, prevu)

        for libelle, montant, echeance, payee in factures:
            budget.ajouter_facture(nom, libelle, montant, echeance, payee)


def completer_clients_demo(racine: Path, aujourd_hui: date, ids: dict[str, str]) -> None:
    """Invités et budgets des clients de démonstration : factures payées, à venir et en retard."""

    def jour(decalage: int) -> str:
        return str(aujourd_hui + timedelta(days=decalage))

    def invites(cle: str, liste: list[dict]) -> None:
        ListeInvites(emplacement(ids[cle], "invites_data", racine)).remplacer(liste)

    invites("chloe", [
        invite("Anne Moreau", "Famille", "Confirmé", "06 39 98 20 01", "anne.moreau@exemple.fr", 1,
               adresse="4 rue des Lilas, 33000 Bordeaux"),
        invite("Louis Moreau", "Famille", "Confirmé", "06 39 98 20 02", regime="Végétarien"),
        invite("Odette Moreau", "Famille", "Confirmé", adresse="12 avenue du Parc, 17000 La Rochelle"),
        invite("Inès Garcia", "Amis", "Invité", "06 39 98 20 03", "ines.garcia@exemple.fr", 1, allergies="arachides"),
        invite("Théo Petit", "Amis", "Confirmé", "06 39 98 20 04", regime="Sans gluten"),
        invite("Manon Leroy", "Amis", "Décliné", email="manon.leroy@exemple.fr"),
        invite("Paul Bernard", "Collègues", "Invité", "06 39 98 20 05"),
        invite("Zoé Laurent", "Famille", "À inviter", adresse="8 chemin des Vignes, 24100 Bergerac")
    ])
    remplir_budget(racine, ids["chloe"], [
        ("Organisation", 3000, [("Acompte organisation", 900, jour(-20), True), ("Solde organisation", 2100, jour(186), False)]),
        ("Domaine / Salle", 6000, [("Acompte Domaine des Tilleuls", 1800, jour(-15), True)]),
        ("Traiteur", 7800, [("Acompte Le Comptoir des Saveurs", 2340, jour(5), False)]),
        ("Feux d'artifice", 2500, [("Acompte Ciel en Fête", 750, jour(-3), False)]),
        ("Pâtisserie / Chocolaterie", 360, [])
    ])

    invites("jade", [
        invite("Léo Martin", "Amis", "Confirmé", "06 39 98 20 11", accompagnants=1),
        invite("Lina Dubois", "Amis", "Invité", "06 39 98 20 12", allergies="lait"),
        invite("Noah Petit", "Amis", "À inviter", adresse="3 rue des Écoles, 33000 Bordeaux"),
        invite("Mila Roux", "Famille", "Confirmé", "06 39 98 20 13", accompagnants=1),
        invite("Sacha Blanc", "Amis", "Décliné", "06 39 98 20 14")
    ])
    remplir_budget(racine, ids["jade"], [
        ("Animation / Spectacle", 350, [("Acompte Merlin l'Enchanteur", 100, jour(-5), True), ("Solde Merlin l'Enchanteur", 250, jour(20), False)]),
        ("Gâteau", 90, []),
        ("Décoration", 150, [("Ballons et guirlandes", 150, jour(-2), True)])
    ])

    remplir_budget(racine, ids["sarah"], [
        ("Photobooth", 450, [("Acompte Clic & Sourire", 135, jour(-7), True)]),
        ("Coiffure et maquillage", 350, []),
        ("Activité", 600, [("Atelier cocktails", 600, jour(40), False)])
    ])

    invites("emma", [
        invite("Julie Fontaine", "Famille", "Confirmé", "06 39 98 20 21", "julie.fontaine@exemple.fr", 1),
        invite("Marc Fontaine", "Famille", "Invité", adresse="27 boulevard Victor Hugo, 44000 Nantes"),
        invite("Sofia Lambert", "Amis", "Confirmé", "06 39 98 20 22", regime="Sans lactose"),
        invite("Nina Perrin", "Amis", "Invité", email="nina.perrin@exemple.fr"),
        invite("Karim Haddad", "Collègues", "À inviter", "06 39 98 20 23")
    ])
    remplir_budget(racine, ids["emma"], [
        ("Photobooth", 450, [("Acompte Clic & Sourire", 135, jour(-10), True)]),
        ("Cadeaux invités", 120, [("Bougies Petits Bonheurs", 120, jour(30), False)]),
        ("Décoration", 400, [])
    ])

    remplir_budget(racine, ids["fiancailles"], [
        ("Traiteur", 3000, [("Acompte Les Délices du Levant", 900, jour(-8), True), ("Solde Les Délices du Levant", 2100, jour(105), False)]),
        ("Salle", 1500, [("Location Salon Andalou", 1500, jour(40), False)]),
        ("Décoration", 500, [])
    ])

    # Événement passé : presque tout le monde est venu et tout est payé
    invites("lopez", [
        invite("Carmen Lopez", "Famille", "Confirmé", "06 39 98 20 31", "carmen.lopez@exemple.fr", 1),
        invite("Diego Lopez", "Famille", "Confirmé", "06 39 98 20 32", accompagnants=2),
        invite("Rosa Martinez", "Famille", "Confirmé", adresse="15 rue Saint-Rémi, 33000 Bordeaux"),
        invite("Pierre Durand", "Amis", "Confirmé", "06 39 98 20 33", regime="Végétarien"),
        invite("Hélène Faure", "Amis", "Confirmé", "06 39 98 20 34", allergies="crustacés"),
        invite("Bruno Caron", "Collègues", "Décliné", "06 39 98 20 35")
    ])
    remplir_budget(racine, ids["lopez"], [
        ("DJ / Musiciens", 1000, [("DJ Groove", 1000, jour(-20), True)]),
        ("Salle", 2500, [("Acompte La Grange Bleue", 750, jour(-60), True), ("Solde La Grange Bleue", 1750, jour(-14), True)]),
        ("Traiteur", 1500, [("Buffet", 1500, jour(-14), True)])
    ])


def creer_demo(racine: Path = RACINE, aujourd_hui: date | None = None) -> None:
    aujourd_hui = aujourd_hui or date.today()
    annuaire = Annuaire(emplacement_annuaire(racine))
    ajouter_catalogue(annuaire)
    date_mariage = mariage(racine, annuaire, aujourd_hui)
    anniversaire(racine, annuaire, date_mariage)
    baby_shower(racine, aujourd_hui)
    seminaire(racine, annuaire, aujourd_hui)
    clients_demo(racine, annuaire, aujourd_hui)
    ecrire_etat("demo_active", True, racine)


def demo_active(racine: Path = RACINE) -> bool:
    return bool(lire_etat(racine).get("demo_active"))


def demo_au_premier_lancement(racine: Path = RACINE) -> None:
    if lire_etat(racine).get("demo_initialisee"):
        return

    creer_demo(racine)
    ecrire_etat("demo_initialisee", True, racine)


def actualiser_rdvs(racine: Path = RACINE, aujourd_hui: date | None = None) -> bool:
    jour = (aujourd_hui or date.today()).isoformat()
    rdvs = charger_donnees(emplacement_agenda(racine), [])
    passes = [rdv for rdv in rdvs if rdv.get("demo") and rdv["date_heure"][:10] < jour]

    for rdv in passes:
        rdv["date_heure"] = jour + rdv["date_heure"][10:]

    if passes:
        sauvegarder_donnees(emplacement_agenda(racine), rdvs)

    return bool(passes)


def sans_marques(donnees: Any) -> Any:
    if isinstance(donnees, list):
        return [sans_marques(element) for element in donnees if not (isinstance(element, dict) and element.get("demo"))]

    if isinstance(donnees, dict):
        return {cle: sans_marques(valeur) for cle, valeur in donnees.items()}

    return donnees


def retirer_demo(racine: Path = RACINE) -> None:
    for dossier in lister(racine):
        if dossier.get("demo"):
            supprimer(dossier["id"], racine)
            continue

        for nom in NOMS_MARQUES:
            cible = emplacement(dossier["id"], nom, racine)
            donnees = charger_donnees(cible, None)

            if donnees is not None:
                sauvegarder_donnees(cible, sans_marques(donnees))

    sauvegarder_donnees(emplacement_agenda(racine), sans_marques(charger_donnees(emplacement_agenda(racine), [])))
    retirer_catalogue(racine)
    ecrire_etat("demo_active", False, racine)


def retirer_catalogue(racine: Path) -> None:
    # Une fiche du catalogue reste si un vrai dossier l'a choisie : on ne casse pas ses données
    annuaire = Annuaire(emplacement_annuaire(racine))
    choisis = {
        choix["prestataire_id"]
        for dossier in lister(racine)
        for choix in charger_donnees(emplacement(dossier["id"], NOM_SELECTION, racine), [])
    }
    annuaire.prestataires = [fiche for fiche in annuaire.prestataires if not fiche.get("demo") or fiche["id"] in choisis]
    annuaire.sauvegarder()
