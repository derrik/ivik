"""The provider interface.

A request is ``{model, system, messages: [{role, content}], max_output_tokens,
temperature}`` (``temperature`` None means "do not send it").
"""

import json

#: What a credential becomes wherever it might otherwise be recorded.
REDACTED = '[redacted]'


class ProviderError(Exception):
    """The call failed (recorded as outcome ``provider_error``)."""


class ProviderTimeout(Exception):
    """The call exceeded its deadline (recorded as outcome ``timeout``)."""


def redact_text(text, secret):
    """Replace every occurrence of ``secret`` in ``text`` with ``REDACTED``.

    Both the literal and the JSON-escaped spelling are replaced, so a secret is
    removed from plain text as well as from serialized JSON.
    """
    if not isinstance(text, str) or not secret:
        return text
    for form in (secret, json.dumps(secret)[1:-1]):
        if form and form != REDACTED:
            text = text.replace(form, REDACTED)
    return text


def redact(value, secret):
    """Redact ``secret`` from every string inside a JSON-shaped value."""
    if isinstance(value, str):
        return redact_text(value, secret)
    if isinstance(value, dict):
        return {redact_text(k, secret): redact(v, secret) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, secret) for v in value]
    return value


class Provider:
    name = 'base'

    def complete(self, request, timeout):
        """Return ``{refusal: bool, text, stop_reason, model, raw, metadata,
        input_tokens, output_tokens}`` or raise ProviderError/ProviderTimeout.
        """
        raise NotImplementedError
