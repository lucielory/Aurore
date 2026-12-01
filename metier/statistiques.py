"""Statistiques d'avancement et de budget, par client et pour tous les clients.

L'avancement est un score sur 100 calculé à partir de critères simples. On le compare à l'avancement attendu
pour le nombre de jours qui restent avant l'événement : c'est le ratio délai / avancement.
"""
from collections import Counter
from datetime import date
from pathlib import Path

from config.evenements import CHAMPS_ESSENTIELS, libelle_evenement
from donnees.dossiers import NOM_FICHE, NOM_SELECTION, RACINE, emplacement, emplacement_annuaire, lister
from donnees.fiche_evenement import FicheEvenement, renseigne
from metier.accueil import jours_avant
from metier.budget import Budget
from metier.invites import ListeInvites
from metier.prestataires import Annuaire, Carnet


# Poids de chaque critère dans le score d'avancement (total : 100)
POIDS = {"fiche": 25, "prestataires": 35, "invites": 25, "budget": 15}

# Avancement attendu : 10 % à un an ou plus de l'événement, 100 % le jour J, en ligne droite entre les deux
JOURS_PREPARATION = 365
ATTENDU_MINIMUM = 10

# Écart toléré (en points) avant de dire qu'un client est en avance ou en retard
TOLERANCE = 10

EN_AVANCE, DANS_LES_TEMPS, EN_RETARD, TERMINE, SANS_DATE = "En avance", "Dans les temps", "En retard", "Terminé", "Date à définir"


def part(fait: float, total: float) -> float:
    return fait / total if total else 0.0


def criteres(fiche: dict, prestataires: list[dict], invites: list[dict], budget: Budget) -> dict[str, float]:
    """Chaque critère vaut entre 0 (rien de fait) et 1 (terminé)."""
    retenus = [prestataire for prestataire in prestataires if prestataire["statut"] != "Refusé"]
    reponses = [invite for invite in invites if invite["statut"] in ("Confirmé", "Décliné")]

    return {
        "fiche": part(sum(renseigne(fiche.get(cle)) for cle in CHAMPS_ESSENTIELS), len(CHAMPS_ESSENTIELS)),
        "prestataires": part(sum(prestataire["statut"] == "Réservé" for prestataire in retenus), len(retenus)),
        "invites": part(len(reponses), len(invites)),
        "budget": 1.0 if budget.postes else 0.0
    }


def avancement(detail: dict[str, float]) -> int:
    return round(sum(POIDS[cle] * valeur for cle, valeur in detail.items()))


def attendu(jours: int | None) -> int | None:
    if jours is None:
        return None

    if jours <= 0:
        return 100

    return max(ATTENDU_MINIMUM, round(100 - jours * (100 - ATTENDU_MINIMUM) / JOURS_PREPARATION))


def etat(score: int, jours: int | None) -> str:
    if jours is None:
        return SANS_DATE

    if jours < 0:
        return TERMINE

    ecart = score - (attendu(jours) or 0)

    if ecart >= TOLERANCE:
        return EN_AVANCE

    return DANS_LES_TEMPS if ecart > -TOLERANCE else EN_RETARD


def budget_du_client(fiche: dict, budget: Budget) -> dict[str, float]:
    # L'enveloppe de la fiche fait foi ; à défaut, la somme des postes prévus
    prevu = fiche.get("budget") or sum(poste["montant_prevu"] for poste in budget.postes)
    engage = budget.total_engage()
    paye = sum(budget.depense_du_poste(poste) for poste in budget.postes)

    return {"prevu": prevu or 0, "engage": engage, "paye": paye, "taux_engage": round(100 * part(engage, prevu or 0))}


def statistiques_du_client(dossier_id: str, annuaire: Annuaire, racine: Path = RACINE, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    fiche = FicheEvenement(emplacement(dossier_id, NOM_FICHE, racine)).donnees
    budget = Budget(emplacement(dossier_id, "budget_data", racine))
    prestataires = Carnet(annuaire, emplacement(dossier_id, NOM_SELECTION, racine)).prestataires
    invites = ListeInvites(emplacement(dossier_id, "invites_data", racine)).invites
    detail = criteres(fiche, prestataires, invites, budget)
    score = avancement(detail)
    jours = jours_avant(fiche, aujourd_hui)

    return {
        "dossier_id": dossier_id, "noms": fiche.get("noms") or "Sans nom", "type": libelle_evenement(fiche), "date": fiche.get("date"),
        "jours": jours, "avancement": score, "attendu": attendu(jours), "etat": etat(score, jours), "detail": detail,
        **budget_du_client(fiche, budget)
    }


def statistiques(racine: Path = RACINE, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    annuaire = Annuaire(emplacement_annuaire(racine))
    clients = [statistiques_du_client(dossier["id"], annuaire, racine, aujourd_hui) for dossier in lister(racine)]
    a_venir = [client for client in clients if client["etat"] not in (TERMINE,)]

    return {
        "clients": clients,
        "a_venir": len(a_venir),
        "en_retard": sum(client["etat"] == EN_RETARD for client in clients),
        "avancement_moyen": round(sum(client["avancement"] for client in a_venir) / len(a_venir)) if a_venir else 0,
        "budget_prevu": sum(client["prevu"] for client in a_venir),
        "budget_engage": sum(client["engage"] for client in a_venir),
        "budget_paye": sum(client["paye"] for client in a_venir),
        "depassements": [client["noms"] for client in clients if client["prevu"] and client["engage"] > client["prevu"]],
        "par_type": dict(Counter(client["type"] for client in clients).most_common()),
        "par_etat": dict(Counter(client["etat"] for client in clients))
    }
