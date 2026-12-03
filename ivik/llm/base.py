"""The provider interface.

A request is ``{model, system, messages: [{role, content}], max_output_tokens,
temperature}`` (``temperature`` None means "do not send it").
"""


class ProviderError(Exception):
    """The call failed (recorded as outcome ``provider_error``)."""


class ProviderTimeout(Exception):
    """The call exceeded its deadline (recorded as outcome ``timeout``)."""


class Provider:
    name = 'base'

    def complete(self, request, timeout):
        """Return ``{refusal: bool, text, stop_reason, model, raw, metadata,
        input_tokens, output_tokens}`` or raise ProviderError/ProviderTimeout.
        """
        raise NotImplementedError
