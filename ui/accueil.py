from datetime import date, datetime, timedelta
from html import escape

import streamlit as st

from config.evenements import libelle_evenement
from donnees.demo import creer_demo, demo_active, retirer_demo
from donnees.dossiers import libelle_dossier
from metier.accueil import JOURS_SURVEILLANCE, etat_rdv, frise_du_jour, heure_lisible, jours_avant, rdvs_de_la_semaine, resume_journee
from metier.agenda import bornes
from metier.devis import date_lisible
from metier.soleil import heures_du_soleil
from textes import JOURS, MOIS, RACCOURCIS, date_longue, montant, noms_courts, pluriel
from ui import composants, design
from ui.commun import echeance_lisible, heure_rdv, ouvrir_dossier, sans_couleur
from ui.contexte import Vue
from ui.discussion import VueDiscussion
from ui.habillage import nom_evenement, nom_organisateur, salutation
from ui.index_documents import nettoyer_index


PASTILLES_RDV = {"passe": ("Passé", "check"), "en_cours": ("En cours", "radio_button_checked"), "a_venir": ("À venir", "schedule")}

VOYELLES = "aeiouyhàâéèêëîïôûü"

TEXTE_DEMO_ACTIVE = (
    "La démonstration est chargée : l'anniversaire de Tom, la baby shower d'Inès & Malik, le séminaire de Nova Tech "
    "et des éléments ajoutés au mariage de Léa & Liam. Les retirer ne touche pas à vos propres données."
)

TEXTE_DEMO_ABSENTE = (
    "Ajoute un anniversaire, une baby shower, un séminaire d'entreprise et des éléments au mariage de Léa & Liam, "
    "datés à partir d'aujourd'hui."
)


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
    retour_accueil()
    ouvrir_dossier(dossier_id, onglet, section)


def accorder(nombre, singulier, forme_plurielle):
    return singulier if nombre <= 1 else forme_plurielle


def date_complete(jour):
    numero = "1<sup>er</sup>" if jour.day == 1 else str(jour.day)
    return f"{JOURS[jour.weekday()].capitalize()} {numero} {MOIS[jour.month - 1]} {jour.year}"


def moment_du_jour(maintenant):
    soleil = heures_du_soleil(maintenant.date())

    if maintenant < soleil.lever:
        return "dark_mode", f"nuit, lever à {heure_lisible(soleil.lever)}"

    if maintenant < soleil.coucher:
        return "light_mode", f"jour, coucher à {heure_lisible(soleil.coucher)}"

    lendemain = heures_du_soleil(maintenant.date() + timedelta(days=1))
    return "dark_mode", f"nuit, lever demain à {heure_lisible(lendemain.lever)}"


def date_evenement(dossier):
    try:
        jour = date.fromisoformat(dossier.get("date") or "")
    except ValueError:
        return ""

    return f"{JOURS[jour.weekday()]} {jour:%d/%m/%Y}"


def de(noms):
    return f"d'{noms}" if noms[:1].lower() in VOYELLES else f"de {noms}"


def rebours(jours):
    return "Jour J" if jours == 0 else f"J-{jours}"


class VueAccueil(Vue):
    def dossier(self, dossier_id):
        return self.ctx.dossiers.get(dossier_id, {})


    def chapeau(self, a_surveiller):
        if not a_surveiller:
            return "Créons des moments inoubliables."

        prochain = a_surveiller[0]
        dossier = self.dossier(prochain["dossier_id"])
        noms = noms_courts(dossier.get("noms")) or "Sans nom"
        quand = "aujourd'hui" if prochain["jours"] == 0 else f"dans {pluriel(prochain['jours'], 'jour')}"
        jour = date.fromisoformat(dossier["date"])

        return f"Prochain jour J : {libelle_evenement(dossier).lower()} {de(noms)}, {date_longue(jour)}, {quand}."


    def afficher_entete(self, donnees, maintenant):
        nom = nom_organisateur()
        prenom = f',<br><span class="dorure-texte">{escape(nom.split()[0])}</span>' if nom else ""
        symbole, soleil = moment_du_jour(maintenant)
        design.afficher_html(
            f'<div class="accueil-entete ciel-masque-doux">'
            f'<p class="ligne-date">{design.symbole_html(symbole)}<span>{date_complete(maintenant)} · '
            f'{heure_lisible(maintenant)} · {escape(soleil)}</span></p>'
            f'<h1>{escape(salutation())}{prenom}</h1><p class="chapeau ciel-masque">{escape(self.chapeau(donnees["a_surveiller"]))}</p></div>'
        )


    @staticmethod
    def afficher_repere(cle, valeur, libelle):
        with st.container(key=f"repere-{cle}"):
            design.afficher_html(f'<p class="repere ciel-masque"><b class="chiffre">{valeur}</b><span>{escape(libelle)}</span></p>')
            st.button(f"Ouvrir : {LISTES_ACCUEIL[cle]}", key=f"ouvrir_{cle}", type="tertiary", on_click=ouvrir_liste, args=(cle,))


    def afficher_reperes(self, donnees):
        rdvs, a_traiter, paiements = donnees["rdvs_du_jour"], donnees["a_faire"], donnees["paiements"]
        conflits = len(donnees["conflits"]) + len(donnees["doubles_reservations"])
        reperes = [
            ("rdv", len(rdvs), "rendez-vous du jour"),
            ("dossiers", len(a_traiter), accorder(len(a_traiter), "dossier à traiter", "dossiers à traiter")),
            ("paiements", len(paiements), accorder(len(paiements), "paiement à suivre", "paiements à suivre")),
            ("conflits", conflits, accorder(conflits, "conflit à résoudre", "conflits à résoudre"))
        ]

        with st.container(key="accueil-reperes", horizontal=True):
            for repere in reperes:
                self.afficher_repere(*repere)


    def afficher_paiement(self, index, facture):
        sens = "À encaisser auprès du client" if facture["sens"] == "client" else "À régler au prestataire"
        etat = "danger" if facture["jours_restants"] < 0 else "attention"
        dossier = nom_evenement(self.dossier(facture["dossier_id"]))

        with design.carte_alerte(
            f"paiement-{index}", etat, sans_couleur(echeance_lisible(facture["jours_restants"])), facture["libelle"],
            f"{sens} · {dossier}", montant(facture["montant"]), "euro"
        ):
            st.button("Voir le budget", key=f"paiement_{index}", on_click=ouvrir_dossier, args=(facture["dossier_id"], "budget", "budget"))


    def afficher_double(self, index, double):
        with design.carte_alerte(
            f"double-{index}", "attention", "Conflit", f"{double['prestataire']} réservé deux fois le {date_lisible(double['date'])}",
            ", ".join(double["dossiers"]), symbole="warning"
        ):
            st.button("Résoudre", key=f"double_{index}", type="primary", on_click=ouvrir_dossier, args=(double["dossier_id"], "prestataires"))


    def afficher_chevauchement(self, index, premier, second):
        details = f"Se chevauchent : {heure_rdv(premier, True)} {premier['dossier']} / {heure_rdv(second, True)} {second['dossier']}"

        with design.carte_alerte(f"conflit-{index}", "attention", "Conflit", f"{premier['titre']} et {second['titre']}", details, symbole="warning"):
            st.button("Résoudre", key=f"conflit_{index}", type="primary", on_click=ouvrir_dossier, args=(premier["dossier_id"], "planning", "agenda"))


    def afficher_urgences(self, donnees):
        if not (donnees["paiements"] or donnees["doubles_reservations"] or donnees["conflits"]):
            return

        with st.container(key="accueil-urgences", horizontal=True):
            for index, facture in enumerate(sorted(donnees["paiements"], key=lambda facture: facture["jours_restants"])):
                self.afficher_paiement(index, facture)

            for index, double in enumerate(donnees["doubles_reservations"]):
                self.afficher_double(index, double)

            for index, (premier, second) in enumerate(donnees["conflits"]):
                self.afficher_chevauchement(index, premier, second)


    def echeance_html(self):
        factures = self.ctx.budget.factures_a_payer()

        if not factures:
            return ""

        facture = factures[0]
        etat = "danger" if facture["jours_restants"] < 0 else "attention"
        quand = sans_couleur(echeance_lisible(facture["jours_restants"])).lower()

        return (
            f'<div><dt>Prochaine échéance</dt><dd><span class="point {etat}" aria-hidden="true"></span>'
            f'{escape(facture["libelle"])}, {escape(montant(facture["montant"]))}, {escape(quand)}</dd></div>'
        )


    def budget_html(self, prevu):
        engage = self.ctx.budget.total_engage()

        if not prevu:
            return f'<div><dt>Budget engagé</dt><dd>{escape(montant(engage))} engagés</dd></div>' if engage else ""

        part = round(100 * engage / prevu)
        return (
            f'<div><dt>Budget engagé</dt><dd>{part} % · {escape(montant(engage))} sur {escape(montant(prevu))}</dd>'
            f'<div class="jauge" role="img" aria-label="{part} % du budget engagé"><span style="--part:{min(part, 100)}%"></span></div></div>'
        )


    def semaine_html(self, fiche, maintenant):
        rdvs = len(rdvs_de_la_semaine(self.ctx.agenda.rdvs, maintenant))
        invites = fiche.get("nombre_invites") or self.ctx.liste_invites.personnes(["Invité", "Confirmé"])
        morceaux = [pluriel(rdvs, "rendez-vous", "rendez-vous") if rdvs else "", f"{pluriel(invites, 'invité')} prévus" if invites else ""]

        if not any(morceaux):
            return ""

        return f'<div><dt>Cette semaine</dt><dd>{escape(" · ".join(filter(None, morceaux)))}</dd></div>'


    def afficher_save_the_date(self, maintenant):
        if not self.ctx.dossier_id:
            return

        fiche = self.ctx.fiche_evenement.donnees
        noms = noms_courts(fiche.get("noms")) or "Sans nom"
        jours = jours_avant(fiche, maintenant.date())
        jour = date.fromisoformat(fiche["date"]) if jours is not None else None
        quand = " · ".join(filter(None, [f"{date_longue(jour)} {jour.year}" if jour else "", fiche.get("lieu")]))
        rebours_html = f'<p class="rebours"><b class="chiffre">{rebours(jours)}</b><span>avant le jour J</span></p>' if jours is not None and jours >= 0 else ""
        faits = self.echeance_html() + self.budget_html(fiche.get("budget")) + self.semaine_html(fiche, maintenant)

        with st.container(key="accueil-save-the-date"):
            design.afficher_html(
                f'<div class="save-the-date ciel-masque"><div class="haut">{design.monogramme_html(fiche.get("noms"))}'
                f'<div><p class="cle">Save the date</p><h2>{escape(noms)}</h2><p class="quand">{escape(quand)}</p></div>{rebours_html}</div>'
                f'<hr class="filet-dore">{f"<dl>{faits}</dl>" if faits else ""}</div>'
            )
            st.button("Ouvrir le dossier", key="ouvrir_dossier_actif", type="primary", on_click=ouvrir_dossier, args=(self.ctx.dossier_id, "fiche"))


    def afficher_heros(self, donnees, maintenant):
        with st.container(key="accueil-heros"):
            texte, carte = st.columns([3, 2])

            with texte:
                self.afficher_entete(donnees, maintenant)
                self.afficher_reperes(donnees)
                self.afficher_urgences(donnees)

            with carte:
                self.afficher_save_the_date(maintenant)


    @staticmethod
    def frise_html(rdvs, maintenant):
        soleil = heures_du_soleil(maintenant.date())
        frise = frise_du_jour(rdvs, maintenant, soleil.lever, soleil.coucher)
        reperes = "".join(
            f'<span class="trait" style="--x:{repere["x"]}%"></span><span class="libelle bas" style="--x:{repere["x"]}%">{escape(repere["texte"])}</span>'
            for repere in frise["reperes"]
        )
        points = "".join(f'<span class="point-rdv" style="--x:{x}%"></span>' for x in frise["rdvs"])
        heures = "".join(f'<span class="libelle haut" style="--x:{groupe["x"]}%">{escape(groupe["texte"])}</span>' for groupe in frise["groupes"])
        maintenant_html = (
            f'<span class="point-maintenant" style="--x:{frise["maintenant"]["x"]}%"></span>'
            f'<span class="libelle bas maintenant" style="--x:{frise["maintenant"]["x"]}%">{escape(frise["maintenant"]["texte"])}</span>'
        )
        resume = ", ".join([*(repere["texte"] for repere in frise["reperes"]), *(groupe["texte"] for groupe in frise["groupes"])])

        return (
            f'<div class="frise-jour ciel-masque" role="img" aria-label="Journée : {escape(resume)}. Il est {escape(frise["maintenant"]["texte"])}.">'
            f'<span class="rail"></span>{reperes}{points}{heures}{maintenant_html}</div>'
        )


    def afficher_rdv(self, index, rdv, maintenant):
        etat = etat_rdv(rdv, maintenant)
        libelle, symbole = PASTILLES_RDV[etat]
        avec = f" · avec {rdv['avec']}" if rdv["avec"] else ""
        lieu = f" · {rdv['lieu']}" if rdv.get("lieu") and rdv["lieu"] != rdv["avec"] else ""
        detail = f"{nom_evenement(self.dossier(rdv['dossier_id']))}{avec}{lieu}"

        with st.container(key=f"accueil-rdv-{index}", horizontal=True, vertical_alignment="center"):
            design.afficher_html(
                f'<div class="rdv ciel-masque"><time class="chiffre">{heure_lisible(bornes(rdv)[0])}</time>'
                f'<div><p class="titre">{escape(rdv["titre"])}</p><p class="detail">{escape(detail)}</p></div>'
                f'<span class="etat {etat}">{design.symbole_html(symbole)}{libelle}</span></div>'
            )
            st.button("Ouvrir", key=f"jour_{index}", on_click=ouvrir_dossier, args=(rdv["dossier_id"], "planning", "agenda"))

        if rdv.get("briefing"):
            with st.expander("Briefing"):
                st.markdown(rdv["briefing"])


    def afficher_journee(self, rdvs, maintenant):
        with st.container(key="accueil-tete-jour", horizontal=True, vertical_alignment="bottom"):
            design.titre_section("Aujourd'hui")

            if rdvs:
                design.afficher_html(f'<p class="resume ciel-masque">{escape(resume_journee(rdvs, maintenant))}</p>')

        design.afficher_html(self.frise_html(rdvs, maintenant))

        for index, rdv in enumerate(rdvs):
            self.afficher_rdv(index, rdv, maintenant)

        if not any(etat_rdv(rdv, maintenant) != "passe" for rdv in rdvs):
            moment = "Ce soir" if maintenant.hour >= 18 else "Ensuite"
            texte = "Rien de prévu." if rdvs else "Aucun rendez-vous aujourd'hui."
            design.afficher_html(f'<div class="rdv rdv-fin ciel-masque"><time>{moment}</time><p>{texte}</p></div>')


    def afficher_carton(self, cle, titre, detail, libelle, au_clic, arguments):
        with design.carton(f"accueil-{cle}"):
            design.afficher_html(f'<p class="titre">{escape(titre)}</p><p class="detail">{escape(detail)}</p>')
            st.button(libelle, key=cle.replace("-", "_"), on_click=au_clic, args=arguments)


    def confirmer_rdv(self, rdv):
        self.ctx.agenda.confirmer(rdv["titre"], rdv["date_heure"], rdv["dossier_id"])


    def afficher_element(self, element):
        dossier_id = element["dossier_id"]
        titre = nom_evenement(self.dossier(dossier_id))
        messages = messages_a_traiter(element)

        if any(messages):
            self.afficher_carton(f"faire-{dossier_id}", titre, ", ".join(filter(None, messages)), "Ouvrir les messages",
                                 ouvrir_dossier, (dossier_id, "messages", "a_envoyer"))

        if element["a_definir"]:
            self.afficher_carton(f"definir-{dossier_id}", titre, f"À définir : {', '.join(element['a_definir'])}", "Compléter la fiche",
                                 ouvrir_dossier, (dossier_id, "fiche"))

        for rdv in element["confirmations"]:
            cle = f"confirmer-{dossier_id}-{rdv['date_heure']}-{rdv['titre']}"
            self.afficher_carton(cle, rdv["titre"], f"{heure_rdv(rdv, True)} avec {rdv['avec']} · confirmation non reçue", "Marquer confirmé",
                                 self.confirmer_rdv, (rdv,))


    def afficher_a_faire(self, elements):
        with st.container(key="accueil-a-faire"):
            design.titre_section("À faire")

            if not elements:
                design.vide("Rien en attente.")

            for element in elements:
                self.afficher_element(element)


    def afficher_evenement(self, element):
        dossier = self.dossier(element["dossier_id"])
        noms = noms_courts(dossier.get("noms")) or "Sans nom"
        manquants = f" · à définir : {', '.join(element['manquants'])}" if element["manquants"] else ""
        detail = f"{libelle_evenement(dossier)} · {date_evenement(dossier)}{manquants}"

        with design.carton(f"accueil-evenement-{element['dossier_id']}", horizontal=True):
            design.afficher_html(
                f'<div class="evenement">{design.monogramme_html(dossier.get("noms"), "vignette")}'
                f'<div><p class="titre">{escape(noms)}</p><p class="detail">{escape(detail)}</p></div>'
                f'<b class="rebours chiffre">{rebours(element["jours"])}</b></div>'
            )
            st.button("Ouvrir", key=f"surveiller_{element['dossier_id']}", on_click=ouvrir_dossier, args=(element["dossier_id"], "fiche"))


    def afficher_evenements(self, a_surveiller):
        with st.container(key="accueil-evenements"):
            design.titre_section("Prochains événements")

            if not a_surveiller:
                design.vide(f"Aucun événement dans les {JOURS_SURVEILLANCE} prochains jours.")

            for element in a_surveiller:
                self.afficher_evenement(element)


    def afficher_demander(self):
        with st.container(key="accueil-demander"):
            design.titre_section("Demander à AURORE")

            if not self.ctx.agent:
                design.vide("Ouvrez un client (page Clients ou menu) pour discuter avec AURORE de son événement.")
                return

            historique = self.ctx.agent.lire_historique()
            composants.afficher_boutons_messages("raccourcis", RACCOURCIS)

            if historique:
                with design.carte("accueil-echange"):
                    design.afficher_html('<p class="resume">Dernier échange avec AURORE · toute la discussion est dans Messages.</p>')
                    VueDiscussion(self.ctx).afficher_conversation(historique[-2:])


    def resume(self, cle, element, maintenant):
        if cle == "rdv":
            return (
                f"{heure_rdv(element)} · {element['titre']}",
                f"{element['dossier']} · avec {element['avec'] or '—'} · {element['lieu'] or 'lieu à préciser'}",
                PASTILLES_RDV[etat_rdv(element, maintenant)][0].lower(), "attention"
            )

        if cle == "dossiers":
            return element["dossier"], ", ".join(points_a_traiter(element)), "", "attention"

        if cle == "paiements":
            sens = "À encaisser auprès du client" if element["sens"] == "client" else "À régler au prestataire"
            return (
                f"{element['libelle']} · {montant(element['montant'])}", f"{sens} · {element['dossier']}",
                sans_couleur(echeance_lisible(element["jours_restants"])).lower(), "danger" if element["jours_restants"] < 0 else "attention"
            )

        if element["genre"] == "double":
            return element["prestataire"], ", ".join(element["dossiers"]), f"réservé deux fois le {date_lisible(element['date'])}", "danger"

        premier, second = element["premier"], element["second"]
        return (
            f"{premier['titre']} et {second['titre']}",
            f"{heure_rdv(premier, True)} {premier['dossier']} / {heure_rdv(second, True)} {second['dossier']}", "se chevauchent", "danger"
        )


    def afficher_liste(self, cle, elements, maintenant):
        st.button("Retour à l'accueil", icon=":material/arrow_back:", key="retour_accueil", type="tertiary", on_click=retour_accueil)
        design.titre_section(f"{LISTES_ACCUEIL[cle]} ({len(elements)})")

        if not elements:
            design.vide("Rien pour l'instant.")
            return

        with design.carte(f"accueil-liste-{cle}"):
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
        design.titre_section(rdv["titre"])
        quand = f"{heure_rdv(rdv, True)} · {pluriel(rdv.get('duree_minutes', 60), 'minute')} · {PASTILLES_RDV[etat_rdv(rdv, maintenant)][0].lower()}"
        self.ligne_detail("Client", rdv["dossier"])
        self.ligne_detail("Quand", quand)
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
        design.titre_section(element["dossier"])
        messages = [message for message in messages_a_traiter(element) if message]

        if messages:
            st.markdown("**Messages** : " + ", ".join(messages))
            self.bouton_ouvrir("Ouvrir les messages", "detail_messages", element["dossier_id"], "messages", "a_envoyer")

        if element["a_definir"]:
            st.markdown(f"**À définir dans la fiche** : {', '.join(element['a_definir'])}")
            self.bouton_ouvrir("Compléter la fiche", "detail_fiche", element["dossier_id"], "fiche", principal=not messages)

        for rdv in element["confirmations"]:
            self.afficher_carton(
                f"detail-confirmer-{element['dossier_id']}-{rdv['date_heure']}-{rdv['titre']}", rdv["titre"],
                f"{heure_rdv(rdv, True)} avec {rdv['avec']} · confirmation non reçue", "Marquer confirmé", self.confirmer_rdv, (rdv,)
            )


    def detail_paiement(self, facture):
        design.titre_section(facture["libelle"])
        self.ligne_detail("Montant", montant(facture["montant"]))
        self.ligne_detail("Sens", "à encaisser auprès du client" if facture["sens"] == "client" else "à régler au prestataire")
        self.ligne_detail("Client", facture["dossier"])
        self.ligne_detail("Poste de budget", facture["poste"])
        self.ligne_detail("Échéance", f"{date_lisible(facture['echeance'])} · {sans_couleur(echeance_lisible(facture['jours_restants'])).lower()}")
        self.bouton_ouvrir("Ouvrir le budget du client", "detail_budget", facture["dossier_id"], "budget", "budget")


    def detail_conflit(self, conflit):
        if conflit["genre"] == "double":
            design.titre_section(f"{conflit['prestataire']} réservé deux fois")
            st.markdown(f"Le **{date_lisible(conflit['date'])}**, pour :")
            par_libelle = {libelle_dossier(fiche): dossier_id for dossier_id, fiche in self.ctx.dossiers.items()}

            for index, libelle in enumerate(conflit["dossiers"]):
                with design.ligne(f"double-detail-{index}"):
                    design.texte_ligne(libelle)

                    if libelle in par_libelle:
                        self.bouton_ouvrir("Ouvrir ses prestataires", f"detail_double_{index}", par_libelle[libelle], "prestataires", "prestataires", False)

            st.caption("Vérifiez avec le prestataire qu'il peut assurer les deux événements, ou choisissez-en un autre pour l'un des clients.")
            return

        design.titre_section("Deux rendez-vous se chevauchent")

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

        with design.carte(f"accueil-detail-{cle}"):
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
        elements = elements_de_la_liste(cle, self.ctx.synthese)
        index = st.session_state.get("accueil_detail")

        with st.container(key="accueil-liste"):
            if index is not None and index < len(elements):
                self.afficher_detail(cle, elements[index], len(elements), maintenant)
            else:
                self.afficher_liste(cle, elements, maintenant)


    def basculer_demo(self):
        if demo_active():
            retirer_demo()
            nettoyer_index()
        else:
            creer_demo()

        self.ctx.recharger_donnees()


    def afficher_demo(self):
        active = demo_active()
        texte = TEXTE_DEMO_ACTIVE if active else TEXTE_DEMO_ABSENTE
        libelle = "Retirer les données de démonstration" if active else "Ajouter les données de démonstration"

        with st.container(key="accueil-demo"):
            design.afficher_html(
                f'<p class="demo">{design.symbole_html("info")}<span><b>Données de démonstration</b> {escape(texte)}</span></p>'
            )
            st.button(libelle, key="basculer_demo", icon=":material/close:" if active else ":material/add:", type="tertiary", on_click=self.basculer_demo)


    def afficher_tableau_de_bord(self):
        if st.session_state.get("accueil_liste") in LISTES_ACCUEIL:
            self.afficher_vue_liste()
            return

        maintenant = datetime.now()
        donnees = self.ctx.synthese
        self.afficher_heros(donnees, maintenant)

        with st.container(key="accueil-grille"):
            gauche, droite = st.columns([7, 5])

            with gauche:
                self.afficher_journee(donnees["rdvs_du_jour"], maintenant)
                self.afficher_demander()

            with droite:
                self.afficher_a_faire(donnees["a_faire"])
                self.afficher_evenements(donnees["a_surveiller"])
                self.afficher_demo()
