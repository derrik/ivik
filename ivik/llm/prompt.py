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


def search_offer_message(question, as_of, max_searches):
    """First message of an iterative record: the question plus the offer."""
    return '%s\n\n%s' % (SEARCH_OFFER % _searches(max_searches),
                         user_message(question, as_of))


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
