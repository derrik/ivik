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


# Iterative retrieval offers the model one text search before it may answer.
# The offer carries no corpus text: nothing is sent before the first search.
SEARCH_OFFER = (
    'You may request one text search before answering. To request it, reply '
    'with exactly one JSON object and nothing else: '
    '{"tool":"search","query":"<text>"}. The matching lines are sent to you '
    'in the next message. Otherwise reply with the answer object.'
)


def search_offer_message(question, as_of):
    """First message of an iterative record: the question plus the offer."""
    return '%s\n\n%s' % (SEARCH_OFFER, user_message(question, as_of))


def retrieved_message(lines):
    """Message handing the model the corpus lines its search returned."""
    if not lines:
        return 'The search matched no lines.'
    return 'Lines:\n%s' % '\n'.join('%s:%d %s' % (name, number, text)
                                    for name, number, text in lines)
