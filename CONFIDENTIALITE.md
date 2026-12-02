# Politique de confidentialité d'AURORE

*Dernière mise à jour : 2 décembre 2026*

AURORE est une application d'organisation d'événements (mariages, anniversaires, baby showers, séminaires…) développée dans le cadre d'un **projet étudiant** (Bachelor 3). Elle n'est ni commercialisée, ni éditée par une entreprise. Le code est public : https://github.com/nour911x/Aurore

Cette page explique quelles données l'application traite, où elles sont conservées et avec quels services elles sont partagées.

## Qui utilise l'application

AURORE est utilisée par une organisatrice ou un organisateur d'événements, protégé par un mot de passe (enregistré haché, jamais en clair). Ses clients et ses prestataires peuvent recevoir un lien privé qui leur montre une partie de leur dossier, en lecture seule.

## Données traitées

- **Dossiers clients** : noms, coordonnées, date, lieu, budget, type d'événement, préférences, historique des échanges.
- **Invités** : noms, coordonnées, réponse, accompagnants ; adresse postale si des faire-parts papier sont envoyés.
- **Données de santé** (allergies, régimes) : uniquement avec le consentement explicite du client, enregistré dans son dossier.
- **Photos, documents et messages** ajoutés par l'organisatrice.
- **Prestataires** : nom, catégorie, coordonnées professionnelles, tarifs.

## Où les données sont conservées

Toutes les données sont enregistrées **localement**, dans une base SQLite sur l'ordinateur ou le serveur où l'organisatrice installe AURORE. Il n'existe pas de serveur central AURORE : les données ne sont pas envoyées aux développeurs de l'application. Les clés d'accès aux services tiers sont conservées dans un fichier `.env` local, jamais publié.

## Services tiers

| Service | Ce qui est envoyé | Pourquoi |
|---|---|---|
| **Groq** (intelligence artificielle) | le texte nécessaire à la tâche demandée | rédiger des messages, résumer, proposer un mood board ou un plan de table |
| **Openverse** | des mots-clés de recherche (ex. « rustic wedding centerpiece ») | trouver des images libres de droits pour le mood board |
| **Instagram** | seulement les photos et légendes que l'organisatrice choisit de publier | publier une réalisation ou un avis client |
| **Pinterest** | voir la section ci-dessous | importer des idées d'inspiration |

Règles appliquées avant tout envoi à l'IA : les adresses postales ne sont jamais envoyées ; les données de santé ne le sont qu'avec le consentement du client, quand la tâche l'exige, et sans le nom des invités. Une photo d'une personne n'est publiable qu'avec son consentement de droit à l'image.

## Pinterest

Si l'organisatrice connecte **son propre compte Pinterest** :

- AURORE lit **uniquement ses tableaux et ses épingles** (accès en lecture seule), pour importer des images d'inspiration dans le mood board d'un client.
- AURORE **ne publie rien, ne modifie ni ne supprime** aucune épingle ni aucun tableau, et n'accède pas aux comptes d'autres utilisateurs.
- Les données Pinterest ne sont **ni vendues, ni partagées**, ni utilisées pour de la publicité ou pour entraîner un modèle d'IA.
- Le jeton d'accès reste sur la machine de l'organisatrice. Elle peut retirer l'accès à tout moment depuis les paramètres de son compte Pinterest ; les épingles importées sont supprimées avec le dossier du client.

## Durée de conservation et droits

Les données sont conservées tant que l'organisatrice garde le dossier. Depuis la fiche d'un client, elle peut **exporter** toutes ses données (fichier JSON) et les **supprimer définitivement**. Chaque client peut lui demander l'accès, la rectification ou la suppression de ses données, conformément au RGPD.

## Ce qu'AURORE ne fait pas

- Pas de vente ni de location de données.
- Pas de publicité, pas de profilage.
- Aucune publication ni aucun envoi sans l'action de l'organisatrice.

Remarque : Streamlit, le cadre technique utilisé, peut envoyer des statistiques d'utilisation anonymes ; ce réglage peut être désactivé dans `.streamlit/config.toml` (`gatherUsageStats = false`).

## Contact

Pour toute question sur cette politique : ouvrir une demande (« issue ») sur le dépôt https://github.com/nour911x/Aurore/issues.

---

### Summary (English)

AURORE is a student event-planning project. All data is stored locally by the event planner. With the planner's consent, AURORE reads **only the planner's own Pinterest boards and pins** (read-only) to import inspiration images into a client's mood board. It never publishes, edits or deletes Pins or boards, never accesses other users' data, and never sells or shares Pinterest data. Access can be revoked at any time from Pinterest settings.
