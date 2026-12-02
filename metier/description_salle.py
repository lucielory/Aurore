from itertools import pairwise

from metier.jour_j import MURS


ARTICLES = {
    "Piste de danse": "La piste de danse",
    "DJ": "Le DJ",
    "Buffet": "Le buffet",
    "Bar": "Le bar",
    "Photobooth": "Le photobooth",
    "Arche": "L'arche",
    "Gâteau": "Le gâteau"
}

# (profondeur, côté) vus par un invité qui entre dans la salle
LIEUX = {
    ("entree", "gauche"): "juste à gauche en entrant",
    ("entree", "centre"): "juste devant l'entrée",
    ("entree", "droite"): "juste à droite en entrant",
    ("milieu", "gauche"): "sur le côté gauche, au milieu de la salle",
    ("milieu", "centre"): "au centre de la salle",
    ("milieu", "droite"): "sur le côté droit, au milieu de la salle",
    ("fond", "gauche"): "au fond à gauche",
    ("fond", "centre"): "au fond, face à l'entrée",
    ("fond", "droite"): "au fond à droite"
}

FORMES = {"Ronde": "rondes", "Rectangulaire": "rectangulaires"}

# Deux tables plus proches que ça (en part de la salle) sont dans la même rangée
ECART_RANGEES = 0.08


class DescriptionSalle:
    """La disposition de la salle racontée depuis l'entrée.

    Chaque objet est situé comme le verrait un invité qui entre :
    près de l'entrée, au milieu ou au fond, et à gauche, au centre
    ou à droite. Le texte se calcule à partir des positions, sans IA :
    il est toujours d'accord avec le plan.
    """

    def __init__(self, disposition: dict) -> None:
        self.disposition = disposition
        self.entree = disposition["entree"]

    def vers_l_entree(self, objet: dict) -> tuple[float, float]:
        """Profondeur (0 à l'entrée, 1 au mur opposé) et côté (0 à gauche,
        1 à droite) de l'objet, pour quelqu'un qui entre dans la salle."""
        x = objet["x"] / self.disposition["largeur"]
        y = objet["y"] / self.disposition["profondeur"]

        return {
            "devant": (1 - y, x),
            "fond": (y, 1 - x),
            "gauche": (x, y),
            "droite": (1 - x, 1 - y)
        }[self.entree["mur"]]

    @staticmethod
    def tiers(valeur: float, noms: tuple[str, str, str]) -> str:
        if valeur < 1 / 3:
            return noms[0]

        return noms[1] if valeur <= 2 / 3 else noms[2]

    def lieu(self, objet: dict) -> str:
        profondeur, cote = self.vers_l_entree(objet)

        return LIEUX[(
            self.tiers(profondeur, ("entree", "milieu", "fond")),
            self.tiers(cote, ("gauche", "centre", "droite"))
        )]

    def phrase_entree(self) -> str:
        return f"L'entrée est {MURS[self.entree['mur']]}."

    def rangees(self, tables: list[dict]) -> list[int]:
        """Combien de tables par rangée, de l'entrée vers le fond."""
        profondeurs = sorted(self.vers_l_entree(table)[0] for table in tables)
        rangees = [1]

        for avant, apres in pairwise(profondeurs):
            if apres - avant > ECART_RANGEES:
                rangees.append(0)

            rangees[-1] += 1

        return rangees

    def phrase_tables(self, tables: list[dict]) -> str:
        if len(tables) == 1:
            return f"La table est {self.lieu(tables[0])}."

        formes = {table["forme"] for table in tables}
        nom = "tables " + FORMES[formes.pop()] if len(formes) == 1 else "tables"
        centre = {
            "x": sum(table["x"] for table in tables) / len(tables),
            "y": sum(table["y"] for table in tables) / len(tables)
        }
        phrase = f"Les {len(tables)} {nom} sont regroupées {self.lieu(centre)}"
        rangees = self.rangees(tables)

        if 1 < len(rangees) < len(tables):
            if len(set(rangees)) == 1:
                phrase += f", en {len(rangees)} rangées de {rangees[0]}"
            else:
                phrase += f", en {len(rangees)} rangées"

        return phrase + "."

    def plus_proches(self, tables: list[dict]) -> str:
        if len(tables) < 3:
            return ""

        tries = sorted(tables, key=lambda table: self.vers_l_entree(table)[0])

        return (
            "Les plus proches de l'entrée : "
            f"{tries[0]['nom']} et {tries[1]['nom']}."
        )

    def phrases(self) -> list[str]:
        objets = self.disposition["objets"]
        honneur = [objet for objet in objets if objet.get("honneur")]
        tables = [
            objet for objet in objets
            if objet["genre"] == "table" and not objet.get("honneur")
        ]
        phrases = [self.phrase_entree()]

        if honneur:
            phrases.append(f"La table d'honneur est {self.lieu(honneur[0])}.")

        if tables:
            phrases.append(self.phrase_tables(tables))

        phrases += [
            f"{ARTICLES.get(objet['nom'], objet['nom'])} est "
            f"{self.lieu(objet)}."
            for objet in objets if objet["genre"] == "element"
        ]

        return phrases + list(filter(None, [self.plus_proches(tables)]))

    def texte(self) -> str:
        return " ".join(self.phrases())
