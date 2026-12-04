"""Fixed fixture only: never presented as live AI."""
from docagent.models import ModelAnalysis
from docagent.provider import ProviderError

SAMPLE = {
    'title': 'Compte rendu — Atelier numérique responsable',
    'text': """Compte rendu de l'atelier numérique responsable

L'atelier aura lieu le 12 mai 2026 à la médiathèque.
Les inscription sont ouverte à tous les habitants.
Le programme comprend une présentation des usages, suivie d'un atelier pratique.
La réunion du 13 mai 2026 accueillera 30 participants.
Le responsable doit envoyer les invitations.
Les participant recevront un guide pour prolonger l'atelier."""
}


def analyze_sample(request):
    if request.text != SAMPLE['text'] or request.references or request.instruction != 'Corrige le français et relève les incohérences sans inventer de faits.':
        raise ProviderError('Démo guidée : rechargez le document exemple sans le modifier, ou configurez une API pour analyser vos propres contenus.')
    def evidence(quote):
        return {'source_id': 'document', 'quote': quote}
    return ModelAnalysis.model_validate({
        'summary': ['Atelier consacré au numérique responsable à la médiathèque.',
            'Le texte annonce 30 participants et un guide de suivi.',
            'Les dates et le responsable des invitations restent à clarifier.'],
        'proposals': [
            {'kind': 'correction', 'title': 'Accorder « inscriptions » et « ouvertes »',
             'quote': 'Les inscription sont ouverte', 'replacement': 'Les inscriptions sont ouvertes',
             'explanation': 'Le sujet et son attribut doivent être au pluriel.',
             'evidence': [evidence('Les inscription sont ouverte à tous les habitants.')]},
            {'kind': 'correction', 'title': 'Accorder le nom « participants »',
             'quote': 'Les participant recevront', 'replacement': 'Les participants recevront',
             'explanation': 'Le déterminant « les » appelle un nom au pluriel.',
             'evidence': [evidence("Les participant recevront un guide pour prolonger l'atelier.")]},
            {'kind': 'contradiction', 'title': 'Deux dates à clarifier',
             'quote': 'La réunion du 13 mai 2026 accueillera 30 participants.',
             'explanation': "L'atelier est daté du 12 mai, puis une réunion du 13 mai est mentionnée. Il peut s'agir de deux événements : une confirmation est nécessaire.",
             'question': "L'atelier et la réunion sont-ils le même événement ? Si oui, quelle est la bonne date ?",
             'evidence': [evidence("L'atelier aura lieu le 12 mai 2026 à la médiathèque."),
                          evidence('La réunion du 13 mai 2026 accueillera 30 participants.')]},
            {'kind': 'missing', 'title': 'Identifier le responsable des invitations',
             'quote': 'Le responsable doit envoyer les invitations.',
             'explanation': "Le document ne précise pas l'identité du responsable.",
             'question': 'Qui doit envoyer les invitations ?',
             'evidence': [evidence('Le responsable doit envoyer les invitations.')]}
        ]
    })
