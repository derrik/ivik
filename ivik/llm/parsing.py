"""The answer contract: exactly one atomic JSON object, with no extraction."""

import json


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
