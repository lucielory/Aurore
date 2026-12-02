import re
import unicodedata
from collections import Counter
from itertools import pairwise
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
        """Les tables situées : la liste détaillée (tables), ou les centres
        [x, y] de la réponse compacte, avec la forme commune."""
        if self.liste("tables"):
            return self.liste("tables")[:TABLES_MAXIMALES]

        centres = self.lecture.get("positions_tables")

        if not isinstance(centres, list):
            return []

        return [
            {**self.table_type(), "x": centre[0], "y": centre[1]}
            for centre in centres[:TABLES_MAXIMALES]
            if isinstance(centre, list | tuple) and len(centre) == 2
        ]

    def table_type(self) -> dict:
        """La forme et les places communes de la réponse compacte."""
        return {
            "forme": self.lecture.get("forme_tables"),
            "places": self.lecture.get("places_par_table")
        }

    def honneur_lu(self) -> dict:
        honneur = self.lecture.get("table_honneur")

        return honneur if isinstance(honneur, dict) else {}

    def forme_majoritaire(self) -> str:
        formes = Counter(
            self.forme(table.get("forme"))
            for table in self.tables_lues() or [self.table_type()]
        )
        formes.pop("", None)

        if not formes:
            return FORMES_TABLE[0]

        return formes.most_common(1)[0][0]

    def places_majoritaires(self) -> int:
        places = Counter(
            int(self.nombre(table.get("places"), 2, PLACES_MAXIMALES, 0))
            for table in self.tables_lues() or [self.table_type()]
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

    def type_image(self) -> str:
        type_image = self.sans_accents(self.lecture.get("type_image"))

        return type_image if type_image in TYPES_IMAGE else "photo"

    def est_une_photo(self) -> bool:
        """Sur une photo, le modèle vision compte et situe mal les tables :
        on n'en garde que le nombre approximatif, jamais la place."""
        return self.type_image() == "photo"

    def tables_vues(self) -> int:
        estimees = self.nombre(
            self.lecture.get("nombre_tables_estime"), 1, TABLES_MAXIMALES, 0
        )

        return min(TABLES_MAXIMALES, max(len(self.tables_lues()), int(estimees)))

    def tables_pour_les_invites(self, places: int, places_honneur: int) -> int:
        if not self.nombre_invites:
            return 0

        return min(TABLES_MAXIMALES, tables_necessaires(
            self.nombre_invites, places, places_honneur
        ))

    def nombre_tables(self, places: int, places_honneur: int) -> int:
        vues = self.tables_vues()
        necessaires = self.tables_pour_les_invites(places, places_honneur)

        # Une photo montre rarement toutes les tables : au moins assez pour les invités
        if self.est_une_photo():
            return max(vues, necessaires, 1)

        # Salle vide sur le plan : autant de tables que d'invités prévus
        return vues or max(necessaires, 1)

    def proposition(self) -> dict:
        """Les réglages que l'organisateur relit avant de valider."""
        places = self.places_majoritaires()
        places_honneur = self.places_honneur()
        photo = self.est_une_photo()

        return {
            "type_image": self.type_image(),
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
            "tables_vues": self.tables_vues(),
            "tables_pour_les_invites": self.tables_pour_les_invites(
                places, places_honneur
            ),
            "tables_situees": 0 if photo else len(self.points_tables()),
            "alignable": not photo
            and self.tables_alignees() != self.points_tables(),
            "entree": self.entree(),
            "couleurs": self.couleurs() if photo else {},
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
            ) if garder_positions and not self.est_une_photo() else {},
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

