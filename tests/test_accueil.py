from datetime import date, datetime, time, timedelta

from donnees.demo import actualiser_rdvs, creer_demo, demo_active, demo_au_premier_lancement, retirer_demo
from donnees.dossiers import NOM_SELECTION, creer, emplacement, emplacement_agenda, lister
from donnees.stockage import charger_donnees
from metier.accueil import champs_a_definir, confirmations_attendues, synthese
from metier.agenda import Agenda, conflits, deviner_type


def rdv(titre, debut, duree=60, avec="", confirme=False):
    return {"titre": titre, "date_heure": debut, "duree_minutes": duree, "avec": avec, "confirme": confirme}


def test_conflits_detecte_les_chevauchements():
    rdvs = [
        rdv("Visite", "2026-12-03T15:30:00"),
        rdv("Essayage", "2026-12-03T15:00:00"),
        rdv("Appel", "2026-12-03T16:30:00", 15)
    ]

    paires = conflits(rdvs)

    assert [(premier["titre"], second["titre"]) for premier, second in paires] == [("Essayage", "Visite")]


def test_type_devine_depuis_le_titre():
    assert deviner_type("Essayage robe") == "Essayage"
    assert deviner_type("degustation menu") == "Dégustation"
    assert deviner_type("Signature contrat") == "Autre"


def test_confirmations_attendues():
    maintenant = datetime(2026, 12, 1, 9)
    rdvs = [
        rdv("Avec prestataire", "2026-12-02T10:00:00", avec="DJ"),
        rdv("Déjà confirmé", "2026-12-02T11:00:00", avec="DJ", confirme=True),
        rdv("Sans interlocuteur", "2026-12-02T12:00:00"),
        rdv("Trop loin", "2026-12-20T10:00:00", avec="DJ")
    ]

    assert [element["titre"] for element in confirmations_attendues(rdvs, maintenant)] == ["Avec prestataire"]


def test_champs_a_definir():
    assert champs_a_definir({"date": "2026-12-20", "lieu": None, "nombre_invites": 25, "budget": None}) == ["lieu", "budget"]


def demo_du_jour(tmp_path):
    aujourd_hui = date.today()
    creer_demo(tmp_path, aujourd_hui)
    return synthese(tmp_path, datetime.combine(aujourd_hui, time(8)))


def test_l_accueil_est_rempli_par_la_demo(tmp_path):
    resultat = demo_du_jour(tmp_path)

    types = {dossier["type_evenement"] for dossier in lister(tmp_path)}
    assert types == {"Mariage", "Anniversaire", "Baby shower", "Entreprise", "Autre"}
    assert len(resultat["rdvs_du_jour"]) >= 1
    assert any(facture["jours_restants"] < 0 for facture in resultat["paiements"])


def test_conflit_volontaire_entre_deux_dossiers(tmp_path):
    resultat = demo_du_jour(tmp_path)

    assert [(premier["titre"], second["titre"]) for premier, second in resultat["conflits"]] == [("Essayage robe", "Visite de salle")]
    premier, second = resultat["conflits"][0]
    assert premier["dossier_id"] != second["dossier_id"]


def test_champs_a_definir_dans_a_faire_pour_un_dossier_proche(tmp_path):
    resultat = demo_du_jour(tmp_path)

    mariage = next(element for element in resultat["a_faire"] if "Léa" in element["dossier"])
    assert "lieu" in mariage["a_definir"]
    assert mariage["relances"] == 1


def test_champs_a_definir_ignores_au_dela_de_la_fenetre(tmp_path):
    creer({"noms": "Zoé", "type_evenement": "Anniversaire", "date": str(date.today() + timedelta(days=120))}, tmp_path)

    resultat = synthese(tmp_path)

    assert resultat["a_faire"] == []


def test_double_reservation_d_un_prestataire_le_meme_jour(tmp_path):
    resultat = demo_du_jour(tmp_path)

    # Le DJ du mariage et de l'anniversaire de Tom, puis le photobooth de l'EVJF de Sarah et de la baby shower d'Emma & Noé
    assert [double["prestataire"] for double in resultat["doubles_reservations"]] == ["DJ Groove", "Clic & Sourire"]
    assert all(len(double["dossiers"]) == 2 for double in resultat["doubles_reservations"])


def test_la_demo_complete_le_mariage_existant_puis_se_retire_proprement(tmp_path):
    existant = creer({"type_evenement": "Mariage", "noms": "léa et liam", "date": str(date.today() + timedelta(days=32))}, tmp_path)

    creer_demo(tmp_path)

    # Le mariage existant, complété, et les 9 dossiers créés par la démo
    assert len(lister(tmp_path)) == 10
    assert any(rdv["dossier_id"] == existant for rdv in charger_donnees(emplacement_agenda(tmp_path), []))

    retirer_demo(tmp_path)

    assert [dossier["id"] for dossier in lister(tmp_path)] == [existant]
    assert charger_donnees(emplacement_agenda(tmp_path), None) == []
    assert charger_donnees(emplacement(existant, NOM_SELECTION, tmp_path), None) == []
    assert not demo_active(tmp_path)


def test_demo_creee_une_seule_fois_au_premier_lancement(tmp_path):
    demo_au_premier_lancement(tmp_path)
    retirer_demo(tmp_path)

    demo_au_premier_lancement(tmp_path)

    assert lister(tmp_path) == []


def test_les_rdvs_de_demo_passes_reviennent_au_jour_du_lancement(tmp_path):
    veille = date(2026, 12, 1)
    creer_demo(tmp_path, veille)
    agenda = Agenda(emplacement_agenda(tmp_path), "client")
    agenda.ajouter_rdv("Vrai rendez-vous", "2026-12-01T18:00:00", 60, "", "")

    assert actualiser_rdvs(tmp_path, date(2026, 12, 5))
    assert not actualiser_rdvs(tmp_path, date(2026, 12, 5))

    dates = {rdv["titre"]: rdv["date_heure"] for rdv in charger_donnees(emplacement_agenda(tmp_path), [])}
    assert dates["Dégustation du menu"] == "2026-12-05T10:00:00"
    assert dates["Vrai rendez-vous"] == "2026-12-01T18:00:00"


def test_chaque_client_de_la_demo_fait_reagir_l_application(tmp_path):
    from donnees.dossiers import emplacement_annuaire
    from metier.galerie import Galerie
    from metier.prestataires import Annuaire, Carnet

    resultat = demo_du_jour(tmp_path)
    dossiers = {dossier["noms"]: dossier for dossier in lister(tmp_path)}

    # Jade : anniversaire à J-20 sans lieu
    jade = next(element for element in resultat["a_faire"] if "Jade" in element["dossier"])
    assert "lieu" in jade["a_definir"]

    # Chloé et Hugo : 3 €/pièce × 120 invités pour les ballotins
    carnet = Carnet(Annuaire(emplacement_annuaire(tmp_path)), emplacement(dossiers["Chloé et Hugo"]["id"], NOM_SELECTION, tmp_path))
    assert carnet.trouver_par_nom("Maison Cacao")["tarif_indicatif"] == 360

    # Famille Lopez : événement passé, avec un avis
    lopez = dossiers["Famille Lopez"]
    assert lopez["date"] < date.today().isoformat()
    galerie = Galerie(emplacement(lopez["id"], "galerie_data", tmp_path), tmp_path / lopez["id"] / "galerie")
    assert galerie.avis[0]["note"] == 5

    # … dont l'avis peut devenir un post Instagram grâce au consentement de Carmen
    from metier.rgpd import consentements_manquants
    assert consentements_manquants(lopez["droit_image"], "Réseaux sociaux") == []

    # Invités et budgets : des invités sans téléphone ni email, une facture en retard chez Chloé et Hugo
    from metier.invites import ListeInvites
    invites = ListeInvites(emplacement(dossiers["Chloé et Hugo"]["id"], "invites_data", tmp_path)).invites
    assert len(invites) == 8
    assert any(not invite["telephone"] and not invite["email"] and invite.get("adresse") for invite in invites)
    assert any("Ciel en Fête" in facture["libelle"] for facture in resultat["paiements"])
