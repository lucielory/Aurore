import re
from functools import lru_cache
from html import escape
from pathlib import Path

import streamlit as st


DOSSIER_STYLES = Path(__file__).with_name("styles")

ICONE = re.compile(r":\w+\[:material/\w+:\]\s*|:material/\w+:\s*")

SEPARATEURS_NOMS = re.compile(r"\s*(?:&|,|\bet\b)\s*")

ETATS = {"danger": "error", "attention": "warning", "ok": "check_circle", "info": "info"}

DEGRADES = (
    '<svg class="aurore-degrades" width="0" height="0" aria-hidden="true" focusable="false"><defs>'
    '<linearGradient id="dorure-trait" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" class="arret-1"/><stop offset=".28" class="arret-3"/><stop offset=".52" class="arret-2"/>'
    '<stop offset=".76" class="arret-4"/><stop offset="1" class="arret-1"/></linearGradient>'
    '<linearGradient id="dorure-plein" x1="0" y1="0" x2="1" y2=".6">'
    '<stop offset="0" class="arret-1"/><stop offset=".28" class="arret-3"/><stop offset=".52" class="arret-2"/>'
    '<stop offset=".76" class="arret-4"/><stop offset="1" class="arret-1"/></linearGradient>'
    "</defs></svg>"
)

SOLEIL_LEVANT = (
    '<svg class="soleil-levant" viewBox="0 0 28 28" aria-hidden="true">'
    '<path d="M3 19h22M8 19a6 6 0 0 1 12 0M14 6v3M6.5 10l2 2M21.5 10l-2 2"/></svg>'
)

PLUME = (
    '<svg class="plume" viewBox="0 0 200 10" preserveAspectRatio="none" aria-hidden="true">'
    '<path pathLength="1" d="M2 6 C 40 2, 80 9, 120 5 S 180 3, 198 6"/></svg>'
)

ANNEAU_MONOGRAMME = (
    '<path class="anneau" pathLength="1" d="M70.6 180.8 A86 86 0 1 1 129.4 180.8"/>'
    '<circle class="anneau interieur" pathLength="1" cx="100" cy="100" r="79"/>'
    '<path class="brin" pathLength="1" d="M78 184 C 90 177, 110 177, 122 184"/>'
    '<path class="brin" pathLength="1" d="M88 180.5 c -5 -7 -2 -12 2 -13 c 2 5 1 9 -2 13 Z"/>'
    '<path class="brin" pathLength="1" d="M112 180.5 c 5 -7 2 -12 -2 -13 c -2 5 -1 9 2 13 Z"/>'
    '<path class="brin" pathLength="1" d="M100 178 c -4 -6 0 -11 0 -11 c 0 0 4 5 0 11 Z"/>'
)

ENVELOPPE = (
    '<svg class="enveloppe" viewBox="0 0 120 80" aria-hidden="true">'
    '<rect x="4" y="10" width="112" height="66" rx="6"/><path d="M6 14 L60 48 L114 14"/></svg>'
)


def icone(texte):
    return re.search(r":material/\w+:", texte).group()


def sans_icone(texte):
    return ICONE.sub("", texte)


@lru_cache(maxsize=1)
def feuille_de_style(versions):
    return "".join(fichier.read_text(encoding="utf-8") for fichier, _ in versions)


def charger_theme():
    versions = tuple((fichier, fichier.stat().st_mtime_ns) for fichier in sorted(DOSSIER_STYLES.glob("*.css")))
    st.html(f"<style>{feuille_de_style(versions)}</style>")
    afficher_html(DEGRADES)


def afficher_html(contenu):
    st.markdown(contenu, unsafe_allow_html=True)


def symbole_html(nom):
    return f'<span class="symbole" aria-hidden="true">{nom}</span>'


def logo_html(sous_titre=""):
    ligne = f'<p class="logo-sous-titre">{escape(sous_titre)}</p>' if sous_titre else ""
    return f'<div class="logo">{SOLEIL_LEVANT}<span class="logo-nom dorure-texte">aurore</span></div>{ligne}'


def initiales(noms):
    personnes = [personne for personne in SEPARATEURS_NOMS.split(noms or "") if personne.strip()]
    return [personne.strip()[0].upper() for personne in personnes[:2]] or ["A"]


def monogramme_html(noms, classe=""):
    lettres = initiales(noms)

    if len(lettres) == 2:
        texte = (
            f'<text x="63" y="128" font-size="80" text-anchor="middle">{escape(lettres[0])}</text>'
            '<text x="100" y="123" font-size="40" text-anchor="middle">&amp;</text>'
            f'<text x="137" y="128" font-size="80" text-anchor="middle">{escape(lettres[1])}</text>'
        )
    else:
        texte = f'<text x="100" y="130" font-size="92" text-anchor="middle">{escape(lettres[0])}</text>'

    return f'<svg class="monogramme {classe}" viewBox="0 0 200 200" aria-hidden="true">{ANNEAU_MONOGRAMME}<g class="lettres">{texte}</g></svg>'


def carte_dossier_html(noms, nom, sous_ligne):
    return (
        f'<div class="carte-dossier">{monogramme_html(noms)}<span class="textes"><span class="nom">{escape(nom)}</span>'
        f'<span class="sous-ligne">{escape(sous_ligne)}</span></span>{symbole_html("expand_more")}</div>'
    )


def grand_titre(titre, sur_titre="", intro=""):
    sur_titre_html = f'<p class="sur-titre">{escape(sur_titre)}</p>' if sur_titre else ""
    intro_html = f'<p class="intro">{escape(intro)}</p>' if intro else ""
    afficher_html(f'<div class="grand-titre ciel-masque-doux">{sur_titre_html}<h1>{escape(titre)}</h1>{intro_html}</div>')


def titre_section(titre):
    afficher_html(f'<div class="titre-section" role="heading" aria-level="2">{escape(sans_icone(titre))}{PLUME}</div>')


def tag_html(texte, etat="info", symbole=""):
    return f'<span class="tag {etat}">{symbole_html(symbole or ETATS[etat])}{escape(texte)}</span>'


def titre_carte_html(texte):
    return f'<p class="titre-carte" role="heading" aria-level="3">{escape(texte)}</p>'


def badge_html(texte, classe=""):
    return f'<span class="badge {classe}">{escape(texte)}</span>'


def carte(cle):
    return st.container(key=f"carte-{cle}")


def carton(cle, horizontal=False):
    with st.container(key=f"enveloppe-{cle}"):
        return st.container(key=f"carton-{cle}", horizontal=horizontal, vertical_alignment="center" if horizontal else "top")


def carte_alerte(cle, etat, etiquette, titre, details="", montant="", symbole=""):
    conteneur = st.container(key=f"alerte-{cle}")
    montant_html = f'<p class="montant chiffre">{escape(montant)}</p>' if montant else ""
    details_html = f'<p class="details">{escape(details)}</p>' if details else ""

    with conteneur:
        afficher_html(f'<div class="carte-alerte {etat}">{tag_html(etiquette, etat, symbole)}{titre_carte_html(titre)}{montant_html}{details_html}</div>')

    return conteneur


def bandeau(cle, etat, mot, texte, symbole=""):
    conteneur = st.container(key=f"bandeau-{cle}", horizontal=True, vertical_alignment="center")

    with conteneur:
        afficher_html(
            f'<p class="bandeau {etat}">{symbole_html(symbole or ETATS[etat])}<span><b>{escape(mot)}</b> {escape(texte)}</span></p>'
        )

    return conteneur


def indicateur_html(libelle, valeur, alerte=False, en_texte=False):
    etat = " nul" if valeur == 0 else " alerte" if alerte else ""
    taille = " texte" if en_texte else ""

    return f'<div class="indicateur{etat}{taille}"><dt>{escape(sans_icone(libelle))}</dt><dd class="chiffre">{escape(str(valeur))}</dd></div>'


def indicateurs(valeurs, alertes=()):
    en_texte = any(isinstance(valeur, str) for valeur in valeurs.values())
    contenu = "".join(indicateur_html(libelle, valeur, libelle in alertes, en_texte) for libelle, valeur in valeurs.items())
    afficher_html(f'<dl class="indicateurs ciel-masque">{contenu}</dl>')


def bloc_chiffres_html(libelle, valeur, figures, detail="", suite="", classe="", titre=""):
    detail_html = f'<span class="detail">{escape(detail)}</span>' if detail else ""
    figures_html = "".join(f'<div><dt>{escape(nom)}</dt><dd class="chiffre">{escape(str(nombre))}</dd></div>' for nom, nombre in figures.items())
    etiquette = f' aria-label="{escape(titre)}"' if titre else ""

    return (
        f'<section class="bloc-chiffres {classe} ciel-masque"{etiquette}><p class="principal"><span class="libelle">{escape(libelle)}</span>'
        f'<b class="chiffre">{escape(str(valeur))}</b>{detail_html}</p><dl class="figures">{figures_html}</dl>{suite}</section>'
    )


def ligne(cle):
    return st.container(key=f"ligne-{cle}", horizontal=True, horizontal_alignment="distribute", vertical_alignment="center")


def texte_ligne(titre, detail="", heure="", etat="", classe_etat="attention"):
    heure_html = f'<time class="heure chiffre">{escape(heure)}</time>' if heure else ""
    etat_html = tag_html(etat, classe_etat) if etat else ""
    detail_html = f'<p class="detail">{escape(detail)}</p>' if detail else ""
    afficher_html(f'<div class="texte-ligne">{heure_html}<div><p class="titre">{escape(titre)}</p>{detail_html}</div>{etat_html}</div>')


def evenement(titre, detail, symbole="", heure="", badge="", classe_badge="", noms=""):
    heure_html = f'<time class="heure chiffre">{escape(heure)}</time>' if heure else ""
    vignette = monogramme_html(noms, "vignette") if noms else f'<span class="vignette">{symbole_html(symbole or "event")}</span>'
    afficher_html(
        f'<div class="texte-ligne">{heure_html}{vignette}<div><p class="titre">{escape(titre)}</p><p class="detail">{escape(detail)}</p></div>'
        f'{badge_html(badge, classe_badge) if badge else ""}</div>'
    )


def profil(nom, role):
    afficher_html(
        f'<div class="profil"><span class="avatar" aria-hidden="true">{escape(nom[:1].upper())}</span>'
        f'<span><span class="nom">{escape(nom)}</span><span class="role">{escape(role)}</span></span></div>'
    )


def vide(texte, titre=""):
    if not titre:
        afficher_html(f'<p class="vide ciel-masque">{escape(texte)}</p>')
        return

    afficher_html(f'<div class="etat-vide ciel-masque">{ENVELOPPE}<p class="titre">{escape(titre)}</p><p class="detail">{escape(texte)}</p></div>')


def rebours_html(rebours):
    if not rebours:
        return ""

    legende = '<span class="legende">avant le jour J</span>' if rebours.startswith("J-") else ""
    return f'<p class="rebours"><b class="dorure-texte chiffre">{escape(rebours)}</b>{legende}</p>'


def entete_dossier(titre, details, rebours=None):
    ligne_details = " · ".join(escape(str(detail)) for detail in details if detail)
    afficher_html(
        f'<header class="entete-dossier">{monogramme_html(titre)}'
        f'<div class="entete-textes ciel-masque"><h1>{escape(titre)}</h1><p class="details">{ligne_details}</p></div>'
        f"{rebours_html(rebours)}</header>"
    )


def lien_action(libelle, cle, au_clic, arguments=()):
    st.button(libelle, key=cle, type="tertiary", on_click=au_clic, args=arguments)
