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
