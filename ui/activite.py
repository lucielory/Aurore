from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from metier.activite import activite, mois_lisible
from metier.devis import date_lisible
from textes import montant, pluriel
from ui import design
from ui.commun import ouvrir_dossier
from ui.contexte import Vue


def echeance(client):
    if client["jours"] is None:
        return "date à définir"

    if client["jours"] < 0:
        return f"événement passé le {date_lisible(client['date'])}"

    return f"événement le {date_lisible(client['date'])}"


class VueActivite(Vue):
    @staticmethod
    def afficher_chiffre_affaires(donnees):
        design.titre_section(":material/euro: Chiffre d'affaires")
        design.indicateurs(
            {
                ":material/payments: Honoraires signés": montant(donnees["honoraires"]),
                ":material/check_circle: Déjà encaissé": montant(donnees["encaisse"]),
                ":material/hourglass_top: Reste à encaisser": montant(donnees["reste"]),
                ":material/receipt_long: Honoraires moyens": montant(donnees["honoraires_moyens"])
            }
        )

        if donnees["sans_honoraires"]:
            st.caption(
                f"Honoraires non renseignés pour {', '.join(donnees['sans_honoraires'])} : "
                "ajoutez-les dans la fiche du client pour un chiffre complet."
            )

        gauche, droite = design.carte("activite-repartition").columns(2)

        with gauche:
            st.markdown("**Par année d'événement**")
            for annee, total in donnees["par_annee"].items():
                st.markdown(f"- {annee} : {montant(total)}")

        with droite:
            st.markdown("**Par type d'événement**")
            for type_evenement, total in donnees["par_type"].items():
                st.markdown(f"- {type_evenement} : {montant(total)}")


    @staticmethod
    def afficher_a_encaisser(clients):
        if not clients:
            return

        st.markdown("**À encaisser**")

        for client in clients:
            passe = client["jours"] is not None and client["jours"] < 0

            with design.carte(f"encaisser-{client['dossier_id']}"), design.ligne(f"encaisser-{client['dossier_id']}"):
                design.texte_ligne(
                    client["noms"], f"{montant(client['encaisse'])} encaissés sur {montant(client['honoraires'])} · {echeance(client)}",
                    etat=f"Reste {montant(client['reste'])}", classe_etat="danger" if passe else "attention"
                )
                st.button(
                    "Ouvrir", key=f"activite_ouvrir_{client['dossier_id']}", icon=":material/arrow_forward:", type="tertiary",
                    on_click=ouvrir_dossier, args=(client["dossier_id"], "fiche")
                )


    @staticmethod
    def afficher_charge(donnees):
        design.titre_section(":material/event: Charge de travail")
        design.indicateurs({
            ":material/event_upcoming: Dans les 30 jours": pluriel(donnees["dans_30_jours"], "événement"),
            ":material/event: Dans les 90 jours": pluriel(donnees["dans_90_jours"], "événement")
        })
        carte = design.carte("activite-charge")
        carte.markdown("**Événements par mois, sur les 12 prochains mois**")
        tableau = pd.DataFrame({
            "Mois": [mois_lisible(ligne["mois"]) for ligne in donnees["par_mois"]],
            "Événements": [ligne["evenements"] for ligne in donnees["par_mois"]]
        })
        # sort=None garde l'ordre chronologique (sinon les mois seraient classés par ordre alphabétique)
        graphique = alt.Chart(tableau).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
            x=alt.X("Mois:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Événements:Q", title=None, axis=alt.Axis(tickMinStep=1)),
            tooltip=["Mois", "Événements"]
        )
        carte.altair_chart(graphique, height=260)


    @staticmethod
    def afficher_partenaires(donnees):
        design.titre_section(":material/groups: Partenaires")

        if not donnees["top"]:
            design.vide("Aucun prestataire réservé pour l'instant.")
            return

        with design.carte("activite-partenaires"):
            for index, partenaire in enumerate(donnees["top"], start=1):
                with design.ligne(f"partenaire-{index}"):
                    design.texte_ligne(
                        partenaire["nom"], partenaire["categorie"],
                        etat=pluriel(partenaire["reservations"], "réservation"), classe_etat="ok"
                    )

        st.caption(
            f"{donnees['taux_devis_acceptes']} % des devis reçus ont été acceptés "
            f"({pluriel(donnees['devis_traites'], 'devis', 'devis')} au total)."
        )


    @staticmethod
    def afficher_bilan(donnees):
        design.titre_section(":material/task_alt: Bilan")
        note = f"{donnees['note_moyenne']} / 5".replace(".", ",") if donnees["note_moyenne"] is not None else "—"
        design.indicateurs({
            ":material/task_alt: Événements réalisés": donnees["realises"],
            ":material/rate_review: Avis reçus": donnees["avis"],
            ":material/star: Note moyenne": note
        })


    def afficher_activite(self):
        donnees = activite(aujourd_hui=date.today())
        self.afficher_chiffre_affaires(donnees)
        self.afficher_a_encaisser(donnees["a_encaisser"])
        self.afficher_charge(donnees)
        self.afficher_partenaires(donnees)
        self.afficher_bilan(donnees)
