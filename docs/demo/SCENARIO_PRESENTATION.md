# Scénario de présentation (30–40 min) — usage interne

**Fil rouge :** « Une nouvelle recrue arrive lundi chez Nova Services. »
Avant : deux onglets ouverts, l'un connecté en **Responsable RH**, l'autre en **Employé** (fenêtre privée).
Notifications coupées, zoom navigateur à 110 %.

| # | Durée | Écran | Ce que vous faites | Phrase clé |
|---|---|---|---|---|
| 1 | 2 min | Tableau de bord | Effectifs, absences du jour, alertes (garantie qui expire, demandes en attente) | « En un coup d'œil, tout ce qui demande votre attention aujourd'hui. » |
| 2 | 5 min | Salariés → Nouveau | Créer la recrue (ou montrer Soukaina Naciri, arrivée il y a 12 jours) et son onboarding | « Le dossier complet, du premier jour à la fin du contrat. » |
| 3 | 5 min | Documents | Générer le **CDI**, montrer l'aperçu PDF, « Modifier le texte », télécharger | « C'est **votre** modèle Word, rempli tout seul, mise en page intacte. » |
| 4 | 4 min | Inventaire | Attribuer un PC, imprimer l'étiquette code-barres, fiche de remise | « Vous savez à tout moment qui a quoi. » |
| 5 | 4 min | Onglet Employé | Portail : demander 3 jours de congé, signaler l'écran en panne | « Vos salariés n'envoient plus de mails ni de papiers. » |
| 6 | 3 min | Onglet RH → Congés | Valider la demande qui vient d'arriver | « Validé en un clic, le solde est mis à jour. » |
| 7 | 4 min | Copilot | « Qui est en congé la semaine prochaine ? » puis « Quel matériel a Youssef Amrani ? » | « Vos données RH répondent en langage naturel. » |
| 8 | 3 min | Paie / Rapports / Journal d'audit | 3 mois de paie, journal de qui a fait quoi, rôles | « Sécurisé, traçable, conforme. » |
| 9 | 10 min | — | Questions, puis proposer l'essai de 14 jours | « On importe vos salariés et vos modèles cette semaine ? » |

## Plan B
- Coupure Internet : vidéo de 4 min enregistrée à l'avance (même scénario).
- Démo abîmée par un essai précédent : sur le VPS, `cd /opt/atam && docker compose -f deploy/demo/docker-compose.yml --env-file deploy/demo/.env exec -T backend python scripts/demo_seed.py --yes` (1 min).

## Après la démo
- Le jour même : e-mail avec le lien, le guide client (GUIDE_CLIENT.md en PDF) et la vidéo.
- Essai de 14 jours, appel de suivi à J+3, puis proposition commerciale.
