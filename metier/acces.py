import hashlib
import hmac
import secrets
import time
import uuid
from collections.abc import Callable
from datetime import date, timedelta
from typing import NamedTuple

from config.profils import CLIENTS, ORGANISATEUR
from donnees.stockage import Emplacement, charger_donnees, sauvegarder_donnees


LONGUEUR_MOT_DE_PASSE = 12

PARAMETRES_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 2**26}

DUREE_LIEN = timedelta(days=90)

ECHECS_AUTORISES = 5

DUREE_BLOCAGE = 60

ALPHABET_CODE = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

LONGUEUR_CODE = 10


class Acces(NamedTuple):
    profil: str
    dossier_id: str | None = None

    @property
    def par_lien(self) -> bool:
        return self.profil != ORGANISATEUR


def hacher(mot_de_passe: str, sel: bytes | None = None) -> str:
    sel = sel or secrets.token_bytes(16)
    empreinte = hashlib.scrypt(mot_de_passe.encode(), salt=sel, **PARAMETRES_SCRYPT)

    return f"{sel.hex()}:{empreinte.hex()}"


def verifier(mot_de_passe: str, hache: str) -> bool:
    try:
        sel = bytes.fromhex(hache.split(":")[0])
    except ValueError:
        return False

    return bool(sel) and hmac.compare_digest(hacher(mot_de_passe, sel), hache)


def empreinte_jeton(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


def nouveau_code() -> str:
    lettres = "".join(secrets.choice(ALPHABET_CODE) for _ in range(LONGUEUR_CODE))
    return f"{lettres[:5]}-{lettres[5:]}"


def normaliser_code(code: str) -> str:
    return "".join(caractere for caractere in code.upper() if caractere.isalnum())


class Tentatives:
    def __init__(self, horloge: Callable[[], float] = time.monotonic) -> None:
        self.horloge = horloge
        self.echecs = 0
        self.bloque_jusqu_a = 0.0

    def secondes_restantes(self) -> int:
        return max(0, round(self.bloque_jusqu_a - self.horloge()))

    def echec(self) -> None:
        self.echecs += 1

        if self.echecs >= ECHECS_AUTORISES:
            self.echecs = 0
            self.bloque_jusqu_a = self.horloge() + DUREE_BLOCAGE

    def reussite(self) -> None:
        self.echecs = 0


class LiensAcces:
    def __init__(self, emplacement: Emplacement) -> None:
        self.emplacement = emplacement
        self.liens: list[dict] = []
        self.charger()

    def charger(self) -> None:
        self.liens = [lien for lien in charger_donnees(self.emplacement, []) if lien["profil"] == CLIENTS]

    def sauvegarder(self) -> None:
        sauvegarder_donnees(self.emplacement, self.liens)

    def creer(self, dossier_id: str, aujourd_hui: date | None = None) -> tuple[str, str]:
        """Un accès client : un lien à ouvrir et un code à taper, qui ouvrent le même dossier."""
        jeton, code = secrets.token_urlsafe(32), nouveau_code()
        self.liens.append({
            "id": uuid.uuid4().hex[:8], "empreinte": empreinte_jeton(jeton), "empreinte_code": empreinte_jeton(normaliser_code(code)),
            "profil": CLIENTS, "dossier_id": dossier_id, "expire_le": ((aujourd_hui or date.today()) + DUREE_LIEN).isoformat()
        })
        self.sauvegarder()

        return jeton, code

    def du_dossier(self, dossier_id: str, aujourd_hui: date | None = None) -> list[dict]:
        jour = (aujourd_hui or date.today()).isoformat()
        return [lien for lien in self.liens if lien["dossier_id"] == dossier_id and lien["expire_le"] >= jour]

    def trouver(self, champ: str, secret: str, aujourd_hui: date | None = None) -> Acces | None:
        empreinte = empreinte_jeton(secret)
        jour = (aujourd_hui or date.today()).isoformat()

        for lien in self.liens:
            if hmac.compare_digest(lien.get(champ, ""), empreinte) and lien["expire_le"] >= jour:
                return Acces(lien["profil"], lien["dossier_id"])

        return None

    def acces(self, jeton: str, aujourd_hui: date | None = None) -> Acces | None:
        return self.trouver("empreinte", jeton, aujourd_hui)

    def acces_par_code(self, code: str, aujourd_hui: date | None = None) -> Acces | None:
        return self.trouver("empreinte_code", normaliser_code(code), aujourd_hui) if normaliser_code(code) else None

    def revoquer(self, lien_id: str) -> None:
        self.liens = [lien for lien in self.liens if lien["id"] != lien_id]
        self.sauvegarder()
