"""The answer contract: exactly one atomic JSON object, with no extraction."""

import json


#: Experiment 005C format control (``--response-format json-schema``): the
#: answer contract as a JSON schema for provider-side constrained decoding.
#: It cannot express "value is null exactly when status is abstain", so the
#: strict parser below still decides; scoring is unchanged.
ANSWER_SCHEMA = {
    'type': 'object',
    'properties': {'status': {'type': 'string', 'enum': ['answer', 'abstain']},
                   'value': {'type': ['string', 'null']}},
    'required': ['status', 'value'],
    'additionalProperties': False,
}
#: Iterative mode: a reply is either a search request or the answer object.
SEARCH_SCHEMA = {
    'type': 'object',
    'properties': {'tool': {'type': 'string', 'enum': ['search']},
                   'query': {'type': 'string'}},
    'required': ['tool', 'query'],
    'additionalProperties': False,
}
ITERATIVE_SCHEMA = {'anyOf': [ANSWER_SCHEMA, SEARCH_SCHEMA]}
RESPONSE_FORMATS = ('free', 'json-schema')


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate key')
    return result


def parse_search_request(text):
    """Return ``{'tool': 'search', 'query': str}`` for a search request.

    The request is the whole message: exactly one JSON object with keys
    ``tool`` (``"search"``) and ``query`` (a string). Anything else returns
    None, which leaves it to the answer contract to judge.
    """
    if not isinstance(text, str):
        return None
    try:
        value = json.loads(text.strip(), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return None
    if (isinstance(value, dict) and set(value) == {'tool', 'query'}
            and value['tool'] == 'search' and isinstance(value['query'], str)):
        return {'tool': 'search', 'query': value['query']}
    return None


def parse_answer(text):
    """Return the answer object, or None when the response is malformed."""
    if not isinstance(text, str):
        return None
    try:
        value = json.loads(text.strip(), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return None
    if not isinstance(value, dict) or set(value) != {'status', 'value'}:
        return None
    if value['status'] == 'abstain' and value['value'] is None:
        return value
    if (value['status'] == 'answer' and isinstance(value['value'], str)
            and value['value'].strip()):
        return value
    return None
