from datetime import date
from html import escape

import streamlit as st

from config.evenements import CHAMPS_SPECIFIQUES, TYPES_EVENEMENT, champs_masques, cle_type, type_du_dossier
from config.profils import ORGANISATEUR
from donnees.dossiers import libelle_dossier
from donnees.dossiers import supprimer as supprimer_dossier
from metier.devis import date_lisible
from metier.invites import entier
from metier.rgpd import PERIMETRES_IMAGE, TEXTE_CONSENTEMENT_SANTE, consentement, consentement_a_renouveler, exporter
from textes import CHAMPS_LISTES, SOURCES_ECHANGE, formater_nom
from ui import design
from ui.commun import FORMAT_DATE, OUI_NON, lire_date, personnes_du_dossier, texte_vers_liste
from ui.connexion import VueConnexion
from ui.contexte import Vue
from ui.index_documents import nettoyer_index


def sous_titre(texte, aide=""):
    aide_html = f'<span class="aide">{escape(aide)}</span>' if aide else ""
    design.afficher_html(f'<p class="fiche-sous-titre" role="heading" aria-level="3">{escape(texte)}{aide_html}</p>')


def en_colonnes(elements, nombre):
    for index, element in enumerate(elements):
        if index % nombre == 0:
            colonnes = st.columns(nombre, vertical_alignment="bottom")

        yield element, colonnes[index % nombre]


class VueFiche(Vue):
    def afficher_type_evenement(self):
        donnees = self.ctx.fiche_evenement.donnees
        actuel = cle_type(donnees["type_evenement"])
        version = st.session_state.get("version_type", 0)
        choix = st.segmented_control(
            "Type d'événement", list(TYPES_EVENEMENT), default=actuel,
            format_func=lambda cle: TYPES_EVENEMENT[cle]["libelle"], key=f"type_{self.ctx.dossier_id}_{actuel}_{version}"
        )

        if not choix or choix == actuel:
            return

        masques = champs_masques(donnees, choix)

        with st.container(key="fiche-changement-type"):
            st.warning(
                f"Passer ce dossier de « {TYPES_EVENEMENT[actuel]['libelle']} » à « {TYPES_EVENEMENT[choix]['libelle']} » ?",
                icon=":material/swap_horiz:"
            )

            if masques:
                st.caption(
                    f"Ces champs seront masqués, pas supprimés : ils réapparaîtront si vous revenez au type "
                    f"{TYPES_EVENEMENT[actuel]['libelle']}. {', '.join(masques)}."
                )

            with st.container(horizontal=True):
                if st.button("Confirmer le changement", icon=":material/check:", type="primary"):
                    self.ctx.fiche_evenement.changer_type(choix)
                    st.rerun()

                if st.button("Annuler", icon=":material/close:", type="tertiary"):
                    st.session_state.version_type = version + 1
                    st.rerun()


    @staticmethod
    def champ_specifique(conteneur, cle, valeur):
        libelle, genre, aide = CHAMPS_SPECIFIQUES[cle]

        if genre == "texte":
            return conteneur.text_input(libelle, value=valeur or "", help=aide) or None

        if genre == "nombre":
            return conteneur.number_input(libelle, min_value=0, step=1, value=entier(valeur) or None, help=aide)

        if genre == "date":
            jour = conteneur.date_input(libelle, value=lire_date(valeur), help=aide, format=FORMAT_DATE)
            return str(jour) if jour else None

        if genre == "oui_non":
            choix = conteneur.selectbox(libelle, list(OUI_NON), index=list(OUI_NON.values()).index(valeur if isinstance(valeur, bool) else None), help=aide)
            return OUI_NON[choix]

        return texte_vers_liste(conteneur.text_area(libelle, value=", ".join(valeur), height=96, help=aide))


    def afficher_fiche_form(self):
        donnees = self.ctx.fiche_evenement.donnees
        type_evenement = type_du_dossier(donnees)
        simples = [cle for cle in type_evenement["champs"] if CHAMPS_SPECIFIQUES[cle][1] != "liste"]
        listes_du_type = [cle for cle in type_evenement["champs"] if CHAMPS_SPECIFIQUES[cle][1] == "liste"]

        with st.form("form_fiche", border=False):
            sous_titre("Contact")
            gauche, milieu, droite = st.columns(3)
            noms = gauche.text_input(type_evenement["personnes"], value=donnees["noms"] or "")
            telephone = milieu.text_input("Téléphone du client", value=donnees["telephone"] or "")
            email = droite.text_input("Email du client", value=donnees["email"] or "")

            sous_titre("L'événement")
            gauche, milieu, droite = st.columns(3)
            date_evenement = gauche.date_input("Date de l'événement", value=lire_date(donnees["date"]), format=FORMAT_DATE)
            lieu = milieu.text_input("Lieu", value=donnees["lieu"] or "")
            theme = droite.text_input("Thème", value=donnees["theme"] or "")
            gauche, milieu, _ = st.columns(3)
            budget = gauche.number_input("Budget (€)", min_value=0, step=500, value=int(donnees["budget"]) if donnees["budget"] else None)
            invites = milieu.number_input("Nombre d'invités", min_value=0, step=5, value=int(donnees["nombre_invites"]) if donnees["nombre_invites"] else None)

            sous_titre(f"Détails : {type_evenement['libelle'].lower()}")
            specifiques = {cle: self.champ_specifique(colonne, cle, donnees[cle]) for cle, colonne in en_colonnes(simples, 3)}

            sous_titre("Goûts et contraintes", "Pour les listes, séparez les éléments par des virgules.")
            elements = [*CHAMPS_LISTES, *listes_du_type]
            colonnes = dict(en_colonnes(elements, 2))
            listes = {cle: colonnes[cle].text_area(CHAMPS_LISTES[cle], value=", ".join(donnees[cle]), height=96) for cle in CHAMPS_LISTES}
            specifiques |= {cle: self.champ_specifique(colonnes[cle], cle, donnees[cle]) for cle in listes_du_type}

            if st.form_submit_button("Enregistrer la fiche", icon=":material/check:", type="primary"):
                nouvelle_fiche = {
                    **specifiques,
                    "noms": noms or None,
                    "telephone": telephone or None,
                    "email": email or None,
                    "date": str(date_evenement) if date_evenement else None,
                    "lieu": lieu or None,
                    "budget": budget,
                    "nombre_invites": invites,
                    "theme": theme or None
                }

                for cle, texte in listes.items():
                    nouvelle_fiche[cle] = texte_vers_liste(texte)

                self.ctx.fiche_evenement.remplacer(nouvelle_fiche)
                st.rerun()


    def afficher_honoraires(self):
        donnees = self.ctx.fiche_evenement.donnees
        design.titre_section("Mes honoraires")

        with design.carte("fiche-honoraires"), st.form(f"form_honoraires_{self.ctx.dossier_id}"):
            gauche, droite = st.columns(2)
            montant = gauche.number_input(
                "Honoraires convenus (€)", min_value=0, step=100, value=entier(donnees["honoraires"]) or None,
                help="Ce que le client vous paie pour l'organisation, hors budget de l'événement."
            )
            encaisse = droite.number_input(
                "Déjà encaissé (€)", min_value=0, step=100, value=entier(donnees["honoraires_encaisses"]) or None
            )
            st.caption("Visible par vous seul·e : jamais montré au client ni envoyé à l'IA.")

            if st.form_submit_button("Enregistrer les honoraires", icon=":material/save:"):
                self.ctx.fiche_evenement.definir_honoraires(montant, encaisse)
                st.rerun()


    @staticmethod
    def tete_echange_html(echange):
        jour = date.fromisoformat(echange["date"]).strftime("%d/%m/%Y")
        return f'<p class="echange-tete"><b>{escape(echange["source"])}</b><time class="chiffre">{jour}</time></p>'


    def afficher_historique(self):
        design.titre_section(":material/history: Historique des échanges")

        if self.ctx.agent.lire_historique() and st.button("Ajouter un résumé de la discussion avec AURORE", icon=":material/summarize:"):
            with st.spinner("AURORE résume la discussion…"):
                resume = self.ctx.agent.resumer_conversation()

            self.ctx.fiche_evenement.ajouter_echange("Discussion avec AURORE", resume)
            st.rerun()

        with st.expander("Noter un échange (rendez-vous, appel, message…)", icon=":material/add:"):
            with st.form("form_echange", clear_on_submit=True):
                source = st.selectbox("Type d'échange", SOURCES_ECHANGE)
                resume = st.text_area("Ce qui a été dit ou décidé")

                if st.form_submit_button("Ajouter à l'historique") and resume:
                    self.ctx.fiche_evenement.ajouter_echange(source, resume)
                    st.rerun()

        historique = self.ctx.fiche_evenement.donnees["historique"]

        if not historique:
            with design.carte("fiche-historique-vide"):
                design.vide("Notez un rendez-vous, un appel ou un message : il s'affichera ici, du plus récent au plus ancien.", "Aucun échange pour l'instant")

        for index, echange in reversed(list(enumerate(historique))):
            with design.carte(f"echange-{index}"):
                design.afficher_html(self.tete_echange_html(echange))
                st.markdown(echange["resume"])


    def afficher_consentement_sante(self):
        donnees = self.ctx.fiche_evenement.donnees
        accord = donnees["consentement_sante"] or {}
        accorde = st.toggle(TEXTE_CONSENTEMENT_SANTE, value=bool(accord.get("accorde")), key=f"sante_{self.ctx.dossier_id}_{accord.get('accorde')}")

        if accorde != bool(accord.get("accorde")):
            self.ctx.fiche_evenement.definir_consentement("consentement_sante", consentement(accorde))
            st.rerun()

        if accord:
            st.caption(f"{'Accordé' if accord['accorde'] else 'Retiré'} le {date_lisible(accord['date'])}.")

        if consentement_a_renouveler(donnees):
            st.info(
                "Cet accord a été donné pour le traiteur uniquement. Pour partager aussi les allergies avec le pâtissier "
                "ou le chocolatier, demandez au client puis renouvelez l'accord.", icon=":material/update:"
            )

            if st.button("Le client accepte aussi pour le pâtissier", icon=":material/check:"):
                self.ctx.fiche_evenement.definir_consentement("consentement_sante", consentement(True))
                st.rerun()

        if donnees["allergies_interdits"] and not accorde:
            st.warning(
                "Des allergies sont notées sans l'accord du client : elles restent visibles par vous seul·e, "
                "ne sont envoyées ni aux prestataires ni à l'IA.", icon=":material/lock:"
            )


    @staticmethod
    def ligne_consentement_html(element):
        etat = "attention" if element["perimetre"] == PERIMETRES_IMAGE[0] else "ok"
        return (
            f'<p class="consentement-ligne"><b>{escape(element["personne"])}</b>{design.tag_html(element["perimetre"], etat)}'
            f'<span class="date">recueilli le {escape(date_lisible(element["date"]))}</span></p>'
        )


    def afficher_consentements_image(self):
        consentements = self.ctx.fiche_evenement.donnees["droit_image"]

        for index, element in enumerate(consentements):
            with st.container(key=f"consentement-image-{index}", horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                design.afficher_html(self.ligne_consentement_html(element))

                if self.ctx.profil == ORGANISATEUR and st.button("Retirer", key=f"retirer_image_{index}", type="tertiary"):
                    self.ctx.fiche_evenement.definir_consentement("droit_image", consentements[:index] + consentements[index + 1:])
                    st.rerun()

        if not consentements:
            design.vide("Aucun consentement de droit à l'image enregistré : seules les photos de décor sont publiables.")

        if self.ctx.profil != ORGANISATEUR:
            return

        with st.form(f"form_droit_image_{self.ctx.dossier_id}", clear_on_submit=True):
            personnes = personnes_du_dossier(self.ctx.fiche_evenement.donnees)
            gauche, milieu, droite = st.columns([2, 2, 1])
            personne = gauche.selectbox("Personne", personnes + ["Autre (préciser)"]) if personnes else "Autre (préciser)"
            autre = gauche.text_input("Nom") if not personnes else ""
            perimetre = milieu.selectbox("Périmètre accepté", PERIMETRES_IMAGE, index=len(PERIMETRES_IMAGE) - 1)
            jour = droite.date_input("Date", value=date.today(), format=FORMAT_DATE)
            precision = st.text_input("Si « Autre », nom de la personne") if personnes else ""

            if st.form_submit_button("Enregistrer le consentement", icon=":material/verified_user:"):
                nom = formater_nom(autre or precision if personne == "Autre (préciser)" else personne)

                if nom:
                    autres = [element for element in consentements if element["personne"] != nom]
                    self.ctx.fiche_evenement.definir_consentement(
                        "droit_image", autres + [{"personne": nom, "perimetre": perimetre, "date": str(jour)}]
                    )
                    st.rerun()


    def retirer_dossier(self):
        supprimer_dossier(self.ctx.dossier_id)
        nettoyer_index()

        for cle in [cle for cle in st.session_state if self.ctx.dossier_id in str(cle)]:
            del st.session_state[cle]

        st.session_state.dossier_actif = None
        self.ctx.agenda.charger()


    def afficher_suppression(self):
        with st.container(key="fiche-suppression"):
            sous_titre("Supprimer ce dossier")
            st.caption(
                "Supprime définitivement la fiche, l'historique, le budget, les devis, les invités, les messages, "
                "les documents, les photos et les rendez-vous de ce client. Cette action est irréversible : exportez d'abord si besoin."
            )
            confirme = st.checkbox(f"Je confirme la suppression définitive du dossier « {libelle_dossier(self.ctx.fiche_evenement.donnees)} »")
            st.button(
                "Supprimer définitivement", icon=":material/delete_forever:",
                disabled=not confirme, on_click=self.retirer_dossier
            )


    def afficher_donnees_client(self):
        with st.expander("Données personnelles du client (RGPD)", icon=":material/shield_person:"):
            st.download_button(
                "Exporter toutes les données de ce client (JSON)", icon=":material/download:",
                data=exporter(self.ctx.dossier_id), file_name=f"aurore-dossier-{self.ctx.dossier_id}.json", mime="application/json"
            )
            self.afficher_suppression()


    def afficher_fiche_client(self):
        design.titre_section("Fiche")

        with design.carte("fiche"):
            self.afficher_type_evenement()
            self.afficher_fiche_form()

        if self.ctx.profil == ORGANISATEUR:
            self.afficher_honoraires()

        design.titre_section(":material/verified_user: Consentements")

        with design.carte("fiche-sante"):
            sous_titre("Données de santé")
            self.afficher_consentement_sante()

        with design.carte("fiche-image"):
            sous_titre("Droit à l'image")
            self.afficher_consentements_image()

        self.afficher_historique()
        design.titre_section("Partage et données")

        with st.container(key="fiche-acces"):
            VueConnexion(self.ctx).afficher_acces_prives()
            self.afficher_donnees_client()
