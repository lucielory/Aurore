import csv
import io
import uuid
from collections import Counter
from typing import Any

from fpdf import FPDF

from donnees.stockage import Emplacement, charger_donnees, sauvegarder_donnees
from metier.devis import date_lisible, texte_pdf
from textes import formater_nom, noms_courts


GROUPES = ["Famille", "Amis", "Collègues", "Autre"]

STATUTS_INVITE = ["À inviter", "Invité", "Confirmé", "Décliné"]

REGIMES = ["Aucun", "Végétarien", "Végan", "Sans gluten", "Sans lactose", "Halal", "Casher", "Sans porc", "Autre"]


def texte(valeur: Any) -> str:
    return valeur.strip() if isinstance(valeur, str) else ""


def entier(valeur: Any) -> int:
    try:
        valeur = float(valeur)
    except (TypeError, ValueError):
        return 0

    return int(valeur) if valeur == valeur else 0


def choix(valeur: str | None, options: list[str]) -> str:
    return valeur if valeur in options else options[0]


def nouvel_invite(
    nom: str, groupe: str | None = "Autre", telephone: str = "", email: str = "", accompagnants: int = 0,
    regime: str | None = "Aucun", allergies: str = "", statut: str | None = "À inviter", invite_id: str | None = None,
    adresse: str = ""
) -> dict:
    return {
        "id": invite_id or uuid.uuid4().hex[:8],
        "nom": formater_nom(nom),
        "groupe": choix(groupe, GROUPES),
        "telephone": telephone,
        "email": email,
        "adresse": adresse.strip(),
        "accompagnants": accompagnants,
        "regime": choix(regime, REGIMES),
        "allergies": allergies,
        "statut": choix(statut, STATUTS_INVITE)
    }


def nettoyer(lignes: list[dict]) -> list[dict]:
    return [
        nouvel_invite(
            texte(ligne.get("nom")),
            ligne.get("groupe"),
            texte(ligne.get("telephone")),
            texte(ligne.get("email")),
            entier(ligne.get("accompagnants")),
            ligne.get("regime"),
            texte(ligne.get("allergies")),
            ligne.get("statut"),
            texte(ligne.get("id")),
            texte(ligne.get("adresse"))
        )
        for ligne in lignes
        if texte(ligne.get("nom"))
    ]


def formater_adresse(rue: str, code_postal: str = "", ville: str = "", pays: str = "") -> str:
    """« 4 rue des Lilas, 33000 Bordeaux » ; le pays n'est ajouté que s'il n'est pas la France."""
    pays = "" if pays.strip().lower() in ("", "france", "fr") else pays.strip()
    localite = " ".join(filter(None, [code_postal.strip(), ville.strip()]))
    return ", ".join(filter(None, [rue.strip(), localite, pays]))


def adresse_vcf(valeur: str) -> str:
    # ADR : boîte postale ; complément ; rue ; ville ; région ; code postal ; pays
    morceaux = (valeur.replace("\\n", " ").split(";") + [""] * 7)[:7]
    rue = " ".join(filter(None, [morceaux[2].strip(), morceaux[1].strip()]))
    return formater_adresse(rue, morceaux[5], morceaux[3], morceaux[6])


def lire_vcf(contenu: str) -> list[dict]:
    contacts = []

    for carte in contenu.split("BEGIN:VCARD")[1:]:
        contact = {"nom": "", "telephone": "", "email": "", "adresse": ""}

        for ligne in carte.splitlines():
            cle, _, valeur = ligne.partition(":")
            cle = cle.split(";")[0].upper()

            if cle == "FN":
                contact["nom"] = valeur.strip()
            elif cle == "TEL" and not contact["telephone"]:
                contact["telephone"] = valeur.strip()
            elif cle == "EMAIL" and not contact["email"]:
                contact["email"] = valeur.strip()
            elif cle == "ADR" and not contact["adresse"]:
                contact["adresse"] = adresse_vcf(valeur)

        contacts.append(contact)

    return contacts


def colonne(ligne: dict, *mots: str, sauf: tuple[str, ...] = ()) -> str:
    for nom_colonne, valeur in ligne.items():
        nom = (nom_colonne or "").lower()

        if nom and texte(valeur) and any(mot in nom for mot in mots) and not any(mot in nom for mot in sauf):
            return texte(valeur)

    return ""


def adresse_csv(ligne: dict) -> str:
    # « Adresse e-mail » n'est pas une adresse postale ; « Address 1 - Type » (Google) contient « Home »
    sauf = ("mail", "messagerie", "web", "type", "label", "libellé")
    rue = colonne(ligne, "street", "rue", sauf=sauf)

    if rue:
        return formater_adresse(
            rue, colonne(ligne, "code postal", "postal", "zip", sauf=sauf), colonne(ligne, "ville", "city", sauf=sauf),
            colonne(ligne, "pays", "country", sauf=sauf)
        )

    # Sinon, une seule colonne « Adresse » déjà complète (éventuellement sur plusieurs lignes)
    complete = colonne(ligne, "adresse", "address", sauf=sauf + ("code", "postal", "ville", "city", "pays", "country"))
    return " ".join(complete.split())


def lire_csv(contenu: str) -> list[dict]:
    separateur = ";" if contenu.count(";") > contenu.count(",") else ","
    contacts = []

    for ligne in csv.DictReader(io.StringIO(contenu), delimiter=separateur):
        colonnes_exactes = {nom_colonne.strip().lower(): valeur for nom_colonne, valeur in ligne.items() if nom_colonne}
        nom_famille = colonne(ligne, "last", "nom de famille") or texte(colonnes_exactes.get("nom"))
        prenom_nom = " ".join(filter(None, [colonne(ligne, "first", "prénom", "prenom"), nom_famille]))
        contacts.append({
            "nom": colonne(ligne, "full name", "nom complet") or prenom_nom or colonne(ligne, "name", "nom"),
            "telephone": colonne(ligne, "phone", "mobile", "tél", "tel"),
            "email": colonne(ligne, "mail"),
            "adresse": adresse_csv(ligne)
        })

    return contacts


def lire_contacts(nom_fichier: str, contenu_brut: bytes) -> list[dict]:
    try:
        contenu = contenu_brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        contenu = contenu_brut.decode("latin-1")

    lecteur = lire_vcf if nom_fichier.lower().endswith(".vcf") else lire_csv

    return [contact for contact in lecteur(contenu) if contact["nom"]]


class ListeInvites:
    def __init__(self, emplacement: Emplacement) -> None:
        self.emplacement = emplacement
        self.invites: list[dict] = []
        self.faire_part = ""
        self.faire_part_valide = False
        self.charger()

    def charger(self) -> None:
        donnees = charger_donnees(self.emplacement, {"invites": [], "faire_part": ""})
        self.invites = donnees["invites"]
        self.faire_part = donnees["faire_part"]
        self.faire_part_valide = donnees.get("faire_part_valide", False)

    def sauvegarder(self) -> None:
        sauvegarder_donnees(self.emplacement, {"invites": self.invites, "faire_part": self.faire_part, "faire_part_valide": self.faire_part_valide})

    def remplacer(self, invites: list[dict]) -> None:
        self.invites = invites
        self.sauvegarder()

    def a_importer(self, contacts: list[dict]) -> list[dict]:
        deja_la = {(invite["nom"].lower(), invite["telephone"]) for invite in self.invites}
        nouveaux = []

        for contact in contacts:
            identite = (contact["nom"].lower(), contact["telephone"])

            if identite not in deja_la:
                deja_la.add(identite)
                nouveaux.append(contact)

        return nouveaux

    def importer(self, contacts: list[dict], groupe: str) -> int:
        nouveaux = [
            nouvel_invite(contact["nom"], groupe, contact["telephone"], contact["email"], adresse=contact.get("adresse", ""))
            for contact in self.a_importer(contacts)
        ]
        self.remplacer(self.invites + nouveaux)

        return len(nouveaux)

    def changer_statut(self, invite_id: str, statut: str) -> None:
        for invite in self.invites:
            if invite["id"] == invite_id:
                invite["statut"] = statut
        self.sauvegarder()

    def definir_faire_part(self, contenu: str) -> None:
        self.faire_part = contenu
        self.faire_part_valide = False
        self.sauvegarder()

    def valider_faire_part(self, valide: bool = True) -> None:
        self.faire_part_valide = valide and bool(self.faire_part)
        self.sauvegarder()

    def personnes(self, statuts: list[str]) -> int:
        return sum(1 + invite["accompagnants"] for invite in self.invites if invite["statut"] in statuts)

    def compter_par_statut(self) -> Counter[str]:
        return Counter(invite["statut"] for invite in self.invites)

    def recap_traiteur(self) -> dict:
        confirmes = [invite for invite in self.invites if invite["statut"] == "Confirmé"]

        return {
            "couverts_confirmes": self.personnes(["Confirmé"]),
            "couverts_attendus": self.personnes(["Invité", "Confirmé"]),
            "regimes": dict(Counter(invite["regime"] for invite in confirmes if invite["regime"] != "Aucun")),
            "allergies": {invite["nom"]: invite["allergies"] for invite in confirmes if invite["allergies"]}
        }


def par_courrier(invite: dict) -> bool:
    """Un faire-part papier : l'invité a une adresse postale."""
    return bool(texte(invite.get("adresse")))


def etiquettes_csv(invites: list[dict]) -> bytes:
    """Fichier pour l'imprimeur ou le publipostage : un invité par ligne, ouvrable dans Excel."""
    sortie = io.StringIO()
    ecrivain = csv.writer(sortie, delimiter=";")
    ecrivain.writerow(["Nom", "Accompagnants", "Adresse"])

    for invite in invites:
        if par_courrier(invite):
            ecrivain.writerow([invite["nom"], invite.get("accompagnants", 0), invite["adresse"]])

    return sortie.getvalue().encode("utf-8-sig")


def message_personnel(invite: dict, faire_part: str) -> str:
    prenom = invite["nom"].split()[0]
    return f"Bonjour {prenom},\n\n{faire_part}"


def generer_faire_part_pdf(faire_part: str, donnees_evenement: dict) -> bytes:
    pdf = FPDF(format=(148, 210))
    pdf.add_page()
    pdf.set_auto_page_break(auto=False)

    pdf.set_draw_color(190, 150, 170)
    pdf.rect(8, 8, 132, 194)
    pdf.rect(10, 10, 128, 190)

    pdf.set_y(50)
    pdf.set_text_color(150, 100, 125)
    pdf.set_font("Times", "BI", 26)
    noms = noms_courts(donnees_evenement["noms"])
    pdf.multi_cell(0, 12, texte_pdf(noms), align="C")

    pdf.line(54, pdf.get_y() + 4, 94, pdf.get_y() + 4)
    pdf.ln(14)
    pdf.set_text_color(60, 60, 60)
    pdf.set_font("Times", "", 12)
    pdf.set_x(20)
    pdf.multi_cell(108, 6.5, texte_pdf(faire_part), align="C")

    details = " - ".join(filter(None, [date_lisible(donnees_evenement["date"]), donnees_evenement["lieu"]]))

    if details:
        pdf.set_y(178)
        pdf.set_text_color(150, 100, 125)
        pdf.set_font("Times", "I", 12)
        pdf.cell(0, 8, texte_pdf(details), align="C")

    return bytes(pdf.output())
