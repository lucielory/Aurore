import streamlit as st

from donnees.dossiers import libelle_dossier
from ui import design
from ui.commun import ouvrir_dossier
from ui.contexte import Vue
from ui.web import ciel


CLE_CLOCHE = "cloche_liste"


def afficher_ciel(bascule):
    ciel(key="ciel", data={"bascule": bascule})


class VueBarre(Vue):
    @staticmethod
    def ouvrir_recherche():
        dossier_id = st.session_state.recherche

        if dossier_id:
            ouvrir_dossier(dossier_id)

        st.session_state.recherche = None


    def afficher_recherche(self):
        st.selectbox(
            "Rechercher", list(self.ctx.dossiers), index=None, key="recherche", placeholder="Rechercher un événement, un client…",
            format_func=lambda dossier_id: libelle_dossier(self.ctx.dossiers[dossier_id]),
            label_visibility="collapsed", on_change=self.ouvrir_recherche
        )


    @staticmethod
    def ouvrir_depuis_cloche(dossier_id, onglet):
        # La liste se referme : sinon elle reste ouverte par-dessus le dossier choisi
        st.session_state[CLE_CLOCHE] = False
        ouvrir_dossier(dossier_id, onglet)


    def afficher_cloche(self, a_faire):
        with st.popover(
            str(len(a_faire)) if a_faire else "", icon=":material/notifications:", help="Dossiers à traiter",
            key=CLE_CLOCHE, on_change="rerun"
        ):
            if not a_faire:
                design.vide("Rien en attente.")

            for element in a_faire:
                st.button(
                    element["dossier"], key=f"cloche_{element['dossier_id']}", type="tertiary",
                    on_click=self.ouvrir_depuis_cloche, args=(element["dossier_id"], "fiche" if element["a_definir"] else "messages")
                )


    def afficher(self, a_faire=None):
        with st.container(key="barre", horizontal=True, vertical_alignment="center"):
            design.afficher_html(design.logo_html())

            if a_faire is not None:
                with st.container(key="barre-recherche"):
                    self.afficher_recherche()

            afficher_ciel(bascule=True)

            if a_faire is not None:
                with st.container(key="cloche"):
                    self.afficher_cloche(a_faire)
