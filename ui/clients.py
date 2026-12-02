from datetime import date

import streamlit as st

from config.evenements import libelle_evenement
from metier.accueil import jours_avant
from metier.devis import date_lisible
from textes import noms_courts, pluriel
from ui import design
from ui.commun import ouvrir_dossier, ouvrir_nouveau_dossier
from ui.contexte import Vue


PERIODES = ["À venir", "Passés", "Tous"]


def periode_du_dossier(dossier, aujourd_hui):
    jours = jours_avant(dossier, aujourd_hui)
    return "Passés" if jours is not None and jours < 0 else "À venir"


def correspond(dossier, recherche):
    texte = " ".join(str(dossier.get(cle) or "") for cle in ("noms", "lieu", "type_evenement", "sous_type")).lower()
    return recherche.strip().lower() in texte


def etat_du_dossier(jours):
    if jours is None:
        return "date à définir"

    if jours < 0:
        return "passé"

    return "aujourd'hui" if jours == 0 else f"J-{jours}"


class VueClients(Vue):
    def afficher_client(self, dossier, aujourd_hui):
        jours = jours_avant(dossier, aujourd_hui)
        details = [libelle_evenement(dossier), date_lisible(dossier.get("date")), dossier.get("lieu") or ""]

        if dossier.get("nombre_invites"):
            details.append(pluriel(dossier["nombre_invites"], "invité"))

        with design.ligne(f"client-{dossier['id']}"):
            design.texte_ligne(
                noms_courts(dossier.get("noms")) or "Sans nom", " · ".join(filter(None, details)),
                etat=etat_du_dossier(jours), classe_etat="attention" if jours is not None and 0 <= jours <= 45 else "ok"
            )
            st.button(
                "Ouvrir", key=f"ouvrir_client_{dossier['id']}", icon=":material/arrow_forward:", type="tertiary",
                on_click=ouvrir_dossier, args=(dossier["id"], "fiche")
            )


    def afficher_clients(self):
        design.grand_titre("Clients", intro="Tous vos dossiers. Ouvrez-en un pour voir sa fiche, son planning et ses prestataires.")
        aujourd_hui = date.today()

        with design.carte("clients-filtres"):
            recherche_col, periode_col = st.columns([3, 2], vertical_alignment="bottom")
            recherche = recherche_col.text_input("Rechercher un client", placeholder="Nom, lieu, type d'événement…")
            periode = periode_col.segmented_control("Période", PERIODES, default=PERIODES[0], key="periode_clients") or PERIODES[0]
            dossiers = [
                dossier for dossier in self.ctx.dossiers.values()
                if correspond(dossier, recherche) and periode in ("Tous", periode_du_dossier(dossier, aujourd_hui))
            ]
            st.caption(pluriel(len(dossiers), "dossier"))

        if periode == "Passés":
            dossiers.reverse()

        if not dossiers:
            design.vide("Aucun client ne correspond.")
        else:
            with design.carte("clients"):
                for dossier in dossiers:
                    self.afficher_client(dossier, aujourd_hui)

        st.button("Nouveau dossier", icon=":material/add:", key="nouveau_depuis_clients", on_click=ouvrir_nouveau_dossier)
