from datetime import datetime

import streamlit as st
from groq import APIError

from config import features
from config.profils import ORGANISATEUR
from donnees.dossiers import libelle_dossier
from donnees.stockage import premier
from metier.achats_salle import POSTE_BUDGET, ListeAchats
from metier.agenda import AUTRE_TYPE, TYPES_RDV, bornes, type_rdv
from metier.description_salle import DescriptionSalle
from metier.jour_j import (
    AUCUNE_TABLE,
    COLONNES_DEROULE,
    ELEMENTS_SALLE,
    FORMES_TABLE,
    MURS,
    TABLE_HONNEUR,
    creer_tables,
    generer_deroule_pdf,
    generer_plan_table_pdf,
    invites_a_placer,
    nettoyer_deroule,
    personnes,
)
from metier.messages import fiche_publique
from metier.plan_photo import COTE_MAXIMAL_M, COTE_MINIMAL_M, TABLES_MAXIMALES, TYPES_IMAGE, PlanDepuisPhoto
from metier.rgpd import recap_anonyme, recap_sans_sante, recoit_donnees_sante, sante_partageable
from metier.salle import EMPLACEMENTS, MARGE, UNITES_PAR_METRE, chevauchements, couleurs_salle, disposer, tables_necessaires
from metier.salle import emplacement as emplacement_dans_la_salle
from textes import CHOIX_TYPE_RDV, date_longue, message_erreur, montant, pluriel
from ui import composants, design
from ui.commun import AUCUN, CONFIG_COLONNES_DEROULE, DELAI_BRIEFING_AUTOMATIQUE, FORMAT_DATE
from ui.contexte import Vue
from ui.habillage import frise_html, plan_salle_html
from ui.salle_3d import salle_3d


class VuePlanning(Vue):
    def afficher_rappels_rdv(self):
        for rdv in self.ctx.rdvs_visibles(self.ctx.agenda.rdvs_proches()):
            date_lisible = datetime.fromisoformat(rdv["date_heure"]).strftime("%d/%m à %H:%M")
            st.info(f"Bientôt : {rdv['titre']} le {date_lisible} avec {rdv['avec']}", icon=":material/event:")


    def generer_briefing(self, rdv):
        if self.ctx.prestataire:
            donnees_evenement = self.ctx.infos_pour_destinataire(self.ctx.prestataire["id"])
            historique, budget, fiche = [], [], fiche_publique(self.ctx.prestataire)
        else:
            fiche = self.ctx.carnet.trouver_par_nom(rdv["avec"])
            besoin_sante = type_rdv(rdv) == "Dégustation" or recoit_donnees_sante(fiche)
            avec_sante = besoin_sante and sante_partageable(self.ctx.fiche_evenement.donnees)
            donnees_evenement = self.ctx.fiche_evenement.infos_sans_historique(avec_sante=avec_sante)
            historique, budget = self.ctx.fiche_evenement.donnees["historique"], self.ctx.budget.resume()

        if self.ctx.liste_invites.invites:
            recap = self.ctx.liste_invites.recap_traiteur()
            avec_sante = "allergies_interdits" in donnees_evenement
            donnees_evenement["invites"] = recap_anonyme(recap) if avec_sante else recap_sans_sante(recap)

        return self.ctx.agent.preparer_briefing(rdv, donnees_evenement, historique, budget, fiche)


    def briefing(self, rdv):
        if self.ctx.prestataire:
            return st.session_state.briefings.get(f"{rdv['titre']}_{rdv['date_heure']}")

        return rdv.get("briefing")


    def preparer_briefing(self, rdv):
        with st.spinner(f"AURORE prépare le briefing de « {rdv['titre']} »…"):
            texte = self.generer_briefing(rdv)

        if self.ctx.prestataire:
            st.session_state.briefings[f"{rdv['titre']}_{rdv['date_heure']}"] = texte
            return

        rdv["briefing"] = texte
        self.ctx.agenda.sauvegarder()


    def briefing_automatique(self, rdv):
        if self.ctx.prestataire or rdv.get("briefing") or bornes(rdv)[0] - datetime.now() > DELAI_BRIEFING_AUTOMATIQUE:
            return

        try:
            self.preparer_briefing(rdv)
        except APIError:
            st.caption("Le briefing automatique n'a pas pu être préparé. Réessayez avec le bouton ci-dessous.")


    def afficher_rdvs(self, lecture_seule=False):
        rdvs = self.ctx.rdvs_visibles(self.ctx.agenda.rdvs_a_venir())

        if not rdvs:
            design.vide("Aucun rendez-vous à venir.")

        for rdv in rdvs:
            debut = datetime.fromisoformat(rdv["date_heure"])
            cle = f"{rdv['titre']}_{rdv['date_heure']}"
            confirmation = ":green[:material/check_circle: confirmé]" if rdv.get("confirme") else ":orange[:material/hourglass_top: à confirmer]"

            with st.container(border=True):
                st.markdown(
                    f"**{rdv['titre']}** · :gray[{type_rdv(rdv)}] — {date_longue(debut)} à {debut:%H:%M} "
                    f"({rdv['duree_minutes']} min)" + (f" · {confirmation}" if rdv["avec"] else "")
                )
                st.markdown(f":material/location_on: {rdv['lieu'] or 'Lieu à préciser'} · :material/person: {rdv['avec'] or '—'}")

                bouton_briefing, bouton_confirmer, bouton_supprimer = st.columns([3, 2, 1])

                if rdv["avec"] and not rdv.get("confirme") and not lecture_seule:
                    bouton_confirmer.button(
                        "Marquer confirmé", key=f"confirme_{cle}", icon=":material/check:",
                        on_click=self.ctx.agenda.confirmer, args=(rdv["titre"], rdv["date_heure"], self.ctx.dossier_id)
                    )

                self.briefing_automatique(rdv)
                libelle = "Mettre à jour le briefing" if self.briefing(rdv) else "Préparer le briefing"

                if bouton_briefing.button(libelle, icon=":material/assignment:", key=f"brief_{cle}"):
                    self.preparer_briefing(rdv)

                if not lecture_seule and bouton_supprimer.button("Supprimer", key=f"del_{cle}"):
                    self.ctx.agenda.supprimer_rdv(rdv["titre"], rdv["date_heure"])
                    st.session_state.briefings.pop(cle, None)
                    st.rerun()

                if self.briefing(rdv):
                    with st.expander("Briefing avant le rendez-vous", icon=":material/assignment:", expanded=True):
                        st.markdown(self.briefing(rdv))

        if rdvs:
            st.download_button(
                "Exporter vers mon calendrier (.ics)", icon=":material/download:",
                data=self.ctx.agenda.exporter_ics(rdvs),
                file_name="aurore_rendez_vous.ics",
                mime="text/calendar"
            )

        if self.ctx.outils.avec_outlook and not self.ctx.prestataire and st.button("Envoyer mes rendez-vous vers Outlook", icon=":material/outbox:"):
            with st.spinner("Synchronisation avec Outlook…"):
                nombre_envoyes = self.ctx.outils.synchroniser_outlook()

            st.success(f"{pluriel(nombre_envoyes, 'rendez-vous ajouté', 'rendez-vous ajoutés')} à Outlook.")


    def afficher_rdv_form(self):
        with st.expander("Ajouter un rendez-vous", icon=":material/add:"):
            with st.form("form_rdv", clear_on_submit=True):
                titre = st.text_input("Titre (ex : essayage robe, visite de salle, dégustation)")
                type_choisi = st.selectbox("Type de rendez-vous", [CHOIX_TYPE_RDV, *TYPES_RDV, AUTRE_TYPE])
                jour = st.date_input("Date", format=FORMAT_DATE)
                heure = st.time_input("Heure")
                duree = st.number_input("Durée (minutes)", min_value=15, step=15, value=60)
                lieu = st.text_input("Lieu")

                if self.ctx.prestataire:
                    avec = self.ctx.prestataire["nom"]
                else:
                    noms_prestataires = [AUCUN] + [prestataire["nom"] for prestataire in self.ctx.carnet.prestataires]
                    prestataire_choisi = st.selectbox("Avec quel prestataire", noms_prestataires)
                    autre = st.text_input("Ou avec quelqu'un d'autre (ex : les clients, la témoin)")
                    avec = autre or ("" if prestataire_choisi == AUCUN else prestataire_choisi)

                if st.form_submit_button("Ajouter le rendez-vous") and titre:
                    date_heure = datetime.combine(jour, heure).isoformat()
                    conflit = self.ctx.agenda.ajouter_rdv(titre, date_heure, duree, lieu, avec, None if type_choisi == CHOIX_TYPE_RDV else type_choisi)

                    if conflit and self.ctx.profil != ORGANISATEUR:
                        st.error("Ce créneau est déjà pris dans l'agenda de l'organisateur. Choisissez un autre horaire.", icon=":material/warning:")
                    elif conflit:
                        st.error(
                            f"Conflit avec « {conflit['titre']} »{self.precision_dossier(conflit)} déjà prévu à ce moment-là. Choisissez un autre créneau.",
                            icon=":material/warning:"
                        )
                    else:
                        st.rerun()


    def precision_dossier(self, rdv):
        dossier = self.ctx.dossiers.get(rdv.get("dossier_id"))

        if not dossier or dossier["id"] == self.ctx.dossier_id:
            return ""

        return f" (dossier {libelle_dossier(dossier)})"


    def afficher_agenda(self):
        self.afficher_rappels_rdv()
        self.afficher_rdvs()
        self.afficher_rdv_form()


    def generer_deroule(self):
        reserves = [
            {"nom": prestataire["nom"], "categorie": prestataire["categorie"]}
            for prestataire in self.ctx.carnet.prestataires if prestataire["statut"] == "Réservé"
        ]
        date_evenement = self.ctx.fiche_evenement.donnees["date"] or ""
        rdvs_jour_j = [rdv for rdv in self.ctx.agenda.rdvs if date_evenement and rdv["date_heure"].startswith(date_evenement)]

        with st.spinner("AURORE construit le déroulé de la journée…"):
            deroule = self.ctx.agent.suggerer_deroule(self.ctx.fiche_evenement.infos_pour_prestataire(), reserves, rdvs_jour_j)

        self.ctx.jour_j.definir_deroule(deroule)
        st.session_state["version_deroule"] = st.session_state.get("version_deroule", 0) + 1
        st.rerun()


    def afficher_deroule(self):
        libelle = "Régénérer le déroulé avec AURORE" if self.ctx.jour_j.deroule else "Construire le déroulé avec AURORE"

        if st.button(libelle, icon=":material/auto_awesome:"):
            self.generer_deroule()

        if not self.ctx.jour_j.deroule:
            st.info("AURORE peut proposer le programme heure par heure à partir de la fiche et des prestataires réservés.")

        st.markdown(frise_html(self.ctx.jour_j.deroule), unsafe_allow_html=True)

        with st.expander("Modifier le déroulé", icon=":material/edit:"):
            composants.editer_tableau(
                "deroule", self.ctx.jour_j.deroule, COLONNES_DEROULE, CONFIG_COLONNES_DEROULE,
                nettoyer_deroule, self.ctx.jour_j.definir_deroule
            )

        if self.ctx.jour_j.deroule:
            st.download_button(
                "Télécharger le déroulé (PDF) pour les prestataires", icon=":material/download:",
                data=generer_deroule_pdf(self.ctx.jour_j.deroule, self.ctx.fiche_evenement.donnees),
                file_name="deroule-jour-j.pdf",
                mime="application/pdf"
            )


    def invites_prevus(self, total_personnes):
        return max(total_personnes, int(self.ctx.fiche_evenement.donnees["nombre_invites"] or 0))


    def afficher_amenagement(self, total_personnes):
        salle = self.ctx.jour_j.salle

        with st.expander("Aménager la salle", icon=":material/construction:", expanded=not salle["tables"]):
            with st.form("form_salle"):
                honneur = premier(salle["tables"], nom=TABLE_HONNEUR)
                ordinaires = [table for table in salle["tables"] if table["nom"] != TABLE_HONNEUR]
                modele = ordinaires[0] if ordinaires else {"forme": FORMES_TABLE[0], "places": 8}
                gauche, droite = st.columns(2)
                invites = gauche.number_input("Nombre d'invités", min_value=0, max_value=1000, value=self.invites_prevus(total_personnes))
                nombre = droite.number_input(
                    "Nombre de tables", min_value=0, max_value=60, value=len(ordinaires), help="0 : calculé d'après le nombre d'invités."
                )
                gauche, droite = st.columns(2)
                forme = gauche.selectbox("Forme des tables", FORMES_TABLE, index=FORMES_TABLE.index(modele["forme"]))
                places = droite.number_input("Places par table", min_value=2, max_value=20, value=modele["places"])
                gauche, droite = st.columns(2)
                places_honneur = gauche.number_input(
                    "Places à la table d'honneur", min_value=0, max_value=30,
                    value=honneur["places"] if honneur else 0 if salle["tables"] else 10, help="0 : pas de table d'honneur."
                )
                elements = droite.multiselect("Dans la salle", ELEMENTS_SALLE, default=salle["elements"] or ELEMENTS_SALLE[:3])

                if st.form_submit_button("Créer le plan de la salle", type="primary"):
                    nombre = nombre or min(60, tables_necessaires(invites, places, places_honneur))
                    self.ctx.jour_j.amenager(creer_tables(nombre, places, forme, places_honneur), elements)
                    st.session_state["version_placement"] = st.session_state.get("version_placement", 0) + 1
                    st.rerun()

        self.afficher_salle_photo(total_personnes)


    def lecture_photo(self):
        # La lecture n'est gardée que pour le client ouvert
        lecture = st.session_state.get("salle_photo")

        return lecture if lecture and lecture["dossier"] == st.session_state.get("dossier_actif") else None


    def lire_photo_salle(self, contenu):
        with st.spinner("AURORE lit l'image de la salle…"):
            try:
                lecture = self.ctx.agent.lire_plan_salle(contenu, ELEMENTS_SALLE, FORMES_TABLE)
            except APIError as erreur:
                # Le plan actuel reste affiché : seule la lecture a échoué
                st.warning(message_erreur(erreur), icon=":material/cloud_off:")
                return
            except OSError:
                lecture = {}

        if not lecture:
            st.warning("AURORE n'a pas réussi à lire cette image. Essayez une photo plus nette ou un plan vu de dessus.", icon=":material/image_not_supported:")
            return

        st.session_state.salle_photo = {"dossier": st.session_state.get("dossier_actif"), "lecture": lecture, "image": contenu}
        st.rerun()


    def afficher_salle_photo(self, total_personnes):
        if not features.SALLE_DEPUIS_PHOTO:
            return

        lecture = self.lecture_photo()
        dimensions = self.ctx.jour_j.salle.get("dimensions") or {}

        with st.expander("Créer le plan à partir d'une photo", icon=":material/photo_camera:", expanded=bool(lecture)):
            st.caption(
                "Un plan du lieu, une photo de la salle ou un croquis : AURORE en tire les dimensions, "
                "les tables et les éléments. Vous relisez tout avant de créer le plan."
            )

            if dimensions:
                largeur, profondeur = (dimensions[cote] / UNITES_PAR_METRE for cote in ("largeur", "profondeur"))
                st.info(f"La salle actuelle vient d'une photo : {largeur:g} × {profondeur:g} m.", icon=":material/straighten:")

                if st.button("Revenir à une salle standard", icon=":material/restart_alt:"):
                    self.ctx.jour_j.revenir_a_la_salle_standard()
                    st.rerun()

            fichier = st.file_uploader(
                "Photo ou plan de la salle", type=["jpg", "jpeg", "png", "webp"],
                key=f"photo_salle_{st.session_state.get('version_photo_salle', 0)}"
            )

            if fichier and st.button("Lire la photo avec AURORE", icon=":material/auto_awesome:", type="primary"):
                self.lire_photo_salle(fichier.getvalue())

            if lecture:
                self.afficher_lecture_salle(lecture, total_personnes)


    def afficher_lecture_salle(self, lecture, total_personnes):
        plan = PlanDepuisPhoto(lecture["lecture"], self.invites_prevus(total_personnes))
        proposition = plan.proposition()
        image, reglages = st.columns([2, 3])
        image.image(lecture["image"], caption=f"AURORE y voit {TYPES_IMAGE[proposition['type_image']]}.")

        if proposition["remarques"]:
            reglages.caption(f":material/visibility: {proposition['remarques']}")

        if plan.est_une_photo():
            vues, utiles = proposition["tables_vues"], proposition["tables_pour_les_invites"]
            nombre = f"environ {pluriel(vues, 'table')}" if vues else "aucune table"
            besoin = f", il en faut {utiles} pour vos invités" if utiles > vues else ""
            reglages.info(
                f"Sur une photo, AURORE voit {nombre}{besoin}. Elle reprend la forme des tables, les éléments, "
                "l'entrée et les couleurs, mais dispose les tables elle-même : la perspective ne permet pas de les "
                "situer exactement. Pour un placement fidèle, envoyez un plan vu de dessus, même dessiné à la main.",
                icon=":material/photo_camera:"
            )

        if not PlanDepuisPhoto.surface_suffisante(proposition):
            reglages.warning("La salle semble petite pour autant de places : vérifiez les dimensions.", icon=":material/warning:")

        with reglages.form("form_salle_photo"):
            gauche, droite = st.columns(2)
            largeur_m = gauche.number_input(
                "Largeur (m)", min_value=float(COTE_MINIMAL_M), max_value=float(COTE_MAXIMAL_M), value=float(proposition["largeur_m"]), step=0.5
            )
            profondeur_m = droite.number_input(
                "Profondeur (m)", min_value=float(COTE_MINIMAL_M), max_value=float(COTE_MAXIMAL_M),
                value=float(proposition["profondeur_m"]), step=0.5, help="Du fond de la salle jusqu'à l'entrée."
            )
            gauche, droite = st.columns(2)
            nombre = gauche.number_input("Nombre de tables", min_value=1, max_value=TABLES_MAXIMALES, value=max(1, proposition["nombre_tables"]))
            forme = droite.selectbox("Forme des tables", FORMES_TABLE, index=FORMES_TABLE.index(proposition["forme"]))
            gauche, droite = st.columns(2)
            places = gauche.number_input("Places par table", min_value=2, max_value=20, value=proposition["places"])
            places_honneur = droite.number_input(
                "Places à la table d'honneur", min_value=0, max_value=30, value=proposition["places_honneur"], help="0 : pas de table d'honneur."
            )
            elements = st.multiselect("Dans la salle", ELEMENTS_SALLE, default=proposition["elements"], key="elements_salle_photo")
            entree = self.champs_entree(proposition["entree"])

            if not proposition["entree"]["lue"]:
                st.caption("AURORE n'a pas vu l'entrée : vérifiez le mur proposé.")

            couleurs = {}

            if proposition["couleurs"]:
                actuelles = couleurs_salle(self.ctx.jour_j.salle, self.ctx.inspiration.moodboard)
                gauche, droite = st.columns(2)
                couleurs = {
                    "nappe": gauche.color_picker("Nappes (vues sur la photo)", proposition["couleurs"].get("nappe", actuelles["nappe"])),
                    "accent": droite.color_picker("Fleurs et détails (vus sur la photo)", proposition["couleurs"].get("accent", actuelles["accent"]))
                }
            situees = proposition["tables_situees"]
            garder = not plan.est_une_photo() and st.checkbox(
                f"Placer les tables comme sur le plan ({pluriel(situees, 'table située', 'tables situées')})" if situees
                else "Placer les éléments comme sur le plan",
                value=True
            )
            aligner = proposition["alignable"] and st.checkbox(
                "Aligner les tables en rangées droites", value=True,
                help="Redresse les rangées d'un croquis tracé à main levée."
            )

            if st.form_submit_button("Créer ce plan", type="primary", icon=":material/view_in_ar:"):
                choix = {
                    "largeur_m": largeur_m, "profondeur_m": profondeur_m, "nombre_tables": nombre,
                    "forme": forme, "places": places, "places_honneur": places_honneur, "elements": elements,
                    "entree": entree, "couleurs": couleurs, "aligner": aligner
                }
                self.ctx.jour_j.amenager_depuis_photo(plan.salle(choix, garder))
                st.session_state.pop("salle_photo", None)
                st.session_state["version_photo_salle"] = st.session_state.get("version_photo_salle", 0) + 1
                st.session_state["version_placement"] = st.session_state.get("version_placement", 0) + 1
                st.rerun()


    def proposer_placement(self, a_placer):
        invites = [
            {"id": invite["id"], "nom": invite["nom"], "groupe": invite["groupe"], "personnes": personnes(invite)}
            for invite in a_placer
        ]
        tables = [{"nom": table["nom"], "places": table["places"]} for table in self.ctx.jour_j.salle["tables"]]

        with st.spinner("AURORE réfléchit au plan de table…"):
            souhaits = self.ctx.agent.suggerer_placement(invites, tables, self.ctx.fiche_evenement.infos_pour_prestataire())

        if not self.ctx.jour_j.placer(souhaits, self.ctx.liste_invites.invites):
            st.warning("AURORE n'a pas réussi à proposer un placement cette fois-ci. Réessaie, ou place les invités à la main ci-dessous.")
            return

        st.session_state["version_placement"] = st.session_state.get("version_placement", 0) + 1
        st.rerun()


    def lignes_placement(self, a_placer):
        return [
            {
                "id": invite["id"], "nom": invite["nom"], "groupe": invite["groupe"], "personnes": personnes(invite),
                "table": self.ctx.jour_j.salle["placement"].get(invite["id"], AUCUNE_TABLE)
            }
            for invite in a_placer
        ]


    def afficher_placement(self, a_placer):
        noms_tables = [AUCUNE_TABLE] + [table["nom"] for table in self.ctx.jour_j.salle["tables"]]
        config = {
            "id": None,
            "nom": st.column_config.TextColumn("Invité", disabled=True),
            "groupe": st.column_config.TextColumn("Groupe", disabled=True),
            "personnes": st.column_config.NumberColumn("Personnes", disabled=True),
            "table": st.column_config.SelectboxColumn("Table", options=noms_tables, required=True)
        }

        with st.expander("Modifier le placement", icon=":material/edit:"):
            composants.editer_tableau(
                "placement", self.lignes_placement(a_placer), ["id", "nom", "groupe", "personnes", "table"], config,
                lambda lignes: [{**ligne, "table": ligne["table"] or AUCUNE_TABLE} for ligne in lignes],
                lambda lignes: self.ctx.jour_j.placer({ligne["id"]: ligne["table"] for ligne in lignes}, self.ctx.liste_invites.invites),
                num_rows="fixed"
            )


    def afficher_tables(self, repartition):
        colonnes = st.columns(3)

        for index, (table, invites) in enumerate(repartition.items()):
            places = next(ligne["places"] for ligne in self.ctx.jour_j.salle["tables"] if ligne["nom"] == table)
            regimes = [invite["regime"] for invite in invites if invite["regime"] != "Aucun"]

            with colonnes[index % 3].container(border=True):
                st.markdown(f"**{table}** · {sum(personnes(invite) for invite in invites)}/{places}")
                st.caption(", ".join(invite["nom"] for invite in invites) or "Personne pour l'instant")

                if regimes:
                    st.caption(":material/restaurant: " + ", ".join(sorted(set(regimes))))


    def afficher_plan_salle(self):
        a_placer = invites_a_placer(self.ctx.liste_invites.invites)
        total = sum(personnes(invite) for invite in a_placer)
        self.afficher_amenagement(total)

        if not self.ctx.jour_j.salle["tables"]:
            st.info("Commence par aménager la salle : nombre de tables, forme, table d'honneur.")
            return

        repartition = self.ctx.jour_j.par_table(self.ctx.liste_invites.invites)
        non_places = self.ctx.jour_j.non_places(self.ctx.liste_invites.invites)
        design.indicateurs({
            ":material/table_restaurant: Tables": len(self.ctx.jour_j.salle["tables"]),
            ":material/chair: Places": sum(table["places"] for table in self.ctx.jour_j.salle["tables"]),
            ":material/groups: Personnes": total,
            "Non placés": len(non_places)
        })

        if not a_placer:
            st.caption("Ajoutez des invités dans l'onglet Invités pour faire le plan de table.")
        elif st.button("Proposer le plan de table avec AURORE", icon=":material/auto_awesome:"):
            self.proposer_placement(a_placer)

        if non_places and len(non_places) < len(a_placer):
            st.warning("Pas encore placés : " + ", ".join(invite["nom"] for invite in non_places))

        disposition = self.disposition_salle(repartition)
        description = DescriptionSalle(disposition).texte()
        st.markdown(plan_salle_html(disposition), unsafe_allow_html=True)
        st.caption("Survole une table pour voir qui y est assis.")
        self.afficher_description(description)

        if a_placer:
            self.afficher_placement(a_placer)
            self.afficher_tables(repartition)
            st.download_button(
                "Télécharger le plan de table (PDF)", icon=":material/download:",
                data=generer_plan_table_pdf(repartition, self.ctx.fiche_evenement.donnees, description),
                file_name="plan-de-table.pdf",
                mime="application/pdf"
            )


    def disposition_salle(self, repartition):
        return disposer(self.ctx.jour_j.salle, repartition)


    def deplacer_element(self):
        deplacement = st.session_state["salle_3d"].deplacement

        try:
            self.ctx.jour_j.placer_element(deplacement["nom"], deplacement["x"], deplacement["y"])
        except (KeyError, TypeError, ValueError):
            st.session_state.deplacement_refuse = True


    def afficher_emplacements(self, disposition):
        with st.expander("Placer un élément sans la souris", icon=":material/place:"):
            with st.form("form_emplacement"):
                gauche, droite = st.columns(2)
                nom = gauche.selectbox("Élément", [objet["nom"] for objet in disposition["objets"]])
                choix = droite.selectbox("Emplacement", list(EMPLACEMENTS))

                if st.form_submit_button("Placer"):
                    self.ctx.jour_j.placer_element(nom, *emplacement_dans_la_salle(disposition, nom, choix))
                    st.rerun()

            self.afficher_formulaire_entree(disposition["entree"])


    def afficher_liste_achats(self, achats):
        fiches = achats.fiches()

        with st.expander(f"Louer ou acheter le mobilier — environ {montant(achats.total())}", icon=":material/shopping_cart:"):
            st.caption("Cliquez sur une chaise, une table ou un élément dans la 3D pour voir sa fiche. Prix indicatifs de location pour une journée.")
            st.dataframe(
                [
                    {
                        "Article": fiche["nom"], "Quantité": fiche["quantite"], "Prix unitaire": montant(fiche["prix"]),
                        "Total": montant(fiche["total"]), "Produit": fiche["lien"]
                    }
                    for fiche in fiches.values()
                ],
                column_config={"Produit": st.column_config.LinkColumn(display_text="Voir le produit")},
                hide_index=True, width="stretch"
            )

            if st.button("Ajouter au budget", icon=":material/add_card:", key="achats_au_budget"):
                if achats.ajouter_au_budget(self.ctx.budget):
                    st.success(f"Le poste « {POSTE_BUDGET} » est ajouté au budget.", icon=":material/check_circle:")
                else:
                    st.info("Ce poste est déjà dans le budget.", icon=":material/info:")


    @staticmethod
    def afficher_description(description):
        with st.container(border=True):
            st.markdown("**:material/door_open: Depuis l'entrée**")
            st.caption(description)


    def champs_entree(self, entree):
        """Le mur de l'entrée et sa place le long du mur, à placer dans un formulaire."""
        murs = list(MURS)
        gauche, droite = st.columns(2)
        mur = gauche.selectbox(
            "Mur de l'entrée", murs, index=murs.index(entree["mur"]), format_func=lambda mur: MURS[mur].capitalize()
        )
        position = droite.slider(
            "Place le long du mur", min_value=0, max_value=100, value=round(entree["position"] * 100), step=5, format="%d %%",
            help="0 % : à gauche (ou en haut), 100 % : à droite (ou en bas)."
        )

        return {"mur": mur, "position": position / 100}


    def afficher_formulaire_entree(self, entree):
        with st.form("form_entree"):
            choix = self.champs_entree(entree)

            if st.form_submit_button("Placer l'entrée"):
                self.ctx.jour_j.placer_entree(choix["mur"], choix["position"])
                st.rerun()


    def afficher_couleurs_salle(self, couleurs):
        with st.expander("Couleurs de la décoration", icon=":material/palette:"):
            with st.form("form_couleurs_salle"):
                gauche, droite = st.columns(2)
                nappe = gauche.color_picker("Nappes", couleurs["nappe"])
                accent = droite.color_picker("Fleurs et détails", couleurs["accent"])

                if st.form_submit_button("Appliquer"):
                    self.ctx.jour_j.definir_couleurs({"nappe": nappe, "accent": accent})
                    st.rerun()


    def afficher_controle_salle(self, disposition):
        salle = self.ctx.jour_j.salle
        places = sum(table["places"] for table in salle["tables"])
        a_placer = invites_a_placer(self.ctx.liste_invites.invites)
        attendus = self.invites_prevus(sum(personnes(invite) for invite in a_placer))
        design.indicateurs({"Tables": len(salle["tables"]), "Places": places, "Invités prévus": attendus}, {"Places"} if places < attendus else ())

        if places < attendus:
            st.warning(f"Il manque {pluriel(attendus - places, 'place')} pour asseoir tout le monde.", icon=":material/chair:")

        conflits = [f"{premier_nom} et {second_nom}" for premier_nom, second_nom in chevauchements(disposition)]

        if conflits:
            st.warning(f"Ces éléments se chevauchent : {', '.join(conflits)}.", icon=":material/warning:")

        if st.session_state.pop("deplacement_refuse", False):
            st.error("Ce déplacement n'a pas pu être enregistré.", icon=":material/error:")


    def afficher_salle_3d(self):
        jour_j = self.ctx.jour_j
        self.afficher_amenagement(sum(personnes(invite) for invite in invites_a_placer(self.ctx.liste_invites.invites)))

        if not jour_j.salle["tables"]:
            design.vide("Aménagez la salle pour la voir en 3D.")
            return

        disposition = self.disposition_salle(jour_j.par_table(self.ctx.liste_invites.invites))
        couleurs = couleurs_salle(jour_j.salle, self.ctx.inspiration.moodboard)
        achats = ListeAchats(disposition) if features.PLAN_ACHETABLE else None
        self.afficher_controle_salle(disposition)
        salle_3d(
            key="salle_3d", data={**disposition, "couleurs": couleurs, "marge": MARGE, "achats": achats.fiches() if achats else None},
            on_deplacement_change=self.deplacer_element
        )
        st.caption("Chaise dorée : place occupée d'après le plan de table. Les positions sont aussi celles du Plan de salle.")
        self.afficher_description(DescriptionSalle(disposition).texte())

        if achats:
            self.afficher_liste_achats(achats)
        self.afficher_couleurs_salle(couleurs)
        self.afficher_emplacements(disposition)

        if jour_j.salle["positions"] and st.button("Revenir à la disposition automatique", icon=":material/restart_alt:"):
            jour_j.reinitialiser_positions()
            st.rerun()
