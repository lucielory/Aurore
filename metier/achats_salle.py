from urllib.parse import quote_plus

from metier.budget import Budget
from metier.salle import UNITES_PAR_METRE


# Les liens ouvrent une recherche de produits : un lien vers une boutique
# précise casserait dès que le produit change de page ou de prix.
URL_RECHERCHE = "https://www.google.com/search?tbm=shop&q={}"

POSTE_BUDGET = "Mobilier & décoration de salle"

# Une table rectangulaire reçoit un centre de table tous les 3 mètres
METRES_PAR_BOUQUET = 3

# Prix indicatifs de location pour une journée, en euros par pièce
ARTICLES: dict[str, dict] = {
    "chaise": {
        "nom": "Chaise de réception", "prix": 3.5,
        "recherche": "location chaise réception mariage"
    },
    "table_ronde": {
        "nom": "Table ronde de banquet", "prix": 12,
        "recherche": "location table ronde banquet 180 cm"
    },
    "table_rectangulaire": {
        "nom": "Table rectangulaire de banquet", "prix": 10,
        "recherche": "location table rectangulaire banquet"
    },
    "nappe": {
        "nom": "Nappe", "prix": 8,
        "recherche": "location nappe mariage"
    },
    "centre_de_table": {
        "nom": "Centre de table fleuri", "prix": 25,
        "recherche": "centre de table fleuri mariage"
    },
    "Piste de danse": {
        "nom": "Piste de danse", "prix": 450,
        "recherche": "location piste de danse"
    },
    "DJ": {
        "nom": "Régie DJ (sono et lumières)", "prix": 300,
        "recherche": "location sono éclairage dj"
    },
    "Buffet": {
        "nom": "Table de buffet", "prix": 40,
        "recherche": "location table buffet traiteur"
    },
    "Bar": {
        "nom": "Comptoir de bar", "prix": 150,
        "recherche": "location comptoir bar événement"
    },
    "Photobooth": {
        "nom": "Photobooth", "prix": 350,
        "recherche": "location photobooth mariage"
    },
    "Arche": {
        "nom": "Arche de cérémonie", "prix": 180,
        "recherche": "location arche cérémonie mariage"
    },
    "Gâteau": {
        "nom": "Présentoir à gâteau", "prix": 30,
        "recherche": "présentoir gâteau mariage"
    }
}


class ListeAchats:
    """Ce qu'il faut louer ou acheter pour meubler la salle.

    Les quantités se comptent sur la disposition de la salle : une chaise
    par place, une nappe et au moins un centre de table par table, une
    pièce par élément (piste, bar…). Chaque article a un prix indicatif
    et un lien vers le produit.
    """

    def __init__(self, disposition: dict) -> None:
        self.disposition = disposition

    @staticmethod
    def lien(article: str) -> str:
        return URL_RECHERCHE.format(quote_plus(ARTICLES[article]["recherche"]))

    @staticmethod
    def bouquets(table: dict) -> int:
        if table["forme"] == "Ronde":
            return 1

        metres = table["largeur"] / UNITES_PAR_METRE

        return max(1, int(metres / METRES_PAR_BOUQUET + 0.5))

    def quantites(self) -> dict[str, int]:
        objets = self.disposition["objets"]
        tables = [objet for objet in objets if objet["genre"] == "table"]
        rondes = sum(table["forme"] == "Ronde" for table in tables)
        quantites = {
            "chaise": sum(table["places"] for table in tables),
            "table_ronde": rondes,
            "table_rectangulaire": len(tables) - rondes,
            "nappe": len(tables),
            "centre_de_table": sum(self.bouquets(table) for table in tables)
        }

        for objet in objets:
            if objet["genre"] == "element" and objet["nom"] in ARTICLES:
                quantites[objet["nom"]] = quantites.get(objet["nom"], 0) + 1

        return {article: nombre for article, nombre in quantites.items() if nombre}

    def fiches(self) -> dict[str, dict]:
        """Chaque article de la salle, prêt à afficher quand on clique dessus."""
        return {
            article: {
                "nom": ARTICLES[article]["nom"],
                "prix": ARTICLES[article]["prix"],
                "quantite": quantite,
                "total": ARTICLES[article]["prix"] * quantite,
                "lien": self.lien(article)
            }
            for article, quantite in self.quantites().items()
        }

    def total(self) -> float:
        return sum(fiche["total"] for fiche in self.fiches().values())

    def ajouter_au_budget(self, budget: Budget) -> bool:
        """Crée le poste du mobilier avec le total estimé, une seule fois."""
        if any(poste["nom"] == POSTE_BUDGET for poste in budget.postes):
            return False

        budget.ajouter_poste(POSTE_BUDGET, round(self.total()))

        return True
