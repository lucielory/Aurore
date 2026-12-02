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

JOURS_SEMAINE = 7

DEBUT_FRISE = 7

FIN_FRISE = 24

MINUTES_REGROUPEMENT = 60

ETATS_RDV = {"passe": ("passé", "passés"), "en_cours": ("en cours", "en cours"), "a_venir": ("à venir", "à venir")}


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
    resultat["doubles_reservations"] = [
        {**double, "dossier_id": double["dossier_ids"][0]} for double in reservations_en_double(toutes_reservations)
    ]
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


def etat_rdv(rdv: dict, maintenant: datetime) -> str:
    debut, fin = bornes(rdv)

    if fin <= maintenant:
        return "passe"

    return "en_cours" if debut <= maintenant else "a_venir"


def resume_journee(rdvs: list[dict], maintenant: datetime) -> str:
    if not rdvs:
        return ""

    etats = [etat_rdv(rdv, maintenant) for rdv in rdvs]
    nombre = f"{len(rdvs)} rendez-vous"

    if len(set(etats)) == 1:
        singulier, forme_plurielle = ETATS_RDV[etats[0]]
        return f"{nombre}, {singulier}" if len(etats) == 1 else f"{nombre}, tous {forme_plurielle}"

    details = [
        f"{etats.count(etat)} {singulier if etats.count(etat) == 1 else forme_plurielle}"
        for etat, (singulier, forme_plurielle) in ETATS_RDV.items() if etat in etats
    ]
    return f"{nombre} : {', '.join(details)}"


def rdvs_de_la_semaine(rdvs: list[dict], maintenant: datetime) -> list[dict]:
    limite = maintenant + timedelta(days=JOURS_SEMAINE)
    return [rdv for rdv in rdvs if maintenant <= bornes(rdv)[1] and bornes(rdv)[0] <= limite]


def heure_lisible(moment: datetime, courte: bool = False) -> str:
    return f"{moment.hour}\u00a0h" if courte and not moment.minute else f"{moment.hour}\u00a0h\u00a0{moment.minute:02d}"


def en_heures(moment: datetime) -> float:
    return moment.hour + moment.minute / 60


def position(moment: datetime, debut: int) -> float:
    heures = min(max(en_heures(moment), debut), FIN_FRISE)
    return round(100 * (heures - debut) / (FIN_FRISE - debut), 2)


def regrouper(debuts: list[datetime]) -> list[list[datetime]]:
    groupes: list[list[datetime]] = []

    for debut in sorted(debuts):
        if groupes and debut - groupes[-1][0] < timedelta(minutes=MINUTES_REGROUPEMENT):
            groupes[-1].append(debut)
        else:
            groupes.append([debut])

    return groupes


def frise_du_jour(rdvs: list[dict], maintenant: datetime, lever: datetime | None = None, coucher: datetime | None = None) -> dict:
    debuts = [bornes(rdv)[0] for rdv in rdvs]
    debut = min([DEBUT_FRISE, *(moment.hour for moment in debuts)])
    reperes = [
        {"x": position(moment, debut), "texte": f"{libelle} {heure_lisible(moment)}"}
        for libelle, moment in (("lever", lever), ("coucher", coucher)) if moment
    ]
    groupes = [
        {"x": round(sum(position(moment, debut) for moment in groupe) / len(groupe), 2),
         "texte": " · ".join(heure_lisible(moment, courte=True) for moment in groupe)}
        for groupe in regrouper(debuts)
    ]

    return {
        "debut": debut,
        "reperes": reperes,
        "rdvs": [position(moment, debut) for moment in sorted(debuts)],
        "groupes": groupes,
        "maintenant": {"x": position(maintenant, debut), "texte": heure_lisible(maintenant)}
    }
