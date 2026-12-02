from datetime import date, timedelta
from html import escape

import pandas as pd
import streamlit as st

from config.profils import ORGANISATEUR, PRESTATAIRE
from donnees.dossiers import emplacement
from metier.budget import POSTE_ORGANISATION, Budget
from metier.devis import STATUTS_DEVIS, date_lisible, date_validite, generer_pdf, lignes_valides, totaux
from metier.messages import EMETTEUR_AURORE, destinataire_clients, suggestion
from metier.prestataires import meme_nom
from textes import NOTES_DEVIS, echeance_texte, montant, noms_clients
from ui import composants, design
from ui.commun import COLONNES_DEVIS, CONFIG_COLONNES_DEVIS, FORMAT_DATE, lire_date, ouvrir_onglet
from ui.contexte import Vue
from ui.messages import VueMessages


ETATS_DEVIS = {
    "Brouillon": ("Brouillon", "info", "edit_note"),
    "Envoyé": ("En attente de signature", "attention", "schedule"),
    "Accepté": ("Signé", "ok", "verified"),
    "Refusé": ("Refusé", "danger", "cancel")
}

CLE_EMETTEUR = "devis_emetteur_organisateur"

CLE_OUVERTURE_DEVIS = "ouvertures_nouveau_devis"

CIRE = (
    "M96.2 50C96.3 54 92.7 58 91.4 62.2C90.1 66.3 90.6 71.3 88.4 74.7C86.2 78 81.3 79.6 78 82.3C74.7 85 72.3 88.7 68.7 91"
    "C65.2 93.3 60.7 95.7 56.6 96C52.5 96.2 48.1 93.1 43.9 92.3C39.7 91.4 35 92.6 31.3 90.9C27.7 89.2 25.2 85 22.1 82.2"
    "C19 79.4 15 77.3 12.5 74.1C10 70.8 7.8 66.7 6.9 62.7C6 58.6 7.1 54.2 7.1 50C7.2 45.8 6.7 41.6 7.3 37.5"
    "C7.9 33.3 8.4 28.2 10.9 24.8C13.3 21.5 18.5 20.2 21.8 17.5C25.2 14.8 27.4 10.5 31 8.4C34.6 6.3 39.2 5.8 43.5 4.9"
    "C47.8 4.1 52.5 2.7 56.7 3.3C60.9 4 65.1 6.6 68.8 8.8C72.5 11 75.3 14.1 79.1 16.5C82.9 18.9 89.7 19.7 91.6 23.2"
    "C93.6 26.8 90.1 33.5 90.9 38C91.7 42.4 96.1 46 96.2 50Z"
)


def somme(valeur):
    return montant(valeur).replace(" ", "\u00a0")


def part(valeur, total):
    return f"{min(max(valeur / total, 0), 1) * 100:.1f}%" if total else "0%"


def pourcentage(valeur, total):
    return f"{round(valeur / total * 100)}\u00a0%"


def en_retard(facture):
    return not facture["payee"] and (lire_date(facture["echeance"]) or date.max) < date.today()


def barre_html(paye, engage, total, etiquette):
    return (
        f'<div class="barre" role="img" aria-label="{escape(etiquette)}">'
        f'<span class="engage" style="--part:{part(engage, total)}"></span>'
        f'<span class="paye" style="--part:{part(paye, total)}"></span></div>'
    )


def resume_html(budget, budget_total):
    engage, paye = budget.total_engage(), budget.total_paye()

    if budget_total:
        reste = budget_total - engage
        libelle, principal = ("Reste à engager", reste) if reste >= 0 else ("Dépassement", -reste)
        meta = f"{pourcentage(engage, budget_total)} engagé · {pourcentage(paye, budget_total)} payé"
        chiffres = {"Budget": budget_total, "Engagé": engage, "Payé": paye}
        legendes = [f"{somme(paye)} payés", f"{somme(engage)} engagés", f"{somme(max(reste, 0))} à engager"]
        total = budget_total
    else:
        libelle, principal, meta = "Engagé", engage, ""
        chiffres = {"Payé": paye, "À payer": engage - paye}
        legendes = [f"{somme(paye)} payés", f"{somme(engage - paye)} à payer"]
        total = engage

    etiquette = f"Sur {somme(total)} : {somme(paye)} payés, {somme(engage)} engagés"
    legendes_html = "".join(f"<span>{escape(legende)}</span>" for legende in legendes)

    return design.bloc_chiffres_html(
        libelle, somme(principal), {nom: somme(valeur) for nom, valeur in chiffres.items()}, meta,
        f'{barre_html(paye, engage, total, etiquette)}<p class="legendes">{legendes_html}</p>', "resume-budget"
    )


def poste_html(budget, poste, libelle_poste):
    engage, paye, prevu = budget.engage_du_poste(poste), budget.depense_du_poste(poste), poste["montant_prevu"]
    reste = (prevu or 0) - engage

    if any(en_retard(facture) for facture in poste["factures"]):
        etat = design.tag_html("paiement en retard", "danger", "error")
    elif prevu and reste < 0:
        etat = design.tag_html(f"dépassement de {somme(-reste)}", "danger", "warning")
    else:
        etat = ""

    reste_html = f'<p class="reste">reste <b class="chiffre">{somme(max(reste, 0))}</b></p>' if prevu else ""
    detail = f"{somme(paye)} payés · {somme(engage)} engagés sur {somme(prevu or 0)} {libelle_poste}"

    return (
        f'<div class="poste"><header class="poste-entete"><p class="nom" role="heading" aria-level="3">{escape(poste["nom"])}</p>{etat}{reste_html}</header>'
        f'{barre_html(paye, engage, prevu or engage, detail)}<p class="meta">{escape(detail)}</p></div>'
    )


def facture_html(facture):
    libelle, valeur, echeance = facture["libelle"], somme(facture["montant"]), date_lisible(facture["echeance"])

    if facture["payee"]:
        etat, texte = design.tag_html("payée", "ok", "check_circle"), f"{libelle} · {valeur}"
    elif en_retard(facture):
        etat, texte = design.tag_html("en retard", "danger", "euro"), f"{libelle} · {valeur} en retard depuis le {echeance}"
    else:
        etat, texte = design.tag_html("à payer", "attention", "schedule"), f"{libelle} · {valeur} avant le {echeance}"

    return f'<p class="facture">{etat} {escape(texte)}</p>'


def cachet_html(noms):
    lettres = "&amp;".join(escape(lettre) for lettre in design.initiales(noms))

    return (
        f'<svg class="cachet" viewBox="0 0 100 100" role="img" aria-label="Devis signé"><path class="cire" d="{CIRE}"/>'
        f'<circle class="empreinte" cx="50" cy="50" r="31"/><text x="50" y="58" text-anchor="middle">{lettres}</text></svg>'
    )


def devis_html(titre, details, montant_ttc="", etats=(), cachet=""):
    montant_html = f'<p class="montant chiffre">{somme(montant_ttc)}</p>' if montant_ttc != "" else ""
    lignes = "".join(f'<p class="meta">{escape(detail)}</p>' for detail in details if detail)
    etats_html = f'<div class="devis-etats">{"".join(etats)}{cachet}</div>' if etats or cachet else ""

    return (
        f'<div class="devis"><div class="devis-entete"><div>{design.titre_carte_html(titre)}{lignes}</div>'
        f"{montant_html}</div>{etats_html}</div>"
    )


class VueBudget(Vue):
    @staticmethod
    def afficher_alertes_factures(budget, cle=None):
        for index, facture in enumerate(budget.factures_a_payer()):
            jours, valeur = facture["jours_restants"], somme(facture["montant"])

            if jours < 0:
                alerte = design.bandeau(
                    f"facture-{cle or 'lecture'}-{index}", "danger", "Facture en retard :",
                    f"{facture['libelle']} ({valeur}), échéance dépassée le {date_lisible(facture['echeance'])}", "error"
                )
            elif jours <= 7:
                alerte = design.bandeau(
                    f"facture-{cle or 'lecture'}-{index}", "attention", f"À payer {echeance_texte(jours)} :",
                    f"{facture['libelle']} ({valeur}, poste {facture['poste']})", "schedule"
                )
            else:
                continue

            if cle and alerte.button("Marquer payée", key=f"{cle}_alerte_payee_{facture['poste']}_{facture['libelle']}"):
                budget.marquer_payee(facture["poste"], facture["libelle"])
                st.rerun()


    @staticmethod
    def afficher_factures(budget, poste, cle, index, lecture_seule):
        factures = poste["factures"]

        with st.expander(f"Factures ({len(factures)})", expanded=any(not facture["payee"] for facture in factures), key=f"{cle}_factures_{index}"):
            if not factures:
                design.vide("Aucune facture pour l'instant.")

            for numero, facture in enumerate(factures):
                with st.container(key=f"facture-{cle}-{index}-{numero}", horizontal=True, vertical_alignment="center"):
                    design.afficher_html(facture_html(facture))

                    if not facture["payee"] and not lecture_seule and st.button("Marquer payée", key=f"{cle}_payee_{poste['nom']}_{facture['libelle']}"):
                        budget.marquer_payee(poste["nom"], facture["libelle"])
                        st.rerun()


    @staticmethod
    def afficher_budget_postes(budget, budget_total, cle, libelle_poste="prévus", lecture_seule=False, actions=None):
        with st.container(key=f"resume-budget-{cle}"):
            design.afficher_html(resume_html(budget, budget_total))

        with st.container(key=f"tete-postes-{cle}", horizontal=True, vertical_alignment="bottom"):
            design.titre_section("Postes")

            if actions and not lecture_seule:
                with st.container(key=f"actions-postes-{cle}", horizontal=True, width="content"):
                    actions()

        with st.container(key=f"grille-postes-{cle}"):
            for index, poste in enumerate(budget.postes):
                with design.carton(f"poste-{cle}-{index}"):
                    design.afficher_html(poste_html(budget, poste, libelle_poste))
                    VueBudget.afficher_factures(budget, poste, cle, index, lecture_seule)


    @staticmethod
    def afficher_budget_forms(budget, cle, exemple_poste="traiteur", exemple_facture="acompte traiteur"):
        with st.popover("Ajouter une facture", icon=":material/receipt_long:", key=f"{cle}_pop_facture"):
            if budget.postes:
                with st.form(f"{cle}_form_facture", clear_on_submit=True):
                    noms_postes = [poste["nom"] for poste in budget.postes]
                    poste_choisi = st.selectbox("Poste", noms_postes)
                    libelle = st.text_input(f"Libellé (ex : {exemple_facture})")
                    montant_facture = st.number_input("Montant (€)", min_value=0, step=50)
                    echeance = st.date_input("Date d'échéance", format=FORMAT_DATE)
                    payee = st.checkbox("Déjà payée")

                    if st.form_submit_button("Ajouter la facture", type="primary") and libelle:
                        budget.ajouter_facture(poste_choisi, libelle, montant_facture, str(echeance), payee)
                        st.rerun()
            else:
                st.caption("Ajoutez d'abord un poste.")

        with st.popover("Ajouter un poste", icon=":material/add:", type="primary", key=f"{cle}_pop_poste"):
            with st.form(f"{cle}_form_poste", clear_on_submit=True):
                nom = st.text_input(f"Nom du poste (ex : {exemple_poste})")
                montant_prevu = st.number_input("Montant prévu (€)", min_value=0, step=100)

                if st.form_submit_button("Ajouter le poste", type="primary") and nom:
                    budget.ajouter_poste(nom, montant_prevu)
                    st.rerun()


    def afficher_achats(self):
        identifiant = self.ctx.prestataire["id"]
        achats = composants.obtenir_persistant(
            f"achats_{self.ctx.dossier_id}_{identifiant}", lambda: Budget(emplacement(self.ctx.dossier_id, f"achats_{identifiant}"))
        )
        st.caption("Vos achats pour cet événement (denrées, boissons, location…) et les factures de vos fournisseurs, avec leurs échéances.")
        self.afficher_alertes_factures(achats, "achats")
        self.afficher_budget_postes(
            achats, None, "achats", "budgétés",
            actions=lambda: self.afficher_budget_forms(achats, "achats", "viandes et poissons", "facture grossiste")
        )


    def afficher_budget(self):
        budget = self.ctx.budget
        self.afficher_alertes_factures(budget, "budget")
        self.afficher_budget_postes(
            budget, self.ctx.fiche_evenement.donnees["budget"], "budget", actions=lambda: self.afficher_budget_forms(budget, "budget")
        )

        if budget.postes:
            return

        design.vide("Aucun poste de budget pour l'instant.")

        if self.ctx.fiche_evenement.donnees["budget"] and st.button("Proposer une répartition adaptée à mon événement", icon=":material/lightbulb:"):
            for poste in self.ctx.agent.suggerer_budget_postes(self.ctx.fiche_evenement.donnees):
                budget.ajouter_poste(poste["nom"], poste["montant_prevu"])

            st.rerun()


    def nouvelles_lignes_devis(self, lignes):
        st.session_state.lignes_devis = lignes
        st.session_state.version_lignes += 1


    def accepter_devis(self, devis, montants):
        prestataire = self.ctx.carnet.trouver(devis["prestataire_id"])
        poste = (prestataire["poste_budget"] or prestataire["categorie"]) if prestataire else POSTE_ORGANISATION
        echeance_solde = lire_date(self.ctx.fiche_evenement.donnees["date"]) or date.today() + timedelta(days=30)
        self.ctx.budget.enregistrer_devis(devis["numero"], montants, poste, echeance_solde)

        if prestataire:
            self.ctx.changer_statut_prestataire(prestataire, "Réservé")


    def changer_statut_devis(self, devis, montants, statut):
        self.ctx.carnet_devis.changer_statut(devis["numero"], statut)

        if statut == "Accepté":
            self.accepter_devis(devis, montants)


    @staticmethod
    def preparer_devis(nom):
        st.session_state[CLE_EMETTEUR] = nom
        st.session_state[CLE_OUVERTURE_DEVIS] = st.session_state.get(CLE_OUVERTURE_DEVIS, 0) + 1


    def conflits_du_dossier(self):
        jour = self.ctx.fiche_evenement.donnees["date"]
        reserves = [prestataire["nom"] for prestataire in self.ctx.carnet.prestataires if prestataire["statut"] == "Réservé"]

        return {
            double["prestataire"]: double["date"] for double in self.ctx.synthese["doubles_reservations"]
            if double["date"] == jour and any(meme_nom(nom, double["prestataire"]) for nom in reserves)
        }


    @staticmethod
    def conflit_de(nom, conflits):
        return next((jour for prestataire, jour in conflits.items() if meme_nom(prestataire, nom)), None)


    @staticmethod
    def tag_conflit(jour):
        return design.tag_html(f"Conflit : réservé deux fois le {date_lisible(jour)}", "attention", "warning")


    def bouton_prestataires(self, cle):
        st.button("Voir dans Prestataires", icon=":material/storefront:", key=f"conflit_{cle}", on_click=ouvrir_onglet, args=(ORGANISATEUR, "prestataires"))


    def afficher_devis_form(self, deja_des_devis):
        if self.ctx.prestataire:
            emetteurs = {self.ctx.prestataire["nom"]: self.ctx.prestataire}
            cle_emetteur = f"devis_emetteur_{self.ctx.prestataire['id']}"
        else:
            emetteurs = {EMETTEUR_AURORE: None} | {prestataire["nom"]: prestataire for prestataire in self.ctx.carnet.prestataires}
            cle_emetteur = CLE_EMETTEUR

        if st.session_state.get(cle_emetteur) not in emetteurs:
            st.session_state.pop(cle_emetteur, None)

        ouvertures = st.session_state.get(CLE_OUVERTURE_DEVIS, 0)

        with st.expander("Nouveau devis", icon=":material/add:", expanded=not deja_des_devis or bool(ouvertures), key=f"devis_nouveau_{ouvertures}"):
            emetteur = st.selectbox("Émis par", list(emetteurs), disabled=bool(self.ctx.prestataire), key=cle_emetteur)
            prestataire = emetteurs[emetteur]

            if st.button("Proposer les lignes avec AURORE", icon=":material/auto_awesome:"):
                categorie = prestataire["categorie"] if prestataire else "Organisation d'événements"
                fiche = self.ctx.fiche_evenement
                infos = self.ctx.infos_pour_destinataire(self.ctx.prestataire["id"]) if self.ctx.prestataire else fiche.infos_sans_historique()

                with st.spinner("AURORE prépare les lignes du devis…"):
                    suggestions = self.ctx.agent.suggerer_devis_lignes(emetteur, categorie, infos)

                self.nouvelles_lignes_devis(lignes_valides(suggestions))

            tableau = st.data_editor(
                pd.DataFrame(st.session_state.lignes_devis, columns=COLONNES_DEVIS),
                column_config=CONFIG_COLONNES_DEVIS,
                num_rows="dynamic",
                width="stretch",
                key=f"lignes_devis_{st.session_state.version_lignes}"
            )

            gauche, milieu, droite = st.columns(3)
            tva = gauche.number_input("TVA (%)", min_value=0.0, value=20.0, step=0.5)
            acompte = milieu.number_input("Acompte (%)", min_value=0, max_value=100, value=30, step=5)
            validite = droite.number_input("Validité (jours)", min_value=1, value=30)
            notes = st.text_area("Conditions / notes", value=NOTES_DEVIS)

            if st.button("Créer le devis", icon=":material/description:", type="primary"):
                lignes = lignes_valides(tableau.to_dict("records"))

                if not lignes:
                    st.warning("Ajoutez au moins une ligne avec une désignation.")
                else:
                    self.ctx.carnet_devis.ajouter_devis(
                        emetteur,
                        prestataire["id"] if prestataire else None,
                        noms_clients(self.ctx.fiche_evenement.donnees),
                        lignes, tva, acompte, validite, notes
                    )
                    self.nouvelles_lignes_devis([])
                    st.rerun()


    def afficher_pdf_devis(self, devis):
        st.download_button(
            "Télécharger le PDF", icon=":material/download:",
            data=generer_pdf(devis, self.ctx.fiche_evenement.donnees),
            file_name=f"{devis['numero']}.pdf",
            mime="application/pdf",
            key=f"pdf_{devis['numero']}",
            type="tertiary"
        )


    def afficher_actions_devis(self, devis, montants, jour_conflit):
        numero = devis["numero"]

        if devis["statut"] != "Accepté" and st.button("Marquer comme signé", icon=":material/verified:", type="primary", key=f"signer_{numero}"):
            self.changer_statut_devis(devis, montants, "Accepté")
            st.rerun()

        if st.button("Préparer le message d'envoi", icon=":material/mail:", key=f"envoi_{numero}"):
            contexte = {**devis, "totaux": montants}
            destinataire = destinataire_clients(self.ctx.fiche_evenement.donnees)
            VueMessages(self.ctx).rediger(suggestion(f"envoi_devis_{numero}", "envoi_devis", destinataire, contexte))

        if jour_conflit:
            self.bouton_prestataires(numero)

        self.afficher_pdf_devis(devis)

        if st.button("Supprimer", icon=":material/delete:", key=f"suppr_devis_{numero}", type="tertiary"):
            self.ctx.carnet_devis.supprimer(numero)
            st.rerun()


    def afficher_devis_carte(self, devis, profil, conflits):
        montants = totaux(devis)
        numero = devis["numero"]
        prestataire = self.ctx.carnet.trouver(devis["prestataire_id"]) if devis["prestataire_id"] else None
        libelle, etat, symbole = ETATS_DEVIS[devis["statut"]]
        jour_conflit = self.conflit_de(devis["emetteur"], conflits)
        etats = [design.tag_html(libelle, etat, symbole)] + ([self.tag_conflit(jour_conflit)] if jour_conflit else [])
        details = [
            " · ".join(filter(None, [prestataire["categorie"] if prestataire else "", f"émis le {date_lisible(devis['date'])}"])),
            f"acompte {somme(montants['acompte'])} · valable jusqu'au {date_validite(devis):%d/%m/%Y}"
        ]
        cachet = cachet_html(self.ctx.fiche_evenement.donnees["noms"]) if devis["statut"] == "Accepté" else ""

        with design.carton(f"devis-{numero}"):
            design.afficher_html(devis_html(devis["emetteur"], details, montants["ttc"], etats, cachet))

            nouveau_statut = st.selectbox(
                "Statut",
                STATUTS_DEVIS,
                index=STATUTS_DEVIS.index(devis["statut"]),
                key=f"statut_devis_{numero}_{devis['statut']}",
                label_visibility="collapsed",
                disabled=profil == PRESTATAIRE
            )

            if nouveau_statut != devis["statut"]:
                self.changer_statut_devis(devis, montants, nouveau_statut)
                st.rerun()

            with st.container(key=f"devis-actions-{numero}", horizontal=True):
                if profil == ORGANISATEUR:
                    self.afficher_actions_devis(devis, montants, jour_conflit)
                else:
                    self.afficher_pdf_devis(devis)

            with st.expander("Voir le détail", key=f"detail_devis_{numero}"):
                st.caption(f"Devis n° {numero} pour {devis['destinataire']}")
                st.dataframe(pd.DataFrame(devis["lignes"]), column_config=CONFIG_COLONNES_DEVIS, hide_index=True, width="stretch")


    def afficher_devis_attendus(self, devis_visibles, conflits):
        for index, prestataire in enumerate(self.ctx.carnet.prestataires):
            if prestataire["statut"] == "Refusé" or any(meme_nom(devis["emetteur"], prestataire["nom"]) for devis in devis_visibles):
                continue

            prevu = self.ctx.budget.prevu_pour(prestataire)
            jour_conflit = self.conflit_de(prestataire["nom"], conflits)

            if not (prevu or jour_conflit):
                continue

            details = [" · ".join(filter(None, [prestataire["categorie"], "aucun devis reçu", f"{somme(prevu)} prévus" if prevu else ""]))]

            with design.carton(f"attendu-{index}"):
                design.afficher_html(devis_html(prestataire["nom"], details, etats=[self.tag_conflit(jour_conflit)] if jour_conflit else []))

                with st.container(key=f"devis-actions-attendu-{index}", horizontal=True):
                    st.button(
                        "Ajouter un devis", icon=":material/upload:", key=f"ajouter_devis_{index}",
                        on_click=self.preparer_devis, args=(prestataire["nom"],)
                    )

                    if jour_conflit:
                        self.bouton_prestataires(f"attendu_{index}")


    def afficher_devis(self, profil):
        devis_visibles = [
            devis for devis in self.ctx.carnet_devis.devis
            if not self.ctx.prestataire or meme_nom(devis["emetteur"], self.ctx.prestataire["nom"])
        ]
        conflits = self.conflits_du_dossier() if profil == ORGANISATEUR else {}

        if not devis_visibles:
            design.vide("Aucun devis pour l'instant.")

        with st.container(key="grille-devis"):
            for devis in reversed(devis_visibles):
                self.afficher_devis_carte(devis, profil, conflits)

            if profil == ORGANISATEUR:
                self.afficher_devis_attendus(devis_visibles, conflits)

        if profil == ORGANISATEUR:
            self.afficher_devis_form(bool(devis_visibles))
