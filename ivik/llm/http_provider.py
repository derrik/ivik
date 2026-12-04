"""Live provider adapters. They run only inside the isolated broker.

Each adapter speaks one provider's documented wire format over HTTPS with
``urllib``, follows no redirects and retries nothing. The credential exists
here and in the broker's memory only: every body, header value and error
message is scrubbed of it before it can be returned to the controller.
"""

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from .base import Provider, ProviderError, ProviderTimeout, redact

#: Public endpoints, used when IVIK_LLM_URL is unset.
ENDPOINTS = {
    'openai-chat': 'https://api.openai.com/v1/chat/completions',
    'anthropic-messages': 'https://api.anthropic.com/v1/messages',
}
#: Plain HTTP is accepted only on these hosts (a local test server).
LOOPBACK_HOSTS = ('127.0.0.1', 'localhost', '::1')


def loopback(url):
    """True when ``url`` names this machine."""
    try:
        return (urllib.parse.urlsplit(url).hostname or '').lower() in LOOPBACK_HOSTS
    except ValueError:
        return False


def validate_endpoint(url):
    """Reject anything but HTTPS, or plain HTTP on a loopback host."""
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port
        host = (parts.hostname or '').lower()
    except ValueError:
        raise ProviderError('insecure provider URL')
    if not url or not host:
        raise ProviderError('insecure provider URL')
    if parts.scheme == 'https':
        return
    if parts.scheme == 'http' and host in LOOPBACK_HOSTS:
        return
    raise ProviderError('insecure provider URL')



def _error_summary(raw):
    """': <type>: <message>' from a JSON error body, else ''.

    Only the provider's own error type and message (at most 200 characters)
    are kept, so a recorded failure says why it failed (for example an
    account condition) without storing the rest of the body. Error bodies do
    not echo request headers, so no credential can appear here.
    """
    try:
        data = json.loads(raw.decode('utf-8'))
        error = data.get('error') if isinstance(data, dict) else None
        if isinstance(error, dict):
            kind = str(error.get('type') or '')[:60]
            message = str(error.get('message') or '')[:200]
            if kind or message:
                return ': %s: %s' % (kind, message)
    except Exception:
        pass
    return ''

class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    """Answer a redirect with a redirect refusal, never with a second request."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _opener(url):
    handlers = [_RefuseRedirect()]
    if loopback(url):
        # A loopback endpoint is reached directly: proxy settings must not apply.
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _text(value):
    return value if isinstance(value, str) else None


def _count(usage, key):
    value = usage.get(key) if isinstance(usage, dict) else None
    return value if type(value) is int else None


def _body(raw, label):
    try:
        data = json.loads(raw)
    except ValueError:
        raise ProviderError('%s is not JSON' % label)
    if not isinstance(data, dict):
        raise ProviderError('%s is not an object' % label)
    return data


class HTTPProvider(Provider):
    """POST one JSON request, parse one JSON response, never retry."""

    endpoint = None

    def __init__(self, api_key=None, endpoint=None):
        self.api_key = api_key if isinstance(api_key, str) else ''
        self.endpoint = endpoint or self.endpoint
        if not isinstance(self.endpoint, str):
            raise ProviderError('insecure provider URL')
        validate_endpoint(self.endpoint)
        if not self.api_key:
            raise ProviderError('no provider credential')

    # -- wire format, per provider -------------------------------------------
    def headers(self):
        raise NotImplementedError

    def payload(self, request):
        raise NotImplementedError

    def parse(self, status, body, request):
        raise NotImplementedError

    # -- transport ----------------------------------------------------------
    def _messages(self, request):
        return [{'role': str(m.get('role')), 'content': str(m.get('content'))}
                for m in request.get('messages') or []]

    def complete(self, request, timeout):
        payload = self.payload(request)
        body = json.dumps(payload).encode('utf-8')
        headers = dict(self.headers())
        headers.setdefault('Content-Type', 'application/json')
        headers.setdefault('Accept', 'application/json')
        opener = _opener(self.endpoint)
        started = time.monotonic()
        try:
            try:
                req = urllib.request.Request(self.endpoint, data=body,
                                             headers=headers, method='POST')
                with opener.open(req, timeout=timeout) as response:
                    status = getattr(response, 'status', None) or response.getcode()
                    raw = response.read()
            except urllib.error.HTTPError as exc:
                status = exc.code
                try:
                    raw = exc.read()
                except Exception:
                    raw = b''
                finally:
                    try:
                        exc.close()
                    except Exception:
                        pass
                if 300 <= status < 400:
                    raise ProviderError('provider redirected (%d)' % status) from exc
                raise ProviderError('provider returned HTTP %d%s'
                                    % (status, _error_summary(raw))) from exc
        except ProviderError:
            raise
        except (socket.timeout, TimeoutError) as exc:
            raise ProviderTimeout('provider call timed out') from exc
        except urllib.error.URLError as exc:
            if _timed_out(exc.reason):
                raise ProviderTimeout('provider call timed out') from exc
            raise ProviderError('provider connection failed') from exc
        except OSError as exc:
            raise ProviderError('provider connection failed') from exc
        if time.monotonic() - started > timeout:
            raise ProviderTimeout('provider call timed out')
        result = self.parse(status, raw.decode('utf-8', 'replace'), request)
        # Nothing that came off the wire keeps the credential.
        return redact(result, self.api_key)


def _timed_out(reason):
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return True
    return isinstance(reason, str) and 'timed out' in reason.lower()


class OpenAIChatProvider(HTTPProvider):
    """``POST /v1/chat/completions`` with a bearer token."""

    name = 'openai-chat'

    def headers(self):
        return {'Authorization': 'Bearer %s' % self.api_key}

    def payload(self, request):
        if request.get('output_schema') is not None:
            raise ProviderError('output schemas are not supported by openai-chat')
        payload = {'model': request['model'],
                   'messages': [{'role': 'system', 'content': request['system']}]
                               + self._messages(request),
                   'max_tokens': request['max_output_tokens']}
        if request.get('temperature') is not None:
            payload['temperature'] = request['temperature']
        return payload

    def parse(self, status, body, request):
        data = _body(body, 'provider response')
        choices = data.get('choices')
        choice = choices[0] if isinstance(choices, list) and choices and isinstance(
            choices[0], dict) else None
        if choice is None:
            raise ProviderError('provider response has no choices')
        message = choice.get('message') if isinstance(choice.get('message'), dict) else {}
        content, refusal = _text(message.get('content')), _text(message.get('refusal'))
        reason = _text(choice.get('finish_reason'))
        usage = data.get('usage') if isinstance(data.get('usage'), dict) else {}
        return {'refusal': bool(refusal) or reason == 'content_filter',
                'text': content if content else (refusal or ''),
                'stop_reason': reason,
                'model': _text(data.get('model')) or request['model'],
                'raw': body, 'metadata': {'provider': self.name, 'status': status},
                'input_tokens': _count(usage, 'prompt_tokens'),
                'output_tokens': _count(usage, 'completion_tokens')}


class AnthropicMessagesProvider(HTTPProvider):
    """``POST /v1/messages`` with an API key and version header."""

    name = 'anthropic-messages'
    VERSION = '2023-06-01'

    def headers(self):
        return {'x-api-key': self.api_key, 'anthropic-version': self.VERSION}

    def payload(self, request):
        payload = {'model': request['model'], 'system': request['system'],
                   'messages': self._messages(request),
                   'max_tokens': request['max_output_tokens']}
        if request.get('temperature') is not None:
            payload['temperature'] = request['temperature']
        if request.get('output_schema') is not None:
            # Structured outputs: constrained decoding to the answer schema.
            payload['output_config'] = {'format': {
                'type': 'json_schema', 'schema': request['output_schema']}}
        return payload

    def parse(self, status, body, request):
        data = _body(body, 'provider response')
        blocks = data.get('content')
        if not isinstance(blocks, list):
            raise ProviderError('provider response has no content')
        parts, refused = [], False
        for block in blocks:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'text' and isinstance(block.get('text'), str):
                parts.append(block['text'])
            elif block.get('type') == 'refusal' and isinstance(block.get('refusal'), str):
                refused = True
                parts.append(block['refusal'])
        reason = _text(data.get('stop_reason'))
        usage = data.get('usage') if isinstance(data.get('usage'), dict) else {}
        return {'refusal': refused or reason == 'refusal', 'text': ''.join(parts),
                'stop_reason': reason,
                'model': _text(data.get('model')) or request['model'],
                'raw': body, 'metadata': {'provider': self.name, 'status': status},
                'input_tokens': _count(usage, 'input_tokens'),
                'output_tokens': _count(usage, 'output_tokens')}


PROVIDERS = {'openai-chat': OpenAIChatProvider,
             'anthropic-messages': AnthropicMessagesProvider}
LIVE_PROVIDERS = tuple(sorted(PROVIDERS))


def make_provider(name, api_key=None, endpoint=None):
    """Build the adapter for ``name``; unknown names fail closed."""
    try:
        builder = PROVIDERS[name]
    except KeyError:
        raise ProviderError('unknown provider: %s' % name)
    return builder(api_key=api_key, endpoint=endpoint)
