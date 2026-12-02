from datetime import date, datetime
from html import escape

import pandas as pd
import streamlit as st

from config.evenements import champs_du_type
from metier.accueil import heure_lisible
from metier.devis import date_lisible
from metier.jour_j import invites_a_placer, marque_places, marque_places_csv, personnes
from metier.rgpd import peut_recevoir_sante, recoit_donnees_sante
from metier.soleil import heures_du_soleil
from textes import date_longue, montant
from ui import design
from ui.budget import VueBudget, en_retard
from ui.commun import lire_date
from ui.contexte import Vue
from ui.habillage import DOSSIER_VIDE_PARTAGE, details_dossier_html, frise_html
from ui.invites import VueInvites
from ui.planning import VuePlanning


INFOS_A_SAVOIR = [
    ("allergies_interdits", "Allergies et interdits", "warning", "allergies"),
    ("preferences", "Préférences des clients", "palette", None),
    ("preferences_musicales", "Goûts musicaux", "music_note", "musique"),
    ("materiel_technique", "Matériel technique", "videocam", "technique")
]


def puces_html(valeurs):
    return "".join(f"<li>{escape(str(valeur))}</li>" for valeur in valeurs)


def a_savoir_html(rubriques):
    lignes = "".join(
        f'<div class="{cle}"><dt>{design.symbole_html(symbole)}{escape(titre)}</dt><dd><ul class="puces">{puces_html(valeurs)}</ul></dd></div>'
        for cle, titre, symbole, valeurs in rubriques
    )
    return f'<dl class="a-savoir">{lignes}</dl>'


def tableau_html(entetes, lignes, numeriques=()):
    tete = "".join(f'<th scope="col" class="{"nombre" if entete in numeriques else ""}">{escape(entete)}</th>' for entete in entetes)
    corps = "".join(
        "<tr>" + "".join(
            f'<td data-libelle="{escape(entete)}" class="{"nombre chiffre" if entete in numeriques else ""}">{escape(str(ligne[entete]))}</td>'
            for entete in entetes
        ) + "</tr>"
        for ligne in lignes
    )
    return f'<div class="tableau-partage"><table class="tableau"><thead><tr>{tete}</tr></thead><tbody>{corps}</tbody></table></div>'


def etat_facture(facture):
    if facture["payee"]:
        return "payée", "ok"

    if en_retard(facture):
        return f"en retard depuis le {date_lisible(facture['echeance'])}", "danger"

    return f"à régler avant le {date_lisible(facture['echeance'])}", "attention"


def facture_html(facture):
    etat, classe = etat_facture(facture)
    return (
        f'<div class="texte-ligne facture"><div><p class="titre">{escape(facture["libelle"])}</p>'
        f'<p class="detail">Poste {escape(facture["poste"])}</p></div>'
        f'<b class="montant chiffre">{escape(montant(facture["montant"]))}</b>{design.tag_html(etat, classe)}</div>'
    )


class VuesPartagees(Vue):
    @staticmethod
    def rubriques_a_savoir(infos, utiles):
        return [
            (cle, titre, symbole, infos[cle])
            for cle, titre, symbole, besoin in INFOS_A_SAVOIR
            if infos.get(cle) and (besoin is None or besoin in utiles)
        ]


    def afficher_invites_prestataire(self, utiles):
        if "invites" in utiles:
            design.titre_section("Les invités")
            VueInvites(self.ctx).afficher_recap_invites()
        elif "couverts" in utiles:
            design.titre_section("Les couverts")
            recap = self.ctx.liste_invites.recap_traiteur()
            design.indicateurs({"Couverts confirmés": recap["couverts_confirmes"], "Couverts attendus": recap["couverts_attendus"]})


    def afficher_couverts_par_table(self):
        lignes = [
            {
                "Table": table,
                "Couverts": sum(personnes(invite) for invite in invites),
                "Régimes": ", ".join(invite["regime"] for invite in invites if invite["regime"] != "Aucun") or "—"
            }
            for table, invites in self.ctx.jour_j.par_table(self.ctx.liste_invites.invites).items()
        ]
        design.titre_section("Couverts par table")

        with design.carte("couverts-par-table"):
            design.afficher_html(tableau_html(["Table", "Couverts", "Régimes"], lignes, numeriques=("Couverts",)))


    def afficher_deroule_prestataire(self, jour):
        soleil = heures_du_soleil(jour) if jour else None
        maintenant = datetime.now() if jour == date.today() else None
        design.titre_section("Déroulé du jour J")
        design.afficher_html(
            '<div class="ciel-masque"><p class="legende-frise"><span class="point" aria-hidden="true"></span>Vos créneaux sont mis en avant.</p>'
            f"{frise_html(self.ctx.jour_j.deroule, self.ctx.prestataire['nom'], jour, soleil, maintenant)}</div>"
        )


    def afficher_evenement(self):
        infos = self.ctx.infos_pour_destinataire(self.ctx.prestataire["id"])
        utiles = self.ctx.infos_utiles()
        rubriques = self.rubriques_a_savoir(infos, utiles)
        avec_invites = bool({"invites", "couverts"} & utiles)

        with st.container(key="partage-evenement"):
            design.indicateurs({
                "Date": date_lisible(infos["date"]) or "À définir",
                "Lieu": infos["lieu"] or "À définir",
                "Invités prévus": infos["nombre_invites"] or "À définir"
            })

            if recoit_donnees_sante(self.ctx.prestataire) and not peut_recevoir_sante(self.ctx.fiche_evenement.donnees, self.ctx.prestataire):
                design.bandeau(
                    "sante", "info", "Confidentialité :",
                    "les allergies et régimes ne vous sont pas transmis, le client n'a pas encore donné son accord.", "lock"
                )

            if rubriques and avec_invites:
                gauche, droite = st.columns([3, 2], gap="large")
            else:
                gauche = droite = st.container()

            if rubriques:
                with gauche:
                    design.titre_section("Ce qu'il faut savoir")

                    with design.carte("a-savoir"):
                        design.afficher_html(a_savoir_html(rubriques))

            with droite:
                self.afficher_invites_prestataire(utiles)

            if self.ctx.jour_j.salle["tables"] and "tables" in utiles:
                self.afficher_couverts_par_table()

            if "papeterie" in utiles:
                self.afficher_papeterie()

            if self.ctx.jour_j.deroule:
                self.afficher_deroule_prestataire(lire_date(infos["date"]))


    def afficher_papeterie(self):
        invites = self.ctx.liste_invites.invites
        tables = self.ctx.jour_j.salle["tables"]
        recap = self.ctx.liste_invites.recap_traiteur()

        design.titre_section("Pour la papeterie")
        design.indicateurs({
            "Couverts confirmés": recap["couverts_confirmes"],
            "Couverts attendus": recap["couverts_attendus"],
            "Tables": len(tables)
        })
        design.afficher_html(
            '<p class="presta-intro ciel-masque">Pour les menus et les numéros de table : '
            "prévoyez quelques exemplaires de plus que les couverts attendus.</p>"
        )

        if not invites_a_placer(invites):
            design.vide("La liste des invités n'est pas encore prête.")
            return

        lignes = marque_places(self.ctx.jour_j.par_table(invites), self.ctx.jour_j.non_places(invites))

        with design.carte("papeterie"):
            design.afficher_html(design.titre_carte_html("Marque-places et plan de table" if tables else "Noms pour les marque-places"))

            if not tables:
                st.caption("Le plan de table n'est pas encore fait : voici les invités attendus, sans leur table.")

            st.dataframe(pd.DataFrame(lignes), hide_index=True, width="stretch")
            st.download_button(
                "Télécharger la liste (Excel, CSV)", icon=":material/download:", data=marque_places_csv(lignes),
                file_name="marque-places.csv", mime="text/csv", key=f"marque_places_{self.ctx.prestataire['id']}"
            )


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
        champs = champs_du_type(donnees)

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

            if self.ctx.liste_invites.faire_part:
                design.titre_section("Texte du faire-part")

                with design.carte("faire-part"):
                    st.markdown(self.ctx.liste_invites.faire_part)


    def afficher_agenda_prestataire(self):
        with st.container(key="partage-agenda"):
            VuePlanning(self.ctx).afficher_rappels_rdv()
            VuePlanning(self.ctx).afficher_rdvs(lecture_seule=True)


    def afficher_devis_prestataire(self, profil):
        with st.container(key="partage-devis"):
            VueBudget(self.ctx).afficher_devis(profil)
            design.titre_section("Factures")
            factures = self.ctx.budget.factures_de(self.ctx.prestataire)

            if not factures:
                design.vide("Aucune facture enregistrée pour votre prestation.")
                return

            with design.carte("factures"):
                for numero, facture in enumerate(factures):
                    with design.ligne(f"facture-{numero}"):
                        design.afficher_html(facture_html(facture))
