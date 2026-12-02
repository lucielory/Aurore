import csv
import io
import math
import re
from typing import Any

from fpdf import FPDF

from donnees.stockage import Emplacement, charger_donnees, sauvegarder_donnees
from metier.devis import date_lisible, texte_pdf
from metier.prestataires import normaliser_nom


COLONNES_DEROULE = ["heure", "moment", "lieu", "intervenants", "details"]

DEBUT_DE_JOURNEE = "06:00"

TABLE_HONNEUR = "Table d'honneur"

FORMES_TABLE = ["Ronde", "Rectangulaire"]

ELEMENTS_SALLE = ["Piste de danse", "Buffet", "DJ", "Bar", "Photobooth", "Arche", "Gâteau"]

AUCUNE_TABLE = "—"

# Le mur de l'entrée, tel qu'on le voit sur le plan vu de dessus
MURS = {"devant": "en bas du plan", "fond": "en haut du plan", "gauche": "à gauche du plan", "droite": "à droite du plan"}


def heure_valide(texte: Any) -> str:
    correspondance = re.search(r"(\d{1,2})\s*[h:]\s*(\d{2})?", str(texte or ""))

    if not correspondance:
        return ""

    heures, minutes = int(correspondance.group(1)), int(correspondance.group(2) or 0)

    return f"{heures:02d}:{minutes:02d}" if heures < 24 and minutes < 60 else ""


def coordonnee_valide(valeur: Any) -> bool:
    return type(valeur) in (int, float) and math.isfinite(valeur)


def texte(valeur: Any) -> str:
    return valeur.strip() if isinstance(valeur, str) else ""


def nettoyer_deroule(lignes: list[dict]) -> list[dict]:
    deroule = [
        {
            "heure": heure_valide(ligne.get("heure")),
            "moment": texte(ligne.get("moment")),
            "lieu": texte(ligne.get("lieu")),
            "intervenants": texte(ligne.get("intervenants")),
            "details": texte(ligne.get("details"))
        }
        for ligne in lignes
        if texte(ligne.get("moment"))
    ]

    return sorted(deroule, key=ordre_dans_la_journee)


def ordre_dans_la_journee(ligne: dict) -> tuple[int, str]:
    if not ligne["heure"]:
        return (2, "")

    return (int(ligne["heure"] < DEBUT_DE_JOURNEE), ligne["heure"])


def personnes(invite: dict) -> int:
    return 1 + invite["accompagnants"]


def invites_a_placer(invites: list[dict]) -> list[dict]:
    return [invite for invite in invites if invite["statut"] != "Décliné"]


def nom_marque_place(invite: dict) -> str:
    # Le nom des accompagnants n'est pas connu : on indique leur nombre pour prévoir les cartons
    return f"{invite['nom']} (+{invite['accompagnants']})" if invite["accompagnants"] else invite["nom"]


def marque_places(repartition: dict[str, list[dict]], non_places: list[dict]) -> list[dict]:
    """Pour l'imprimeur : seulement le nom et la table, jamais le régime ni les allergies."""
    lignes = [
        {"Table": table, "Nom": nom_marque_place(invite)}
        for table, invites in repartition.items()
        for invite in sorted(invites, key=lambda invite: invite["nom"])
    ]
    return lignes + [
        {"Table": AUCUNE_TABLE, "Nom": nom_marque_place(invite)}
        for invite in sorted(non_places, key=lambda invite: invite["nom"])
    ]


def marque_places_csv(lignes: list[dict]) -> bytes:
    sortie = io.StringIO()
    ecrivain = csv.DictWriter(sortie, fieldnames=["Table", "Nom"], delimiter=";")
    ecrivain.writeheader()
    ecrivain.writerows(lignes)
    return sortie.getvalue().encode("utf-8-sig")


def creer_tables(nombre: int, places: int, forme: str, places_honneur: int) -> list[dict]:
    tables = [{"nom": TABLE_HONNEUR, "places": places_honneur, "forme": "Rectangulaire"}] if places_honneur else []

    return tables + [{"nom": f"Table {numero}", "places": places, "forme": forme} for numero in range(1, nombre + 1)]


class JourJ:
    def __init__(self, emplacement: Emplacement) -> None:
        self.emplacement = emplacement
        self.deroule: list[dict] = []
        self.salle: dict = {"tables": [], "elements": [], "placement": {}, "positions": {}, "couleurs": {}, "dimensions": {}, "entree": {}}
        self.charger()

    def charger(self) -> None:
        donnees = charger_donnees(self.emplacement, {})
        self.deroule = donnees.get("deroule", [])
        self.salle = {**self.salle, **donnees.get("salle", {})}

    def sauvegarder(self) -> None:
        sauvegarder_donnees(self.emplacement, {"deroule": self.deroule, "salle": self.salle})

    def definir_deroule(self, deroule: list[dict]) -> None:
        self.deroule = nettoyer_deroule(deroule)
        self.sauvegarder()

    def amenager(self, tables: list[dict], elements: list[str]) -> None:
        noms = {table["nom"] for table in tables}
        self.salle = {
            **self.salle,
            "tables": tables,
            "elements": elements,
            "placement": {invite: table for invite, table in self.salle["placement"].items() if table in noms},
            "positions": {nom: position for nom, position in self.salle["positions"].items() if nom in noms | set(elements)}
        }
        self.sauvegarder()

    def amenager_depuis_photo(self, salle: dict) -> None:
        """Tables, éléments, positions et dimensions lus sur la photo de la salle."""
        self.amenager(salle["tables"], salle["elements"])
        self.salle["positions"] = salle["positions"]
        self.salle["dimensions"] = salle["dimensions"]
        self.salle["entree"] = salle["entree"]

        if salle.get("couleurs"):
            self.salle["couleurs"] = salle["couleurs"]

        self.sauvegarder()

    def revenir_a_la_salle_standard(self) -> None:
        self.salle["dimensions"] = {}
        self.salle["positions"] = {}
        self.salle["entree"] = {}
        self.sauvegarder()

    def placer_entree(self, mur: str, position: float) -> None:
        if mur not in MURS or not coordonnee_valide(position):
            raise ValueError(f"Entrée impossible : {mur}")

        self.salle["entree"] = {"mur": mur, "position": min(max(float(position), 0.0), 1.0)}
        self.sauvegarder()

    def placer_element(self, nom: str, x: Any, y: Any) -> None:
        connus = {table["nom"] for table in self.salle["tables"]} | set(self.salle["elements"])

        if nom not in connus or not (coordonnee_valide(x) and coordonnee_valide(y)):
            raise ValueError(f"Déplacement impossible : {nom}")

        self.salle["positions"][nom] = [x, y]
        self.sauvegarder()

    def reinitialiser_positions(self) -> None:
        self.salle["positions"] = {}
        self.sauvegarder()

    def definir_couleurs(self, couleurs: dict[str, str]) -> None:
        self.salle["couleurs"] = couleurs
        self.sauvegarder()

    def placer(self, souhaits: dict, invites: list[dict]) -> int:
        if len(souhaits) == 1 and isinstance(next(iter(souhaits.values())), dict):
            souhaits = next(iter(souhaits.values()))

        places_libres = {table["nom"]: table["places"] for table in self.salle["tables"]}
        noms_exacts = {normaliser_nom(nom): nom for nom in places_libres}
        placement: dict[str, str] = {}

        for invite in invites_a_placer(invites):
            table = noms_exacts.get(normaliser_nom(str(souhaits.get(invite["id"], ""))))

            if table and places_libres[table] >= personnes(invite):
                placement[invite["id"]] = table
                places_libres[table] -= personnes(invite)

        self.salle["placement"] = placement
        self.sauvegarder()

        return len(placement)

    def par_table(self, invites: list[dict]) -> dict[str, list[dict]]:
        repartition: dict[str, list[dict]] = {table["nom"]: [] for table in self.salle["tables"]}

        for invite in invites_a_placer(invites):
            table = self.salle["placement"].get(invite["id"])

            if table in repartition:
                repartition[table].append(invite)

        return repartition

    def non_places(self, invites: list[dict]) -> list[dict]:
        return [invite for invite in invites_a_placer(invites) if invite["id"] not in self.salle["placement"]]


def generer_plan_table_pdf(repartition: dict[str, list[dict]], donnees_evenement: dict, description: str = "") -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, texte_pdf(" - ".join(filter(None, ["Plan de table", donnees_evenement["noms"]]))), new_x="LMARGIN", new_y="NEXT")

    if description:
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5, texte_pdf(description), new_x="LMARGIN", new_y="NEXT")

    for table, invites in repartition.items():
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, texte_pdf(f"{table} ({sum(personnes(invite) for invite in invites)} couverts)"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)

        if not invites:
            continue

        with pdf.table(col_widths=(70, 30, 40, 50), line_height=6) as tableau:
            tableau.row([texte_pdf(entete) for entete in ["Invité", "Accompagnants", "Régime", "Allergies"]])

            for invite in invites:
                regime = "" if invite["regime"] == "Aucun" else invite["regime"]
                tableau.row([texte_pdf(valeur) for valeur in [invite["nom"], str(invite["accompagnants"] or ""), regime, invite["allergies"]]])

    return bytes(pdf.output())


def generer_deroule_pdf(deroule: list[dict], donnees_evenement: dict) -> bytes:
    pdf = FPDF(orientation="landscape")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    titre = " - ".join(filter(None, ["Déroulé du jour J", donnees_evenement["noms"], date_lisible(donnees_evenement["date"])]))
    pdf.cell(0, 10, texte_pdf(titre), new_x="LMARGIN", new_y="NEXT")

    if donnees_evenement["lieu"]:
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 7, texte_pdf(donnees_evenement["lieu"]), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)
    pdf.set_font("Helvetica", "", 10)

    with pdf.table(col_widths=(18, 55, 45, 60, 99), line_height=6) as tableau:
        tableau.row([texte_pdf(entete) for entete in ["Heure", "Moment", "Lieu", "Qui", "Détails"]])

        for ligne in deroule:
            tableau.row([texte_pdf(ligne[colonne]) for colonne in COLONNES_DEROULE])

    return bytes(pdf.output())
