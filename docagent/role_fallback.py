"""Prewritten, role-only messages; no model call, CV analysis or retrieved evidence."""
import re
import unicodedata


MESSAGES = (
    (r'\b(?:data (?:scientist|analyst|engineer)|analyste de donnees|ingenieur (?:de |des |en )?donnees)\b',
     'Les outils des métiers de la donnée pourraient accélérer certaines étapes de préparation et d’analyse. '
     'Formuler une question utile, vérifier la qualité des données et expliquer les limites resteraient des points d’appui. '
     'Une piste simple : documenter les sources et les biais possibles d’un petit jeu de données.'),
    (r'\b(?:developpeur|developpeuse|programmeur|programmeuse|devops|informaticien|informaticienne)\b|'
     r'\b(?:ingenieur|architecte) (?:en )?(?:logiciel|logicielle|informatique)\b|'
     r'\b(?:software (?:engineer|developer|architect)|web developer)\b',
     'Le développement logiciel pourrait évoluer avec davantage d’assistance à l’écriture et à la maintenance du code. '
     'Comprendre les besoins, concevoir, tester et vérifier resteraient des points d’appui. '
     'Une piste simple : renforcer les tests et expliquer les choix techniques d’un petit projet.'),
    (r'\b(?:enseignant|enseignante|professeur|professeure|instituteur|institutrice|formateur|formatrice|teacher)\b',
     'Les supports et les activités pédagogiques pourraient évoluer avec de nouveaux outils. '
     'Expliquer, adapter une activité et accompagner les apprentissages resteraient des points d’appui. '
     'Une piste simple : comparer deux façons d’expliquer une notion et recueillir les retours des apprenants.'),
    (r'\b(?:designer|graphiste|illustrateur|illustratrice|ux|ui)\b',
     'Les outils de création pourraient faciliter l’exploration de variantes. '
     'Définir une intention, comprendre un usage et justifier ses choix resteraient des points d’appui. '
     'Une piste simple : montrer dans un portfolio les étapes qui relient un besoin au résultat final.'),
    (r'\b(?:medecin|infirmier|infirmiere|soignant|soignante|nurse|doctor)\b',
     'Certaines tâches administratives et de suivi pourraient évoluer avec de nouveaux outils. '
     'L’écoute, la relation humaine, la confidentialité et la vérification des informations resteraient des points d’appui. '
     'Une piste simple : découvrir les outils du métier dans un cadre de formation adapté.'),
)

GENERAL_MESSAGE = (
    'Les outils et les méthodes de ce métier pourraient évoluer, sans que cela permette de prédire un avenir individuel. '
    'Le savoir-faire, le jugement et la compréhension des besoins resteraient des points d’appui. '
    'Une piste simple : choisir une tâche du métier, observer comment elle évolue et identifier une compétence à approfondir.'
)


def role_fallback(role):
    """Accept only the confirmed role so the message cannot depend on CV/profile details."""
    normalized = ''.join(char for char in unicodedata.normalize('NFKD', role.casefold())
                         if not unicodedata.combining(char))
    normalized = ' '.join(re.findall(r'[a-z0-9]+', normalized))
    content = next((message for pattern, message in MESSAGES if re.search(pattern, normalized)), GENERAL_MESSAGE)
    return {'kind': 'role_fallback', 'role': role, 'content': content,
        'notice': 'La génération est momentanément indisponible. Ce message de secours est prédéfini '
                  'et dépend uniquement du métier confirmé : il ne constitue pas une projection personnalisée '
                  'ni une réponse issue des archives du musée.'}
