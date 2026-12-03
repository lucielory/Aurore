from datetime import date, time, timedelta

from tests.test_interface import ecran_du_mariage


def formulaire_rdv(titre="", jour=None, heure=None):
    page, _ = ecran_du_mariage(onglet="planning", section="agenda")
    page.run()

    if titre:
        next(champ for champ in page.text_input if champ.label.startswith("Titre")).input(titre)

    if jour:
        page.date_input[0].set_value(jour)

    if heure:
        page.time_input[0].set_value(heure)

    next(bouton for bouton in page.button if bouton.label == "Ajouter le rendez-vous").click().run()

    return page


def affiche(page, titre):
    return any(titre in texte.value for texte in page.markdown)


def test_un_rendez_vous_a_venir_est_ajoute_et_affiche():
    page = formulaire_rdv("Essayage robe", date.today() + timedelta(days=3), time(15, 0))

    assert not page.exception
    assert not page.error
    assert affiche(page, "Essayage robe")


def test_sans_titre_un_message_l_explique():
    page = formulaire_rdv(jour=date.today() + timedelta(days=3), heure=time(15, 0))

    assert [erreur.value for erreur in page.error] == ["Indiquez un titre pour le rendez-vous."]


def test_un_creneau_deja_passe_est_refuse_avec_un_message():
    page = formulaire_rdv("Visite passée", date.today() - timedelta(days=1), time(15, 0))

    assert "est déjà passé" in page.error[0].value
    assert not affiche(page, "Visite passée")
