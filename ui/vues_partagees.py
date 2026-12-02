from datetime import datetime

import pandas as pd
import streamlit as st

from config.evenements import CHAMPS_INTERNES, champs_du_type
from metier.accueil import heure_lisible
from metier.devis import date_lisible
from textes import date_longue
from ui import design
from ui.budget import VueBudget
from ui.contexte import Vue
from ui.habillage import DOSSIER_VIDE_PARTAGE, details_dossier_html
from ui.invites import VueInvites


class VuesPartagees(Vue):
    def afficher_prochains_rdvs(self):
        rdvs = self.ctx.agenda.rdvs_a_venir()

        if not rdvs:
            design.vide("Aucun rendez-vous prévu pour l'instant.")

        for numero, rdv in enumerate(rdvs):
            debut = datetime.fromisoformat(rdv["date_heure"])

            with design.ligne(f"rdv-client-{numero}"):
                design.evenement(rdv["titre"], f"{date_longue(debut)} · {rdv['lieu'] or 'lieu à préciser'}", "event", heure_lisible(debut))


    def afficher_recap_client(self):
        donnees = self.ctx.fiche_evenement.donnees
        champs = {cle: libelle for cle, libelle in champs_du_type(donnees).items() if cle not in CHAMPS_INTERNES}

        with st.container(key="partage-recap"):
            design.indicateurs({
                "Date": date_lisible(donnees["date"]) or "À définir",
                "Lieu": donnees["lieu"] or "À définir",
                "Invités": donnees["nombre_invites"] or "À définir",
                "Rendez-vous à venir": len(self.ctx.agenda.rdvs_a_venir())
            })
            rendez_vous, evenement = st.columns([3, 2], gap="large") if champs else (st.container(), None)

            with rendez_vous:
                design.titre_section("Prochains rendez-vous")

                with design.carte("prochains-rdvs"):
                    self.afficher_prochains_rdvs()

            if evenement:
                with evenement:
                    design.titre_section("Votre événement")

                    with design.carte("votre-evenement"):
                        design.afficher_html(details_dossier_html(donnees, {}, champs, DOSSIER_VIDE_PARTAGE))


    def afficher_budget_client(self):
        with st.container(key="partage-budget"):
            design.bandeau("lecture-seule", "info", "Lecture seule :", "pour toute modification, écrivez à votre organisateur.", "visibility")
            VueBudget.afficher_alertes_factures(self.ctx.budget)

            if not self.ctx.budget.postes:
                design.vide("Votre organisateur le détaille au fil des devis.", "Budget pas encore détaillé")

            VueBudget.afficher_budget_postes(self.ctx.budget, self.ctx.fiche_evenement.donnees["budget"], "budget_client", lecture_seule=True)


    def afficher_invitations(self):
        invites = self.ctx.liste_invites.invites

        with st.container(key="partage-invitations"):
            if not invites:
                design.vide("Votre organisateur la prépare : vous la retrouverez ici.", "Liste d'invités pas encore créée")
                return

            VueInvites(self.ctx).afficher_compteurs_invites()
            design.titre_section("La liste")
            st.dataframe(
                pd.DataFrame(invites, columns=["nom", "groupe", "accompagnants", "statut"]),
                column_config={
                    "nom": "Nom", "groupe": "Groupe", "accompagnants": "+ Accomp.", "statut": "Statut"
                },
                hide_index=True,
                width="stretch"
            )

            if self.ctx.liste_invites.faire_part and self.ctx.liste_invites.faire_part_valide:
                design.titre_section("Texte du faire-part")

                with design.carte("faire-part"):
                    st.markdown(self.ctx.liste_invites.faire_part)

