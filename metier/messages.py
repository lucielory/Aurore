import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from donnees.stockage import Emplacement, charger_donnees, premier, sauvegarder_donnees
from textes import noms_clients


if TYPE_CHECKING:
    from metier.agenda import Agenda
    from metier.budget import Budget
    from metier.prestataires import Carnet


TYPES_MESSAGE = {
    "demande_devis": "Demande de devis",
    "relance": "Relance devis",
    "confirmation": "Demande de confirmation",
    "rappel_rdv": "Rappel de rendez-vous",
    "rappel_paiement": "Rappel de paiement",
    "envoi_devis": "Envoi du devis",
    "recap_traiteur": "Récapitulatif invités pour le traiteur ou le pâtissier",
    "envoi_moodboard": "Envoi du moodboard",
    "demande_droit_image": "Demande d'autorisation de droit à l'image",
    "demande_avis": "Demande d'avis après l'événement",
    "libre": "Message libre"
}

DELAI_RELANCE = 5
DELAI_CONFIRMATION = 3
DELAI_RAPPEL = 1
DELAI_PAIEMENT = 3
DELAI_AVIS = 3

STATUTS_MESSAGE = ["brouillon", "à valider", "validé", "envoyé", "annulé"]

TRANSITIONS = {
    "brouillon": {"à valider", "annulé"},
    "à valider": {"validé", "brouillon", "annulé"},
    "validé": {"envoyé", "brouillon", "annulé"},
    "envoyé": set(),
    "annulé": set()
}

MODIFIABLES = {"brouillon", "à valider"}

EN_COURS = ["brouillon", "à valider", "validé"]

EMETTEUR_AURORE = "AURORE - Organisation d'événements"

NOMS_CLIENTS = {"clients", "client", "les clients", "mariés", "maries", "les mariés"}


def destinataire_prestataire(prestataire: dict) -> dict:
    return {
        "destinataire": prestataire["nom"],
        "prestataire_id": prestataire["id"],
        "telephone": prestataire["telephone"],
        "email": prestataire["email"]
    }


def fiche_publique(prestataire: dict) -> dict:
    return {
        "nom": prestataire["nom"], "categorie": prestataire["categorie"],
        "specialite": prestataire.get("specialite", ""), "statut": prestataire["statut"]
    }


def destinataire_clients(donnees_evenement: dict) -> dict:
    return {
        "destinataire": noms_clients(donnees_evenement),
        "prestataire_id": None,
        "telephone": donnees_evenement["telephone"],
        "email": donnees_evenement["email"]
    }


def suggestion(cle: str, type_message: str, destinataire: dict, contexte: dict) -> dict:
    return {"cle": cle, "type": type_message, "contexte": contexte, **destinataire}


def suggestions_prestataires(carnet: "Carnet") -> list[dict]:
    aujourd_hui = date.today()
    suggestions = []

    for prestataire in carnet.prestataires:
        destinataire = destinataire_prestataire(prestataire)
        contexte = fiche_publique(prestataire)
        depuis = prestataire.get("statut_depuis", aujourd_hui.isoformat())

        if prestataire["statut"] == "À contacter":
            suggestions.append(suggestion(f"devis_{prestataire['id']}", "demande_devis", destinataire, contexte))

        if prestataire["statut"] == "Devis demandé" and (aujourd_hui - date.fromisoformat(depuis)).days >= DELAI_RELANCE:
            suggestions.append(suggestion(f"relance_{prestataire['id']}_{depuis}", "relance", destinataire, contexte))

    return suggestions


def suggestions_rdvs(agenda: "Agenda", carnet: "Carnet", donnees_evenement: dict) -> list[dict]:
    suggestions = []

    for rdv in agenda.rdvs_proches(jours=DELAI_CONFIRMATION):
        jours_restants = (datetime.fromisoformat(rdv["date_heure"]).date() - date.today()).days
        type_message = "rappel_rdv" if jours_restants <= DELAI_RAPPEL else "confirmation"
        destinataires = [destinataire_clients(donnees_evenement)]
        prestataire = carnet.trouver_par_nom(rdv["avec"])

        if prestataire:
            destinataires.append(destinataire_prestataire(prestataire))

        for destinataire in destinataires:
            cle = f"{type_message}_{rdv['titre']}_{rdv['date_heure']}_{destinataire['destinataire']}"
            suggestions.append(suggestion(cle, type_message, destinataire, rdv))

    return suggestions


def suggestions_factures(budget: "Budget", donnees_evenement: dict) -> list[dict]:
    return [
        suggestion(f"paiement_{facture['poste']}_{facture['libelle']}", "rappel_paiement", destinataire_clients(donnees_evenement), facture)
        for facture in budget.factures_a_payer()
        if facture["jours_restants"] <= DELAI_PAIEMENT
    ]


def suggestions_avis(donnees_evenement: dict) -> list[dict]:
    try:
        jour_j = date.fromisoformat(donnees_evenement["date"])
    except (TypeError, ValueError):
        return []

    if (date.today() - jour_j).days < DELAI_AVIS:
        return []

    return [suggestion(f"avis_{jour_j}", "demande_avis", destinataire_clients(donnees_evenement), {"date_evenement": donnees_evenement["date"]})]


def detecter_messages(donnees_evenement: dict, carnet: "Carnet", agenda: "Agenda", budget: "Budget") -> list[dict]:
    return (
        suggestions_prestataires(carnet)
        + suggestions_rdvs(agenda, carnet, donnees_evenement)
        + suggestions_factures(budget, donnees_evenement)
        + suggestions_avis(donnees_evenement)
    )


class Messagerie:
    def __init__(self, emplacement: Emplacement) -> None:
        self.emplacement = emplacement
        self.messages: list[dict] = []
        self.charger()

    def charger(self) -> None:
        self.messages = charger_donnees(self.emplacement, [])

    def sauvegarder(self) -> None:
        sauvegarder_donnees(self.emplacement, self.messages)

    def cles_traitees(self) -> set[str]:
        return {message["cle"] for message in self.messages}

    def a_preparer(self, suggestions: list[dict]) -> list[dict]:
        deja_traitees = self.cles_traitees()
        return [suggestion for suggestion in suggestions if suggestion["cle"] not in deja_traitees]

    def ajouter(self, suggestion: dict, contenu: str, statut: str = "à valider") -> None:
        self.messages.append({
            "id": uuid.uuid4().hex[:8],
            "cle": suggestion["cle"],
            "type": suggestion["type"],
            "destinataire": suggestion["destinataire"],
            "prestataire_id": suggestion["prestataire_id"],
            "telephone": suggestion["telephone"],
            "email": suggestion["email"],
            "contexte": suggestion.get("contexte") or {},
            "contenu": contenu,
            "statut": statut,
            "date": date.today().isoformat()
        })
        self.sauvegarder()

    def trouver(self, message_id: str) -> dict:
        message = premier(self.messages, id=message_id)

        if message is None:
            raise ValueError(f"Message introuvable : {message_id}")

        return message

    def changer_statut(self, message_id: str, statut: str) -> dict:
        message = self.trouver(message_id)

        if statut not in TRANSITIONS[message["statut"]]:
            raise ValueError(f"Un message « {message['statut']} » ne peut pas passer à « {statut} ».")

        message["statut"] = statut
        message["date"] = date.today().isoformat()
        message.setdefault("historique", []).append({"statut": statut, "date": message["date"]})
        self.sauvegarder()

        return message

    def modifier_contenu(self, message_id: str, contenu: str) -> None:
        message = self.trouver(message_id)

        if message["statut"] not in MODIFIABLES:
            raise ValueError("Un message validé doit être repassé en brouillon avant d'être modifié.")

        message["contenu"] = contenu
        self.sauvegarder()

    def reecrire(self, message_id: str, contenu: str) -> None:
        message = self.trouver(message_id)

        if message["statut"] not in EN_COURS:
            raise ValueError("Ce message n'est plus modifiable.")

        message["contenu"] = contenu
        message["statut"] = "à valider"
        self.sauvegarder()

    def par_statut(self, *statuts: str) -> list[dict]:
        return [message for message in self.messages if message["statut"] in statuts]
