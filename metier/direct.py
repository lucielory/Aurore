from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from metier.jour_j import DEBUT_DE_JOURNEE
from metier.soleil import HeuresDuSoleil


MOTS_DEHORS = ["dehors", "extérieur", "exterieur", "jardin", "terrasse", "parc", "plage", "cour"]

POINTS_DU_RAIL = 7

DEBUT_DE_SOIREE = time(19, 0)


@dataclass(frozen=True)
class Etape:
    moment: str
    lieu: str
    intervenants: str
    details: str
    debut: datetime | None
    fin: datetime | None
    etat: str = "a_venir"
    lumiere: str = ""


@dataclass(frozen=True)
class Point:
    libelle: str
    quand: datetime
    genre: str
    detail: str = ""


def debut_etape(jour: date, heure: str) -> datetime | None:
    if not heure:
        return None

    debut = datetime.combine(jour, time.fromisoformat(heure))

    return debut + timedelta(days=1) if heure < DEBUT_DE_JOURNEE else debut


def dehors(lieu: str) -> bool:
    texte = lieu.lower()
    return any(mot in texte for mot in MOTS_DEHORS)


def chevauchement(debut: datetime, fin: datetime, de: datetime, a: datetime) -> timedelta:
    return max(timedelta(0), min(fin, a) - max(debut, de))


def lumiere(debut: datetime | None, fin: datetime | None, lieu: str, soleil: HeuresDuSoleil | None) -> str:
    if not debut or not soleil:
        return ""

    if fin and chevauchement(debut, fin, soleil.doree, soleil.coucher) * 2 >= fin - debut or not fin and soleil.doree <= debut < soleil.coucher:
        return "doree"

    if debut <= soleil.coucher < (fin or debut):
        return "coucher"

    if soleil.coucher <= debut < soleil.nuit:
        return "crepuscule"

    return "nuit_dehors" if debut >= soleil.nuit and dehors(lieu) else ""


def etat(debut: datetime | None, fin: datetime | None, maintenant: datetime | None) -> str:
    if not maintenant or not debut or maintenant < debut:
        return "a_venir"

    return "faite" if fin and maintenant >= fin else "en_cours"


def etapes_du_jour(deroule: list[dict], jour: date, maintenant: datetime | None = None, soleil: HeuresDuSoleil | None = None) -> list[Etape]:
    debuts = [debut_etape(jour, ligne["heure"]) for ligne in deroule]
    suivants = [next((suivant for suivant in debuts[index + 1:] if suivant), None) for index in range(len(debuts))]

    return [
        Etape(
            ligne["moment"], ligne["lieu"], ligne["intervenants"], ligne["details"], debut, fin,
            etat(debut, fin, maintenant), lumiere(debut, fin, ligne["lieu"], soleil)
        )
        for ligne, debut, fin in zip(deroule, debuts, suivants, strict=True)
    ]


def en_cours(etapes: list[Etape]) -> Etape | None:
    return next((etape for etape in etapes if etape.etat == "en_cours"), None)


def suivante(etapes: list[Etape]) -> Etape | None:
    return next((etape for etape in etapes if etape.etat == "a_venir" and etape.debut), None)


def minutes_restantes(etape: Etape, maintenant: datetime) -> int | None:
    if not etape.fin:
        return None

    return max(0, round((etape.fin - maintenant).total_seconds() / 60))


def avancement(etape: Etape, maintenant: datetime) -> float:
    if not etape.debut or not etape.fin or etape.fin <= etape.debut:
        return 0.0

    return min(1.0, max(0.0, (maintenant - etape.debut) / (etape.fin - etape.debut)))


def du_soir(etapes: list[Etape], jour: date, soleil: HeuresDuSoleil | None) -> list[Etape]:
    limite = soleil.coucher if soleil else datetime.combine(jour, DEBUT_DE_SOIREE)
    return [etape for etape in etapes if etape.debut and etape.debut >= limite]


def reperes(etapes: list[Etape], soleil: HeuresDuSoleil | None) -> list[Point]:
    debuts = [etape.debut for etape in etapes if etape.debut]

    if not soleil or not debuts:
        return []

    candidats = [Point("Coucher du soleil, début du crépuscule", soleil.coucher, "coucher"), Point("Fin du crépuscule, nuit", soleil.nuit, "nuit")]

    return [point for point in candidats if min(debuts) <= point.quand <= max(debuts)]


def points_du_soleil(soleil: HeuresDuSoleil) -> list[Point]:
    return [
        Point("Lever", soleil.lever, "lever", "Lever du soleil"),
        Point("Heure dorée", soleil.doree, "doree", "Début de l'heure dorée"),
        Point("Coucher", soleil.coucher, "coucher", "Coucher du soleil"),
        Point("Nuit", soleil.nuit, "nuit", "Fin du crépuscule, nuit")
    ]


def ecart(etape: Etape, quand: datetime) -> timedelta:
    return abs(etape.debut - quand) if etape.debut else timedelta.max


def rail(etapes: list[Etape], soleil: HeuresDuSoleil, maintenant: datetime | None = None) -> list[Point]:
    points = points_du_soleil(soleil)
    courante = en_cours(etapes)

    if maintenant:
        points.append(Point("Maintenant", maintenant, "maintenant", courante.moment if courante else ""))

    datees = [etape for etape in etapes if etape.debut and etape is not courante]
    prioritaires = [etape for etape in [suivante(etapes)] if etape and maintenant]
    autres = sorted((etape for etape in datees if etape not in prioritaires), key=lambda etape: ecart(etape, soleil.coucher))

    for etape in (prioritaires + autres)[:max(0, POINTS_DU_RAIL - len(points))]:
        if etape.debut:
            points.append(Point(etape.moment, etape.debut, "faite" if etape.etat == "faite" else "etape", etape.moment))

    return sorted(points, key=lambda point: point.quand)
