import json
import logging
import httpx
import config

logger = logging.getLogger('docagent.provider')


class ProviderError(RuntimeError):
    def __init__(self, message, code='provider_error', retryable=False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class LLM:
    def __init__(self):
        self.provider = config.PROVIDER

    def complete(self, messages, *, schema=None):
        if self.provider == 'demo':
            raise ProviderError('La démo accepte uniquement le document exemple. Configurez une API dans .env pour vos documents et le chat.', 'demo_mode')
        if not config.API_KEY or not config.LLM_MODEL or not config.BASE_URL:
            raise ProviderError('Configuration incomplète : renseignez LLM_PROVIDER, LLM_MODEL et LLM_API_KEY dans .env.', 'configuration')
        payload = {'model': config.LLM_MODEL, 'messages': messages, 'temperature': 0,
                   'max_completion_tokens': 4096 if schema else 2000}
        if self.provider == 'groq' and config.LLM_MODEL.startswith('openai/gpt-oss-'):
            payload.update(reasoning_effort='low', include_reasoning=False)
        if schema:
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
                code = {401:'authentication',403:'permission',404:'model_unavailable',429:'quota'}.get(status,'http_error')
                text = {401:'Clé API refusée.',403:'Accès au modèle refusé.',
                    404:'Modèle introuvable. Vérifiez LLM_MODEL.',
                    429:'Quota API atteint. Attendez avant de réessayer.'}.get(status,
                    f'Le fournisseur a refusé la requête (HTTP {status}). Vérifiez le modèle configuré.')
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
        try:
            return schema.model_validate_json(self.complete(messages, schema=schema.model_json_schema()))
        except ValidationError:
            raise ProviderError('La réponse IA ne respecte pas le format attendu. Aucune modification appliquée.', 'invalid_schema', True) from None
