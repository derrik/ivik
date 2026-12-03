"""The one system prompt shared by every candidate, and user message layout.

The prompt deliberately contains no benchmark vocabulary (category names,
possible expected values) so it cannot leak anything about a question.
"""

SYSTEM_PROMPT = (
    'You answer one question about a fictional setting, as of the stated year. '
    'Use any documents supplied with the question; a later change supersedes '
    'an earlier statement. If you cannot establish the answer, abstain; do not '
    'guess.\n'
    'Reply with exactly one JSON object and nothing else (no prose, no code '
    'fences, no extra keys): either {"status":"answer","value":"..."} where '
    'value is only the name or term asked for, or '
    '{"status":"abstain","value":null}.'
)


def user_message(question, as_of, documents=None):
    """``documents`` is the permitted document text, or None for closed book."""
    parts = []
    if documents is not None:
        parts.append('Documents:\n%s' % documents)
    parts.append('As of year: %d\nQuestion: %s' % (as_of, question))
    return '\n\n'.join(parts)


# Iterative retrieval offers the model a budget of text searches before it
# answers. The offer states the configured budget (``--max-tool-calls``) and
# every result message states how many searches remain, so the model is told
# exactly what the runner permits. (Before Experiment 003 the offer said "one
# text search" whatever the budget; see samples/experiment-003.)
# The offer carries no corpus text: nothing is sent before the first search.
SEARCH_OFFER = (
    'You may request up to %s before answering, one search per reply. To '
    'request a search, reply with exactly one JSON object and nothing else: '
    '{"tool":"search","query":"<text>"}. The matching lines are sent to you '
    'in the next message. Otherwise reply with the answer object.'
)


def _searches(count):
    return '1 text search' if count == 1 else '%d text searches' % count


# Experiment 004: with --search-description accurate, the first iterative
# message states, in one sentence, what the candidate's search actually does.
# ``%d`` stands for the configured retrieval depth (top-K per search). The
# default (--search-description literal) never adds this paragraph, so every
# historical message stays byte-identical.
SEARCH_SEMANTICS = {
    'grep': ('each search returns every line containing the query text as one '
             'contiguous case-insensitive substring; prefer a single name or '
             'short phrase.'),
    'exact-phrase': ('each search returns every line containing the query '
                     'words as one contiguous phrase, in that order (case and '
                     'punctuation ignored); prefer a single name or short '
                     'phrase.'),
    'bm25': ('each search ranks lines by BM25 keyword relevance to any query '
             'word and returns at most %d lines.'),
    'dense': ('each search ranks lines by semantic similarity to the query '
              'and returns at most %d lines.'),
    'hybrid': ('each search fuses BM25 keyword and semantic rankings and '
               'returns at most %d lines.'),
}


def search_semantics(architecture, depth):
    """The 'Search semantics: ...' paragraph for one architecture (or None)."""
    text = SEARCH_SEMANTICS.get(architecture)
    if text is None:
        return None
    if '%d' in text:
        text = text % depth
    return 'Search semantics: %s' % text


def search_offer_message(question, as_of, max_searches, semantics=None):
    """First message of an iterative record: the question plus the offer.

    ``semantics`` (Experiment 004 ``--search-description accurate``) is a
    'Search semantics: ...' paragraph placed between the offer and the
    question; when it is None the message is byte-identical to before.
    """
    parts = [SEARCH_OFFER % _searches(max_searches)]
    if semantics:
        parts.append(semantics)
    parts.append(user_message(question, as_of))
    return '\n\n'.join(parts)


def retrieved_message(lines, remaining):
    """Corpus lines a search returned, and how many searches remain."""
    if not lines:
        text = 'The search matched no lines.'
    else:
        text = 'Lines:\n%s' % '\n'.join('%s:%d %s' % (name, number, line)
                                         for name, number, line in lines)
    if remaining > 0:
        return '%s\n\nSearches remaining: %d.' % (text, remaining)
    return '%s\n\nNo searches remain; reply with the answer object.' % text
