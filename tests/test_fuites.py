from pathlib import Path
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from config.profils import CLIENTS
from donnees.dossiers import NOM_FICHE, emplacement, emplacement_acces, lister
from donnees.fiche_evenement import FicheEvenement
from llm.agent import AgentConversation
from metier.acces import LiensAcces
from metier.invites import ListeInvites, nouvel_invite
from textes import ONGLETS


APP = str(Path(__file__).parent.parent / "app.py")


def dossier_demo(noms):
    page = AppTest.from_file(APP, default_timeout=60)
    page.session_state["organisateur"] = True
    page.run()
    return next(dossier for dossier in lister() if dossier["noms"] == noms)


def page_client(dossier_id, onglet="recap"):
    jeton, _ = LiensAcces(emplacement_acces()).creer(dossier_id)
    page = AppTest.from_file(APP, default_timeout=60)
    page.query_params["acces"] = jeton
    page.session_state[f"onglets_{CLIENTS}"] = ONGLETS[onglet]
    return page.run()


def textes(page):
    return " ".join(texte.value for texte in page.markdown)


def test_le_client_ne_voit_ni_la_facturation_ni_les_prestataires():
    dossier = dossier_demo("Claire Dubois")
    page = page_client(dossier["id"])

    assert not page.exception
    assert "bon de commande" not in textes(page)
    assert "Prestataires" not in textes(page)


def faire_part(valide):
    dossier = dossier_demo("Léa et Liam")
    invites = ListeInvites(emplacement(dossier["id"], "invites_data"))
    invites.invites = [nouvel_invite("Camille")]
    invites.definir_faire_part("Texte du faire-part de test")

    if valide:
        invites.valider_faire_part()

    return textes(page_client(dossier["id"], "invitations"))


def test_le_faire_part_n_est_visible_qu_une_fois_valide():
    assert "Texte du faire-part de test" not in faire_part(valide=False)
    assert "Texte du faire-part de test" in faire_part(valide=True)


def test_l_ia_cote_client_ne_recoit_ni_facturation_ni_coordonnees():
    dossier = dossier_demo("Claire Dubois")
    fiche = FicheEvenement(emplacement(dossier["id"], NOM_FICHE))
    fiche.donnees["telephone"], fiche.donnees["email"] = "06 11 22 33 44", "claire@exemple.fr"
    outils = SimpleNamespace(fiche_evenement=fiche)
    consignes = AgentConversation.consignes_session(CLIENTS, outils)["content"]

    assert "bon de commande" not in consignes
    assert "06 11 22 33 44" not in consignes and "claire@exemple.fr" not in consignes
    assert dossier["noms"] in consignes
