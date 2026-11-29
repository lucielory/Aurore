import pytest

from donnees.stockage import Emplacement
from metier.invites import ListeInvites, entier, etiquettes_csv, lire_contacts, nettoyer, par_courrier


VCF = "BEGIN:VCARD\nFN:Paul Martin\nTEL;TYPE=CELL:0601020304\nTEL:0999\nEMAIL:paul@exemple.fr\nEND:VCARD\nBEGIN:VCARD\nTEL:06\nEND:VCARD\n"


def test_contacts_vcf():
    assert lire_contacts("contacts.VCF", VCF.encode()) == [
        {"nom": "Paul Martin", "telephone": "0601020304", "email": "paul@exemple.fr", "adresse": ""}
    ]


def test_adresse_lue_dans_un_vcf():
    vcf = "BEGIN:VCARD\nFN:Rosa Martinez\nADR;TYPE=HOME:;Bât. B;15 rue Saint-Rémi;Bordeaux;;33000;France\nEND:VCARD\n"

    assert lire_contacts("c.vcf", vcf.encode())[0]["adresse"] == "15 rue Saint-Rémi Bât. B, 33000 Bordeaux"


def test_adresse_lue_dans_un_export_google_sans_prendre_le_type():
    contenu = (
        "Name,E-mail 1 - Value,Address 1 - Type,Address 1 - Formatted,Address 1 - Street,Address 1 - City,"
        "Address 1 - Postal Code,Address 1 - Country\n"
        'Anne Moreau,anne@exemple.fr,Home,"4 rue des Lilas\n33000 Bordeaux",4 rue des Lilas,Bordeaux,33000,Belgique\n'
    )

    assert lire_contacts("g.csv", contenu.encode())[0]["adresse"] == "4 rue des Lilas, 33000 Bordeaux, Belgique"


def test_l_adresse_e_mail_n_est_pas_une_adresse_postale():
    contenu = "Nom;Prénom;Adresse e-mail\nDurand;Paul;paul@exemple.fr\n"

    assert lire_contacts("f.csv", contenu.encode())[0]["adresse"] == ""


def test_adresse_gardee_a_l_import_et_exportee_pour_les_etiquettes(tmp_path):
    liste = ListeInvites(Emplacement(tmp_path, "test", "invites"))
    liste.importer([
        {"nom": "Rosa Martinez", "telephone": "", "email": "", "adresse": "15 rue Saint-Rémi, 33000 Bordeaux"},
        {"nom": "Paul Durand", "telephone": "06", "email": "", "adresse": ""}
    ], "Famille")

    assert [par_courrier(invite) for invite in liste.invites] == [True, False]
    assert nettoyer(liste.invites)[0]["adresse"] == "15 rue Saint-Rémi, 33000 Bordeaux"

    lignes = etiquettes_csv(liste.invites).decode("utf-8-sig").splitlines()
    assert lignes == ["Nom;Accompagnants;Adresse", "Rosa Martinez;0;15 rue Saint-Rémi, 33000 Bordeaux"]


@pytest.mark.parametrize("contenu", [
    "Nom;Prénom;Téléphone;Email\nMartin;Zoé;06;zoe@exemple.fr\n".encode(),
    "Nom;Prénom;Téléphone;Email\nMartin;Zoé;06;zoe@exemple.fr\n".encode("latin-1"),
    b"First Name,Last Name,Phone,E-mail\nZo\xc3\xa9,Martin,06,zoe@exemple.fr\n"
])
def test_contacts_csv(contenu):
    assert lire_contacts("contacts.csv", contenu) == [{"nom": "Zoé Martin", "telephone": "06", "email": "zoe@exemple.fr", "adresse": ""}]


@pytest.mark.parametrize(("valeur", "attendu"), [("2", 2), (None, 0), (float("nan"), 0), ("x", 0)])
def test_entiers(valeur, attendu):
    assert entier(valeur) == attendu


def test_nettoyer_ignore_les_lignes_vides_et_les_choix_inconnus():
    invites = nettoyer([{"nom": "paul", "groupe": "Martiens", "regime": "Végan"}, {"nom": " "}, {}])

    assert [(invite["nom"], invite["groupe"], invite["regime"]) for invite in invites] == [("Paul", "Famille", "Végan")]


def test_statuts_faire_part_et_couverts(tmp_path):
    liste = ListeInvites(Emplacement(tmp_path, "test", "invites"))
    liste.remplacer(nettoyer([
        {"id": "a", "nom": "Paul", "accompagnants": 1, "statut": "Confirmé", "regime": "Halal", "allergies": "noix"},
        {"id": "b", "nom": "Zoé", "statut": "Invité"}
    ]))
    liste.definir_faire_part("Venez !")
    liste.valider_faire_part()

    assert liste.recap_traiteur() == {"couverts_confirmes": 2, "couverts_attendus": 3, "regimes": {"Halal": 1}, "allergies": {"Paul": "noix"}}
    assert ListeInvites(liste.emplacement).faire_part_valide

    liste.definir_faire_part("Corrigé")
    liste.changer_statut("b", "Confirmé")

    assert not liste.faire_part_valide
    assert liste.compter_par_statut() == {"Confirmé": 2}
