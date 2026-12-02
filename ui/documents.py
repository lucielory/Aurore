from html import escape

import streamlit as st

from metier.devis import date_lisible
from textes import pluriel
from ui import composants, design
from ui.contexte import Vue
from ui.index_documents import ouvrir_vector_db


TYPES_DOCUMENT = ["pdf", "txt", "md"]


def document_html(document):
    return (
        f'<div class="document">{design.symbole_html("description")}<div>'
        f'<p class="document-nom">{escape(document["nom"])}</p>'
        f'<p class="document-detail">ajouté le {escape(date_lisible(document["date"]))}, '
        f'{escape(pluriel(document["extraits"], "extrait"))}</p></div></div>'
    )


class VueDocuments(Vue):
    def importer_document(self, nom, contenu):
        from llm.rag.extraits import extraire

        self.ctx.documents.verifier_nom(nom)
        extraits = extraire(nom, contenu)
        document_id = self.ctx.documents.nouvel_id()
        ouvrir_vector_db().ajouter_document(self.ctx.dossier_id, document_id, extraits)
        self.ctx.documents.ajouter(document_id, nom, contenu, len(extraits))


    def supprimer_document(self, document):
        ouvrir_vector_db().supprimer_document(document["id"])
        self.ctx.documents.supprimer(document["id"])


    def afficher_import_document(self):
        with st.form("form_document", clear_on_submit=True):
            fichier = st.file_uploader("Ajouter un contrat, un devis ou des conditions (PDF, TXT ou MD)", type=TYPES_DOCUMENT)

            if not st.form_submit_button("Ajouter au dossier", icon=":material/upload_file:", type="primary") or not fichier:
                return

            try:
                with st.spinner("Lecture et indexation du document…"):
                    self.importer_document(fichier.name, fichier.getvalue())
            except ValueError as erreur:
                st.error(str(erreur), icon=":material/error:")
            else:
                st.success(f"« {fichier.name} » est prêt à être interrogé.", icon=":material/check_circle:")


    def afficher_liste_documents(self):
        if not self.ctx.documents.documents:
            design.vide("Ajoutez un contrat ou un devis : AURORE pourra y répondre.", "Aucun document pour l'instant")
            return

        with design.carte("documents"):
            for document in self.ctx.documents.documents:
                with design.ligne(f"document-{document['id']}"):
                    design.afficher_html(document_html(document))

                    if st.button("Supprimer", icon=":material/delete:", type="tertiary", key=f"suppr_document_{document['id']}"):
                        self.supprimer_document(document)
                        st.rerun()


    def afficher_question_documents(self):
        with st.form("form_question_documents"):
            question = st.text_input("Votre question", placeholder="Jusqu'à quand peut-on annuler le traiteur sans frais ?")

            if not st.form_submit_button("Chercher dans les documents", icon=":material/search:") or not question:
                return

        with st.spinner("AURORE lit les documents…"):
            resultats = self.ctx.interroger_documents(question)

        for numero, resultat in enumerate(resultats):
            with st.container(key=f"docs-reponse-{numero}"):
                design.afficher_html(f'<p class="docs-question">{escape(resultat["question"])}</p>')
                st.markdown(resultat["reponse"])
                composants.afficher_sources(resultat["sources"])


    def afficher_documents(self):
        design.afficher_html(
            '<p class="presta-intro ciel-masque">AURORE répond uniquement à partir des documents de ce dossier, en citant ses sources.</p>'
        )
        self.afficher_import_document()
        design.titre_section("Documents du dossier")
        self.afficher_liste_documents()

        if self.ctx.documents.documents:
            design.titre_section("Interroger les documents")
            self.afficher_question_documents()
