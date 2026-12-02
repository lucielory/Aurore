import re
import unicodedata
from collections import Counter
from itertools import pairwise
from statistics import median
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

# Redressement en grille (en part de la salle) : deux tables plus proches
# que ça sont dans la même rangée ou la même colonne. Les écarts de colonne
# sont plus larges, car la perspective fait pencher les rangées qui fuient.
ECART_RANGEE = 0.07
ECART_COLONNE = 0.08
TABLES_MINIMUM_GRILLE = 4
REMPLISSAGE_GRILLE = 0.6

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
            "alignable": self.tables_alignees() != self.points_tables(),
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

    @staticmethod
    def groupes(valeurs: list[float], ecart: float) -> list[list[int]]:
        """Les indices des valeurs proches, groupe par groupe, dans l'ordre."""
        ordre = sorted(range(len(valeurs)), key=valeurs.__getitem__)
        groupes = [[ordre[0]]]

        for avant, apres in pairwise(ordre):
            if valeurs[apres] - valeurs[avant] > ecart:
                groupes.append([])

            groupes[-1].append(apres)

        return groupes

    @staticmethod
    def aligner(
        points: list[tuple[float, float]]
    ) -> list[tuple[float, float]]:
        """Remet sur une grille des tables lues à peu près en rangées.

        Sur une photo en perspective, une rangée qui s'éloigne semble
        pencher et les rangées du fond semblent serrées. Si les tables
        forment des rangées et des colonnes, chaque colonne reprend sa
        position moyenne et les rangées sont espacées régulièrement.
        Une disposition libre (pas de grille) est laissée telle quelle.
        """
        if len(points) < TABLES_MINIMUM_GRILLE:
            return points

        rangees = PlanDepuisPhoto.groupes(
            [y for _, y in points], ECART_RANGEE
        )
        colonnes = PlanDepuisPhoto.groupes(
            [x for x, _ in points], ECART_COLONNE
        )
        cases = {
            (rang, colonne)
            for rang, groupe in enumerate(rangees) for colonne, autre in
            enumerate(colonnes) for index in groupe if index in autre
        }
        grille = len(rangees) * len(colonnes)

        if (
            len(rangees) < 2 or len(colonnes) < 2 or len(cases) < len(points)
            or len(points) < REMPLISSAGE_GRILLE * grille
        ):
            return points

        x_colonnes = [
            sum(points[index][0] for index in groupe) / len(groupe)
            for groupe in colonnes
        ]
        y_rangees = [
            sum(points[index][1] for index in groupe) / len(groupe)
            for groupe in rangees
        ]
        pas = (y_rangees[-1] - y_rangees[0]) / (len(rangees) - 1)
        alignes = list(points)

        for rang, groupe in enumerate(rangees):
            for index in groupe:
                colonne = next(
                    numero for numero, autre in enumerate(colonnes)
                    if index in autre
                )
                alignes[index] = (
                    round(x_colonnes[colonne], 3),
                    round(y_rangees[0] + rang * pas, 3)
                )

        return alignes

    def points_tables(self) -> list[tuple[float, float]]:
        return [
            position for table in self.tables_lues()
            if (position := self.position_lue(table)) is not None
        ]

    def tables_alignees(self) -> list[tuple[float, float]]:
        return self.aligner(self.points_tables())

    def positions(
        self, largeur: float, profondeur: float, noms: set[str],
        aligner: bool = False
    ) -> dict[str, list[float]]:
        """Les fractions de la photo, en unités du plan de salle."""
        positions = {}
        redressees = iter(self.tables_alignees()) if aligner else None

        for nom, entree in self.positions_lues():
            position = self.position_lue(entree)

            # Les tables ordinaires situées, dans le même ordre que points_tables
            if redressees and position and nom.startswith("Table ") and nom != TABLE_HONNEUR:
                position = next(redressees)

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
            "positions": self.positions(
                largeur, profondeur, noms, bool(reglages.get("aligner"))
            ) if garder_positions else {},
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


class ConsensusLectures:
    """Plusieurs lectures de la même image, réduites à une seule.

    Le modèle vision ne répond pas toujours pareil : une table de plus,
    un DJ inventé, l'entrée sur le mauvais mur. On garde ce sur quoi la
    majorité des lectures s'accorde, et on mesure leur accord.
    """

    def __init__(self, lectures: list[Any]) -> None:
        self.lectures = [
            lecture for lecture in lectures
            if isinstance(lecture, dict) and lecture
        ]

    @staticmethod
    def majoritaire(valeurs: list[Any]) -> Any:
        return Counter(valeurs).most_common(1)[0][0] if valeurs else None

    def nombres(self, cle: str) -> list[float]:
        nombres = []

        for lecture in self.lectures:
            valeur = PlanDepuisPhoto.nombre(lecture.get(cle), 0, 1e6, 0)

            if valeur:
                nombres.append(valeur)

        return nombres

    def nombre_de_tables(self, lecture: dict) -> int:
        return len(PlanDepuisPhoto(lecture).tables_lues())

    def reference(self) -> dict:
        """La lecture qui a le nombre de tables le plus fréquent ; sans
        majorité (8, 10 et 12), celle du milieu plutôt qu'une extrême."""
        nombres = [self.nombre_de_tables(lecture) for lecture in self.lectures]
        nombre = self.majoritaire(nombres)

        if nombres.count(nombre) * 2 <= len(nombres):
            nombre = sorted(nombres)[(len(nombres) - 1) // 2]

        return self.lectures[nombres.index(nombre)]

    def accord(self) -> float:
        """La part des lectures d'accord sur le nombre de tables."""
        if not self.lectures:
            return 0.0

        nombres = [self.nombre_de_tables(lecture) for lecture in self.lectures]

        return nombres.count(self.majoritaire(nombres)) / len(nombres)

    def concordantes(self) -> bool:
        """Deux lectures au moins, d'accord sur les tables et l'entrée :
        inutile d'en demander une de plus."""
        if len(self.lectures) < 2:
            return False

        nombres = [self.nombre_de_tables(lecture) for lecture in self.lectures]
        tolerance = max(1, round(0.1 * median(nombres)))
        murs = {
            PlanDepuisPhoto(lecture).entree()["mur"]
            if PlanDepuisPhoto(lecture).entree()["lue"] else None
            for lecture in self.lectures
        }

        return max(nombres) - min(nombres) <= tolerance and len(murs) == 1

    def entree(self) -> dict | None:
        lues = [
            (PlanDepuisPhoto.mur(lecture["entree"].get("mur")), lecture["entree"])
            for lecture in self.lectures
            if isinstance(lecture.get("entree"), dict)
        ]
        murs = [mur for mur, _ in lues if mur]
        mur = self.majoritaire(murs)

        # Une entrée vue sur un mur différent à chaque lecture n'est pas fiable
        if murs.count(mur) * 2 <= len(self.lectures):
            return None
        positions = [
            position for autre, entree in lues
            if autre == mur
            and (position := PlanDepuisPhoto.fraction(entree.get("position")))
            is not None
        ]

        return {"mur": mur, "position": median(positions) if positions else 0.5}

    def elements(self, reference: dict) -> list[dict]:
        """Les éléments vus par la majorité des lectures."""
        vus: Counter = Counter()
        exemples: dict[str, dict] = {}

        for lecture in self.lectures:
            for nom, entree in PlanDepuisPhoto(lecture).elements_lus():
                vus[nom] += 1
                exemples.setdefault(nom, entree)

        dans_la_reference = dict(PlanDepuisPhoto(reference).elements_lus())

        return [
            {**dans_la_reference.get(nom, exemples[nom]), "nom": nom}
            for nom in ELEMENTS_SALLE
            if vus[nom] * 2 > len(self.lectures)
        ]

    def lecture(self) -> dict:
        if not self.lectures:
            return {}

        reference = self.reference()
        avec_honneur = sum(
            1 for lecture in self.lectures
            if PlanDepuisPhoto(lecture).places_honneur()
        )
        lecture = {
            **reference,
            "type_image": self.majoritaire([
                PlanDepuisPhoto.sans_accents(autre.get("type_image"))
                for autre in self.lectures
            ]),
            "elements": self.elements(reference),
            "entree": self.entree()
        }

        for cle in ("largeur_m", "profondeur_m"):
            if self.nombres(cle):
                lecture[cle] = median(self.nombres(cle))

        if avec_honneur * 2 <= len(self.lectures):
            lecture["table_honneur"] = None

        return lecture
