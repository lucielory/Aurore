import uuid
from html import escape

import streamlit as st

from metier.devis import date_lisible
from metier.messages import MODIFIABLES, TYPES_MESSAGE, destinataire_clients, destinataire_prestataire, suggestion
from ui import composants, design
from ui.commun import resume_contexte
from ui.contexte import Vue


ETIQUETTES = {
    "à préparer": ("info", "schedule"),
    "brouillon": ("neutre", "edit_note"),
    "à valider": ("attention", "rate_review"),
    "validé": ("ok", "task_alt")
}


CONSIGNE_RELECTURE = "Rien ne part sans votre validation : relisez, corrigez si besoin, puis validez."

CONSIGNE_ENVOI = "Ces boutons ouvrent WhatsApp ou votre messagerie avec le texte prêt : c'est vous qui envoyez."


def texte_html(texte):
    return escape(texte).replace("\n", "<br>")


def entete_message(message, statut, detail=""):
    etat, symbole = ETIQUETTES[statut]
    meta = " · ".join(filter(None, [f"Pour {message['destinataire']}", detail]))
    design.afficher_html(
        f'<div class="entete-message"><div>{design.titre_carte_html(TYPES_MESSAGE[message["type"]])}'
        f'<p class="meta">{escape(meta)}</p></div>{design.tag_html(statut, etat, symbole)}</div>'
    )


def actions(cle):
    return st.container(key=f"actions-message-{cle}", horizontal=True, vertical_alignment="center")


class VueMessages(Vue):
    def ecrire(self, message, consigne=""):
        with st.spinner("AURORE rédige le message…"):
            return self.ctx.agent.rediger_message(
                TYPES_MESSAGE[message["type"]],
                message["destinataire"],
                message.get("contexte") or {},
                self.ctx.infos_pour_destinataire(message["prestataire_id"]),
                consigne
            )


    def rediger(self, suggestion_message, consigne=""):
        self.ctx.messagerie.ajouter(suggestion_message, self.ecrire(suggestion_message, consigne))
        st.rerun()


    def reecrire(self, message):
        self.ctx.messagerie.reecrire(message["id"], self.ecrire(message))
        st.rerun()


    def changer_statut_message(self, message, statut):
        self.ctx.messagerie.changer_statut(message["id"], statut)
        st.rerun()


    def marquer_envoye(self, message):
        self.ctx.messagerie.changer_statut(message["id"], "envoyé")
        self.ctx.fiche_evenement.ajouter_echange(
            "Message",
            f"**{TYPES_MESSAGE[message['type']]}** envoyé à {message['destinataire']} :\n\n{message['contenu']}"
        )

        prestataire = self.ctx.carnet.trouver(message["prestataire_id"])

        if message["type"] == "demande_devis" and prestataire:
            self.ctx.changer_statut_prestataire(prestataire, "Devis demandé")

        st.rerun()


    def afficher_suggestion(self, suggestion_message):
        cle = suggestion_message["cle"]

        with design.carte(f"preparer-{cle}"):
            detail = resume_contexte(suggestion_message["contexte"])
            entete_message(suggestion_message, "à préparer", "" if detail == suggestion_message["destinataire"] else detail)

            with actions(f"preparer-{cle}"):
                if st.button("Rédiger avec AURORE", icon=":material/edit:", type="primary", key=f"rediger_{cle}"):
                    self.rediger(suggestion_message)

                if st.button("Ignorer", type="tertiary", key=f"ignorer_{cle}"):
                    self.ctx.messagerie.ajouter(suggestion_message, "", "annulé")
                    st.rerun()


    def afficher_suggestions(self, suggestions):
        design.titre_section("À préparer")

        if not suggestions:
            design.vide("Rien à préparer pour l'instant.")
            return

        with st.container(key="liste-a-preparer"):
            for suggestion_message in suggestions:
                self.afficher_suggestion(suggestion_message)


    def afficher_a_relire(self, message):
        with design.carte(f"relire-{message['id']}"):
            entete_message(message, message["statut"])
            contenu = st.text_area(
                "Message", value=message["contenu"], height=180, label_visibility="collapsed",
                key=f"contenu_{message['id']}_{hash(message['contenu'])}"
            )

            if contenu != message["contenu"]:
                self.ctx.messagerie.modifier_contenu(message["id"], contenu)

            with actions(f"relire-{message['id']}"):
                if message["statut"] == "brouillon":
                    if st.button("Prêt à relire", icon=":material/rate_review:", type="primary", key=f"relire_{message['id']}"):
                        self.changer_statut_message(message, "à valider")
                elif st.button("Valider", icon=":material/task_alt:", type="primary", key=f"valider_{message['id']}"):
                    self.changer_statut_message(message, "validé")

                if st.button("Réécrire avec AURORE", icon=":material/refresh:", key=f"reecrire_{message['id']}"):
                    self.reecrire(message)

                if st.button("Annuler", type="tertiary", key=f"annuler_{message['id']}"):
                    self.changer_statut_message(message, "annulé")


    def afficher_a_valider(self, messages):
        design.titre_section("À relire et valider")
        design.afficher_html(f'<p class="consigne-messages ciel-masque">{CONSIGNE_RELECTURE}</p>')

        if not messages:
            design.vide("Aucun message à relire.")

        for message in messages:
            self.afficher_a_relire(message)


    def afficher_a_envoyer(self, message):
        type_message = TYPES_MESSAGE[message["type"]]

        with design.carte(f"envoyer-{message['id']}"):
            entete_message(message, "validé")
            design.afficher_html(f'<div class="lettre">{texte_html(message["contenu"])}</div>')

            if not (message["telephone"] or message["email"]):
                design.bandeau(
                    f"sans-contact-{message['id']}", "attention", "Pas de téléphone ni d'email",
                    "pour ce destinataire : copiez le message ou complétez sa fiche."
                )
            else:
                composants.afficher_boutons_contact(message["telephone"], message["email"], message=message["contenu"], sujet=type_message)
                design.afficher_html(f'<p class="consigne-messages">{CONSIGNE_ENVOI}</p>')

            with actions(f"envoyer-{message['id']}"):
                if st.button("Marquer comme envoyé", icon=":material/check_circle:", type="primary", key=f"envoye_{message['id']}"):
                    self.marquer_envoye(message)

                if st.button("Modifier", icon=":material/edit:", key=f"modifier_{message['id']}"):
                    self.changer_statut_message(message, "brouillon")

                if st.button("Annuler", type="tertiary", key=f"annuler_{message['id']}"):
                    self.changer_statut_message(message, "annulé")


    def afficher_valides(self, messages):
        design.titre_section("Validés, à envoyer")

        if not messages:
            design.vide("Aucun message validé en attente d'envoi.")

        for message in messages:
            self.afficher_a_envoyer(message)


    def afficher_message_libre(self):
        destinataires = [destinataire_clients(self.ctx.fiche_evenement.donnees)] + [
            destinataire_prestataire(prestataire) for prestataire in self.ctx.carnet.prestataires
        ]
        par_nom = {destinataire["destinataire"]: destinataire for destinataire in destinataires}

        with st.expander("Écrire un message libre", icon=":material/edit:"):
            with st.form("form_message_libre", clear_on_submit=True):
                choix = st.selectbox("Destinataire", list(par_nom))
                consigne = st.text_area("Que voulez-vous lui dire ?")
                avec_aurore, moi_meme = st.columns(2)
                rediger = avec_aurore.form_submit_button("Rédiger avec AURORE", icon=":material/auto_awesome:")
                ecrire = moi_meme.form_submit_button("Garder mon texte en brouillon", icon=":material/edit_note:")

                if consigne and (rediger or ecrire):
                    nouveau = suggestion(f"libre_{uuid.uuid4().hex[:8]}", "libre", par_nom[choix], {})

                    if rediger:
                        self.rediger(nouveau, f"Ce que le message doit dire : {consigne}")

                    self.ctx.messagerie.ajouter(nouveau, consigne, "brouillon")
                    st.rerun()


    def afficher_historique_messages(self):
        for statut, titre, icone in [("envoyé", "Envoyés", "send"), ("annulé", "Annulés", "cancel")]:
            messages = [message for message in self.ctx.messagerie.par_statut(statut) if message["contenu"]]

            if messages:
                with st.expander(f"{titre} ({len(messages)})", icon=f":material/{icone}:"):
                    design.afficher_html("".join(
                        f'<div class="archive-message"><p class="titre">{escape(TYPES_MESSAGE[message["type"]])} → {escape(message["destinataire"])}</p>'
                        f'<p class="meta">{escape(date_lisible(message["date"]))}</p><p class="contenu">{texte_html(message["contenu"])}</p></div>'
                        for message in reversed(messages)
                    ))


    def afficher_messages(self, suggestions):
        a_valider = self.ctx.messagerie.par_statut(*MODIFIABLES)
        valides = self.ctx.messagerie.par_statut("validé")

        with st.container(key="messages-outils"):
            st.toggle(
                "Indiquer aux prestataires l'enveloppe prévue pour leur poste",
                key="donner_enveloppe",
                help="Désactivé : aucun montant n'est donné, le prestataire propose son prix."
            )

        if suggestions or a_valider or valides:
            self.afficher_suggestions(suggestions)
            self.afficher_a_valider(a_valider)
            self.afficher_valides(valides)
        else:
            design.vide("Les messages à préparer et à valider arriveront ici, comme du courrier.", "Aucun message en attente")

        self.afficher_message_libre()
        self.afficher_historique_messages()
