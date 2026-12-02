import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


PARIS = (48.8566, 2.3522)

FUSEAU = ZoneInfo("Europe/Paris")

HAUTEUR_LEVER = -0.833

HAUTEUR_HEURE_DOREE = 6.0

HAUTEUR_NUIT = -6.0


@dataclass(frozen=True)
class HeuresDuSoleil:
    lever: datetime
    doree: datetime
    coucher: datetime
    nuit: datetime


def angle_du_jour(jour: date) -> float:
    return 2 * math.pi / 365 * (jour.timetuple().tm_yday - 1)


def equation_du_temps(angle: float) -> float:
    return 229.18 * (
        0.000075 + 0.001868 * math.cos(angle) - 0.032077 * math.sin(angle)
        - 0.014615 * math.cos(2 * angle) - 0.040849 * math.sin(2 * angle)
    )


def declinaison(angle: float) -> float:
    return (
        0.006918 - 0.399912 * math.cos(angle) + 0.070257 * math.sin(angle) - 0.006758 * math.cos(2 * angle)
        + 0.000907 * math.sin(2 * angle) - 0.002697 * math.cos(3 * angle) + 0.00148 * math.sin(3 * angle)
    )


def moment_du_soleil(jour: date, hauteur: float, matin: bool, latitude: float, longitude: float) -> datetime:
    angle = angle_du_jour(jour)
    phi, delta = math.radians(latitude), declinaison(angle)
    cosinus = (math.sin(math.radians(hauteur)) - math.sin(phi) * math.sin(delta)) / (math.cos(phi) * math.cos(delta))
    demi_arc = math.degrees(math.acos(max(-1.0, min(1.0, cosinus))))
    minutes_utc = 720 - 4 * (longitude + (demi_arc if matin else -demi_arc)) - equation_du_temps(angle)
    minuit_utc = datetime(jour.year, jour.month, jour.day, tzinfo=ZoneInfo("UTC"))

    return (minuit_utc + timedelta(minutes=round(minutes_utc))).astimezone(FUSEAU).replace(tzinfo=None)


def heures_du_soleil(jour: date, latitude: float = PARIS[0], longitude: float = PARIS[1]) -> HeuresDuSoleil:
    return HeuresDuSoleil(
        lever=moment_du_soleil(jour, HAUTEUR_LEVER, True, latitude, longitude),
        doree=moment_du_soleil(jour, HAUTEUR_HEURE_DOREE, False, latitude, longitude),
        coucher=moment_du_soleil(jour, HAUTEUR_LEVER, False, latitude, longitude),
        nuit=moment_du_soleil(jour, HAUTEUR_NUIT, False, latitude, longitude)
    )
