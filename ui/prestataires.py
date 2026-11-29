import streamlit as st

from donnees.dossiers import libelle_dossier
from metier.accueil import doubles_reservations
from metier.devis import date_lisible
from metier.prestataires import (
    CATEGORIES,
    STATUTS,
    UNITE_PAR_DEFAUT,
    UNITES_TARIF,
    demarches_a_prevoir,
    meme_nom,
    tarif_lisible,
)
from textes import montant, pluriel
from ui import composants, design
from ui.commun import AUCUN, FORMAT_DATE, ICONES_STATUT
from ui.contexte import Vue


def tarif_general(prestataire):
    return tarif_lisible({"tarif_indicatif": prestataire.get("tarif_general"), "unite_tarif": prestataire.get("unite_tarif")})


def tarif_du_dossier(prestataire):
    """« ~7 800 € pour ce dossier (65 €/pers) », ou le tarif général si le total n'est pas encore connu."""
    general = tarif_general(prestataire) if prestataire.get("unite_tarif") != UNITE_PAR_DEFAUT else ""

    if prestataire["tarif_indicatif"]:
        return f":material/euro: ~{montant(prestataire['tarif_indicatif'])} pour ce dossier" + (f" ({general})" if general else "")

    return f":material/euro: {general} · total à définir" if general else ""


class VuePrestataires(Vue):
    @property
    def nombre_invites(self):
        return self.ctx.fiche_evenement.donnees.get("nombre_invites")


    def afficher_resume_carnet(self):
        compteurs = self.ctx.carnet.compter_par_statut()
        design.indicateurs({f"{ICONES_STATUT[statut]} {statut}": compteurs[statut] for statut in STATUTS})


    def afficher_ajout_facture_prestataire(self, prestataire):
        with st.expander("Ajouter son devis / acompte au budget", icon=":material/receipt_long:"):
            if not self.ctx.budget.postes:
                st.caption("Créez d'abord les postes dans l'onglet Budget & devis.")
                return

            with st.form(f"facture_{prestataire['id']}", clear_on_submit=True):
                noms_postes = [poste["nom"] for poste in self.ctx.budget.postes]
                index_poste = noms_postes.index(prestataire["poste_budget"]) if prestataire["poste_budget"] in noms_postes else 0
                poste_choisi = st.selectbox("Poste", noms_postes, index=index_poste)
                libelle = st.text_input("Libellé", value=f"Acompte {prestataire['nom']}")
                montant = st.number_input("Montant (€)", min_value=0, step=50, value=prestataire["tarif_indicatif"] or 0)
                echeance = st.date_input("Date d'échéance", format=FORMAT_DATE)
                payee = st.checkbox("Déjà payée")

                if st.form_submit_button("Ajouter au budget") and libelle:
                    self.ctx.budget.ajouter_facture(poste_choisi, libelle, montant, str(echeance), payee)
                    st.success("Ajouté au budget", icon=":material/check_circle:")


    def afficher_conditions(self, prestataire):
        with st.expander("Conditions pour ce dossier", icon=":material/tune:"):
            with st.form(f"conditions_{prestataire['id']}"):
                postes = [AUCUN] + [poste["nom"] for poste in self.ctx.budget.postes]
                actuel = prestataire["poste_budget"] if prestataire["poste_budget"] in postes else AUCUN
                gauche, droite = st.columns(2)
                tarif = gauche.number_input(
                    "Tarif pour ce dossier (€)", min_value=0, step=100, value=int(prestataire["tarif_indicatif"] or 0),
                    help="Montant total pour cet événement. C'est lui qui préremplit le budget."
                )
                poste_budget = droite.selectbox("Poste de budget", postes, index=postes.index(actuel))

                if prestataire.get("unite_tarif") != UNITE_PAR_DEFAUT and prestataire.get("tarif_general"):
                    invites = pluriel(self.nombre_invites, "invité") if self.nombre_invites else "nombre d'invités à définir dans la fiche"
                    st.caption(f"Tarif général : {tarif_general(prestataire)} · {invites}.")

                if st.form_submit_button("Enregistrer"):
                    self.ctx.carnet.modifier_conditions(prestataire["id"], tarif, None if poste_budget == AUCUN else poste_budget)
                    st.rerun()


    def afficher_prestataire(self, prestataire, doubles):
        with st.container(border=True):
            infos, statut = st.columns([3, 2])
            infos.markdown(f"**{prestataire['nom']}** {ICONES_STATUT[prestataire['statut']]}")

            details = [
                texte for texte in [
                    f":material/star: {prestataire['specialite']}" if prestataire["specialite"] else "",
                    f":material/person: {prestataire['contact']}" if prestataire["contact"] else "",
                    tarif_du_dossier(prestataire),
                    f":material/folder: {prestataire['poste_budget']}" if prestataire["poste_budget"] else ""
                ] if texte
            ]

            if details:
                infos.caption(" · ".join(details))

            nouveau_statut = statut.selectbox(
                "Statut",
                STATUTS,
                index=STATUTS.index(prestataire["statut"]),
                key=f"statut_{prestataire['id']}_{prestataire['statut']}",
                label_visibility="collapsed"
            )

            if nouveau_statut != prestataire["statut"]:
                self.ctx.changer_statut_prestataire(prestataire, nouveau_statut)
                st.rerun()

            for double in doubles:
                autres = [dossier for dossier in double["dossiers"] if dossier != libelle_dossier(self.ctx.fiche_evenement.donnees)]

                if meme_nom(double["prestataire"], prestataire["nom"]) and autres:
                    st.warning(
                        f"Aussi réservé le {date_lisible(double['date'])} pour : {', '.join(autres)}.",
                        icon=":material/event_busy:"
                    )

            if prestataire["notes"]:
                st.markdown(f":material/notes: {prestataire['notes']}")

            demarches = demarches_a_prevoir(prestataire)

            if demarches and prestataire["statut"] != "Refusé":
                st.info(
                    "**Feux d'artifice : démarches à prévoir**\n\n" + "\n".join(f"- {demarche}" for demarche in demarches),
                    icon=":material/local_fire_department:"
                )

            composants.afficher_boutons_contact(prestataire["telephone"], prestataire["email"], prestataire["lien"])

            self.afficher_conditions(prestataire)

            if prestataire["statut"] == "Réservé":
                self.afficher_ajout_facture_prestataire(prestataire)

            if st.button("Retirer de ce dossier", key=f"suppr_presta_{prestataire['id']}", help="Le prestataire reste dans le carnet commun."):
                self.ctx.carnet.supprimer(prestataire["id"])
                st.rerun()


    def afficher_prestataire_form(self, titre="Ajouter un prestataire", cle="form_prestataire", categorie_defaut=CATEGORIES[0]):
        with st.expander(titre, icon=":material/add:"):
            with st.form(cle, clear_on_submit=True):
                gauche, droite = st.columns(2)
                nom = gauche.text_input("Nom (ex : Traiteur Saveurs d'Orient)")
                categorie = droite.selectbox("Catégorie", CATEGORIES, index=CATEGORIES.index(categorie_defaut))
                specialite = st.text_input(
                    "Spécialité ou style (facultatif)",
                    placeholder="Cuisine orientale, vegan, jazz, gospel, magie pour enfants, feux d'artifice…"
                )
                gauche, droite = st.columns(2)
                contact = gauche.text_input("Personne à contacter")
                telephone = droite.text_input("Téléphone (ex : 06 12 34 56 78)")
                email = gauche.text_input("Email")
                lien = droite.text_input("Site ou Instagram (lien complet)")
                prix, unite, budget = st.columns(3)
                tarif = prix.number_input("Tarif indicatif (€)", min_value=0, step=10)
                unite_choisie = unite.selectbox(
                    "Unité", UNITES_TARIF, help="Par personne ou par pièce : le total pour ce dossier est calculé avec le nombre d'invités."
                )
                postes = [AUCUN] + [poste["nom"] for poste in self.ctx.budget.postes]
                poste_budget = budget.selectbox("Poste de budget", postes)
                notes = st.text_area("Notes (disponibilités, impressions…)", height=68)

                if st.form_submit_button("Ajouter au carnet et à ce dossier") and nom:
                    self.ctx.carnet.ajouter_prestataire(
                        nom, categorie, contact, telephone, email, lien,
                        tarif, None if poste_budget == AUCUN else poste_budget, notes, specialite,
                        unite_choisie, self.nombre_invites
                    )
                    st.rerun()


    def afficher_choix_dans_carnet(self):
        disponibles = {
            " · ".join(filter(None, [fiche["nom"], fiche["categorie"], fiche.get("specialite"), tarif_lisible(fiche)])): fiche
            for fiche in self.ctx.carnet.disponibles()
        }

        if not disponibles:
            return

        with st.expander("Choisir dans le carnet commun", icon=":material/menu_book:"):
            choix = st.selectbox("Prestataire", list(disponibles))

            if st.button("Ajouter à ce dossier", icon=":material/add:"):
                self.ctx.carnet.selectionner(disponibles[choix]["id"], nombre_invites=self.nombre_invites)
                st.rerun()


    def afficher_prestataires(self):
        st.caption("Le carnet est commun à tous vos dossiers ; le statut, le tarif et le poste de budget sont propres à ce dossier.")

        if not self.ctx.carnet.prestataires:
            design.vide("Aucun prestataire dans ce dossier. Choisissez-en dans le carnet commun ou ajoutez-en un nouveau.")
        else:
            self.afficher_resume_carnet()

        doubles = [double for double in doubles_reservations() if double["date"] == self.ctx.fiche_evenement.donnees["date"]]

        for categorie, membres in self.ctx.carnet.par_categorie().items():
            design.titre_section(categorie)

            for prestataire in membres:
                self.afficher_prestataire(prestataire, doubles)

        self.afficher_choix_dans_carnet()
        self.afficher_prestataire_form()
