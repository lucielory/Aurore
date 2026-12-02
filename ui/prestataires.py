from html import escape

import streamlit as st

from donnees.dossiers import libelle_dossier
from metier.accueil import clients_par_prestataire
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
from ui.commun import AUCUN, FORMAT_DATE, ouvrir_dossier
from ui.contexte import Vue


ETATS_STATUT = {
    "À contacter": ("info", "radio_button_unchecked"),
    "Devis demandé": ("attention", "hourglass_top"),
    "Devis reçu": ("info", "description"),
    "Réservé": ("ok", "check_circle"),
    "Refusé": ("danger", "cancel")
}


def tarif_general(prestataire):
    return tarif_lisible({"tarif_indicatif": prestataire.get("tarif_general"), "unite_tarif": prestataire.get("unite_tarif")})


DU_CARNET, DANS_LE_DOSSIER, DEJA_CONNU, NOUVEAU = "du carnet", "dans le dossier", "déjà connu", "nouveau"


def interpreter_choix(choix, fiches, du_dossier, disponibles):
    """Ce que désigne la liste « Prestataire » : une fiche proposée, ou un nom tapé à la main."""
    if choix in fiches:
        return DU_CARNET, fiches[choix]

    if any(meme_nom(prestataire["nom"], choix) for prestataire in du_dossier):
        return DANS_LE_DOSSIER, None

    existant = next((fiche for fiche in disponibles if meme_nom(fiche["nom"], choix)), None)

    return (DEJA_CONNU, existant) if existant else (NOUVEAU, None)


def tarif_du_dossier(prestataire):
    """« 65 €/pers » quand le tarif n'est pas un forfait, « total à définir » tant que le total du dossier n'est pas connu."""
    general = tarif_general(prestataire) if prestataire.get("unite_tarif", UNITE_PAR_DEFAUT) != UNITE_PAR_DEFAUT else ""

    if prestataire.get("tarif_indicatif"):
        return general

    return f"{general} · total à définir" if general else ""


def entete_prestataire_html(prestataire):
    meta = " · ".join(
        texte for texte in [
            prestataire["categorie"],
            prestataire.get("specialite") or "",
            prestataire["contact"],
            tarif_du_dossier(prestataire),
            f"poste {prestataire['poste_budget']}" if prestataire["poste_budget"] else ""
        ] if texte
    )
    tarif = f'<p class="presta-tarif chiffre">~{escape(montant(prestataire["tarif_indicatif"]))}</p>' if prestataire["tarif_indicatif"] else ""

    return (
        f'<div class="presta-entete"><div>{design.titre_carte_html(prestataire["nom"])}'
        f'<p class="presta-meta">{escape(meta)}</p></div>{tarif}</div>'
    )


def statut_html(prestataire):
    etat, symbole = ETATS_STATUT[prestataire["statut"]]
    depuis = f" depuis le {date_lisible(prestataire['statut_depuis'])}" if prestataire.get("statut_depuis") else ""

    return design.tag_html(f"{prestataire['statut']}{depuis}", etat, symbole)


class VueCarnetCommun(Vue):
    """Tous les prestataires, quand aucun client n'est ouvert."""

    def afficher_fiche(self, prestataire, clients):
        with design.carte(f"presta-carnet-{prestataire['id']}"):
            design.afficher_html(entete_prestataire_html({"contact": "", "tarif_indicatif": 0, **prestataire, "poste_budget": None}))

            if prestataire.get("notes"):
                design.afficher_html(f'<p class="presta-notes">{escape(prestataire["notes"])}</p>')

            composants.afficher_boutons_contact(prestataire.get("telephone"), prestataire.get("email"), prestataire.get("lien"))

            if not clients:
                st.caption("Choisi par aucun client pour l'instant.")

            for client in clients:
                st.button(
                    f"{client['dossier']} · {client['statut']}", icon=":material/folder_open:", type="tertiary",
                    key=f"carnet_{prestataire['id']}_{client['dossier_id']}",
                    on_click=ouvrir_dossier, args=(client["dossier_id"], "prestataires")
                )


    def afficher_ajout(self):
        with st.expander("Ajouter au carnet commun", icon=":material/add:"):
            with st.form("form_carnet_commun", clear_on_submit=True):
                gauche, droite = st.columns(2)
                nom = gauche.text_input("Nom")
                categorie = droite.selectbox("Catégorie", CATEGORIES)
                contact = gauche.text_input("Personne à contacter")
                telephone = droite.text_input("Téléphone (ex : 06 12 34 56 78)")
                email = gauche.text_input("Email")
                lien = droite.text_input("Site ou Instagram (lien complet)")
                tarif = gauche.number_input("Tarif indicatif (€)", min_value=0, step=100)
                notes = st.text_area("Notes (spécialités, disponibilités, impressions…)", height=68)

                if st.form_submit_button("Ajouter au carnet") and nom:
                    self.ctx.annuaire.ajouter({
                        "nom": nom, "categorie": categorie, "contact": contact, "telephone": telephone,
                        "email": email, "lien": lien, "tarif_indicatif": tarif, "notes": notes
                    })
                    st.rerun()


    def afficher_carnet(self):
        design.grand_titre("Prestataires", intro="Votre carnet commun à tous les clients. Ouvrez un client pour voir ceux qu'il a choisis.")
        clients = clients_par_prestataire()
        with design.carte("carnet-filtres"):
            recherche, filtre = st.columns([3, 2], vertical_alignment="bottom")
            texte = recherche.text_input("Rechercher un prestataire", placeholder="Nom, notes…").strip().lower()
            categories = filtre.multiselect("Catégories", CATEGORIES, placeholder="Toutes")
            prestataires = [
                prestataire for prestataire in self.ctx.annuaire.prestataires
                if (not categories or prestataire["categorie"] in categories)
                and texte in f"{prestataire['nom']} {prestataire.get('notes') or ''}".lower()
            ]
            st.caption(pluriel(len(prestataires), "prestataire"))

        if not self.ctx.annuaire.prestataires:
            design.vide("Ajoutez un premier prestataire ci-dessous.", "Le carnet est vide")

        inconnues = sorted({prestataire["categorie"] for prestataire in prestataires} - set(CATEGORIES))

        for rang, categorie in enumerate(CATEGORIES + inconnues):
            membres = sorted((p for p in prestataires if p["categorie"] == categorie), key=lambda p: p["nom"].lower())

            if membres:
                design.titre_section(categorie)

                with st.container(key=f"presta-grille-{rang}"):
                    for prestataire in membres:
                        self.afficher_fiche(prestataire, clients.get(prestataire["id"], []))

        self.afficher_ajout()


class VuePrestataires(Vue):
    @property
    def nombre_invites(self):
        return self.ctx.fiche_evenement.donnees.get("nombre_invites")


    def afficher_resume_carnet(self):
        design.indicateurs(self.ctx.carnet.compter_par_statut())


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


    def afficher_statut(self, prestataire):
        with st.container(key=f"presta-statut-{prestataire['id']}", horizontal=True, vertical_alignment="center"):
            design.afficher_html(statut_html(prestataire))
            nouveau_statut = st.selectbox(
                "Statut",
                STATUTS,
                index=STATUTS.index(prestataire["statut"]),
                key=f"statut_{prestataire['id']}_{prestataire['statut']}",
                label_visibility="collapsed"
            )

        if nouveau_statut != prestataire["statut"]:
            self.ctx.changer_statut_prestataire(prestataire, nouveau_statut)
            st.rerun()


    def afficher_conflits(self, prestataire, doubles):
        for double in doubles:
            autres = [dossier for dossier in double["dossiers"] if dossier != libelle_dossier(self.ctx.fiche_evenement.donnees)]

            if meme_nom(double["prestataire"], prestataire["nom"]) and autres:
                design.afficher_html(design.tag_html(
                    f"Conflit : aussi réservé le {date_lisible(double['date'])} pour {', '.join(autres)}",
                    "attention", "event_busy"
                ))


    def afficher_prestataire(self, prestataire, doubles):
        with design.carte(f"presta-{prestataire['id']}"):
            design.afficher_html(entete_prestataire_html(prestataire))
            self.afficher_statut(prestataire)
            self.afficher_conflits(prestataire, doubles)

            if prestataire["notes"]:
                design.afficher_html(f'<p class="presta-notes">{escape(prestataire["notes"])}</p>')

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

            if st.button(
                "Retirer de ce dossier", key=f"suppr_presta_{prestataire['id']}", type="tertiary",
                icon=":material/remove_circle:", help="Le prestataire reste dans le carnet commun."
            ):
                self.ctx.carnet.supprimer(prestataire["id"])
                st.rerun()


    def formulaire_nouveau_prestataire(self, cle, categorie_defaut, nom_defaut="", au_succes=None):
        with st.form(cle, clear_on_submit=True):
            gauche, droite = st.columns(2)
            nom = gauche.text_input("Nom (ex : Traiteur Saveurs d'Orient)", value=nom_defaut)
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

                if au_succes:
                    au_succes()

                st.rerun()


    @staticmethod
    def ajoute():
        st.session_state["version_ajout_prestataire"] = st.session_state.get("version_ajout_prestataire", 0) + 1


    def ajouter_existant(self, fiche):
        self.ctx.carnet.selectionner(fiche["id"], nombre_invites=self.nombre_invites)
        self.ajoute()


    def afficher_fiche_existante(self, fiche):
        details = [fiche.get("specialite"), fiche.get("contact"), fiche.get("telephone"), tarif_lisible(fiche)]
        st.caption(" · ".join(filter(None, details)) or "Fiche sans coordonnées pour l'instant.")

        if fiche.get("notes"):
            st.caption(fiche["notes"])

        st.button(
            "Ajouter à ce dossier", key=f"ajouter_existant_{fiche['id']}", icon=":material/add:", type="primary",
            on_click=self.ajouter_existant, args=(fiche,)
        )


    def afficher_ajout_prestataire(self):
        """Deux étapes : la catégorie, puis un prestataire du carnet commun ou le nom d'un nouveau."""
        version = st.session_state.get("version_ajout_prestataire", 0)
        disponibles = self.ctx.carnet.disponibles()
        nombres = {categorie: sum(fiche["categorie"] == categorie for fiche in disponibles) for categorie in CATEGORIES}

        with design.carte("presta-ajout"), st.expander("Ajouter un prestataire", icon=":material/add:", expanded=not self.ctx.carnet.prestataires):
            gauche, droite = st.columns(2)
            categorie = gauche.selectbox(
                "1. Catégorie", CATEGORIES, index=None, placeholder="Choisir une catégorie",
                format_func=lambda categorie: f"{categorie} ({nombres[categorie]} dans le carnet)" if nombres[categorie] else categorie,
                key=f"ajout_categorie_{self.ctx.dossier_id}_{version}"
            )

            if not categorie:
                st.caption("Choisissez une catégorie : vous verrez les prestataires de votre carnet, ou pourrez en créer un nouveau.")
                return

            fiches = {
                " · ".join(filter(None, [fiche["nom"], fiche.get("specialite"), tarif_lisible(fiche)])): fiche
                for fiche in sorted(disponibles, key=lambda fiche: fiche["nom"].lower()) if fiche["categorie"] == categorie
            }
            choix = droite.selectbox(
                "2. Prestataire", list(fiches), index=None, accept_new_options=True,
                placeholder="Choisir dans le carnet ou taper un nouveau nom" if fiches else "Taper le nom du nouveau prestataire",
                key=f"ajout_nom_{self.ctx.dossier_id}_{version}_{categorie}"
            )

            if not choix:
                return

            cas, fiche = interpreter_choix(choix, fiches, self.ctx.carnet.prestataires, disponibles)

            if cas == DANS_LE_DOSSIER:
                st.info(f"« {choix} » est déjà dans ce dossier.", icon=":material/info:")
                return

            if cas == DEJA_CONNU:
                st.info(f"« {fiche['nom']} » est déjà dans votre carnet ({fiche['categorie']}).", icon=":material/menu_book:")

            if fiche:
                self.afficher_fiche_existante(fiche)
                return

            design.afficher_html(design.titre_carte_html(f"Nouveau prestataire : {choix}"))
            st.caption("Complétez sa fiche : elle rejoint aussi le carnet commun.")
            self.formulaire_nouveau_prestataire(f"form_nouveau_{version}", categorie, choix, self.ajoute)


    def afficher_prestataires(self):
        design.afficher_html(
            '<p class="presta-intro ciel-masque">Le carnet est commun à tous vos dossiers ; '
            "le statut, le tarif et le poste de budget sont propres à ce dossier.</p>"
        )

        if self.ctx.carnet.prestataires:
            self.afficher_resume_carnet()

        design.titre_section("Prestataires du dossier")
        self.afficher_ajout_prestataire()

        if not self.ctx.carnet.prestataires:
            design.vide(
                "Choisissez-en dans le carnet commun ou ajoutez-en un nouveau.",
                "Aucun prestataire dans ce dossier"
            )
            return

        doubles = [double for double in self.ctx.synthese["doubles_reservations"] if double["date"] == self.ctx.fiche_evenement.donnees["date"]]

        with st.container(key="presta-grille"):
            for membres in self.ctx.carnet.par_categorie().values():
                for prestataire in membres:
                    self.afficher_prestataire(prestataire, doubles)
