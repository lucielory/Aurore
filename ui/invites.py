import uuid
from html import escape

import pandas as pd
import streamlit as st

from metier.invites import (
    GROUPES,
    STATUTS_INVITE,
    etiquettes_csv,
    generer_faire_part_pdf,
    lire_contacts,
    message_personnel,
    nettoyer,
    par_courrier,
)
from metier.messages import destinataire_prestataire, suggestion
from metier.rgpd import peut_recevoir_sante, recap_sans_sante, recoit_donnees_sante
from textes import pluriel
from ui import composants, design
from ui.commun import COLONNES_INVITES, CONFIG_COLONNES_INVITES
from ui.contexte import Vue
from ui.messages import VueMessages


def barre_reponses_html(compteurs):
    total = sum(compteurs.values())
    confirmes, en_attente, a_inviter, declines = (compteurs[statut] for statut in ["Confirmé", "Invité", "À inviter", "Décliné"])
    resume = (
        f"Sur {pluriel(total, 'invité')} : {pluriel(confirmes, 'confirmé')}, {en_attente} en attente de réponse, "
        f"{a_inviter} à inviter, {pluriel(declines, 'décliné')}"
    )
    legende = [pluriel(confirmes, "confirmé"), f"{en_attente} en attente de réponse", f"{a_inviter} à inviter"]

    return (
        f'<div class="barre-reponses" role="img" aria-label="{escape(resume)}" '
        f'style="--confirmes:{100 * confirmes / total:.1f}%;--en-attente:{100 * en_attente / total:.1f}%">'
        '<span class="confirmes"></span><span class="en-attente"></span></div>'
        f'<p class="legendes">{"".join(f"<span>{escape(texte)}</span>" for texte in legende)}</p>'
    )


def cellule_html(balise, contenu, nombre):
    classe = ' class="nombre chiffre"' if nombre else ""
    return f"<{balise}{classe}>{contenu}</{balise}>"


def tableau_html(legende, entetes, lignes, nombres=False):
    derniere = len(entetes) - 1
    tete = "".join(cellule_html("th", escape(entete), nombres and rang == derniere) for rang, entete in enumerate(entetes))
    corps = "".join(
        "<tr>" + "".join(cellule_html("td", cellule, nombres and rang == derniere) for rang, cellule in enumerate(ligne)) + "</tr>"
        for ligne in lignes
    )

    return (
        f'<table class="tableau tableau-invites ciel-masque"><caption>{escape(legende)}</caption>'
        f"<thead><tr>{tete}</tr></thead><tbody>{corps}</tbody></table>"
    )


class VueInvites(Vue):
    def apres_modif_invites(self):
        st.session_state.version_invites += 1
        st.rerun()


    def afficher_compteurs_invites(self):
        liste = self.ctx.liste_invites
        compteurs = liste.compter_par_statut()
        prevus = self.ctx.fiche_evenement.donnees.get("nombre_invites")
        detail = " · ".join(filter(None, [
            f"dont {pluriel(liste.personnes(['Confirmé']), 'confirmée')}",
            pluriel(prevus, "invité prévu", "invités prévus") if prevus else ""
        ]))
        design.afficher_html(design.bloc_chiffres_html(
            "Personnes attendues", liste.personnes(["Invité", "Confirmé"]), {statut: compteurs[statut] for statut in STATUTS_INVITE},
            detail, barre_reponses_html(compteurs), "chiffres-invites", "Réponses des invités"
        ))


    def afficher_import_contacts(self):
        with st.expander("Importer des contacts (.vcf ou .csv)"):
            st.caption(
                "Depuis votre téléphone ou Google Contacts : Exporter → fichier .vcf ou .csv. "
                "Rien n'est importé sans votre confirmation : seuls le nom, le téléphone, l'email et l'adresse postale sont repris."
            )
            fichier = st.file_uploader("Fichier de contacts (VCF ou CSV)", type=["vcf", "csv"])

            if not fichier:
                return

            contacts = lire_contacts(fichier.name, fichier.getvalue())
            nouveaux = self.ctx.liste_invites.a_importer(contacts)
            st.markdown(
                f"**{pluriel(len(nouveaux), 'contact à importer', 'contacts à importer')}**"
                + (f" · {pluriel(len(contacts) - len(nouveaux), 'doublon ignoré', 'doublons ignorés')}" if len(contacts) > len(nouveaux) else "")
            )
            st.dataframe(
                pd.DataFrame(nouveaux, columns=["nom", "telephone", "email", "adresse"]),
                column_config={"nom": "Nom", "telephone": "Téléphone", "email": "Email", "adresse": "Adresse postale"},
                hide_index=True, width="stretch"
            )
            groupe = st.selectbox("Groupe à attribuer", GROUPES)

            if nouveaux and st.button(f"Importer {pluriel(len(nouveaux), 'contact')}", icon=":material/person_add:", type="primary"):
                importes = self.ctx.liste_invites.importer(contacts, groupe)
                st.session_state.message_import = f"{pluriel(importes, 'contact importé', 'contacts importés')} dans le groupe {groupe}."
                self.apres_modif_invites()

        if "message_import" in st.session_state:
            st.success(st.session_state.pop("message_import"), icon=":material/check_circle:")


    def afficher_table_invites(self):
        st.caption("Modifiez directement le tableau. Ajoutez une ligne tout en bas, supprimez en cochant à gauche.")

        with st.container(key="invites-tableau"):
            composants.editer_tableau(
                "invites", self.ctx.liste_invites.invites, COLONNES_INVITES, CONFIG_COLONNES_INVITES,
                nettoyer, self.ctx.liste_invites.remplacer
            )


    def afficher_liste(self):
        if self.ctx.liste_invites.invites:
            self.afficher_compteurs_invites()
        else:
            design.vide("Importez vos contacts ou ajoutez une ligne dans le tableau ci-dessous.", "Aucun invité pour l'instant")

        design.titre_section("La liste")

        with design.carte("liste-invites"):
            self.afficher_import_contacts()
            self.afficher_table_invites()


    def afficher_redaction_faire_part(self):
        design.titre_section("Le faire-part")

        with design.carte("faire-part"):
            if st.button("Rédiger le faire-part avec AURORE", icon=":material/auto_awesome:"):
                with st.spinner("AURORE écrit votre faire-part…"):
                    self.ctx.liste_invites.definir_faire_part(
                        self.ctx.agent.rediger_faire_part(self.ctx.fiche_evenement.infos_sans_historique())
                    )

            valide = self.ctx.liste_invites.faire_part_valide
            faire_part = st.text_area("Texte du faire-part", value=self.ctx.liste_invites.faire_part, height=200, disabled=valide)

            if faire_part != self.ctx.liste_invites.faire_part:
                self.ctx.liste_invites.definir_faire_part(faire_part)

            if faire_part and valide:
                design.afficher_html(design.tag_html("Texte validé, prêt à être envoyé", "ok", "task_alt"))

            if faire_part:
                self.afficher_actions_faire_part(faire_part, valide)


    def afficher_actions_faire_part(self, faire_part, valide):
        with st.container(key="invites-actions-faire-part", horizontal=True):
            if valide:
                st.button("Modifier le texte", icon=":material/edit:", on_click=self.ctx.liste_invites.valider_faire_part, args=(False,))
            else:
                st.button("Valider le texte", icon=":material/task_alt:", type="primary", on_click=self.ctx.liste_invites.valider_faire_part)

            st.download_button(
                "Télécharger le faire-part (PDF)", icon=":material/download:",
                data=generer_faire_part_pdf(faire_part, self.ctx.fiche_evenement.donnees),
                file_name="faire-part.pdf",
                mime="application/pdf"
            )


    @staticmethod
    def afficher_envoi_courrier(selection):
        papier = [invite for invite in selection if par_courrier(invite)]

        if not papier:
            return

        st.download_button(
            f"Adresses pour les faire-parts papier ({pluriel(len(papier), 'invité')})", icon=":material/markunread_mailbox:",
            data=etiquettes_csv(papier), file_name="adresses-faire-parts.csv", mime="text/csv",
            help="Un fichier à ouvrir dans Excel ou à transmettre à l'imprimeur pour les étiquettes."
        )


    def afficher_envoi_faire_parts(self):
        design.titre_section("Envoyer les faire-parts")

        if not self.ctx.liste_invites.faire_part_valide:
            st.info("Rédigez puis validez le texte du faire-part ci-dessus avant de l'envoyer.")
            return

        groupes = st.multiselect("Envoyer à", GROUPES, default=GROUPES)
        selection = [
            invite for invite in self.ctx.liste_invites.invites
            if invite["statut"] == "À inviter" and invite["groupe"] in groupes
        ]
        st.caption(f"{pluriel(len(selection), "invité n'a", "invités n'ont")} pas encore reçu le faire-part.")
        self.afficher_envoi_courrier(selection)

        for invite in selection:
            self.afficher_envoi(invite)


    def afficher_envoi(self, invite):
        with st.container(key=f"invites-envoi-{invite['id']}"):
            identite, contacts, marquer = st.columns([2, 3, 2], vertical_alignment="center")

            with identite:
                design.texte_ligne(invite["nom"], invite["groupe"])

            with contacts:
                if invite["telephone"] or invite["email"]:
                    composants.afficher_boutons_contact(
                        invite["telephone"], invite["email"],
                        message=message_personnel(invite, self.ctx.liste_invites.faire_part), sujet="Faire-part"
                    )

                if par_courrier(invite):
                    st.caption(f":material/markunread_mailbox: Par courrier : {invite['adresse']}")
                elif not (invite["telephone"] or invite["email"]):
                    st.caption("Pas de téléphone, d'email ni d'adresse : ajoutez-les dans la liste.")

            if marquer.button("Marquer comme invité", icon=":material/check_circle:", key=f"invite_{invite['id']}", type="tertiary"):
                self.ctx.liste_invites.changer_statut(invite["id"], "Invité")
                self.apres_modif_invites()


    def afficher_recap_traiteur(self):
        recap = self.afficher_recap_invites()
        traiteurs = {
            f"{prestataire['nom']} · {prestataire['categorie']}": prestataire
            for prestataire in self.ctx.carnet.prestataires if recoit_donnees_sante(prestataire)
        }

        if not traiteurs:
            st.caption("Ajoutez le traiteur ou le pâtissier dans l'onglet Prestataires pour lui envoyer ce récapitulatif.")
            return

        with st.container(key="invites-traiteur"):
            traiteur = traiteurs[st.selectbox("Traiteur ou pâtissier", list(traiteurs))]

            if not peut_recevoir_sante(self.ctx.fiche_evenement.donnees, traiteur):
                st.warning(
                    "Le client n'a pas donné son accord pour partager les allergies et les régimes avec ce prestataire : "
                    "le message ne contiendra que le nombre de couverts. Recueillez son accord dans la fiche client.",
                    icon=":material/lock:"
                )
                recap = recap_sans_sante(recap)

            if st.button("Préparer le message pour ce prestataire", icon=":material/mail:"):
                cle = f"recap_traiteur_{uuid.uuid4().hex[:8]}"
                VueMessages(self.ctx).rediger(suggestion(cle, "recap_traiteur", destinataire_prestataire(traiteur), recap))


    def afficher_recap_invites(self):
        recap = self.ctx.liste_invites.recap_traiteur()
        design.afficher_html(design.bloc_chiffres_html(
            "Couverts confirmés", recap["couverts_confirmes"], {"Couverts attendus": recap["couverts_attendus"]},
            classe="chiffres-invites", titre="Couverts"
        ))

        if recap["regimes"]:
            design.afficher_html(tableau_html(
                "Régimes particuliers (invités confirmés)", ["Régime", "Invités"],
                [(escape(regime), nombre) for regime, nombre in recap["regimes"].items()], nombres=True
            ))

        if recap["allergies"]:
            design.afficher_html(tableau_html(
                "Allergies", ["Invité", "Allergies"],
                [(escape(nom), design.tag_html(allergies, "attention")) for nom, allergies in recap["allergies"].items()]
            ))

        return recap


    def afficher_invites(self):
        panneau_liste, panneau_faire_part, panneau_traiteur = st.tabs(
            ["Liste", "Faire-parts", "Pour le traiteur"]
        )

        with panneau_liste:
            self.afficher_liste()

        with panneau_faire_part:
            self.afficher_redaction_faire_part()
            self.afficher_envoi_faire_parts()

        with panneau_traiteur:
            self.afficher_recap_traiteur()
