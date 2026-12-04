import json
import logging
from copy import deepcopy
import httpx
import config

logger = logging.getLogger('docagent.provider')


def strict_json_schema(schema):
    """Constrain structure on Groq; retain content bounds in descriptions and locally."""
    result = deepcopy(schema)
    content_constraints = ('minLength', 'maxLength', 'pattern', 'format', 'minimum',
        'maximum', 'exclusiveMinimum', 'exclusiveMaximum', 'multipleOf', 'minItems',
        'maxItems', 'uniqueItems', 'minProperties', 'maxProperties')

    def visit(node):
        if isinstance(node, dict):
            node.pop('default', None)
            constraints = {key: node.pop(key) for key in content_constraints if key in node}
            if constraints:
                node['description'] = (node.get('description', '') +
                    ' Contraintes applicatives à respecter : ' +
                    json.dumps(constraints, ensure_ascii=False)).strip()
            if node.get('type') == 'object':
                node['additionalProperties'] = False
                node['required'] = list(node.get('properties', {}))
            for key in ('properties', '$defs', 'definitions'):
                for value in node.get(key, {}).values():
                    visit(value)
            for key in ('items', 'additionalProperties', 'not', 'contains', 'if', 'then', 'else'):
                visit(node.get(key))
            for key in ('anyOf', 'oneOf', 'allOf', 'prefixItems'):
                for value in node.get(key, []):
                    visit(value)

    visit(result)
    return result


class ProviderError(RuntimeError):
    def __init__(self, message, code='provider_error', retryable=False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class LLM:
    def __init__(self):
        self.provider = config.PROVIDER

    def complete(self, messages, *, schema=None, strict_schema=True):
        if self.provider == 'demo':
            raise ProviderError('La démo accepte uniquement le document exemple. Configurez une API dans .env pour vos documents et le chat.', 'demo_mode')
        if not config.API_KEY or not config.LLM_MODEL or not config.BASE_URL:
            raise ProviderError('Configuration incomplète : renseignez LLM_PROVIDER, LLM_MODEL et LLM_API_KEY dans .env.', 'configuration')
        payload = {'model': config.LLM_MODEL, 'messages': messages, 'temperature': 0,
                   'max_completion_tokens': 4096 if schema else 2000}
        groq_oss = self.provider == 'groq' and config.LLM_MODEL in (
            'openai/gpt-oss-20b', 'openai/gpt-oss-120b')
        if groq_oss:
            payload.update(reasoning_effort='low', include_reasoning=False)
        if schema:
            if groq_oss and strict_schema:
                payload['response_format'] = {'type': 'json_schema', 'json_schema': {
                    'name': 'docagent_response', 'strict': True, 'schema': strict_json_schema(schema)}}
                payload['messages'] = [*messages, {'role': 'user', 'content':
                    'Retourne les données JSON demandées dans le format de réponse imposé. '
                    'Remplis tous ses champs ; utilise les listes vides ou null lorsque le schéma le permet '
                    'et que les données manquent. Ne recopie pas le schéma et n’invente pas de fait.'}]
            else:
                payload['response_format'] = {'type': 'json_object'}
                payload['messages'] = [*messages, {'role': 'user', 'content':
                    'Réponds à la demande précédente avec un objet de DONNÉES JSON validé par le schéma ci-dessous. '
                    'Les noms de champs sont les clés de properties : remplis ces champs avec les valeurs demandées. '
                    'Ne recopie PAS la structure du schéma. Ses métadonnées ($defs, required, additionalProperties) sont des '
                    'règles de validation, pas des données à renvoyer. Schéma de validation : ' + json.dumps(schema, ensure_ascii=False)}]
        for attempt in range(2):
            try:
                with httpx.Client(timeout=httpx.Timeout(60, connect=10)) as client:
                    response = client.post(config.BASE_URL.rstrip('/') + '/chat/completions',
                        headers={'Authorization': 'Bearer ' + config.API_KEY}, json=payload)
                    response.raise_for_status()
                try:
                    data = response.json()
                    choices = data['choices']
                    choice = choices[0]
                    message = choice['message']
                    content = message.get('content')
                    finish = choice.get('finish_reason')
                except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                    raise ProviderError('Le fournisseur a renvoyé un format de réponse inattendu. Réessayez.', 'invalid_response', True) from None
                if finish == 'length':
                    # A reasoning model can exhaust its budget before returning content.
                    if attempt == 0:
                        payload['max_completion_tokens'] = 8192
                        continue
                    raise ProviderError('La réponse a été interrompue par la limite de génération. Raccourcissez la demande ou le document.', 'output_limit', True)
                if message.get('refusal') or finish == 'content_filter':
                    raise ProviderError('Le fournisseur n’a pas accepté cette demande. Reformulez-la.', 'refusal')
                if not isinstance(content, str) or not content.strip():
                    if attempt == 0:
                        continue
                    raise ProviderError('Le fournisseur a renvoyé une réponse vide. Réessayez avec une question plus courte.', 'empty_response', True)
                return content
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status in (502, 503, 504) and attempt == 0:
                    continue
                if status == 400:
                    try:
                        body = exc.response.json()
                    except ValueError:
                        body = None
                    error = body.get('error') if isinstance(body, dict) else None
                    error = error if isinstance(error, dict) else {}
                    message = error.get('message')
                    message = message.casefold() if isinstance(message, str) else ''
                    param = error.get('param')
                    schema_rejected = (error.get('code') == 'json_validate_failed' or
                        message.startswith(('failed to generate json',
                            'generated json does not match the expected schema')) or
                        (isinstance(param, str) and param.startswith('response_format')))
                    if self.provider == 'groq' and schema and schema_rejected:
                        # Never log/return the provider's message or failed_generation: both can contain CV text.
                        logger.warning('Provider rejected structured generation: status=400 category=invalid_schema')
                        raise ProviderError('Le fournisseur n’a pas pu générer le format JSON attendu. Réessayez.',
                            'invalid_schema', True) from None
                    if error.get('code') == 'context_length_exceeded':
                        raise ProviderError('La demande dépasse la taille acceptée par le modèle. '
                            'Raccourcissez le profil ou la conversation.', 'input_limit') from None
                code = {401:'authentication',403:'permission',404:'model_unavailable',429:'quota'}.get(status,'http_error')
                text = {401:'Clé API refusée.',403:'Accès au modèle refusé.',
                    404:'Modèle introuvable. Vérifiez LLM_MODEL.',
                    429:'Quota API atteint. Attendez avant de réessayer.'}.get(status,
                    f'Le fournisseur a refusé la requête (HTTP {status}). Vérifiez les paramètres du fournisseur.')
                raise ProviderError(text, code, status in (429, 502, 503, 504)) from None
            except httpx.TimeoutException:
                if attempt == 0:
                    continue
                raise ProviderError('Le fournisseur met trop de temps à répondre. Réessayez avec une demande plus courte.', 'timeout', True) from None
            except httpx.RequestError as exc:
                # No exception text, URL, headers, CV, prompt or response body in logs.
                logger.warning('Provider connection failed: %s', type(exc).__name__)
                if attempt == 0:
                    continue
                raise ProviderError('Connexion au fournisseur impossible. Vérifiez votre accès réseau et réessayez.', 'connection', True) from None

    def structured(self, messages, schema):
        from pydantic import ValidationError
        conversation = list(messages)
        force_json_object = False
        for attempt in range(2):
            options = {'schema': schema.model_json_schema()}
            if force_json_object:
                options['strict_schema'] = False
            try:
                raw = self.complete(conversation, **options)
            except ProviderError as exc:
                if exc.code != 'invalid_schema' or self.provider != 'groq' or attempt:
                    raise
                # This consumes the same single repair budget as a Pydantic failure.
                # JSON Object Mode still goes through all original Pydantic/evidence checks.
                force_json_object = True
                conversation += [{'role': 'user', 'content':
                    'La génération du format JSON a échoué. Reprends la demande initiale avec '
                    'tous les champs et les types du schéma. Rends uniquement les données JSON, '
                    'sans recopier le schéma. Respecte les faits, les sources et leurs incertitudes.'}]
                continue
            try:
                return schema.model_validate_json(raw)
            except ValidationError as exc:
                if attempt == 0:
                    errors = [{'field': list(error['loc']), 'type': error['type'],
                        'bounds': {key: value for key, value in error.get('ctx', {}).items()
                                   if key in ('min_length', 'max_length', 'ge', 'le')}}
                        for error in exc.errors(include_input=False, include_url=False)[:8]]
                    conversation += [{'role': 'assistant', 'content': raw},
                        {'role': 'user', 'content':
                            'Corrige uniquement le format de la réponse précédente : champs, types, '
                            'tailles et éléments obligatoires. Respecte les données, les sources et '
                            'leurs incertitudes ; aucun fait inventé. Erreurs de validation : ' +
                            json.dumps(errors, ensure_ascii=False)}]
        raise ProviderError('La réponse IA ne respecte pas le format attendu après une tentative de correction. Réessayez avec une demande plus courte.', 'invalid_schema', True) from None
