# Mettre la démo en ligne sur Render

Le fichier [render.yaml](../render.yaml) prépare un **Web Service Python gratuit**, avec HTTPS, la branche `main`, Python 3.13 via `.python-version` et un contrôle de santé. Le frontend et l’API sont hébergés ensemble : aucune URL API à modifier.

## 1. Créer la démo

1. Ouvrir [Deploy to Render](https://render.com/deploy?repo=https://github.com/tweylib/DocAgent).
2. Se connecter à Render ou créer son compte. Si Render demande une connexion GitHub, sélectionner le dépôt **tweylib/DocAgent** ; limiter l’autorisation à ce dépôt lorsque proposé.
3. Donner un nom au Blueprint, par exemple `docagent`. Vérifier le service `docagent-demo` et le plan **Free** avant de continuer. Aucun abonnement payant n’est prévu par le fichier.
4. Remplir les deux valeurs secrètes demandées :

   | Champ Render | Valeur à copier depuis le `.env` local |
   | --- | --- |
   | `LLM_API_KEY` | La valeur de la clé **Groq**, sans `LLM_API_KEY=` |
   | `TAVILY_API_KEY` | La valeur de la clé **Tavily**, sans `TAVILY_API_KEY=` |

   `LLM_PROVIDER=groq` et `LLM_MODEL=openai/gpt-oss-120b` sont déjà définis. Ne jamais placer une clé dans le nom du fournisseur, une URL, GitHub ou un message. Le `.env` local n’est pas envoyé à Render.

5. Confirmer la création du Blueprint / le déploiement, puis ouvrir le service. Attendre **Live** dans ses événements. Si Render impose une vérification de compte, la terminer dans son interface.
6. Copier **l’URL HTTPS affichée par Render**. C’est ce lien qu’il faut transmettre au jury ; les visiteurs n’ont ni compte Render ni clé à fournir. Le nom de domaine exact est attribué à la création.

## 2. Vérifier avant de partager

- Ouvrir l’URL dans une fenêtre privée : le musée doit apparaître.
- Ouvrir `/api/health` sur ce même domaine : vérifier `status: "ok"`, `demo: false`, `model_configured: true` et `web_configured: true`. Cela vérifie la présence de la configuration, pas la validité des clés ni le quota restant.
- Vérifier aussi `version` et `revision` : la version **0.5.2** inclut la récupération des erreurs JSON de Groq et le message de secours basé uniquement sur le métier ; `revision` indique le commit réellement déployé sur Render. Après un push, comparer ce champ avec le dernier commit GitHub avant de retester.
- Choisir **Archives du musée**, période **2006–2046**, et demander : « Comment pourrait évoluer le métier de développeur d’ici 2046 ? » Vérifier la réponse, ses sources et la variante **Parler 2046**.
- Dans la projection métier, utiliser [ce CV fictif](profil-demo.md), confirmer les informations extraites, puis choisir **2040**. Les générations successives consomment plusieurs appels API.
- Essayer **Contexte réel** avec la période **2006–2026** pour vérifier Tavily. Une période entièrement future ne déclenche pas de recherche web.

Les clés restent côté serveur. Les données envoyées aux fournisseurs suivent les mêmes règles que localement ; privilégier le CV fictif pour une démonstration partagée. Le prototype ne fournit pas de comptes utilisateurs ni de limitation des appels par visiteur.

## 3. Comprendre les limites de la démo gratuite

- **Veille après 15 minutes sans trafic** : la première ouverture peut prendre environ une minute. Ouvrir la page avant une présentation.
- **SQLite temporaire** : les analyses enregistrées disparaissent après redémarrage, mise en veille ou nouveau déploiement. Exporter les résultats à conserver. Les archives fournies dans Git sont rechargées ; les CV et projections ne sont pas enregistrés automatiquement.
- **Quotas séparés** : héberger sur Render n’augmente pas les limites Groq ou Tavily. En cas de quota par minute, attendre son renouvellement ; une limite journalière ou de dépense nécessite une action dans le compte fournisseur. Passer de 120B à 20B ne garantit pas une hausse des limites.

Les mises à jour automatiques sont désactivées pour garder une version stable pendant l’évaluation. Après un nouveau push, ouvrir le service Render, puis **Manual Deploy → Deploy latest commit**. Pour changer une clé : **Environment**, modifier sa valeur et enregistrer avec redéploiement.

## En cas de problème

| Symptôme | Action |
| --- | --- |
| Échec du build | Ouvrir les logs de déploiement et relever la première erreur d’installation ; ne pas partager de clés. |
| Service qui ne démarre pas | Vérifier le démarrage `uvicorn main:app --host 0.0.0.0 --port $PORT --workers 1`, sans utiliser `python main.py` sur Render. |
| Configuration IA incomplète | Vérifier les quatre variables `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `TAVILY_API_KEY` dans **Environment**. |
| Clé refusée ou modèle indisponible | Vérifier la clé Groq, les permissions et le modèle dans le compte fournisseur. |
| Variante 2046 indisponible | La réponse claire peut rester utilisable ; consulter le message de validation ou de quota. |

Références : [déployer FastAPI](https://render.com/docs/deploy-fastapi), [secrets Render](https://render.com/docs/configure-environment-variables), [limites du plan gratuit](https://render.com/docs/free), [limites Groq](https://console.groq.com/docs/rate-limits).
