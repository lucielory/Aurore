import math
import os
from datetime import date, datetime
from html import escape

from config.evenements import libelle_evenement
from donnees.fiche_evenement import renseigne
from metier.accueil import heure_lisible
from metier.devis import date_lisible
from metier.direct import Point, etapes_du_jour, minutes_restantes, reperes
from textes import montant, noms_courts, pluriel
from ui.design import symbole_html


def salutation():
    heure = datetime.now().hour
    return "Bonsoir" if heure < 5 or heure >= 18 else "Bonjour"


def nom_organisateur():
    return os.environ.get("NOM_ORGANISATEUR", "").strip()


def jours_restants(texte_date):
    try:
        return (date.fromisoformat(texte_date) - date.today()).days
    except (TypeError, ValueError):
        return None


def compte_a_rebours(jours):
    if jours is None or jours < 0:
        return None

    if jours == 0:
        return "C'est aujourd'hui"

    if jours == 1:
        return "C'est demain"

    return f"J-{jours}"


NOTES_LUMIERE = {
    "doree": ("wb_sunny", "Dans l'heure dorée, {doree} à {coucher}"),
    "coucher": ("wb_twilight", "Le soleil se couche à {coucher}"),
    "crepuscule": ("wb_twilight", "Après le coucher du soleil"),
    "nuit_dehors": ("dark_mode", "Il fera nuit : prévoir l'éclairage")
}

SYMBOLES_REPERES = {"coucher": "wb_twilight", "nuit": "dark_mode"}

TEINTES_TABLES = 4

DOSSIER_VIDE = "AURORE remplit ce dossier au fil de la discussion."

DOSSIER_VIDE_PARTAGE = "Les informations de l'événement apparaîtront ici dès qu'elles seront renseignées."


def nom_evenement(dossier):
    return f"{noms_courts(dossier.get('noms')) or 'Sans nom'} · {libelle_evenement(dossier)}"


def duree_lisible(minutes):
    heures, reste = divmod(minutes, 60)
    return f"{heures}\u00a0h\u00a0{reste:02d}" if heures else f"{reste}\u00a0min"


def infos_etape(etape):
    horaire = f"{heure_lisible(etape.debut)} à {heure_lisible(etape.fin)}" if etape.debut and etape.fin else ""
    return " · ".join(escape(valeur) for valeur in [horaire, etape.lieu, etape.intervenants] if valeur)


def note_lumiere(etape, soleil):
    if not etape.lumiere:
        return ""

    symbole, texte = NOTES_LUMIERE[etape.lumiere]
    texte = texte.format(doree=heure_lisible(soleil.doree), coucher=heure_lisible(soleil.coucher))

    return f'<p class="note">{symbole_html(symbole)}{escape(texte)}</p>'


def etape_html(etape, soleil, mis_en_avant, maintenant):
    concerne = bool(mis_en_avant) and mis_en_avant.lower() in etape.intervenants.lower()
    classes = " ".join(filter(None, ["etape", etape.etat.replace("_", "-"), "concerne" if concerne else ""]))
    restant = minutes_restantes(etape, maintenant) if maintenant and etape.etat == "en_cours" else None
    infos = infos_etape(etape)
    morceaux = [
        f'<p class="moment">{escape(etape.moment)}</p>',
        f'<p class="infos">{infos}</p>' if infos else "",
        f'<p class="details">{escape(etape.details)}</p>' if etape.details else "",
        note_lumiere(etape, soleil),
        f'<b class="reste">encore {duree_lisible(restant)}</b>' if restant is not None else ""
    ]
    heure = heure_lisible(etape.debut) if etape.debut else "—"

    return (
        f'<li class="{classes}"><time class="heure chiffre">{heure}</time><span class="noeud" aria-hidden="true"></span>'
        f'<div class="corps">{"".join(morceaux)}</div></li>'
    )


def repere_html(point):
    return (
        f'<li class="repere"><time class="heure chiffre">{heure_lisible(point.quand)}</time><span class="noeud" aria-hidden="true"></span>'
        f"<p>{symbole_html(SYMBOLES_REPERES[point.genre])}{escape(point.libelle)}</p></li>"
    )


def quand(element):
    return element.quand if isinstance(element, Point) else element.debut


def chronologie(etapes, soleil):
    lignes = [*etapes, *reperes(etapes, soleil)]
    return sorted((ligne for ligne in lignes if quand(ligne)), key=quand) + [ligne for ligne in lignes if not quand(ligne)]


def ligne_html(element, soleil, mis_en_avant, maintenant):
    if isinstance(element, Point):
        return repere_html(element)

    return etape_html(element, soleil, mis_en_avant, maintenant)


def frise_html(deroule, mis_en_avant=None, jour=None, soleil=None, maintenant=None):
    etapes = etapes_du_jour(deroule, jour or date.today(), maintenant, soleil)
    faites = [etape for etape in etapes if etape.etat == "faite"][:-1]
    lignes = chronologie(etapes, soleil)
    plus_tot = "".join(ligne_html(ligne, soleil, mis_en_avant, maintenant) for ligne in lignes if ligne in faites)
    suite = "".join(ligne_html(ligne, soleil, mis_en_avant, maintenant) for ligne in lignes if ligne not in faites)
    pli = (
        f'<details class="pli-frise"><summary>Plus tôt : {pluriel(len(faites), "étape faite", "étapes faites")}'
        f'{symbole_html("expand_more")}</summary><ol class="frise">{plus_tot}</ol></details>'
    ) if faites else ""

    return f'{pli}<ol class="frise">{suite}</ol>'


def lettres_invite(nom):
    return nom.strip()[:2]


def chaises_rondes(table):
    rayon = table["largeur"] / 2 + 13
    angles = [2 * math.pi * index / table["places"] - math.pi / 2 for index in range(table["places"])]
    return [(table["x"] + rayon * math.cos(angle), table["y"] + rayon * math.sin(angle)) for angle in angles]


def chaises_rectangulaires(table):
    if not table["places"]:
        return []

    cotes = [-1] if table["honneur"] else [-1, 1]
    par_cote = -(-table["places"] // len(cotes))
    pas = table["largeur"] / par_cote
    positions = [
        (table["x"] - table["largeur"] / 2 + pas * (index + 0.5), table["y"] + cote * (table["profondeur"] / 2 + 13))
        for cote in cotes for index in range(par_cote)
    ]
    return positions[:table["places"]]


def chaises_svg(table):
    positions = chaises_rondes(table) if table["forme"] == "Ronde" else chaises_rectangulaires(table)
    lettres = [lettres_invite(nom) for nom in table["invites"]]
    chaises = []

    for index, (x, y) in enumerate(positions):
        occupee = index < table["occupees"]
        texte = f'<text x="{x:.1f}" y="{y + 4:.1f}">{escape(lettres[index])}</text>' if index < len(lettres) else ""
        chaises.append(f'<g class="chaise{" occupee" if occupee else ""}"><circle cx="{x:.1f}" cy="{y:.1f}" r="10"/>{texte}</g>')

    return "".join(chaises)


def teinte(index, table):
    return 2 if table.get("honneur") else index % TEINTES_TABLES + 1


def hachures_svg(prefixe):
    return "".join(
        f'<pattern id="{prefixe}-hachure-{numero}" class="hachure teinte-{numero}" width="9" height="9" '
        f'patternUnits="userSpaceOnUse" patternTransform="rotate(-40)"><line x1="0" y1="0" x2="0" y2="9"/></pattern>'
        for numero in range(1, TEINTES_TABLES + 1)
    )


def element_svg(element, prefixe):
    x, y, largeur, profondeur = element["x"], element["y"], element["largeur"], element["profondeur"]
    piste = element["nom"] == "Piste de danse"
    remplissage = f'fill="url(#{prefixe}-hachure-3)"' if piste else 'fill="none"'
    texte = f'<text class="plan-texte" x="{x}" y="{y + 5}">{escape(element["nom"])}</text>'

    if profondeur > largeur:
        texte = f'<text class="plan-texte" transform="translate({x + 5} {y}) rotate(-90)">{escape(element["nom"])}</text>'

    classe = "plan-zone piste teinte-3" if piste else "plan-zone"
    rectangle = f'<rect class="{classe}" x="{x - largeur / 2}" y="{y - profondeur / 2}" width="{largeur}" height="{profondeur}" rx="6" {remplissage}/>'

    return rectangle + texte


NOMS_DANS_LA_BULLE = 10

HAUTEUR_LIGNE_BULLE = 17


def bulle_svg(table):
    """Les noms des invités, affichés au survol de la table (en CSS : marche aussi là où l'info-bulle native ne s'affiche pas)."""
    noms = table["invites"] or ["Personne pour l'instant"]
    lignes = noms[:NOMS_DANS_LA_BULLE] + ([f"+ {len(noms) - NOMS_DANS_LA_BULLE} autres"] if len(noms) > NOMS_DANS_LA_BULLE else [])
    largeur = 24 + 7 * max(len(ligne) for ligne in lignes)
    hauteur = 12 + HAUTEUR_LIGNE_BULLE * len(lignes)
    x, y = table["x"], table["y"]
    # Au-dessus de la table, ou en dessous pour la première rangée
    haut = y - table["profondeur"] / 2 - 8 - hauteur
    haut = haut if haut >= 0 else y + table["profondeur"] / 2 + 8
    textes = "".join(
        f'<text x="{x}" y="{haut + 6 + HAUTEUR_LIGNE_BULLE * (index + 1) - 4}">{escape(ligne)}</text>' for index, ligne in enumerate(lignes)
    )

    return f'<g class="plan-bulle"><rect x="{x - largeur / 2}" y="{haut}" width="{largeur}" height="{hauteur}" rx="6"/>{textes}</g>'


def table_svg(table, numero, prefixe):
    x, y, largeur, profondeur = table["x"], table["y"], table["largeur"], table["profondeur"]
    classe = f"plan-table{' pleine' if table['occupees'] >= table['places'] else ''}"
    remplissage = f'fill="url(#{prefixe}-hachure-{numero})"'
    noms = escape(", ".join(table["invites"]) or "Personne pour l'instant")

    if table["forme"] == "Ronde":
        forme = f'<circle class="{classe}" cx="{x}" cy="{y}" r="{largeur / 2}" {remplissage}/>'
    else:
        forme = f'<rect class="{classe}" x="{x - largeur / 2}" y="{y - profondeur / 2}" width="{largeur}" height="{profondeur}" rx="6" {remplissage}/>'

    return (
        f'<g class="table teinte-{numero}"><title>{noms}</title>{chaises_svg(table)}{forme}'
        f'<text class="plan-texte" x="{x}" y="{y - 2}">{escape(table["nom"])}</text>'
        f'<text class="plan-compte" x="{x}" y="{y + 15}">{table["occupees"]}/{table["places"]}</text>{bulle_svg(table)}</g>'
    )


def entree_svg(entree, largeur, profondeur):
    """La porte, dessinée sur son mur, avec son nom côté salle."""
    x, y, demi = entree["x"], entree["y"], entree["largeur"] / 2
    x, y = min(max(x, 4), largeur - 4), min(max(y, 4), profondeur - 4)

    if entree["mur"] in ("devant", "fond"):
        trait = f'<line class="plan-entree" x1="{x - demi}" y1="{y}" x2="{x + demi}" y2="{y}"/>'
        texte_y = y - 14 if entree["mur"] == "devant" else y + 24
        return f'{trait}<text class="plan-entree-texte" x="{x}" y="{texte_y}">Entrée</text>'

    trait = f'<line class="plan-entree" x1="{x}" y1="{y - demi}" x2="{x}" y2="{y + demi}"/>'
    texte_x = x + 40 if entree["mur"] == "gauche" else x - 40

    return f'{trait}<text class="plan-entree-texte" x="{texte_x}" y="{y + 5}">Entrée</text>'


def plan_salle_html(disposition, prefixe="plan", classe=""):
    largeur, profondeur = disposition["largeur"], disposition["profondeur"]
    tables = [objet for objet in disposition["objets"] if objet["genre"] == "table"]
    elements = "".join(element_svg(objet, prefixe) for objet in disposition["objets"] if objet["genre"] == "element")
    dessins = "".join(table_svg(table, teinte(index, table), prefixe) for index, table in enumerate(tables))

    return (
        f'<svg class="plan {classe}" viewBox="0 0 {largeur} {profondeur}" role="img" aria-label="Plan de salle">'
        f"<defs>{hachures_svg(prefixe)}</defs>"
        f'<rect class="plan-fond" x="4" y="4" width="{largeur - 8}" height="{profondeur - 8}" rx="10"/>{elements}{dessins}'
        f'{entree_svg(disposition["entree"], largeur, profondeur) if disposition.get("entree") else ""}</svg>'
    )


def legende_plan_html(disposition):
    tables = [objet for objet in disposition["objets"] if objet["genre"] == "table"]
    elements = "".join(f'<li><b>{escape(table["nom"])}</b> {table["occupees"]}</li>' for table in tables)
    return f'<ul class="legende-plan">{elements}</ul>'


def valeur_lisible(cle, contenu):
    if isinstance(contenu, bool):
        return "Oui" if contenu else "Non"

    if isinstance(contenu, list):
        return ", ".join(contenu)

    if cle.startswith("date"):
        return date_lisible(contenu)

    if cle == "budget" and contenu:
        return montant(contenu)

    return contenu


def details_dossier_html(donnees_evenement, champs_essentiels, champs_details, texte_vide=DOSSIER_VIDE):
    connus = [
        (libelle, valeur_lisible(cle, donnees_evenement[cle]))
        for cle, libelle in {**champs_essentiels, **champs_details}.items() if renseigne(donnees_evenement[cle])
    ]
    manquants = [libelle.lower() for cle, libelle in champs_essentiels.items() if not renseigne(donnees_evenement[cle])]
    lignes = "".join(f"<div><dt>{escape(libelle)}</dt><dd>{escape(str(contenu))}</dd></div>" for libelle, contenu in connus)
    corps = f'<dl class="details-dossier">{lignes}</dl>' if connus else f'<p class="a-definir">{escape(texte_vide)}</p>'
    a_definir = f'<p class="a-definir">À définir : {", ".join(manquants)}</p>' if manquants else ""

    return corps + a_definir
