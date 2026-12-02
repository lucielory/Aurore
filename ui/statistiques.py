from datetime import date

import pandas as pd
import streamlit as st

from metier.devis import date_lisible
from metier.statistiques import EN_RETARD, POIDS, TERMINE, statistiques
from textes import montant, pluriel
from ui import design
from ui.activite import VueActivite
from ui.commun import ouvrir_dossier
from ui.contexte import Vue


LIBELLES_CRITERES = {"fiche": "Fiche complète", "prestataires": "Prestataires réservés", "invites": "Réponses des invités", "budget": "Budget posé"}


def jours_lisibles(jours):
    if jours is None:
        return "—"

    return "passé" if jours < 0 else f"J-{jours}"


class VueStatistiques(Vue):
    def afficher_global(self, donnees):
        design.indicateurs(
            {
                ":material/event_upcoming: Événements à venir": donnees["a_venir"],
                ":material/trending_up: Avancement moyen": f"{donnees['avancement_moyen']} %",
                ":material/warning: Clients en retard": donnees["en_retard"],
                ":material/payments: Budget engagé / prévu": f"{montant(donnees['budget_engage'])} / {montant(donnees['budget_prevu'])}"
            },
            alertes=[":material/warning: Clients en retard"] if donnees["en_retard"] else []
        )

        if donnees["depassements"]:
            st.warning(f"Budget dépassé : {', '.join(donnees['depassements'])}.", icon=":material/money_off:")


    def afficher_tableau(self, clients):
        design.titre_section(":material/table_chart: Par client")
        lignes = sorted(
            (client for client in clients if client["etat"] != TERMINE),
            key=lambda client: (client["jours"] is None, client["jours"] or 0)
        )

        if not lignes:
            design.vide("Aucun événement à venir.")
            return

        st.dataframe(
            pd.DataFrame([{
                "Client": client["noms"], "Événement": client["type"], "Date": date_lisible(client["date"]) or "À définir",
                "Délai": jours_lisibles(client["jours"]), "Avancement": client["avancement"], "Attendu": client["attendu"],
                "État": client["etat"],
                # Montants en texte : le format de colonne ne sait pas grouper les milliers (« 15 000 € »)
                "Budget prévu": montant(client["prevu"]), "Engagé": montant(client["engage"]), "Engagé (%)": client["taux_engage"]
            } for client in lignes]),
            column_config={
                "Avancement": st.column_config.ProgressColumn("Avancement", min_value=0, max_value=100, format="%d %%"),
                "Attendu": st.column_config.NumberColumn("Attendu", format="%d %%", help="Avancement normal pour ce délai"),
                "Engagé": st.column_config.TextColumn("Engagé", help="Total des factures et acomptes enregistrés"),
                "Engagé (%)": st.column_config.ProgressColumn("Engagé (%)", min_value=0, max_value=100, format="%d %%")
            },
            hide_index=True, width="stretch"
        )

        en_retard = [client for client in lignes if client["etat"] == EN_RETARD]

        for client in en_retard:
            manque = [LIBELLES_CRITERES[cle] for cle, valeur in client["detail"].items() if valeur < 1]

            with design.carte(f"retard-{client['dossier_id']}"), design.ligne(f"retard-{client['dossier_id']}"):
                design.texte_ligne(
                    client["noms"], f"À faire avancer : {', '.join(manque).lower()}",
                    etat=f"{client['avancement']} % au lieu de {client['attendu']} %", classe_etat="danger"
                )
                st.button(
                    "Ouvrir", key=f"stat_ouvrir_{client['dossier_id']}", icon=":material/arrow_forward:", type="tertiary",
                    on_click=ouvrir_dossier, args=(client["dossier_id"], "fiche")
                )


    @staticmethod
    def afficher_repartition(donnees):
        design.titre_section(":material/donut_small: Répartition")
        gauche, droite = design.carte("statistiques-repartition").columns(2)

        with gauche:
            st.markdown("**Par type d'événement**")
            for type_evenement, nombre in donnees["par_type"].items():
                st.markdown(f"- {type_evenement} : {nombre}")

        with droite:
            st.markdown("**Budget des événements à venir**")
            st.markdown(f"- Prévu : {montant(donnees['budget_prevu'])}")
            st.markdown(f"- Engagé : {montant(donnees['budget_engage'])}")
            st.markdown(f"- Déjà payé : {montant(donnees['budget_paye'])}")


    def afficher_statistiques(self):
        design.grand_titre(
            "Statistiques",
            intro="Où en est chaque client par rapport au temps qui reste, et où en est votre activité."
        )
        suivi, mon_activite = st.tabs([":material/checklist: Suivi des clients", ":material/insights: Mon activité"])

        with mon_activite:
            VueActivite(self.ctx).afficher_activite()

        with suivi:
            self.afficher_suivi()


    def afficher_suivi(self):
        donnees = statistiques(aujourd_hui=date.today())
        self.afficher_global(donnees)
        self.afficher_tableau(donnees["clients"])
        self.afficher_repartition(donnees)

        with st.expander("Comment l'avancement est calculé", icon=":material/help:"):
            st.markdown(
                "Un score sur 100 : "
                + ", ".join(f"{LIBELLES_CRITERES[cle].lower()} ({poids} points)" for cle, poids in POIDS.items())
                + ". On le compare à l'avancement attendu pour le délai restant : 10 % à un an ou plus de l'événement, "
                "100 % le jour J. Un écart de plus de 10 points donne « En avance » ou « En retard »."
            )
            st.caption(pluriel(len(donnees["clients"]), "dossier") + " pris en compte, événements passés compris pour la répartition.")
