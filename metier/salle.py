from typing import Any

from metier.jour_j import MURS, TABLE_HONNEUR, personnes


UNITES_PAR_METRE = 40

LARGEUR_SALLE = 1000

PROFONDEUR_MINIMALE = 640

MARGE = 30

ALLEE = 70

# Des allées de plus en plus serrées (1,75 m, 1,25 m, 0,9 m) pour faire tenir les tables dans une salle donnée
ALLEES = (ALLEE, 50, 36)

LARGEUR_PAR_PLACE = 24

COTE_TABLE = 48

DIAMETRE_MINIMAL = 60

TAILLES_ELEMENTS = {
    "Piste de danse": (240, 120),
    "DJ": (90, 50),
    "Buffet": (50, 240),
    "Bar": (50, 180),
    "Photobooth": (130, 50),
    "Arche": (120, 30),
    "Gâteau": (50, 50)
}

EMPLACEMENTS = {
    f"{profondeur}, {cote}": (x, y)
    for profondeur, y in {"Au fond": 0.0, "Au milieu": 0.5, "Devant": 1.0}.items()
    for cote, x in {"à gauche": 0.0, "au centre": 0.5, "à droite": 1.0}.items()
}

COULEURS_PAR_DEFAUT = {"nappe": "#FFFFFF", "accent": "#B8975A"}

ENTREE_PAR_DEFAUT = {"mur": "devant", "position": 0.5}

LARGEUR_ENTREE = 72


def objet(nom: str, genre: str, largeur: float, profondeur: float, **details: Any) -> dict:
    return {"nom": nom, "genre": genre, "x": 0.0, "y": 0.0, "largeur": largeur, "profondeur": profondeur, **details}


def taille_table(table: dict) -> tuple[float, float]:
    places = table["places"]

    if table["forme"] == "Ronde":
        diametre = max(DIAMETRE_MINIMAL, round(places * LARGEUR_PAR_PLACE / 3.14) + 10)
        return diametre, diametre

    par_cote = places if table["nom"] == TABLE_HONNEUR else -(-places // 2)
    return max(72, par_cote * LARGEUR_PAR_PLACE), COTE_TABLE


def objet_table(table: dict, invites: list[dict]) -> dict:
    largeur, profondeur = taille_table(table)

    return objet(
        table["nom"], "table", largeur, profondeur, forme=table["forme"], places=table["places"], honneur=table["nom"] == TABLE_HONNEUR,
        occupees=sum(personnes(invite) for invite in invites), invites=[invite["nom"] for invite in invites]
    )


def poser(element: dict, x: float, y: float) -> dict:
    return {**element, "x": x, "y": y}


def pas_des_tables(tables: list[dict], allee: float) -> tuple[float, float]:
    return max(table["largeur"] for table in tables) + allee, max(table["profondeur"] for table in tables) + allee


def poser_tables(
    tables: list[dict], debut: float, largeur: float = LARGEUR_SALLE, fin: float | None = None, cotes: bool = True
) -> tuple[list[dict], float]:
    """Les tables en rangées, à partir de debut. Dans une salle aux dimensions connues (fin), les allées se resserrent
    jusqu'à ce que toutes les rangées tiennent avant le mur de l'entrée."""
    if not tables:
        return [], debut

    # Le buffet et le bar occupent les côtés : on leur garde la place
    reserve = 4 * MARGE + 2 * ALLEE if cotes else 2 * MARGE

    for allee in ALLEES if fin is not None else ALLEES[:1]:
        pas_x, pas_y = pas_des_tables(tables, allee)
        colonnes = max(1, int((largeur - reserve) // pas_x))
        rangs = -(-len(tables) // colonnes)

        if fin is None or rangs * pas_y <= fin - debut:
            break

    posees = []

    for index, table in enumerate(tables):
        rang, colonne = divmod(index, colonnes)
        dans_le_rang = min(colonnes, len(tables) - rang * colonnes)
        x = largeur / 2 + (colonne - (dans_le_rang - 1) / 2) * pas_x
        posees.append(poser(table, x, debut + pas_y * (rang + 0.5)))

    return posees, debut + pas_y * rangs


def disposition_automatique(
    tables: list[dict], elements: list[dict], largeur: float = LARGEUR_SALLE, profondeur_cible: float | None = None
) -> tuple[list[dict], float]:
    par_nom = {element["nom"]: element for element in elements}
    posees = []
    y: float = MARGE + 45

    for table in [table for table in tables if table["honneur"]]:
        posees.append(poser(table, largeur / 2, y))
        y += 75

    if "Piste de danse" in par_nom:
        posees.append(poser(par_nom["Piste de danse"], largeur / 2, y + 60))

    if "DJ" in par_nom:
        posees.append(poser(par_nom["DJ"], largeur / 2 + (180 if "Piste de danse" in par_nom else 0), y + 60))

    if "Gâteau" in par_nom:
        posees.append(poser(par_nom["Gâteau"], largeur / 2 - 180, y + 60))

    if {"Piste de danse", "DJ", "Gâteau"} & par_nom.keys():
        y += 140

    devant = 80 if {"Arche", "Photobooth"} & par_nom.keys() else 0
    fin = profondeur_cible - MARGE - devant if profondeur_cible else None
    rangees, y = poser_tables(
        [table for table in tables if not table["honneur"]], y, largeur, fin, bool({"Buffet", "Bar"} & par_nom.keys())
    )
    profondeur = max(PROFONDEUR_MINIMALE, y + 2 * MARGE + devant)

    for nom, x in [("Buffet", MARGE + 25), ("Bar", largeur - MARGE - 25)]:
        if nom in par_nom:
            posees.append(poser(par_nom[nom], x, profondeur / 2))

    for nom, x in [("Arche", 120), ("Photobooth", largeur - 120)]:
        if nom in par_nom:
            posees.append(poser(par_nom[nom], x, profondeur - MARGE - 25))

    return posees + rangees, profondeur


def borner(element: dict, x: float, y: float, profondeur: float, largeur: float = LARGEUR_SALLE) -> tuple[float, float]:
    demi_largeur, demi_profondeur = element["largeur"] / 2, element["profondeur"] / 2

    return (
        min(max(x, demi_largeur + MARGE), largeur - demi_largeur - MARGE),
        min(max(y, demi_profondeur + MARGE), profondeur - demi_profondeur - MARGE)
    )


def entree_valide(entree: Any) -> dict:
    """Le mur de l'entrée et sa place le long du mur (0 : un bout, 1 : l'autre)."""
    if not isinstance(entree, dict) or entree.get("mur") not in MURS:
        return dict(ENTREE_PAR_DEFAUT)

    try:
        position = float(entree.get("position", 0.5))
    except (TypeError, ValueError):
        position = 0.5

    return {"mur": entree["mur"], "position": min(max(position, 0.0), 1.0) if position == position else 0.5}


def placer_entree(entree: Any, largeur: float, profondeur: float) -> dict:
    entree = entree_valide(entree)
    mur, position = entree["mur"], entree["position"]
    longueur = largeur if mur in ("devant", "fond") else profondeur
    # La porte ne déborde pas des coins de la salle
    bord = LARGEUR_ENTREE / 2 + MARGE
    centre = min(max(position * longueur, bord), longueur - bord)
    x, y = {"devant": (centre, profondeur), "fond": (centre, 0.0), "gauche": (0.0, centre), "droite": (largeur, centre)}[mur]

    return {**entree, "x": x, "y": y, "largeur": LARGEUR_ENTREE}


def disposer(salle: dict, repartition: dict[str, list[dict]]) -> dict:
    tables = [objet_table(table, repartition.get(table["nom"], [])) for table in salle["tables"]]
    elements = [objet(nom, "element", *TAILLES_ELEMENTS[nom]) for nom in salle["elements"] if nom in TAILLES_ELEMENTS]
    # Salle lue sur une photo : ses vraies dimensions ; sinon une salle standard qui s'agrandit selon les tables
    dimensions = salle.get("dimensions") or {}
    largeur = dimensions.get("largeur") or LARGEUR_SALLE
    objets, profondeur = disposition_automatique(tables, elements, largeur, dimensions.get("profondeur"))
    profondeur = dimensions.get("profondeur") or profondeur
    positions = salle.get("positions", {})
    places = []

    for element in objets:
        x, y = positions.get(element["nom"], (element["x"], element["y"]))
        places.append(poser(element, *borner(element, x, y, profondeur, largeur)))

    return {"largeur": largeur, "profondeur": profondeur, "objets": places, "entree": placer_entree(salle.get("entree"), largeur, profondeur)}


def emplacement(disposition: dict, nom: str, choix: str) -> tuple[float, float]:
    part_x, part_y = EMPLACEMENTS[choix]
    element = next(element for element in disposition["objets"] if element["nom"] == nom)

    return borner(
        element, part_x * disposition["largeur"], part_y * disposition["profondeur"], disposition["profondeur"], disposition["largeur"]
    )


def se_touchent(premier: dict, second: dict) -> bool:
    return (
        abs(premier["x"] - second["x"]) < (premier["largeur"] + second["largeur"]) / 2
        and abs(premier["y"] - second["y"]) < (premier["profondeur"] + second["profondeur"]) / 2
    )


def chevauchements(disposition: dict) -> list[tuple[str, str]]:
    objets = disposition["objets"]

    return [
        (premier["nom"], second["nom"])
        for index, premier in enumerate(objets)
        for second in objets[index + 1:]
        if se_touchent(premier, second)
    ]


def tables_necessaires(nombre_invites: int, places: int, places_honneur: int) -> int:
    return max(1, -(-max(nombre_invites - places_honneur, 0) // places))


def couleurs_salle(salle: dict, moodboard: dict) -> dict[str, str]:
    teintes = [couleur["hex"] for couleur in moodboard.get("couleurs", [])]
    proposees = {**COULEURS_PAR_DEFAUT, **({"accent": teintes[0]} if teintes else {})}

    return {**proposees, **salle.get("couleurs", {})}
