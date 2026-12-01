import json
from datetime import date
from pathlib import Path

from donnees.dossiers import RACINE, dossier_racine, emplacement_agenda
from donnees.stockage import charger_donnees, charger_dossier


CHAMPS_SANTE = ["allergies_interdits"]

CHAMPS_CONSENTEMENT = ["consentement_sante", "droit_image"]

# Prestataires qui préparent ce que mangent les invités. Les goodies non alimentaires n'en font pas partie :
# un chocolatier se range dans « Pâtisserie / Chocolaterie ».
CATEGORIES_DONNEES_SANTE = ["Traiteur", "Pâtisserie / Chocolaterie"]

# Un accord donné avant l'arrivée du pâtissier ne valait que pour le traiteur
DESTINATAIRES_ANCIEN_CONSENTEMENT = ["Traiteur"]

PERIMETRES_IMAGE = ["Aucun", "Portfolio", "Réseaux sociaux et portfolio"]

USAGES_PHOTO = {"Portfolio": "Portfolio", "Réseaux sociaux": "Réseaux sociaux et portfolio"}

TEXTE_CONSENTEMENT_SANTE = (
    "Le client accepte que ces informations (allergies, régimes, interdits alimentaires) soient conservées "
    "et partagées avec les prestataires concernés, c'est-à-dire le traiteur et le pâtissier ou chocolatier uniquement."
)


def consentement(accorde: bool) -> dict:
    return {"accorde": accorde, "date": date.today().isoformat(), "destinataires": list(CATEGORIES_DONNEES_SANTE)}


def sante_partageable(donnees: dict) -> bool:
    return bool((donnees.get("consentement_sante") or {}).get("accorde"))


def destinataires_sante(donnees: dict) -> list[str]:
    accord = donnees.get("consentement_sante") or {}
    return accord.get("destinataires", DESTINATAIRES_ANCIEN_CONSENTEMENT) if accord.get("accorde") else []


def consentement_a_renouveler(donnees: dict) -> bool:
    return sante_partageable(donnees) and set(destinataires_sante(donnees)) != set(CATEGORIES_DONNEES_SANTE)


def recoit_donnees_sante(prestataire: dict | None) -> bool:
    return prestataire is not None and prestataire["categorie"] in CATEGORIES_DONNEES_SANTE


def peut_recevoir_sante(donnees: dict, prestataire: dict | None) -> bool:
    return prestataire is not None and recoit_donnees_sante(prestataire) and prestataire["categorie"] in destinataires_sante(donnees)


def sans_sante(donnees: dict) -> dict:
    return {cle: valeur for cle, valeur in donnees.items() if cle not in CHAMPS_SANTE}


def recap_sans_sante(recap: dict) -> dict:
    return {cle: valeur for cle, valeur in recap.items() if cle not in ("regimes", "allergies")}


def recap_anonyme(recap: dict) -> dict:
    return {**recap, "allergies": sorted(set(recap.get("allergies", {}).values()))}


def couvre(perimetre: str, usage: str) -> bool:
    return PERIMETRES_IMAGE.index(perimetre) >= PERIMETRES_IMAGE.index(USAGES_PHOTO[usage])


def consentements_manquants(droit_image: list[dict], usage: str) -> list[str]:
    if not droit_image:
        return ["aucun consentement enregistré"]

    return [element["personne"] for element in droit_image if not couvre(element["perimetre"], usage)]


def exporter(dossier_id: str, racine: Path = RACINE) -> str:
    dossier = dossier_racine(racine) / dossier_id
    contenu = charger_dossier(racine, dossier_id)
    contenu["rendez_vous"] = [rdv for rdv in charger_donnees(emplacement_agenda(racine), []) if rdv.get("dossier_id") == dossier_id]
    contenu["photos"] = sorted(photo.name for photo in (dossier / "galerie").glob("*")) if (dossier / "galerie").exists() else []

    return json.dumps({"dossier": dossier_id, "export": date.today().isoformat(), **contenu}, ensure_ascii=False, indent=2)
