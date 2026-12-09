# Newsletter Sécurité & Défense (association universitaire)

Chaque dimanche, un GitHub Action collecte l'actualité sécurité/défense des 7 derniers jours dans la presse spécialisée, choisit les 6 nouvelles les plus importantes, les rédige avec Gemini, puis ouvre une **issue** de relecture (vous recevez un e-mail de GitHub).

LinkedIn ne permet pas de publier une newsletter par programme : l'étape finale (coller et publier) reste manuelle, environ deux minutes. Vous pouvez publier depuis votre profil ou depuis la Page de l'association si vous en êtes administrateur.

## Mise en place (une seule fois)

1. **Créer le dépôt** `Newsletter-Securite-Defense`, public (nécessaire pour GitHub Pages gratuit).
2. **Importer les fichiers** : `scripts/generate.py`, `editions/.gitkeep`, `.gitignore`, `README.md`.
3. **Créer le workflow par l'interface** : onglet *Actions* → *set up a workflow yourself*, nommer le fichier `newsletter.yml`, coller le contenu de `workflow/newsletter.yml`, *Commit*.
4. **Ajouter le secret** : *Settings → Secrets and variables → Actions → New repository secret* : `GEMINI_API_KEY` (clé gratuite de Google AI Studio).
5. **Ajouter deux variables** (même page, onglet *Variables*) : `NEWSLETTER_TITRE` (le nom de la newsletter) et `NEWSLETTER_AUTEUR` (le nom de l'association, affiché sous le titre). Sans elles, le titre par défaut est « Sécurité & Défense : la semaine » et aucune signature n'est affichée.
6. **Activer GitHub Pages** : *Settings → Pages → Deploy from a branch → main / (root)*.
7. **Premier essai** : *Actions → Newsletter hebdomadaire → Run workflow*.

## Chaque semaine

1. Ouvrez l'issue « Newsletter du … ». Lisez d'abord la rubrique **À vérifier avant de publier**.
2. Ouvrez la page de l'édition (lien en tête de l'issue), cliquez sur **Copier la newsletter**.
3. Sur LinkedIn : *Écrire un article*, choisissez la newsletter (la première fois : *Créer une newsletter*), collez, relisez, publiez.

## Ce que fait le script

- Lit des flux RSS de médias spécialisés (Breaking Defense, The Defense Post, Defence Industry Europe, War on the Rocks, Defense One, Opex360) et des recherches Google Actualités en anglais et en français (OTAN, Ukraine, Moyen-Orient, Indo-Pacifique, cyber, terrorisme, budgets, nucléaire, drones…).
- Garde les articles de la semaine, fusionne les doublons (en comptant combien de médias reprennent le fait) et équilibre les sources (70 articles au maximum envoyés au modèle).
- Fait choisir et rédiger par Gemini **6 nouvelles**, de 2 à 3 lignes chacune, qui commencent par un emoji (le drapeau du pays concerné, ou un emoji de thème s'il n'y a pas de pays unique). Un fait repris par plusieurs médias compte comme plus important ; Gemini varie les régions et n'utilise que les articles fournis, avec un lien par nouvelle.
- **Vérifie le résultat** : retire les liens absents des articles collectés et signale un nombre de nouvelles ou une longueur inhabituels et un choix d'articles trop limité.
- Signale dans l'issue les flux inaccessibles ou vides : si un média change son adresse, la liste `FLUX` du script se modifie facilement.
- Si Gemini est indisponible ou si la clé manque, produit une **version sans rédaction** (liste des articles) et le dit dans l'issue.

## Réglages

- Nombre de jours couverts : champ *jours* au lancement manuel (7 par défaut).
- Nombre de nouvelles : variable `NB_NOUVELLES` (6 par défaut ; à ajouter comme variable du dépôt et dans le workflow si vous voulez en changer).
- Jour et heure d'envoi : ligne `cron` du workflow (dimanche 16 h UTC par défaut).
- Sources et thèmes : listes `FLUX` et requêtes Google Actualités dans `scripts/generate.py`.
- Mots à ne jamais publier : variable `MOTS_INTERDITS` (séparés par des virgules), optionnelle.

## À savoir

- Les résumés viennent de la presse et de l'IA : relisez toujours, surtout les chiffres et les noms, avant de publier.
- Certains liens Google Actualités ne peuvent pas être décodés ; ils fonctionnent mais sont moins lisibles (un avertissement apparaît).
- Les dépôts publics sans activité pendant 60 jours voient leurs tâches planifiées suspendues ; les éditions commitées chaque semaine l'évitent.
