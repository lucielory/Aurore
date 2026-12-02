import os

import streamlit as st
from dotenv import load_dotenv

from config.profils import CLIENTS, ORGANISATEUR
from donnees.dossiers import emplacement_acces
from metier.acces import Acces, LiensAcces, Tentatives, verifier
from metier.devis import date_lisible
from textes import BASELINE, ERREUR_CODE, ERREUR_LIEN, ERREUR_MOT_DE_PASSE_ABSENT, LIBELLES_PROFIL
from ui import design
from ui.commun import PROFILS_ACTIFS
from ui.contexte import Vue


PARAMETRE_LIEN = "acces"

CLE_CODE = "code_client"


@st.cache_resource
def tentatives():
    return Tentatives()


def verifier_tentative(reussie):
    attente = tentatives().secondes_restantes()

    if attente:
        st.error(f"Trop d'essais. Réessayez dans {attente} secondes.", icon=":material/timer:")
        return False

    if reussie():
        tentatives().reussite()
        return True

    tentatives().echec()
    return False


def afficher_connexion_organisateur():
    load_dotenv()
    hache = os.environ.get("MOT_DE_PASSE_HACHE")

    if not hache:
        st.error(ERREUR_MOT_DE_PASSE_ABSENT, icon=":material/lock:")
        return

    with st.form("connexion"):
        mot_de_passe = st.text_input("Mot de passe organisateur", type="password")

        if not st.form_submit_button("Se connecter", icon=":material/login:", type="primary"):
            return

    if verifier_tentative(lambda: verifier(mot_de_passe, hache)):
        st.session_state.organisateur = True
        st.rerun()
    elif not tentatives().secondes_restantes():
        st.error("Mot de passe incorrect.", icon=":material/lock:")


def afficher_connexion_client():
    with st.form("connexion_client"):
        code = st.text_input("Code d'accès", placeholder="ABCDE-12345", help="Le code reçu de votre organisateur.")

        if not st.form_submit_button("Entrer", icon=":material/login:", type="primary"):
            return

    if verifier_tentative(lambda: LiensAcces(emplacement_acces()).acces_par_code(code) is not None):
        st.session_state[CLE_CODE] = code
        st.rerun()
    elif not tentatives().secondes_restantes():
        st.error(ERREUR_CODE, icon=":material/lock:")


def afficher_connexion():
    design.afficher_html(design.logo_html(BASELINE))
    role = st.segmented_control(
        "Vous êtes", [ORGANISATEUR, CLIENTS], default=ORGANISATEUR, key="role_connexion", required=True,
        format_func={ORGANISATEUR: "Organisateur", CLIENTS: "Client"}.get
    )

    if role == CLIENTS:
        afficher_connexion_client()
    else:
        afficher_connexion_organisateur()


def acces_client():
    liens = LiensAcces(emplacement_acces())

    if PARAMETRE_LIEN in st.query_params:
        return liens.acces(st.query_params[PARAMETRE_LIEN]), ERREUR_LIEN

    return liens.acces_par_code(st.session_state[CLE_CODE]), ERREUR_CODE


def identifier():
    if PARAMETRE_LIEN in st.query_params or st.session_state.get(CLE_CODE):
        acces, erreur = acces_client()

        if acces and PROFILS_ACTIFS.get(acces.profil, False):
            return acces

        st.session_state.pop(CLE_CODE, None)
        st.error(erreur, icon=":material/link_off:")
        return None

    if st.session_state.get("organisateur"):
        return Acces(ORGANISATEUR)

    with st.container(key="connexion-page"):
        afficher_connexion()

    return None


def adresse_du_lien(jeton):
    adresse = (st.context.url or "").split("?")[0]
    return f"{adresse}?{PARAMETRE_LIEN}={jeton}"


class VueConnexion(Vue):
    @staticmethod
    def afficher_deconnexion():
        if st.button("Se déconnecter", icon=":material/logout:", type="tertiary"):
            st.session_state.clear()
            st.query_params.clear()
            st.rerun()


    def afficher_nouvel_acces(self, liens):
        if not PROFILS_ACTIFS[CLIENTS] or not st.button("Créer un accès client", icon=":material/add_link:"):
            return

        jeton, code = liens.creer(self.ctx.dossier_id)
        st.warning(
            "Notez-les maintenant : ils ne seront plus affichés. Donnez au client le code, ou envoyez-lui le lien.",
            icon=":material/key:"
        )
        st.markdown("**Code d'accès** (à taper sur la page de connexion, rubrique Client)")
        st.code(code, language=None)
        st.markdown("**Lien direct**")
        st.code(adresse_du_lien(jeton), language=None)


    def afficher_acces_prives(self):
        liens = LiensAcces(emplacement_acces())

        with st.expander("Accès du client", icon=":material/link:"):
            self.afficher_nouvel_acces(liens)

            for lien in liens.du_dossier(self.ctx.dossier_id):
                infos, bouton = st.columns([4, 1], vertical_alignment="center")
                infos.markdown(f"**{LIBELLES_PROFIL[CLIENTS]}** · :gray[valable jusqu'au {date_lisible(lien['expire_le'])}]")

                if bouton.button("Révoquer", icon=":material/link_off:", key=f"revoquer_{lien['id']}"):
                    liens.revoquer(lien["id"])
                    st.rerun()
