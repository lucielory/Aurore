import uuid
from html import escape
from pathlib import Path

import streamlit as st
from groq import RateLimitError

from config import features
from config.profils import ORGANISATEUR
from donnees.dossiers import chemin
from metier.devis import date_lisible
from metier.galerie import CATEGORIES_PHOTO, TAGS_PHOTO, generer_autorisation_pdf, publiable, tag
from metier.images import IMAGES_PAR_ELEMENT, ImagesMoodboard
from metier.inspiration import CATEGORIES_BEAUTE, ELEMENTS_MOODBOARD, generer_moodboard_pdf, lien_maps
from metier.instagram import (
    CarteTemoignage,
    ErreurInstagram,
    PublicationInstagram,
)
from metier.messages import destinataire_clients, suggestion
from metier.rgpd import USAGES_PHOTO, consentements_manquants
from textes import noms_clients, pluriel
from ui import composants, design
from ui.contexte import Vue
from ui.fiche import VueFiche
from ui.messages import VueMessages
from ui.prestataires import VuePrestataires


DOSSIER_IMAGES = "moodboard"

NOTE_MAXIMALE = 5

ETOILE = (
    '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z"/></svg>'
)


def tete_section(cle, titre):
    conteneur = st.container(key=f"tete-{cle}", horizontal=True, horizontal_alignment="distribute", vertical_alignment="center")

    with conteneur:
        design.titre_section(titre)

    return conteneur


def actions(cle):
    return st.container(key=f"actions-{cle}", horizontal=True, horizontal_alignment="right", vertical_alignment="center")


def nuancier_html(couleurs):
    teintes = "".join(
        f'<li class="teinte"><span class="pastille" style="--teinte:{escape(couleur["hex"])}"></span>'
        f'<b>{escape(couleur["nom"])}</b><small class="chiffre">{escape(couleur["hex"])}</small></li>'
        for couleur in couleurs
    )

    return f'<ul class="nuancier" aria-label="Palette de couleurs">{teintes}</ul>' if teintes else ""


def mots_cles_html(mots):
    puces = "".join(f"<li>{design.badge_html(mot, 'neutre')}</li>" for mot in mots)

    return f'<ul class="mots-cles" aria-label="Mots-clés">{puces}</ul>' if puces else ""


def moodboard_html(moodboard):
    ambiance = f'<p class="ambiance">{escape(moodboard["ambiance"])}</p>' if moodboard["ambiance"] else ""

    return (
        f'<div class="moodboard"><p class="sur-titre">Moodboard</p><p class="moodboard-titre" role="heading" aria-level="2">{escape(moodboard["titre"])}</p>'
        f'{ambiance}{mots_cles_html(moodboard["mots_cles"])}{nuancier_html(moodboard["couleurs"])}</div>'
    )


def credit_html(image):
    source = image["source"]
    lien = f' · <a href="{escape(source)}" target="_blank" rel="noopener">source</a>' if source else ""

    return f'<p class="credit">{escape(image["auteur"])} · {escape(image["licence"])}{lien}</p>'


def etoiles_html(note):
    etoiles = "".join(
        f'<span class="etoile{" pleine" if rang < note else ""}">{ETOILE}</span>' for rang in range(NOTE_MAXIMALE)
    )

    return f'<p class="etoiles" role="img" aria-label="Note de {note} sur {NOTE_MAXIMALE}">{etoiles}</p>'


def avis_html(avis):
    return (
        f'<div class="avis">{etoiles_html(avis["note"])}<blockquote class="citation">« {escape(avis["commentaire"])} »</blockquote>'
        f'<p class="signature"><b>{escape(avis["auteur"])}</b> · {escape(date_lisible(avis["date"]))}</p></div>'
    )


def usages_html(photo, droit_image):
    lignes = []

    for usage in USAGES_PHOTO:
        ok, raison = publiable(photo, droit_image, usage)
        etat = design.tag_html(f"{usage} : publiable", "ok") if ok else design.tag_html(f"{usage} : non publiable", "attention", "lock")
        lignes.append(f'<li>{etat}<span class="raison">{escape(raison)}</span></li>')

    return f'<ul class="usages">{"".join(lignes)}</ul>'


class VueInspiration(Vue):
    def images_moodboard(self):
        dossier = chemin(self.ctx.dossier_id, DOSSIER_IMAGES)

        return ImagesMoodboard(Path(dossier))

    def composer_images(self, page=1):
        if not features.MOODBOARD_IMAGES:
            return

        with st.spinner("AURORE cherche des images libres de droits…"):
            images = self.images_moodboard().composer(
                self.ctx.inspiration.moodboard, page
            )

        self.ctx.inspiration.definir_images(images, page)

        if not images:
            st.warning(
                "Aucune image trouvée : vérifiez la connexion internet, "
                "puis relancez la recherche.",
                icon=":material/cloud_off:"
            )

    def images_lisibles(self):
        """Les images encore présentes sur le disque, avec leur crédit."""
        stock = self.images_moodboard()
        images = {}

        for element, liste in self.ctx.inspiration.moodboard.get(
            "images", {}
        ).items():
            lisibles = [
                (contenu, ImagesMoodboard.credit(image), image)
                for image in liste
                if (contenu := stock.lire(image))
            ]

            if lisibles:
                images[element] = lisibles

        return images

    @staticmethod
    def afficher_images(images):
        for element, liste in images.items():
            rang = ELEMENTS_MOODBOARD.index(element) if element in ELEMENTS_MOODBOARD else len(ELEMENTS_MOODBOARD)
            with design.carte(f"images-{rang}"):
                design.afficher_html(design.titre_carte_html(element))

                for colonne, (contenu, _, image) in zip(
                    st.columns(IMAGES_PAR_ELEMENT), liste, strict=False
                ):
                    colonne.image(contenu, width="stretch")
                    with colonne:
                        design.afficher_html(credit_html(image))

    def afficher_galerie_moodboard(self):
        if not features.MOODBOARD_IMAGES:
            return {}

        images = self.images_lisibles()

        with tete_section("images-moodboard", "Images d'inspiration"):
            libelle = "Autres images" if images else "Chercher des images"

            if st.button(libelle, icon=":material/refresh:"):
                page = self.ctx.inspiration.moodboard.get("page_images", 0) + 1
                self.composer_images(page if images else 1)
                st.rerun()

        if images:
            self.afficher_images(images)

        return images

    def afficher_moodboard(self):
        with st.container(key="inspiration-moodboard"):
            self.afficher_contenu_moodboard()

    def afficher_contenu_moodboard(self):
        with tete_section("moodboard", "Moodboard"):
            if st.button("Créer le moodboard à partir de la discussion", icon=":material/auto_awesome:"):
                with st.spinner("AURORE compose votre moodboard…"):
                    self.ctx.inspiration.definir_moodboard(
                        self.ctx.agent.suggerer_moodboard(self.ctx.fiche_evenement.infos_sans_historique(), ELEMENTS_MOODBOARD)
                    )

                self.composer_images()

        moodboard = self.ctx.inspiration.moodboard

        if not moodboard:
            design.vide(
                "Discute d'abord avec AURORE de vos goûts (style, couleurs, saison…), puis crée le moodboard.",
                "Aucun moodboard pour l'instant"
            )
            return

        with design.carte("moodboard"):
            design.afficher_html(moodboard_html(moodboard))

        images = self.afficher_galerie_moodboard()

        if features.PINTEREST_MOODBOARD_AUTO:
            design.afficher_html(design.titre_carte_html("Inspirations Pinterest"))
            composants.afficher_liens({f":material/push_pin: {element}": lien for element, lien in moodboard["liens"].items()})

        images_pdf = {
            element: [(contenu, credit) for contenu, credit, _ in liste]
            for element, liste in images.items()
        }

        with actions("moodboard"):
            st.download_button(
                "Télécharger le moodboard (PDF)", icon=":material/download:",
                data=generer_moodboard_pdf(
                    moodboard, self.ctx.fiche_evenement.donnees["noms"],
                    features.PINTEREST_MOODBOARD_AUTO, images_pdf
                ),
                file_name="moodboard.pdf",
                mime="application/pdf"
            )
            envoyer = st.button("Préparer l'envoi aux clients", icon=":material/mail:", type="primary")

        if envoyer:
            cle = f"moodboard_{uuid.uuid4().hex[:8]}"
            avec_liens = features.PINTEREST_MOODBOARD_AUTO
            contexte = moodboard if avec_liens else {cle_moodboard: valeur for cle_moodboard, valeur in moodboard.items() if cle_moodboard != "liens"}
            VueMessages(self.ctx).rediger(
                suggestion(cle, "envoi_moodboard", destinataire_clients(self.ctx.fiche_evenement.donnees), contexte),
                "Présente le style en une phrase" + (" et inclus les liens Pinterest du contexte, un par ligne." if avec_liens else ".")
            )


    @staticmethod
    def afficher_recommandation(categorie, recommandation, lieu):
        design.indicateurs({"Budget à prévoir": recommandation.get("fourchette", "")})
        st.markdown(recommandation.get("conseil", ""))

        types = recommandation.get("types", [])

        for index, (colonne, type_adresse) in enumerate(zip(st.columns(2) * len(types), types, strict=False)):
            with colonne, design.carte(f"adresse-{index}"):
                design.afficher_html(
                    f'{design.titre_carte_html(type_adresse.get("type", ""))}'
                    f'<p class="raison">{escape(type_adresse.get("pourquoi", ""))}</p>'
                )
                st.link_button("Trouver près de chez vous", lien_maps(type_adresse.get("recherche", categorie), lieu), icon=":material/location_on:")

        if recommandation.get("questions"):
            with design.carte("questions-adresses"):
                design.afficher_html(design.titre_carte_html("Questions à poser"))

                for question in recommandation["questions"]:
                    st.markdown(f"- {question}")


    def afficher_adresses(self):
        with st.container(key="inspiration-adresses"):
            self.afficher_contenu_adresses()

    def afficher_contenu_adresses(self):
        design.titre_section("Boutiques & beauté")
        gauche, droite = st.columns(2)
        categorie = gauche.selectbox("Que cherchez-vous ?", list(CATEGORIES_BEAUTE))
        lieu = droite.text_input("Ville ou secteur de recherche", value=self.ctx.fiche_evenement.donnees["lieu"] or "")

        if st.button("Demander conseil à AURORE", icon=":material/auto_awesome:"):
            with st.spinner("AURORE réfléchit à ce qui vous correspond…"):
                self.ctx.inspiration.definir_recommandation(
                    categorie,
                    self.ctx.agent.recommander_adresses(
                        categorie, self.ctx.fiche_evenement.infos_sans_historique(), self.ctx.budget.resume()
                    )
                )

        recommandation = self.ctx.inspiration.recommandations.get(categorie)

        if recommandation:
            self.afficher_recommandation(categorie, recommandation, lieu)
            VuePrestataires(self.ctx).afficher_prestataire_form(
                "Vous avez trouvé une adresse ? Ajoutez-la au carnet",
                f"form_adresse_{categorie}",
                CATEGORIES_BEAUTE[categorie]
            )


    def analyser_photos(self, photos):
        for photo in photos:
            try:
                analyse = self.ctx.agent.analyser_photo(self.ctx.galerie.lire(photo), CATEGORIES_PHOTO)
            except RateLimitError:
                st.warning("Limite de Groq atteinte : relance l'analyse des photos restantes dans une minute.")
                return

            categorie = analyse.get("categorie")
            self.ctx.galerie.modifier(
                photo["id"],
                categorie=categorie if categorie in CATEGORIES_PHOTO else "Autre",
                personnes=bool(analyse["personnes"]) if "personnes" in analyse else None,
                description=analyse.get("description", "")
            )


    def afficher_import_photos(self):
        fichiers = st.file_uploader(
            "Ajouter des photos (JPG, PNG ou WEBP)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True,
            key=f"photos_{st.session_state.version_galerie}"
        )

        if fichiers and st.button("Ajouter à la galerie et trier avec AURORE", icon=":material/download:", type="primary"):
            nouvelles = [self.ctx.galerie.ajouter_photo(fichier.getvalue(), fichier.type) for fichier in fichiers]

            with st.spinner(f"AURORE trie {pluriel(len(nouvelles), 'photo')}…"):
                self.analyser_photos(nouvelles)

            st.session_state.version_galerie += 1
            st.rerun()

        restantes = self.ctx.galerie.a_analyser()

        if not restantes:
            return

        nombre = pluriel(len(restantes), "photo restante", "photos restantes")

        with design.bandeau("photos-a-analyser", "attention", "À trier :", f"{nombre} sans catégorie ni statut de publication."):
            analyser = st.button(f"Analyser {nombre}", icon=":material/search:")

        if analyser:
            with st.spinner("AURORE analyse les photos…"):
                self.analyser_photos(restantes)

            st.rerun()


    def afficher_photo(self, photo):
        with design.carte(f"photo-{photo['id']}"):
            st.image(self.ctx.galerie.lire(photo), width="stretch")
            design.afficher_html(usages_html(photo, self.ctx.fiche_evenement.donnees["droit_image"]))

            categorie = st.selectbox(
                "Catégorie", CATEGORIES_PHOTO, index=CATEGORIES_PHOTO.index(photo["categorie"]),
                key=f"categorie_{photo['id']}_{photo['categorie']}", label_visibility="collapsed"
            )
            tag_choisi = st.segmented_control(
                "Tag", list(TAGS_PHOTO), default=tag(photo["personnes"]), format_func=TAGS_PHOTO.get,
                key=f"tag_{photo['id']}_{photo['personnes']}", label_visibility="collapsed"
            )

            changements = {}

            if categorie != photo["categorie"]:
                changements["categorie"] = categorie

            if tag_choisi and tag_choisi != tag(photo["personnes"]):
                changements["personnes"] = tag_choisi == "avec_personnes"

            if changements:
                self.ctx.galerie.modifier(photo["id"], **changements)
                st.rerun()

            if st.button("Supprimer", key=f"suppr_photo_{photo['id']}", icon=":material/delete:", type="tertiary"):
                self.ctx.galerie.supprimer(photo["id"])
                st.rerun()


    def afficher_photos(self):
        with st.container(key="inspiration-photos"):
            self.afficher_contenu_photos()

    def afficher_contenu_photos(self):
        self.afficher_import_photos()

        if not self.ctx.galerie.photos:
            design.vide("Ajoutez les photos du jour J ci-dessus.", "Aucune photo pour l'instant")
            return

        filtre = st.pills("Afficher", ["Toutes"] + CATEGORIES_PHOTO, default="Toutes")
        photos = [photo for photo in reversed(self.ctx.galerie.photos) if filtre in ("Toutes", None, photo["categorie"])]

        for index, colonne in enumerate(st.columns(3, gap="medium")):
            with colonne:
                for photo in photos[index::3]:
                    self.afficher_photo(photo)


    def afficher_droit_image(self, profil):
        with st.container(key="inspiration-droit-image"):
            self.afficher_contenu_droit_image(profil)

    def afficher_contenu_droit_image(self, profil):
        design.bandeau(
            "regle-droit-image", "info", "Règle :",
            "sans consentement, seules les photos sans personne reconnaissable (salle, déco, buffet, détails) sont publiables. "
            "Les photos où des invités sont reconnaissables ne sont jamais publiées.",
            "verified_user"
        )
        design.titre_section("Consentements")

        with design.carte("droit-image"):
            VueFiche(self.ctx).afficher_consentements_image()

        with actions("droit-image"):
            demander = profil == ORGANISATEUR and st.button("Préparer la demande d'autorisation aux clients", icon=":material/mail:")
            st.download_button(
                "Télécharger l'autorisation à signer (PDF)", icon=":material/download:",
                data=generer_autorisation_pdf(self.ctx.fiche_evenement.donnees),
                file_name="autorisation-droit-image.pdf",
                mime="application/pdf"
            )

        if demander:
            cle = f"droit_image_{uuid.uuid4().hex[:8]}"
            destinataire = destinataire_clients(self.ctx.fiche_evenement.donnees)
            VueMessages(self.ctx).rediger(suggestion(cle, "demande_droit_image", destinataire, {"usage": "Instagram et site d'AURORE"}))


    @staticmethod
    def instagram():
        return PublicationInstagram()

    def publier_par_api(self, instagram, cle, contenu, legende, au_publier):
        """Toujours après une confirmation : un post est public."""
        with st.popover(
            "Publier", icon=":material/send:", type="primary", width="stretch"
        ):
            st.markdown(
                "L'image et la légende seront publiées sur le compte "
                "Instagram d'AURORE, visibles par tout le monde."
            )

            if not st.button(
                "Confirmer la publication", key=f"confirmer_{cle}",
                type="primary", disabled=not legende.strip()
            ):
                return

            with st.spinner("Publication sur Instagram…"):
                try:
                    resultat = instagram.publier(contenu, legende)
                except ErreurInstagram as erreur:
                    st.error(str(erreur), icon=":material/error:")
                    return

            au_publier(resultat["lien"])
            st.rerun()

    def afficher_actions_publication(
        self, cle, contenu, nom_fichier, legende, au_publier
    ):
        """Télécharger, puis publier par l'API si elle est configurée,
        sinon ouvrir Instagram et marquer le post comme publié."""
        instagram = self.instagram()
        telecharger, publier, marquer = st.columns(3)
        telecharger.download_button(
            "Image", icon=":material/download:", data=contenu,
            file_name=nom_fichier, key=f"dl_{cle}", width="stretch"
        )

        if instagram.est_configuree():
            with publier:
                self.publier_par_api(
                    instagram, cle, contenu, legende, au_publier
                )
            return

        publier.link_button(
            "Instagram", "https://www.instagram.com/",
            icon=":material/share:", width="stretch"
        )

        if marquer.button(
            "Publiée", icon=":material/check_circle:",
            key=f"publiee_{cle}", width="stretch", type="tertiary"
        ):
            au_publier("")
            st.rerun()

    @staticmethod
    def lien_post(element):
        lien = element.get("lien_instagram")

        return f" · [voir le post]({lien})" if lien else ""

    def afficher_publication(self, photo):
        with design.carte(f"publication-{photo['id']}"):
            image, texte = st.columns([1, 2], gap="medium")
            contenu = self.ctx.galerie.lire(photo)
            image.image(contenu, width="stretch")

            with texte:
                if st.button("Rédiger la légende avec AURORE", icon=":material/auto_awesome:", key=f"legende_{photo['id']}"):
                    with st.spinner("AURORE écrit la légende…"):
                        legende = self.ctx.agent.rediger_legende(
                            f"photo « {photo['categorie']} » : {photo['description']}", self.ctx.fiche_evenement.infos_pour_prestataire()
                        )

                    self.ctx.galerie.modifier(photo["id"], legende=legende)
                    st.rerun()

                legende = st.text_area(
                    "Légende", value=photo["legende"], height=150,
                    key=f"texte_legende_{photo['id']}_{hash(photo['legende'])}"
                )

                if legende != photo["legende"]:
                    self.ctx.galerie.modifier(photo["id"], legende=legende)

                self.afficher_actions_publication(
                    f"photo_{photo['id']}", contenu, photo["fichier"], legende,
                    lambda lien: self.ctx.galerie.modifier(
                        photo["id"], publiee=True, lien_instagram=lien
                    )
                )


    def afficher_instagram(self):
        with st.container(key="inspiration-instagram"):
            self.afficher_contenu_instagram()

    def afficher_contenu_instagram(self):
        a_publier = [photo for photo in self.ctx.galerie.publiables(self.ctx.fiche_evenement.donnees["droit_image"]) if not photo["publiee"]]
        deja_publiees = [photo for photo in self.ctx.galerie.photos if photo["publiee"]]

        if self.instagram().est_configuree():
            consigne = "relisez la légende, puis publiez : AURORE demande toujours confirmation."
        else:
            consigne = (
                "copiez la légende, téléchargez la photo et publiez-la depuis Instagram. Pour publier directement "
                "depuis AURORE, configurez l'API Instagram (voir le README)."
            )

        design.bandeau("consigne-instagram", "info", "Seules les photos autorisées apparaissent ici :", consigne, "share")

        if not a_publier:
            design.vide("Les photos de décor et celles des clients consentants arriveront ici.", "Aucune photo publiable en attente")

        for photo in a_publier:
            self.afficher_publication(photo)

        if deja_publiees:
            nombre = pluriel(
                len(deja_publiees), "photo déjà publiée",
                "photos déjà publiées"
            )
            liens = "".join(self.lien_post(photo) for photo in deja_publiees)
            st.caption(f":material/push_pin: {nombre}{liens}.")


    def afficher_avis(self, profil):
        with st.container(key="inspiration-avis"):
            self.afficher_contenu_avis()

    def afficher_contenu_avis(self):
        with tete_section("avis", "Avis des clients"):
            demander = st.button("Demander un avis aux clients", icon=":material/mail:")

        if demander:
            cle = f"avis_manuel_{uuid.uuid4().hex[:8]}"
            destinataire = destinataire_clients(self.ctx.fiche_evenement.donnees)
            VueMessages(self.ctx).rediger(suggestion(cle, "demande_avis", destinataire, {"date_evenement": self.ctx.fiche_evenement.donnees["date"]}))

        with st.expander("Enregistrer un avis reçu", icon=":material/add:"):
            with st.form("form_avis", clear_on_submit=True):
                note = st.slider("Note", 1, NOTE_MAXIMALE, NOTE_MAXIMALE)
                commentaire = st.text_area("Avis des clients sur l'organisation de leur événement")

                if st.form_submit_button("Enregistrer l'avis", type="primary") and commentaire:
                    self.ctx.galerie.ajouter_avis(noms_clients(self.ctx.fiche_evenement.donnees), note, commentaire)
                    st.rerun()

        if not self.ctx.galerie.avis:
            design.vide("Demandez-leur un avis après le jour J, ou enregistrez celui que vous avez reçu.", "Aucun avis pour l'instant")

        for avis in reversed(self.ctx.galerie.avis):
            with design.carte(f"avis-{avis['id']}"):
                design.afficher_html(avis_html(avis))
                self.afficher_temoignage(avis)

    def afficher_temoignage(self, avis):
        if not features.INSTAGRAM_FEEDBACK:
            return

        if consentements_manquants(self.ctx.fiche_evenement.donnees["droit_image"], "Réseaux sociaux"):
            st.caption(":material/lock: Pour en faire un post, il faut le consentement de droit à l'image de chaque client pour les réseaux sociaux.")
            return

        if st.button("Transformer en post témoignage", icon=":material/auto_awesome:", key=f"post_avis_{avis['id']}"):
            with st.spinner("AURORE prépare le post…"):
                publication = self.ctx.agent.rediger_legende(
                    f"témoignage des clients, note {avis['note']}/5 : « {avis['commentaire']} »",
                    self.ctx.fiche_evenement.infos_pour_prestataire(),
                    "Cite un court extrait de leur avis entre guillemets."
                )

            self.ctx.galerie.modifier_avis(avis["id"], post=publication)
            st.rerun()

        if avis["post"]:
            self.afficher_post_temoignage(avis)

    def afficher_post_temoignage(self, avis):
        """La carte témoignage et sa légende, prêtes à publier."""
        if avis.get("publie"):
            st.caption(
                ":material/check_circle: Témoignage publié sur Instagram"
                f"{self.lien_post(avis)}."
            )
            return

        carte = CarteTemoignage(
            avis["commentaire"], avis["note"], avis["auteur"]
        ).generer()
        image, texte = st.columns([1, 2], gap="medium")
        image.image(carte, width="stretch")

        with texte:
            legende = st.text_area(
                "Post Instagram", value=avis["post"], height=150,
                key=f"texte_post_{avis['id']}_{hash(avis['post'])}"
            )

            if legende != avis["post"]:
                self.ctx.galerie.modifier_avis(avis["id"], post=legende)

            self.afficher_actions_publication(
                f"avis_{avis['id']}", carte, f"temoignage_{avis['id']}.jpg",
                legende,
                lambda lien: self.ctx.galerie.modifier_avis(
                    avis["id"], publie=True, lien_instagram=lien
                )
            )
