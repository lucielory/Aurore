from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from config.evenements import CHAMPS_ESSENTIELS
from donnees.dossiers import NOM_FICHE, NOM_SELECTION, RACINE, emplacement, emplacement_agenda, emplacement_annuaire, libelle_dossier, lister
from donnees.fiche_evenement import FicheEvenement, renseigne
from metier.agenda import Agenda, bornes, conflits, type_rdv
from metier.budget import POSTE_ORGANISATION, Budget
from metier.messages import MODIFIABLES, Messagerie, detecter_messages
from metier.prestataires import Annuaire, Carnet, reservations_en_double


if TYPE_CHECKING:
    from metier.prestataires import Carnet


JOURS_SURVEILLANCE = 45

JOURS_PAIEMENT = 7

JOURS_CONFIRMATION = 7


def champs_a_definir(fiche: dict) -> list[str]:
    return [libelle.lower() for cle, libelle in CHAMPS_ESSENTIELS.items() if not renseigne(fiche.get(cle))]


def jours_avant(fiche: dict, aujourd_hui: date) -> int | None:
    try:
        return (date.fromisoformat(fiche["date"]) - aujourd_hui).days
    except (TypeError, ValueError, KeyError):
        return None


def a_surveiller(fiche: dict, aujourd_hui: date) -> bool:
    jours = jours_avant(fiche, aujourd_hui)
    return jours is not None and 0 <= jours <= JOURS_SURVEILLANCE


def sens_facture(facture: dict) -> str:
    return "client" if facture["poste"] == POSTE_ORGANISATION else "prestataire"


def confirmations_attendues(rdvs: list[dict], maintenant: datetime) -> list[dict]:
    limite = maintenant + timedelta(days=JOURS_CONFIRMATION)
    return [
        rdv for rdv in rdvs
        if rdv["avec"] and not rdv.get("confirme") and maintenant <= bornes(rdv)[0] <= limite
    ]


def avec_dossier(rdv: dict, libelles: dict) -> dict:
    return {**rdv, "type": type_rdv(rdv), "dossier": libelles.get(rdv.get("dossier_id"), "Sans dossier")}


def reservations(carnet: "Carnet", fiche: dict, origine: dict) -> list[dict]:
    return [
        {"prestataire_id": prestataire["id"], "nom": prestataire["nom"], "date": fiche.get("date"), **origine}
        for prestataire in carnet.prestataires if prestataire["statut"] == "Réservé"
    ]


def doubles_reservations(racine: Path = RACINE) -> list[dict]:
    annuaire = Annuaire(emplacement_annuaire(racine))
    toutes = []

    for dossier in lister(racine):
        carnet = Carnet(annuaire, emplacement(dossier["id"], NOM_SELECTION, racine))
        toutes += reservations(carnet, dossier, {"dossier_id": dossier["id"], "dossier": libelle_dossier(dossier)})

    return reservations_en_double(toutes)


def clients_par_prestataire(racine: Path = RACINE) -> dict[str, list[dict]]:
    """Pour chaque prestataire du carnet commun, les dossiers qui l'ont choisi, avec leur statut."""
    annuaire = Annuaire(emplacement_annuaire(racine))
    par_prestataire: dict[str, list[dict]] = {}

    for dossier in lister(racine):
        carnet = Carnet(annuaire, emplacement(dossier["id"], NOM_SELECTION, racine))

        for prestataire in carnet.prestataires:
            par_prestataire.setdefault(prestataire["id"], []).append(
                {"dossier_id": dossier["id"], "dossier": libelle_dossier(dossier), "statut": prestataire["statut"]}
            )

    return par_prestataire


def synthese(racine: Path = RACINE, maintenant: datetime | None = None) -> dict:
    maintenant = maintenant or datetime.now()
    aujourd_hui = maintenant.date()
    agenda = Agenda(emplacement_agenda(racine))
    annuaire = Annuaire(emplacement_annuaire(racine))
    libelles = {}
    toutes_reservations = []
    resultat: dict[str, list] = {"rdvs_du_jour": [], "a_faire": [], "paiements": [], "a_surveiller": [], "conflits": [], "doubles_reservations": []}

    for dossier in lister(racine):
        dossier_id = dossier["id"]
        fiche = FicheEvenement(emplacement(dossier_id, NOM_FICHE, racine)).donnees
        libelles[dossier_id] = libelle_dossier(fiche)
        agenda.pour_dossier(dossier_id)
        budget = Budget(emplacement(dossier_id, "budget_data", racine))
        messagerie = Messagerie(emplacement(dossier_id, "messages_data", racine))
        carnet = Carnet(annuaire, emplacement(dossier_id, NOM_SELECTION, racine))
        suggestions = messagerie.a_preparer(detecter_messages(fiche, carnet, agenda, budget))
        origine = {"dossier_id": dossier_id, "dossier": libelles[dossier_id]}
        toutes_reservations += reservations(carnet, fiche, origine)

        resultat["a_faire"].append({
            **origine,
            "a_valider": len(messagerie.par_statut(*MODIFIABLES)),
            "a_envoyer": len(messagerie.par_statut("validé")),
            "relances": sum(suggestion["type"] == "relance" for suggestion in suggestions),
            "a_preparer": sum(suggestion["type"] != "relance" for suggestion in suggestions),
            "confirmations": confirmations_attendues(agenda.rdvs, maintenant),
            "a_definir": champs_a_definir(fiche) if a_surveiller(fiche, aujourd_hui) else []
        })

        resultat["paiements"] += [
            {**facture, **origine, "sens": sens_facture(facture)}
            for facture in budget.factures_a_payer()
            if facture["jours_restants"] <= JOURS_PAIEMENT
        ]

        if a_surveiller(fiche, aujourd_hui):
            resultat["a_surveiller"].append({
                **origine, "jours": jours_avant(fiche, aujourd_hui), "manquants": champs_a_definir(fiche)
            })

    resultat["a_faire"] = [
        element for element in resultat["a_faire"]
        if any(element[cle] for cle in ("a_valider", "a_envoyer", "relances", "a_preparer", "confirmations", "a_definir"))
    ]
    resultat["doubles_reservations"] = reservations_en_double(toutes_reservations)
    resultat["a_surveiller"].sort(key=lambda element: element["jours"])

    resultat["rdvs_du_jour"] = [
        avec_dossier(rdv, libelles) for rdv in sorted(agenda.tous, key=lambda rdv: rdv["date_heure"])
        if bornes(rdv)[0].date() == aujourd_hui
    ]
    resultat["conflits"] = [
        (avec_dossier(premier, libelles), avec_dossier(second, libelles))
        for premier, second in conflits(agenda.tous)
        if bornes(second)[1] >= maintenant
    ]

    return resultat
