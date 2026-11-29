"""Catalogue de prestataires fictifs pour la démonstration : un à trois par catégorie.

Les noms sont inventés. Les téléphones sont dans la plage réservée à la fiction (06 39 98 xx xx) et les emails
en @exemple.fr, sauf pour les prestataires historiques de la démo, qui gardent leur numéro pour ne pas être dupliqués.
"""
from typing import Any

from metier.prestataires import Annuaire, meme_fiche


def fiche(
    nom: str, categorie: str, specialite: str, contact: str, telephone: str, email: str,
    tarif: float, unite: str = "forfait", notes: str = ""
) -> dict[str, Any]:
    return {
        "nom": nom, "categorie": categorie, "specialite": specialite, "contact": contact, "telephone": telephone,
        "email": email, "lien": "", "tarif_indicatif": tarif, "unite_tarif": unite, "notes": notes
    }


CATALOGUE = [
    fiche("Saveurs d'Orient", "Traiteur", "Cuisine orientale, couscous et tajines", "Nadia", "06 39 98 10 01",
          "saveurs.orient@exemple.fr", 70, "par personne", "Dégustation sur rendez-vous."),
    fiche("Le Comptoir des Saveurs", "Traiteur", "Cuisine française, buffet", "Laurent", "06 39 98 10 02",
          "comptoir.saveurs@exemple.fr", 65, "par personne", "Dégustation offerte à partir de 80 couverts."),
    fiche("Verde & Co", "Traiteur", "Vegan et sans gluten", "Camille", "06 39 98 10 03",
          "verde.co@exemple.fr", 55, "par personne", "Menus adaptés aux allergies sur demande."),
    fiche("Les Délices du Levant", "Traiteur", "Cuisine libanaise, mezzés, halal", "Rami", "06 39 98 10 04",
          "delices.levant@exemple.fr", 50, "par personne"),

    fiche("DJ Groove", "DJ / Musiciens", "Soul, funk et hits actuels", "Yanis", "06 45 67 89 10",
          "dj.groove@exemple.fr", 1000, notes="Lumières de piste incluses."),
    fiche("Swing Trio", "DJ / Musiciens", "Jazz, ambiance cocktail", "Élise", "06 39 98 10 05",
          "swing.trio@exemple.fr", 1200, notes="Idéal pour le vin d'honneur."),
    fiche("Chœur Lumière", "DJ / Musiciens", "Gospel, cérémonie", "Joseph", "06 39 98 10 06",
          "choeur.lumiere@exemple.fr", 1500, notes="8 chanteurs."),

    fiche("Domaine des Tilleuls", "Domaine / Salle", "Château, jusqu'à 150 personnes", "Mme Garnier", "06 39 98 10 07",
          "domaine.tilleuls@exemple.fr", 6000, notes="Hébergement sur place."),
    fiche("La Grange Bleue", "Domaine / Salle", "Salle champêtre, jusqu'à 80 personnes", "Paul", "06 39 98 10 08",
          "grange.bleue@exemple.fr", 2500),
    fiche("Rooftop Les Étoiles", "Domaine / Salle", "Rooftop avec vue, jusqu'à 80 personnes", "Maëlle", "06 39 98 10 26",
          "rooftop.etoiles@exemple.fr", 3500, notes="Bâche prévue en cas de pluie."),

    fiche("Studio Lumière", "Photographe", "Reportage photo et vidéo", "Julien", "06 98 76 54 32",
          "studio.lumiere@exemple.fr", 2400, notes="Livraison en 6 semaines."),
    fiche("Clic & Sourire", "Photographe", "Photobooth", "Inès", "06 39 98 10 09",
          "clic.sourire@exemple.fr", 450, notes="Impressions illimitées."),

    fiche("Fleurs de Lune", "Fleuriste", "Bohème, fleurs séchées", "Léna", "06 11 22 33 44",
          "fleurs.lune@exemple.fr", 1500),
    fiche("L'Atelier Rose", "Fleuriste", "Classique, roses", "Margaux", "06 39 98 10 10",
          "atelier.rose@exemple.fr", 1800),

    fiche("Maison Cacao", "Pâtisserie / Chocolaterie", "Chocolatier, ballotins pour les invités", "Hugo", "06 39 98 10 11",
          "maison.cacao@exemple.fr", 3, "par pièce", "Contient des fruits à coque : vérifier les allergies."),
    fiche("Sucre d'Art", "Pâtisserie / Chocolaterie", "Pièce montée, wedding cake", "Sofia", "06 39 98 10 12",
          "sucre.art@exemple.fr", 6, "par personne", "Options sans gluten."),

    fiche("Petits Bonheurs", "Cadeaux invités / Goodies", "Bougies et dragées personnalisées", "Anaïs", "06 39 98 10 13",
          "petits.bonheurs@exemple.fr", 4, "par pièce"),
    fiche("Graine de Souvenir", "Cadeaux invités / Goodies", "Sachets de graines à planter", "Thomas", "06 39 98 10 14",
          "graine.souvenir@exemple.fr", 2, "par pièce", "Cadeau écoresponsable."),

    fiche("Encre & Papier", "Papeterie / Imprimeur", "Faire-parts letterpress", "Claire", "06 39 98 10 15",
          "encre.papier@exemple.fr", 3.5, "par pièce", "Délai de 3 semaines."),
    fiche("Studio Calligraphie", "Papeterie / Imprimeur", "Menus et marque-places", "Agathe", "06 39 98 10 16",
          "studio.calligraphie@exemple.fr", 250),

    fiche("Studio Lumen", "Audiovisuel / Technique", "Son, lumière et vidéoprojection", "Bastien", "06 39 98 10 24",
          "studio.lumen@exemple.fr", 3200, notes="Régie complète pour séminaires et galas."),
    fiche("Écran Magique", "Audiovisuel / Technique", "Diaporama et film souvenir, piste de danse lumineuse", "Lina", "06 39 98 10 25",
          "ecran.magique@exemple.fr", 600, notes="Vidéoprojecteur, écran et montage du diaporama compris."),

    fiche("Merlin l'Enchanteur", "Animation / Spectacle", "Magie pour enfants", "Merlin", "06 39 98 10 17",
          "merlin.magie@exemple.fr", 350, notes="Spectacle de 45 minutes, de 4 à 10 ans."),
    fiche("Compagnie Danse Étoile", "Animation / Spectacle", "Danseurs, ouverture de bal", "Nora", "06 39 98 10 18",
          "danse.etoile@exemple.fr", 800),
    fiche("Ciel en Fête", "Animation / Spectacle", "Feux d'artifice", "Marc", "06 39 98 10 19",
          "ciel.fete@exemple.fr", 2500, notes="Artificier certifié ; déclaration en mairie à prévoir."),

    fiche("Atelier Blanche", "Tenues", "Robes de mariée sur mesure", "Blanche", "06 39 98 10 20",
          "atelier.blanche@exemple.fr", 2500, notes="3 essayages compris."),
    fiche("Le Dressing de Monsieur", "Tenues", "Costumes, location", "Karim", "06 39 98 10 21",
          "dressing.monsieur@exemple.fr", 300),

    fiche("Belle Heure", "Maquillage / Coiffure", "Coiffure et maquillage à domicile", "Lou", "06 39 98 10 22",
          "belle.heure@exemple.fr", 350, notes="Essai la veille."),
    fiche("Studio Mèches", "Maquillage / Coiffure", "Coiffure enfants et invités", "Sam", "06 39 98 10 23",
          "studio.meches@exemple.fr", 300, notes="Jusqu'à 10 personnes."),
]


def ajouter_catalogue(annuaire: Annuaire) -> None:
    """Ajoute le catalogue au carnet commun.

    Un prestataire déjà présent (même nom, pas de contact contradictoire) est seulement complété, jamais dupliqué
    ni marqué « démo » : retirer la démonstration ne supprime donc jamais une fiche créée à la main.
    """
    for element in CATALOGUE:
        nouveau = not any(meme_fiche(existant, element) for existant in annuaire.prestataires)
        prestataire_id = annuaire.ajouter(element)

        if nouveau:
            fiche_ajoutee = annuaire.trouver(prestataire_id)

            if fiche_ajoutee is not None:
                fiche_ajoutee["demo"] = True

    annuaire.sauvegarder()
