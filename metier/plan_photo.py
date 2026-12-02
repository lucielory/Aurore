import re
import unicodedata
from collections import Counter
from typing import Any

from metier.jour_j import (
    ELEMENTS_SALLE,
    FORMES_TABLE,
    TABLE_HONNEUR,
    creer_tables,
)
from metier.salle import UNITES_PAR_METRE, entree_valide, tables_necessaires


TYPES_IMAGE = {
    "plan": "un plan",
    "photo": "une photo",
    "croquis": "un croquis"
}

LARGEUR_PAR_DEFAUT_M = 25
PROFONDEUR_PAR_DEFAUT_M = 16
COTE_MINIMAL_M = 6
COTE_MAXIMAL_M = 80
PLACES_PAR_DEFAUT = 8
PLACES_MAXIMALES = 20
PLACES_HONNEUR_MAXIMALES = 30
TABLES_MAXIMALES = 60

# Un dîner assis demande environ 1,3 m² par personne, allées comprises
SURFACE_PAR_PERSONNE_M2 = 1.3

# Le mur de l'entrée lu sur l'image, ramené aux murs d'AURORE
MURS_LUS = {
    "devant": ["bas", "devant", "sud", "avant", "premier plan"],
    "fond": ["haut", "fond", "nord", "arriere"],
    "gauche": ["gauche", "ouest"],
    "droite": ["droite", "est"]
}

MOTIF_COULEUR = re.compile(r"#[0-9A-Fa-f]{6}")

MOTS_PAR_ELEMENT = {
    "Piste de danse": ["piste", "danse", "dancefloor"],
    "Buffet": ["buffet"],
    "DJ": ["dj", "platine", "sono", "musique"],
    "Bar": ["bar", "comptoir"],
    "Photobooth": ["photobooth", "photo booth", "borne photo"],
    "Arche": ["arche"],
    "Gâteau": ["gateau", "piece montee", "wedding cake"]
}


class PlanDepuisPhoto:
    """Ce que l'IA a lu sur la photo d'une salle, vérifié et borné.

    L'IA décrit la salle vue de dessus en JSON : dimensions en mètres,
    tables et éléments avec leur position en fraction de la salle
    (x du mur de gauche au mur de droite, y du mur du haut au mur du
    bas), mur de l'entrée et couleurs. Rien n'est utilisé sans passer
    par ici : une valeur absurde est ramenée dans les limites.
    """

    def __init__(self, lecture: Any, nombre_invites: int = 0) -> None:
        self.lecture = lecture if isinstance(lecture, dict) else {}
        self.nombre_invites = max(0, int(nombre_invites or 0))

    @staticmethod
    def sans_accents(texte: Any) -> str:
        decompose = unicodedata.normalize("NFKD", str(texte or ""))

        return "".join(
            lettre for lettre in decompose
            if not unicodedata.combining(lettre)
        ).lower().strip()

    @staticmethod
    def nombre(
        valeur: Any, minimum: float, maximum: float, defaut: float
    ) -> float:
        try:
            nombre = float(valeur)
        except (TypeError, ValueError):
            return defaut

        if nombre != nombre or nombre <= 0:
            return defaut

        return min(max(nombre, minimum), maximum)

    @staticmethod
    def fraction(valeur: Any) -> float | None:
        try:
            nombre = float(valeur)
        except (TypeError, ValueError):
            return None

        return min(max(nombre, 0.0), 1.0) if nombre == nombre else None

    @staticmethod
    def forme(valeur: Any) -> str:
        texte = PlanDepuisPhoto.sans_accents(valeur)

        if texte.startswith(("rect", "carr", "long", "impe")):
            return "Rectangulaire"

        return "Ronde" if texte.startswith(("rond", "circ", "oval")) else ""

    @staticmethod
    def element(valeur: Any) -> str | None:
        texte = PlanDepuisPhoto.sans_accents(valeur)

        for nom, mots in MOTS_PAR_ELEMENT.items():
            if texte == PlanDepuisPhoto.sans_accents(nom) or any(
                mot in texte for mot in mots
            ):
                return nom

        return None

    @staticmethod
    def mur(valeur: Any) -> str | None:
        texte = PlanDepuisPhoto.sans_accents(valeur)

        # Des mots entiers : « plafond » ne doit pas devenir le fond
        for mur, mots in MURS_LUS.items():
            if any(re.search(rf"\b{mot}\b", texte) for mot in mots):
                return mur

        return None

    def entree(self) -> dict:
        """Le mur de l'entrée et sa place le long de ce mur."""
        lue = self.lecture.get("entree")

        if not isinstance(lue, dict) or self.mur(lue.get("mur")) is None:
            return entree_valide(None) | {"lue": False}

        position = self.fraction(lue.get("position"))
        entree = entree_valide({
            "mur": self.mur(lue.get("mur")),
            "position": 0.5 if position is None else position
        })

        return entree | {"lue": True}

    def couleurs(self) -> dict[str, str]:
        """Nappes et détails vus sur une photo en couleur (pas un plan)."""
        lues = self.lecture.get("couleurs")

        if not isinstance(lues, dict):
            return {}

        return {
            cle: lues[cle].upper()
            for cle in ("nappe", "accent")
            if isinstance(lues.get(cle), str)
            and MOTIF_COULEUR.fullmatch(lues[cle])
        }

    def liste(self, cle: str) -> list[dict]:
        valeur = self.lecture.get(cle)

        if not isinstance(valeur, list):
            return []

        return [entree for entree in valeur if isinstance(entree, dict)]

    def tables_lues(self) -> list[dict]:
        return self.liste("tables")[:TABLES_MAXIMALES]

    def honneur_lu(self) -> dict:
        honneur = self.lecture.get("table_honneur")

        return honneur if isinstance(honneur, dict) else {}

    def forme_majoritaire(self) -> str:
        formes = Counter(
            self.forme(table.get("forme")) for table in self.tables_lues()
        )
        formes.pop("", None)

        if not formes:
            return FORMES_TABLE[0]

        return formes.most_common(1)[0][0]

    def places_majoritaires(self) -> int:
        places = Counter(
            int(self.nombre(table.get("places"), 2, PLACES_MAXIMALES, 0))
            for table in self.tables_lues()
        )
        places.pop(0, None)

        if not places:
            return PLACES_PAR_DEFAUT

        return places.most_common(1)[0][0]

    def places_honneur(self) -> int:
        places = self.honneur_lu().get("places")

        return int(self.nombre(places, 2, PLACES_HONNEUR_MAXIMALES, 0))

    def elements_lus(self) -> list[tuple[str, dict]]:
        """Les éléments reconnus, une seule fois chacun."""
        trouves: dict[str, dict] = {}

        for entree in self.liste("elements"):
            nom = self.element(entree.get("nom"))

            if nom and nom not in trouves:
                trouves[nom] = entree

        return [(nom, trouves[nom]) for nom in ELEMENTS_SALLE if nom in trouves]

    def nombre_tables(self, places: int, places_honneur: int) -> int:
        lues = len(self.tables_lues())

        if lues:
            return lues

        # Salle vide sur la photo : autant de tables que d'invités prévus
        return min(TABLES_MAXIMALES, tables_necessaires(
            self.nombre_invites, places, places_honneur
        ))

    def proposition(self) -> dict:
        """Les réglages que l'organisateur relit avant de valider."""
        places = self.places_majoritaires()
        places_honneur = self.places_honneur()
        type_image = self.sans_accents(self.lecture.get("type_image"))

        return {
            "type_image": type_image if type_image in TYPES_IMAGE else "photo",
            "largeur_m": round(self.nombre(
                self.lecture.get("largeur_m"), COTE_MINIMAL_M,
                COTE_MAXIMAL_M, LARGEUR_PAR_DEFAUT_M
            ), 1),
            "profondeur_m": round(self.nombre(
                self.lecture.get("profondeur_m"), COTE_MINIMAL_M,
                COTE_MAXIMAL_M, PROFONDEUR_PAR_DEFAUT_M
            ), 1),
            "nombre_tables": self.nombre_tables(places, places_honneur),
            "forme": self.forme_majoritaire(),
            "places": places,
            "places_honneur": places_honneur,
            "elements": [nom for nom, _ in self.elements_lus()],
            "tables_situees": sum(
                1 for table in self.tables_lues() if self.position_lue(table)
            ),
            "entree": self.entree(),
            "couleurs": self.couleurs()
            if type_image == "photo" else {},
            "remarques": str(self.lecture.get("remarques") or "").strip()
        }

    def position_lue(self, entree: dict) -> tuple[float, float] | None:
        x, y = self.fraction(entree.get("x")), self.fraction(entree.get("y"))

        return None if x is None or y is None else (x, y)

    def positions_lues(self) -> list[tuple[str, dict]]:
        """Nom dans AURORE et entrée lue, dans l'ordre de la photo."""
        noms = []

        if self.honneur_lu():
            noms.append((TABLE_HONNEUR, self.honneur_lu()))

        noms += [
            (f"Table {numero}", table)
            for numero, table in enumerate(self.tables_lues(), start=1)
        ]

        return noms + self.elements_lus()

    def positions(
        self, largeur: float, profondeur: float, noms: set[str]
    ) -> dict[str, list[float]]:
        """Les fractions de la photo, en unités du plan de salle."""
        positions = {}

        for nom, entree in self.positions_lues():
            position = self.position_lue(entree)

            if nom in noms and position is not None:
                positions[nom] = [
                    round(position[0] * largeur, 1),
                    round(position[1] * profondeur, 1)
                ]

        return positions

    def salle(self, reglages: dict, garder_positions: bool = True) -> dict:
        """La salle à enregistrer, d'après les réglages relus."""
        largeur = round(float(reglages["largeur_m"]) * UNITES_PAR_METRE, 1)
        profondeur = round(
            float(reglages["profondeur_m"]) * UNITES_PAR_METRE, 1
        )
        tables = creer_tables(
            int(reglages["nombre_tables"]), int(reglages["places"]),
            reglages["forme"], int(reglages["places_honneur"])
        )
        elements = [
            nom for nom in reglages["elements"] if nom in ELEMENTS_SALLE
        ]
        noms = {table["nom"] for table in tables} | set(elements)

        return {
            "tables": tables,
            "elements": elements,
            "positions": self.positions(largeur, profondeur, noms)
            if garder_positions else {},
            "dimensions": {"largeur": largeur, "profondeur": profondeur},
            "entree": entree_valide(reglages.get("entree")),
            "couleurs": {
                cle: valeur
                for cle, valeur in (reglages.get("couleurs") or {}).items()
                if cle in ("nappe", "accent")
                and MOTIF_COULEUR.fullmatch(str(valeur))
            }
        }

    @staticmethod
    def surface_suffisante(reglages: dict) -> bool:
        personnes = (
            int(reglages["nombre_tables"]) * int(reglages["places"])
            + int(reglages["places_honneur"])
        )
        surface = float(reglages["largeur_m"]) * float(reglages["profondeur_m"])

        return surface >= personnes * SURFACE_PAR_PERSONNE_M2
