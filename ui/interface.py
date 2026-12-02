import streamlit as st
from groq import APIError

from config.evenements import CHAMPS_ESSENTIELS, libelle_evenement
from config.profils import ORGANISATEUR, PRESTATAIRE
from donnees.dossiers import libelle_court
from llm.agent import PROFILS
from metier.devis import date_lisible
from metier.messages import MODIFIABLES, detecter_messages
from metier.statistiques import statistiques_du_client
from textes import (
    ACCUEILS,
    CHAMPS_DOSSIER_PRESTATAIRE,
    ERREUR_LIEN,
    LIBELLES_PROFIL,
    LIBELLES_SECTIONS,
    ONGLETS,
    PAGES_GLOBALES,
    PAGES_SANS_DOSSIER,
    message_erreur,
    noms_courts,
    pluriel,
)
from ui import design
from ui.accueil import VueAccueil
from ui.barre import VueBarre
from ui.budget import VueBudget
from ui.clients import VueClients
from ui.commun import (
    ESPACES,
    PROFILS_ACTIFS,
    SECTIONS,
    SECTIONS_ACTIVES,
    afficher_tuiles,
    details_dossier,
    fermer_dossier,
    nouveau_dossier,
    ouvrir_messages,
    ouvrir_nouveau_dossier,
    ouvrir_onglet,
    pages_du_menu,
)
from ui.connexion import VueConnexion
from ui.contexte import Vue
from ui.design import icone, sans_icone
from ui.discussion import VueDiscussion
from ui.documents import VueDocuments
from ui.fiche import VueFiche
from ui.habillage import DOSSIER_VIDE, DOSSIER_VIDE_PARTAGE, compte_a_rebours, details_dossier_html, jours_restants, nom_organisateur, salutation
from ui.inspiration import VueInspiration
from ui.invites import VueInvites
from ui.messages import VueMessages
from ui.planning import VuePlanning
from ui.prestataires import VueCarnetCommun, VuePrestataires
from ui.statistiques import VueStatistiques
from ui.vues_partagees import VuesPartagees


class InterfaceUtilisateur(Vue):
    def details_pour_prestataire(self, donnees):
        masques = {
            "allergies_interdits": "allergies",
            "preferences_musicales": "musique",
            "materiel_technique": "technique"
        }
        return {
            cle: libelle for cle, libelle in details_dossier(donnees, prive=False).items()
            if masques.get(cle, "toujours") in self.ctx.infos_utiles() | {"toujours"}
        }


    def afficher_choix_dossier(self):
        identifiants = list(self.ctx.dossiers)
        ouverte = self.page_ouverte()
        actif = self.ctx.dossiers.get(self.ctx.dossier_id) if self.ctx.dossier_id else None

        if actif:
            sous_ligne = " · ".join(filter(None, [libelle_evenement(actif), compte_a_rebours(jours_restants(actif.get("date")))]))
            carte = design.carte_dossier_html(noms_courts(actif.get("noms")), libelle_court(actif), sous_ligne)
        else:
            carte = design.carte_dossier_html("", "Choisir un client", pluriel(len(identifiants), "dossier"))

        with st.container(key="menu-dossier"):
            design.afficher_html(carte)
            choix = st.selectbox(
                "Changer de dossier", identifiants, index=identifiants.index(self.ctx.dossier_id) if self.ctx.dossier_id else None,
                placeholder="Choisir un client…", label_visibility="collapsed",
                format_func=lambda dossier_id: libelle_court(self.ctx.dossiers[dossier_id])
            )

        if self.ctx.dossier_id:
            st.button(
                "Fermer ce client", icon=":material/close:", type="tertiary", key="fermer_dossier",
                on_click=fermer_dossier, args=(ouverte if ouverte in PAGES_GLOBALES else "accueil",)
            )

        if choix and choix != self.ctx.dossier_id:
            st.session_state.dossier_actif = choix

            if ouverte in PAGES_SANS_DOSSIER:
                ouvrir_onglet(ORGANISATEUR, "fiche")

            st.rerun()


    def choisir_vue(self):
        self.ctx.profil = st.segmented_control(
            "Espace", [nom for nom in PROFILS if PROFILS_ACTIFS.get(nom, True)], default=ORGANISATEUR, key="profil", format_func=LIBELLES_PROFIL.get,
            bind="query-params", required=True
        )

        if self.ctx.profil == PRESTATAIRE and self.ctx.dossier_id and self.ctx.carnet.prestataires:
            nom = st.selectbox(
                "Prestataire", [prestataire["nom"] for prestataire in self.ctx.carnet.prestataires],
                key="prestataire_actif", label_visibility="collapsed"
            )
            self.ctx.prestataire = self.ctx.carnet.trouver_par_nom(nom)


    def pages_du_menu(self):
        return pages_du_menu(self.ctx.profil, bool(self.ctx.dossier_id))


    def page_ouverte(self):
        pages = self.pages_du_menu() or ESPACES[self.ctx.profil]
        libelles = {ONGLETS[onglet]: onglet for onglet in pages}
        return libelles.get(st.session_state.get(f"onglets_{self.ctx.profil}"), pages[0])


    def compteur_menu(self, onglet):
        if onglet != "messages" or not self.ctx.dossier_id:
            return ""

        # Le même total que le bandeau « Messages » : à préparer, à valider et validés à envoyer
        dossier = next((element for element in self.ctx.synthese["a_faire"] if element["dossier_id"] == self.ctx.dossier_id), {})
        total = sum(dossier.get(cle, 0) for cle in ("a_preparer", "relances", "a_valider", "a_envoyer"))
        return f" `{total}`" if total else ""


    def afficher_navigation(self):
        ouverte = self.page_ouverte()

        for onglet in self.pages_du_menu():
            # Accueil et Clients portent sur tous les dossiers : y aller ferme le client ouvert
            ferme = self.ctx.profil == ORGANISATEUR and onglet in PAGES_SANS_DOSSIER
            st.button(
                sans_icone(ONGLETS[onglet]) + self.compteur_menu(onglet), icon=icone(ONGLETS[onglet]), key=f"menu_{onglet}", width="stretch",
                type="primary" if onglet == ouverte else "secondary",
                on_click=fermer_dossier if ferme else ouvrir_onglet, args=(onglet,) if ferme else (self.ctx.profil, onglet)
            )


    def afficher_menu(self):
        with st.sidebar:
            design.afficher_html(design.logo_html())
            dossier = st.container()
            navigation = st.container(key="menu-navigation")

            nouveau = st.container(key="menu-nouveau")

            if not self.ctx.acces.par_lien:
                with st.container(key="menu-bas"):
                    if nom_organisateur():
                        design.profil(nom_organisateur(), LIBELLES_PROFIL[ORGANISATEUR])

                    self.choisir_vue()
                    VueConnexion(self.ctx).afficher_deconnexion()

            if self.ctx.profil == ORGANISATEUR:
                with dossier:
                    self.afficher_choix_dossier()

                nouveau.button("Nouveau dossier", icon=":material/add:", width="stretch", on_click=ouvrir_nouveau_dossier)

            with navigation:
                self.afficher_navigation()


    def afficher_entete_dossier(self):
        donnees = self.ctx.fiche_evenement.donnees
        profil = self.ctx.profil
        invites = donnees["nombre_invites"]
        details = [date_lisible(donnees["date"]), libelle_evenement(donnees), donnees["lieu"], pluriel(invites, "invité") if invites else ""]

        # L'avancement est un outil de pilotage de l'organisateur : ni le client ni le prestataire ne le voient
        if profil == ORGANISATEUR:
            avancement = statistiques_du_client(self.ctx.dossier_id, self.ctx.annuaire)
            details.append(f"Avancement {avancement['avancement']} % · {avancement['etat'].lower()}")

        design.entete_dossier(noms_courts(donnees["noms"]) or "Dossier sans nom", details, compte_a_rebours(jours_restants(donnees["date"])))
        affichage = {**donnees, "type_evenement": libelle_evenement(donnees)}

        with st.expander("Récapitulatif du dossier"):
            if profil == PRESTATAIRE:
                design.afficher_html(
                    details_dossier_html(affichage, CHAMPS_DOSSIER_PRESTATAIRE, self.details_pour_prestataire(donnees), DOSSIER_VIDE_PARTAGE)
                )
            else:
                texte_vide = DOSSIER_VIDE if profil == ORGANISATEUR else DOSSIER_VIDE_PARTAGE
                design.afficher_html(details_dossier_html(affichage, CHAMPS_ESSENTIELS, details_dossier(donnees), texte_vide))
                nombre_echanges = len(donnees["historique"])

                if nombre_echanges:
                    st.caption(f"{pluriel(nombre_echanges, 'échange')} dans l'historique")


    def afficher_notification(self, suggestions):
        a_preparer = len(suggestions)
        a_valider = len(self.ctx.messagerie.par_statut(*MODIFIABLES))
        a_envoyer = len(self.ctx.messagerie.par_statut("validé"))
        morceaux = [
            pluriel(a_preparer, "message à préparer", "messages à préparer") if a_preparer else "",
            pluriel(a_valider, "message à valider", "messages à valider") if a_valider else "",
            pluriel(a_envoyer, "message validé à envoyer", "messages validés à envoyer") if a_envoyer else ""
        ]

        if not (a_preparer or a_valider or a_envoyer):
            return

        with design.bandeau("notification", "info", "Messages", ", ".join(filter(None, morceaux)), "mail"):
            design.lien_action("Voir dans Messages", "voir-messages", ouvrir_messages, (self.ctx.profil,))


    @staticmethod
    def afficher_section(afficheur):
        try:
            afficheur()
        except APIError as erreur:
            st.error(message_erreur(erreur), icon=":material/cloud_off:")


    @staticmethod
    def sections(onglet):
        return [section for section in SECTIONS.get(onglet, [onglet]) if SECTIONS_ACTIVES.get(section, True)]


    def afficher_page(self, afficheurs):
        profil, onglet = self.ctx.profil, self.page_ouverte()
        sections = self.sections(onglet)

        if len(sections) == 1:
            self.afficher_section(afficheurs[sections[0]])
            return

        panneaux = st.tabs(
            [sans_icone(LIBELLES_SECTIONS[section]) for section in sections],
            key=f"sections_{profil}_{onglet}", on_change="rerun"
        )

        for section, panneau in zip(sections, panneaux, strict=True):
            if panneau.open:
                with panneau:
                    self.afficher_section(afficheurs[section])


    @staticmethod
    def ouvrir_dialogue_si_demande():
        if st.session_state.get("ouvrir_nouveau_dossier"):
            nouveau_dossier()


    def afficher_sans_dossier(self):
        if self.ctx.profil != ORGANISATEUR:
            VueBarre(self.ctx).afficher()
            design.vide("Revenez à la vue Organisateur et ouvrez un client pour voir ce qu'il voit.", "Aucun client ouvert")
            return

        afficheurs = {
            "accueil": VueAccueil(self.ctx).afficher_tableau_de_bord,
            "liste_clients": VueClients(self.ctx).afficher_clients,
            "prestataires": VueCarnetCommun(self.ctx).afficher_carnet,
            "statistiques": VueStatistiques(self.ctx).afficher_statistiques
        }

        with st.container(key="page"):
            VueBarre(self.ctx).afficher(self.ctx.synthese["a_faire"])
            self.afficher_section(afficheurs[self.page_ouverte()])


    def afficher_premier_dossier(self):
        titre, intro = ACCUEILS[ORGANISATEUR]
        VueBarre(self.ctx).afficher()
        design.afficher_html(design.logo_html())
        design.grand_titre(titre, salutation(), intro)
        afficher_tuiles("tuiles", ouvrir_nouveau_dossier)
        # Sans aucun dossier, l'accueil n'est pas accessible : on garde ici le moyen de remettre la démonstration
        VueAccueil(self.ctx).afficher_demo()


    def lancer(self):
        if self.ctx.acces.par_lien:
            if self.ctx.lien_perime():
                st.error(ERREUR_LIEN, icon=":material/link_off:")
                return

            self.ctx.appliquer_lien()

        if not self.ctx.dossiers:
            self.afficher_premier_dossier()
            self.ouvrir_dialogue_si_demande()
            return

        self.afficher_menu()
        profil = self.ctx.profil

        if not self.ctx.dossier_id:
            self.afficher_sans_dossier()
            self.ouvrir_dialogue_si_demande()
            return

        if profil == PRESTATAIRE and not self.ctx.prestataire:
            VueBarre(self.ctx).afficher()
            design.vide("Ajoutez-en depuis l'espace Organisateur, onglet Prestataires.", "Aucun prestataire dans le carnet")
            return

        self.ctx.preparer_conversation()

        page = st.container(key="page")

        with st.container(key="saisie"):
            VueDiscussion(self.ctx).traiter_message(profil)

        with page:
            VueBarre(self.ctx).afficher(self.ctx.synthese["a_faire"] if profil == ORGANISATEUR else None)
            VueDiscussion(self.ctx).afficher_message_echoue(profil)
            suggestions = self.ctx.messagerie.a_preparer(
                detecter_messages(self.ctx.fiche_evenement.donnees, self.ctx.carnet, self.ctx.agenda, self.ctx.budget)
            )

            if self.page_ouverte() not in PAGES_SANS_DOSSIER:
                self.afficher_entete_dossier()

                if profil == ORGANISATEUR and self.page_ouverte() != "messages":
                    self.afficher_notification(suggestions)

            self.afficher_page({
                "accueil": VueAccueil(self.ctx).afficher_tableau_de_bord,
                "liste_clients": VueClients(self.ctx).afficher_clients,
                "statistiques": VueStatistiques(self.ctx).afficher_statistiques,
                "recap": VuesPartagees(self.ctx).afficher_recap_client,
                "budget_client": VuesPartagees(self.ctx).afficher_budget_client,
                "invitations": VuesPartagees(self.ctx).afficher_invitations,
                "agenda_prestataire": VuesPartagees(self.ctx).afficher_agenda_prestataire,
                "devis_prestataire": lambda: VuesPartagees(self.ctx).afficher_devis_prestataire(profil),
                "discussion": lambda: VueDiscussion(self.ctx).afficher_discussion(profil),
                "a_envoyer": lambda: VueMessages(self.ctx).afficher_messages(suggestions),
                "fiche": VueFiche(self.ctx).afficher_fiche_client,
                "evenement": VuesPartagees(self.ctx).afficher_evenement,
                "invites": VueInvites(self.ctx).afficher_invites,
                "prestataires": VuePrestataires(self.ctx).afficher_prestataires,
                "documents": VueDocuments(self.ctx).afficher_documents,
                "budget": VueBudget(self.ctx).afficher_budget,
                "devis": lambda: VueBudget(self.ctx).afficher_devis(profil),
                "agenda": VuePlanning(self.ctx).afficher_agenda,
                "deroule": VuePlanning(self.ctx).afficher_deroule,
                "plan_salle": VuePlanning(self.ctx).afficher_plan_salle,
                "salle_3d": VuePlanning(self.ctx).afficher_salle_3d,
                "moodboard": VueInspiration(self.ctx).afficher_moodboard,
                "adresses": VueInspiration(self.ctx).afficher_adresses,
                "photos": VueInspiration(self.ctx).afficher_photos,
                "droit_image": lambda: VueInspiration(self.ctx).afficher_droit_image(profil),
                "avis": lambda: VueInspiration(self.ctx).afficher_avis(profil),
                "instagram": VueInspiration(self.ctx).afficher_instagram
            })

        self.ouvrir_dialogue_si_demande()
