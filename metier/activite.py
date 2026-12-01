"""Indicateurs business de l'organisatrice : honoraires, charge de travail, partenaires et bilan.

Les honoraires sont ce que le client paie à l'organisatrice (à ne pas confondre avec le budget de l'événement,
qui sert à payer les prestataires). Ils restent internes : jamais montrés au client ni envoyés à l'IA.
"""
from collections import Counter
from datetime import date
from pathlib import Path

from config.evenements import libelle_evenement
from donnees.dossiers import NOM_FICHE, NOM_SELECTION, RACINE, chemin, emplacement, emplacement_annuaire, lister
from donnees.fiche_evenement import FicheEvenement
from metier.accueil import jours_avant
from metier.galerie import Galerie
from metier.prestataires import Annuaire, Carnet


MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]

# Statuts où le prestataire a envoyé un devis : il a été accepté (Réservé) ou non
DEVIS_TRAITES = ("Devis reçu", "Réservé", "Refusé")

NOMBRE_PARTENAIRES = 5


def honoraires(fiche: dict) -> tuple[float, float]:
    """(montant convenu, déjà encaissé) ; l'encaissé ne dépasse jamais le montant."""
    montant = float(fiche.get("honoraires") or 0)
    encaisse = float(fiche.get("honoraires_encaisses") or 0)
    return montant, min(encaisse, montant)


def debut_de_mois(jour: date, decalage: int = 0) -> date:
    index = jour.month - 1 + decalage
    return date(jour.year + index // 12, index % 12 + 1, 1)


def mois_lisible(jour: date) -> str:
    return f"{MOIS[jour.month - 1]} {jour.year}"


def charge_par_mois(dates: list[date], aujourd_hui: date, nombre_mois: int = 12) -> list[dict]:
    """Nombre d'événements pour chacun des prochains mois, mois en cours compris."""
    par_mois = Counter(debut_de_mois(jour) for jour in dates)
    return [
        {"mois": debut_de_mois(aujourd_hui, decalage), "evenements": par_mois[debut_de_mois(aujourd_hui, decalage)]}
        for decalage in range(nombre_mois)
    ]


def partenaires(carnets: list[list[dict]]) -> dict:
    """Les prestataires les plus réservés, tous clients confondus, et le taux de devis acceptés."""
    reservations: Counter = Counter()
    categories = {}
    traites = acceptes = 0

    for prestataires in carnets:
        for prestataire in prestataires:
            if prestataire["statut"] in DEVIS_TRAITES:
                traites += 1

            if prestataire["statut"] == "Réservé":
                acceptes += 1
                reservations[prestataire["nom"]] += 1
                categories[prestataire["nom"]] = prestataire["categorie"]

    return {
        "top": [
            {"nom": nom, "categorie": categories[nom], "reservations": nombre}
            for nom, nombre in reservations.most_common(NOMBRE_PARTENAIRES)
        ],
        "devis_traites": traites,
        "taux_devis_acceptes": round(100 * acceptes / traites) if traites else 0
    }


def activite(racine: Path = RACINE, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    annuaire = Annuaire(emplacement_annuaire(racine))
    clients, carnets, avis = [], [], []

    for dossier in lister(racine):
        fiche = FicheEvenement(emplacement(dossier["id"], NOM_FICHE, racine)).donnees
        montant, encaisse = honoraires(fiche)
        jours = jours_avant(fiche, aujourd_hui)
        clients.append({
            "dossier_id": dossier["id"], "noms": fiche.get("noms") or "Sans nom", "type": libelle_evenement(fiche),
            "date": fiche.get("date"), "jours": jours, "honoraires": montant, "encaisse": encaisse, "reste": montant - encaisse
        })
        carnets.append(Carnet(annuaire, emplacement(dossier["id"], NOM_SELECTION, racine)).prestataires)
        avis += Galerie(emplacement(dossier["id"], "galerie_data", racine), Path(chemin(dossier["id"], "galerie", racine))).avis

    avec_honoraires = [client for client in clients if client["honoraires"]]
    a_venir = [client for client in clients if client["jours"] is not None and client["jours"] >= 0]
    realises = [client for client in clients if client["jours"] is not None and client["jours"] < 0]
    par_annee: Counter = Counter()
    par_type: Counter = Counter()

    for client in avec_honoraires:
        par_annee[client["date"][:4] if client["date"] else "Date à définir"] += client["honoraires"]
        par_type[client["type"]] += client["honoraires"]

    return {
        "honoraires": sum(client["honoraires"] for client in clients),
        "encaisse": sum(client["encaisse"] for client in clients),
        "reste": sum(client["reste"] for client in clients),
        "honoraires_moyens": round(sum(client["honoraires"] for client in avec_honoraires) / len(avec_honoraires)) if avec_honoraires else 0,
        "sans_honoraires": [client["noms"] for client in clients if not client["honoraires"]],
        "par_annee": dict(sorted(par_annee.items())),
        "par_type": dict(par_type.most_common()),
        # Les soldes des événements déjà passés d'abord : ce sont eux qu'il faut relancer
        "a_encaisser": sorted(
            (client for client in clients if client["reste"] > 0),
            key=lambda client: (client["jours"] is None, client["jours"] if client["jours"] is not None else 0)
        ),
        "dans_30_jours": sum(client["jours"] <= 30 for client in a_venir),
        "dans_90_jours": sum(client["jours"] <= 90 for client in a_venir),
        "par_mois": charge_par_mois([date.fromisoformat(client["date"]) for client in a_venir], aujourd_hui),
        **partenaires(carnets),
        "realises": len(realises),
        "avis": len(avis),
        "note_moyenne": round(sum(element["note"] for element in avis) / len(avis), 1) if avis else None
    }
