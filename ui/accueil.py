from datetime import datetime

import streamlit as st

from config.evenements import cle_type, libelle_evenement
from donnees.demo import creer_demo, demo_active, retirer_demo
from donnees.dossiers import libelle_dossier
from metier.accueil import JOURS_SURVEILLANCE, synthese
from metier.agenda import bornes
from metier.devis import date_lisible
from textes import RACCOURCIS, date_longue, montant, noms_courts, pluriel
from ui import composants, design
from ui.commun import echeance_lisible, heure_rdv, ouvrir_dossier, ouvrir_nouveau_dossier, sans_couleur
from ui.contexte import Vue
from ui.discussion import VueDiscussion
from ui.habillage import nom_organisateur, salutation
from ui.index_documents import nettoyer_index


SYMBOLES_RDV = {"Essayage": "checkroom", "Visite": "apartment", "Dégustation": "restaurant", "Réunion": "groups", "Appel": "call"}

TEINTES_RDV = ["#C79A5B", "#8B2340", "#6F8F6A"]

# Les 4 cartes de l'accueil : chacune ouvre la liste de ses éléments, puis le détail d'un élément
LISTES_ACCUEIL = {
    "rdv": "Rendez-vous aujourd'hui",
    "dossiers": "Dossiers à traiter",
    "paiements": "Paiements à suivre",
    "conflits": "Conflits"
}


def messages_a_traiter(element):
    return [
        pluriel(element["a_valider"], "message à valider", "messages à valider") if element["a_valider"] else "",
        pluriel(element["a_envoyer"], "message validé à envoyer", "messages validés à envoyer") if element["a_envoyer"] else "",
        pluriel(element["relances"], "relance") if element["relances"] else "",
        pluriel(element["a_preparer"], "message à préparer", "messages à préparer") if element["a_preparer"] else ""
    ]


def points_a_traiter(element):
    points = [message for message in messages_a_traiter(element) if message]

    if element["a_definir"]:
        points.append(f"à définir : {', '.join(element['a_definir'])}")

    if element["confirmations"]:
        points.append(pluriel(len(element["confirmations"]), "confirmation attendue", "confirmations attendues"))

    return points


def elements_de_la_liste(cle, donnees):
    if cle == "rdv":
        return donnees["rdvs_du_jour"]

    if cle == "dossiers":
        return donnees["a_faire"]

    if cle == "paiements":
        return sorted(donnees["paiements"], key=lambda facture: facture["jours_restants"])

    return (
        [{"genre": "double", **double} for double in donnees["doubles_reservations"]]
        + [{"genre": "chevauchement", "premier": premier, "second": second} for premier, second in donnees["conflits"]]
    )


def ouvrir_liste(cle):
    st.session_state.accueil_liste = cle
    st.session_state.accueil_detail = None


def voir_element(index):
    st.session_state.accueil_detail = index


def retour_liste():
    st.session_state.accueil_detail = None


def retour_accueil():
    ouvrir_liste(None)


def ouvrir_depuis_accueil(dossier_id, onglet, section=None):
    # En revenant plus tard sur l'accueil, on retrouve le tableau de bord, pas la liste
    retour_accueil()
    ouvrir_dossier(dossier_id, onglet, section)


class VueAccueil(Vue):
    @staticmethod
    def lien_ouvrir(cle, dossier_id, onglet, section=None, libelle="Ouvrir"):
        design.lien_action(libelle, cle, ouvrir_dossier, (dossier_id, onglet, section))


    @staticmethod
    def etat_rdv(rdv, maintenant):
        debut, fin = bornes(rdv)

        if fin <= maintenant:
            return "Passé", "neutre"

        return ("En cours", "ok") if debut <= maintenant else ("À venir", "")


    def afficher_rdvs_du_jour(self, rdvs, maintenant):
        design.titre_section(":material/today: Aujourd'hui")

        if not rdvs:
            design.vide("Aucun rendez-vous aujourd'hui.")

        for index, rdv in enumerate(rdvs):
            badge, classe = self.etat_rdv(rdv, maintenant)

            with design.ligne(f"rdv-{index}"):
                design.evenement(
                    rdv["titre"], f"{rdv['dossier']} · avec {rdv['avec'] or '—'} · {rdv['lieu'] or 'lieu à préciser'}",
                    SYMBOLES_RDV.get(rdv["type"], "event"), heure=heure_rdv(rdv), teinte=TEINTES_RDV[index % len(TEINTES_RDV)],
                    badge=badge, classe_badge=classe
                )
                self.lien_ouvrir(f"jour_{index}", rdv["dossier_id"], "planning", "agenda")

            if rdv.get("briefing"):
                with st.expander("Briefing"):
                    st.markdown(rdv["briefing"])


    def afficher_conflits(self, paires, doubles):
        design.titre_section(":material/warning: Conflits")

        if not paires and not doubles:
            design.vide("Aucun conflit.")

        for index, double in enumerate(doubles):
            with design.ligne(f"double-{index}"):
                design.texte_ligne(
                    double["prestataire"], ", ".join(double["dossiers"]), etat=f"réservé deux fois le {date_lisible(double['date'])}", classe_etat="alerte"
                )

        for index, (premier, second) in enumerate(paires):
            with design.ligne(f"conflit-{index}"):
                design.texte_ligne(
                    f"{premier['titre']} et {second['titre']}",
                    f"{heure_rdv(premier, True)} {premier['dossier']} / {heure_rdv(second, True)} {second['dossier']}",
                    etat="se chevauchent", classe_etat="alerte"
                )


    def confirmer_rdv(self, rdv):
        self.ctx.agenda.confirmer(rdv["titre"], rdv["date_heure"], rdv["dossier_id"])


    def afficher_confirmation(self, rdv):
        cle = f"{rdv['dossier_id']}_{rdv['date_heure']}_{rdv['titre']}"

        with design.ligne(f"confirmation-{cle}"):
            design.texte_ligne(rdv["titre"], f"{heure_rdv(rdv, True)} avec {rdv['avec']}", etat="confirmation non reçue")
            design.lien_action("Marquer confirmé", f"confirmer_{cle}", self.confirmer_rdv, (rdv,))


    def afficher_a_faire(self, elements):
        design.titre_section(":material/task_alt: À faire")

        if not elements:
            design.vide("Rien en attente.")

        for element in elements:
            messages = messages_a_traiter(element)

            if any(messages):
                with design.ligne(f"faire-{element['dossier_id']}"):
                    design.texte_ligne(element["dossier"], ", ".join(filter(None, messages)))
                    self.lien_ouvrir(f"faire_{element['dossier_id']}", element["dossier_id"], "messages", "a_envoyer", "Ouvrir les messages")

            if element["a_definir"]:
                with design.ligne(f"definir-{element['dossier_id']}"):
                    design.texte_ligne(element["dossier"], f"À définir : {', '.join(element['a_definir'])}")
                    self.lien_ouvrir(f"definir_{element['dossier_id']}", element["dossier_id"], "fiche", libelle="Compléter la fiche")

            for rdv in element["confirmations"]:
                self.afficher_confirmation(rdv)


    def afficher_paiements(self, factures):
        design.titre_section(":material/payments: Paiements")

        if not factures:
            design.vide("Aucun paiement à suivre.")

        for index, facture in enumerate(sorted(factures, key=lambda facture: facture["jours_restants"])):
            sens = "À encaisser auprès du client" if facture["sens"] == "client" else "À régler au prestataire"
            retard = facture["jours_restants"] < 0

            with design.ligne(f"paiement-{index}"):
                design.texte_ligne(
                    f"{facture['libelle']} · {montant(facture['montant'])}", f"{sens} · {facture['dossier']}",
                    etat=sans_couleur(echeance_lisible(facture["jours_restants"])).lower(), classe_etat="alerte" if retard else "attention"
                )
                self.lien_ouvrir(f"paiement_{index}", facture["dossier_id"], "budget", "budget")


    def afficher_a_surveiller(self, dossiers):
        design.titre_section(":material/auto_awesome: Prochains événements")

        if not dossiers:
            design.vide(f"Aucun événement dans les {JOURS_SURVEILLANCE} prochains jours.")

        for dossier in dossiers:
            fiche = self.ctx.dossiers.get(dossier["dossier_id"], {})
            manquants = f" · à définir : {', '.join(dossier['manquants'])}" if dossier["manquants"] else " · dossier complet"
            vignette = "mariage" if cle_type(fiche.get("type_evenement")) == "mariage" else "fete"

            with design.ligne(f"surveiller-{dossier['dossier_id']}"):
                design.evenement(
                    f"{noms_courts(fiche.get('noms')) or 'Sans nom'} · {libelle_evenement(fiche)}",
                    f"{date_lisible(fiche.get('date'))}{manquants}", vignette=vignette,
                    badge=f"J-{dossier['jours']}", classe_badge="" if dossier["manquants"] else "ok"
                )
                self.lien_ouvrir(f"surveiller_{dossier['dossier_id']}", dossier["dossier_id"], "fiche")


    @staticmethod
    def ouvrir_recherche():
        dossier_id = st.session_state.recherche

        if dossier_id:
            ouvrir_dossier(dossier_id)

        st.session_state.recherche = None


    def afficher_barre_recherche(self, a_faire):
        recherche, cloche = st.columns([6, 1], vertical_alignment="center")

        with recherche.container(key="recherche-globale"):
            st.selectbox(
                "Rechercher", list(self.ctx.dossiers), index=None, key="recherche", placeholder="Rechercher un événement, un client…",
                format_func=lambda dossier_id: libelle_dossier(self.ctx.dossiers[dossier_id]),
                label_visibility="collapsed", on_change=self.ouvrir_recherche
            )

        with cloche.popover(str(len(a_faire)) if a_faire else "", icon=":material/notifications:", help="Dossiers à traiter", width="stretch"):
            if not a_faire:
                design.vide("Rien en attente.")

            for element in a_faire:
                st.button(
                    element["dossier"], key=f"cloche_{element['dossier_id']}", type="tertiary",
                    on_click=ouvrir_dossier, args=(element["dossier_id"], "fiche" if element["a_definir"] else "messages")
                )


    def afficher_cartes(self, donnees):
        nombre_conflits = len(donnees["conflits"]) + len(donnees["doubles_reservations"])
        retards = any(facture["jours_restants"] < 0 for facture in donnees["paiements"])
        cartes = [
            ("rdv", "calendar_today", "", len(donnees["rdvs_du_jour"]), False),
            ("dossiers", "folder", "", len(donnees["a_faire"]), False),
            ("paiements", "euro", "rose", len(donnees["paiements"]), retards),
            ("conflits", "warning" if nombre_conflits else "check", "rose" if nombre_conflits else "menthe", nombre_conflits, bool(nombre_conflits))
        ]

        for colonne, (cle, symbole, teinte, valeur, alerte) in zip(st.columns(4), cartes, strict=True):
            with colonne:
                design.carte(cle, symbole, teinte, LISTES_ACCUEIL[cle], valeur, alerte, au_clic=ouvrir_liste, arguments=(cle,))


    def resume(self, cle, element, maintenant):
        """(titre, détail, état, classe de l'état) d'un élément, pour sa ligne dans la liste."""
        if cle == "rdv":
            return (
                f"{heure_rdv(element)} · {element['titre']}",
                f"{element['dossier']} · avec {element['avec'] or '—'} · {element['lieu'] or 'lieu à préciser'}",
                self.etat_rdv(element, maintenant)[0].lower(), "attention"
            )

        if cle == "dossiers":
            return element["dossier"], ", ".join(points_a_traiter(element)), "", "attention"

        if cle == "paiements":
            sens = "À encaisser auprès du client" if element["sens"] == "client" else "À régler au prestataire"
            return (
                f"{element['libelle']} · {montant(element['montant'])}", f"{sens} · {element['dossier']}",
                sans_couleur(echeance_lisible(element["jours_restants"])).lower(), "alerte" if element["jours_restants"] < 0 else "attention"
            )

        if element["genre"] == "double":
            return element["prestataire"], ", ".join(element["dossiers"]), f"réservé deux fois le {date_lisible(element['date'])}", "alerte"

        premier, second = element["premier"], element["second"]
        return (
            f"{premier['titre']} et {second['titre']}",
            f"{heure_rdv(premier, True)} {premier['dossier']} / {heure_rdv(second, True)} {second['dossier']}", "se chevauchent", "alerte"
        )


    def afficher_liste(self, cle, elements, maintenant):
        st.button("Retour à l'accueil", icon=":material/arrow_back:", key="retour_accueil", type="tertiary", on_click=retour_accueil)
        design.titre_section(f"{LISTES_ACCUEIL[cle]} ({len(elements)})")

        if not elements:
            design.vide("Rien pour l'instant.")

        for index, element in enumerate(elements):
            titre, detail, etat, classe = self.resume(cle, element, maintenant)

            with design.ligne(f"liste-{cle}-{index}"):
                design.texte_ligne(titre, detail, etat=etat, classe_etat=classe)
                st.button("Voir", key=f"voir_{cle}_{index}", icon=":material/chevron_right:", type="tertiary", on_click=voir_element, args=(index,))


    @staticmethod
    def ligne_detail(libelle, valeur):
        if valeur:
            st.markdown(f"**{libelle}** : {valeur}")


    @staticmethod
    def bouton_ouvrir(libelle, cle, dossier_id, onglet, section=None, principal=True):
        st.button(
            libelle, key=cle, icon=":material/arrow_forward:", type="primary" if principal else "secondary",
            on_click=ouvrir_depuis_accueil, args=(dossier_id, onglet, section)
        )


    def detail_rdv(self, rdv, maintenant):
        design.titre_section(f":material/{SYMBOLES_RDV.get(rdv['type'], 'event')}: {rdv['titre']}")
        self.ligne_detail("Client", rdv["dossier"])
        self.ligne_detail("Quand", f"{heure_rdv(rdv, True)} · {pluriel(rdv.get('duree_minutes', 60), 'minute')} · {self.etat_rdv(rdv, maintenant)[0].lower()}")
        self.ligne_detail("Avec", rdv["avec"] or "—")
        self.ligne_detail("Lieu", rdv["lieu"] or "à préciser")

        if rdv["avec"]:
            self.ligne_detail("Confirmation", "reçue" if rdv.get("confirme") else "pas encore reçue")

        if rdv.get("briefing"):
            with st.expander("Briefing", expanded=True):
                st.markdown(rdv["briefing"])

        with st.container(horizontal=True):
            self.bouton_ouvrir("Ouvrir l'agenda du client", "detail_agenda", rdv["dossier_id"], "planning", "agenda")

            if rdv["avec"] and not rdv.get("confirme"):
                st.button("Marquer confirmé", key="detail_confirmer", icon=":material/check:", on_click=self.confirmer_rdv, args=(rdv,))


    def detail_dossier(self, element):
        design.titre_section(f":material/folder: {element['dossier']}")
        messages = [message for message in messages_a_traiter(element) if message]

        if messages:
            st.markdown("**Messages** : " + ", ".join(messages))
            self.bouton_ouvrir("Ouvrir les messages", "detail_messages", element["dossier_id"], "messages", "a_envoyer")

        if element["a_definir"]:
            st.markdown(f"**À définir dans la fiche** : {', '.join(element['a_definir'])}")
            self.bouton_ouvrir("Compléter la fiche", "detail_fiche", element["dossier_id"], "fiche", principal=not messages)

        if element["confirmations"]:
            st.markdown("**Rendez-vous à faire confirmer**")

            for rdv in element["confirmations"]:
                self.afficher_confirmation(rdv)


    def detail_paiement(self, facture):
        design.titre_section(f":material/euro: {facture['libelle']}")
        self.ligne_detail("Montant", montant(facture["montant"]))
        self.ligne_detail("Sens", "à encaisser auprès du client" if facture["sens"] == "client" else "à régler au prestataire")
        self.ligne_detail("Client", facture["dossier"])
        self.ligne_detail("Poste de budget", facture["poste"])
        self.ligne_detail("Échéance", f"{date_lisible(facture['echeance'])} · {sans_couleur(echeance_lisible(facture['jours_restants'])).lower()}")
        self.bouton_ouvrir("Ouvrir le budget du client", "detail_budget", facture["dossier_id"], "budget", "budget")


    def detail_conflit(self, conflit):
        if conflit["genre"] == "double":
            design.titre_section(f":material/warning: {conflit['prestataire']} réservé deux fois")
            st.markdown(f"Le **{date_lisible(conflit['date'])}**, pour :")
            par_libelle = {libelle_dossier(fiche): dossier_id for dossier_id, fiche in self.ctx.dossiers.items()}

            for index, libelle in enumerate(conflit["dossiers"]):
                with design.ligne(f"double-detail-{index}"):
                    design.texte_ligne(libelle)

                    if libelle in par_libelle:
                        self.bouton_ouvrir("Ouvrir ses prestataires", f"detail_double_{index}", par_libelle[libelle], "prestataires", "prestataires", False)

            st.caption("Vérifiez avec le prestataire qu'il peut assurer les deux événements, ou choisissez-en un autre pour l'un des clients.")
            return

        design.titre_section(":material/warning: Deux rendez-vous se chevauchent")

        for index, rdv in enumerate([conflit["premier"], conflit["second"]]):
            with design.ligne(f"chevauchement-detail-{index}"):
                design.texte_ligne(rdv["titre"], f"{heure_rdv(rdv, True)} · {rdv['dossier']} · {rdv['lieu'] or 'lieu à préciser'}")
                self.bouton_ouvrir("Ouvrir l'agenda", f"detail_chevauchement_{index}", rdv["dossier_id"], "planning", "agenda", False)

        st.caption("Déplacez l'un des deux rendez-vous depuis l'agenda du client concerné.")


    def afficher_detail(self, cle, element, nombre, maintenant):
        st.button(
            f"Retour : {LISTES_ACCUEIL[cle].lower()} ({nombre})", icon=":material/arrow_back:", key="retour_liste",
            type="tertiary", on_click=retour_liste
        )

        if cle == "rdv":
            self.detail_rdv(element, maintenant)
        elif cle == "dossiers":
            self.detail_dossier(element)
        elif cle == "paiements":
            self.detail_paiement(element)
        else:
            self.detail_conflit(element)


    def afficher_vue_liste(self):
        cle = st.session_state.accueil_liste
        maintenant = datetime.now()
        elements = elements_de_la_liste(cle, synthese(maintenant=maintenant))
        index = st.session_state.get("accueil_detail")

        # L'élément a pu disparaître (rendez-vous confirmé, facture payée…) : on revient à la liste
        if index is not None and index < len(elements):
            self.afficher_detail(cle, elements[index], len(elements), maintenant)
        else:
            self.afficher_liste(cle, elements, maintenant)


    def afficher_demo(self):
        with st.expander("Données de démonstration", icon=":material/science:"):
            if demo_active():
                st.caption(
                    "La démonstration est chargée : l'anniversaire de Tom, "
                    "la baby shower d'Inès & Malik, le séminaire de "
                    "Nova Tech et des éléments "
                    "ajoutés au mariage de Léa & Liam. Les retirer ne touche pas à vos propres données."
                )

                if st.button("Retirer les données de démonstration", icon=":material/delete:"):
                    retirer_demo()
                    nettoyer_index()
                    self.ctx.recharger_donnees()
                    st.rerun()
            else:
                st.caption(
                    "Ajoute un anniversaire, une baby shower, un séminaire "
                    "d'entreprise et des éléments au mariage de Léa & "
                    "Liam, datés à partir d'aujourd'hui."
                )

                if st.button("Ajouter les données de démonstration", icon=":material/add:"):
                    creer_demo()
                    self.ctx.recharger_donnees()
                    st.rerun()


    def afficher_aujourd_hui(self):
        maintenant = datetime.now()
        donnees = synthese(maintenant=maintenant)
        nom = nom_organisateur()
        self.afficher_barre_recherche(donnees["a_faire"])
        design.banniere(
            f"{salutation()}, {nom.split()[0]} !" if nom else f"{salutation()} !",
            f"{date_longue(maintenant)} {maintenant.year}", "Créons des moments inoubliables."
        )
        self.afficher_cartes(donnees)
        gauche, droite = st.columns([2, 1])

        with gauche:
            with design.bloc("jour"):
                self.afficher_rdvs_du_jour(donnees["rdvs_du_jour"], maintenant)

            with design.bloc("faire"):
                self.afficher_a_faire(donnees["a_faire"])

        with droite:
            st.button("Nouveau dossier", icon=":material/add:", key="nouveau_dossier_accueil", type="primary", width="stretch", on_click=ouvrir_nouveau_dossier)

            with design.bloc("evenements"):
                self.afficher_a_surveiller(donnees["a_surveiller"])

            with design.bloc("conflits"):
                self.afficher_conflits(donnees["conflits"], donnees["doubles_reservations"])

            with design.bloc("paiements"):
                self.afficher_paiements(donnees["paiements"])


    def afficher_tableau_de_bord(self):
        if st.session_state.get("accueil_liste") in LISTES_ACCUEIL:
            self.afficher_vue_liste()
            return

        self.afficher_aujourd_hui()
        design.titre_section("Demander à AURORE")

        # La discussion porte sur un dossier : sans client ouvert, AURORE n'a rien à consulter
        if not self.ctx.agent:
            st.caption("Ouvrez un client (page Clients ou menu) pour discuter avec AURORE de son événement.")
            self.afficher_demo()
            return

        historique = self.ctx.agent.lire_historique()
        composants.afficher_boutons_messages("raccourcis", RACCOURCIS)

        if historique:
            st.caption("Dernier échange avec AURORE. Toute la discussion est dans Messages.")
            VueDiscussion(self.ctx).afficher_conversation(historique[-2:])

        self.afficher_demo()
