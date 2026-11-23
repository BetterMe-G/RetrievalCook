"""Bounded, untrusted conversation context for intent resolution; persistence is browser-local."""
MAX_MESSAGES = 12
MAX_MESSAGE_CHARS = 4000
MAX_HISTORY_CHARS = 12000


def validate_history(history):
    if history is None:
        return []
    if not isinstance(history, list) or len(history) > MAX_MESSAGES:
        raise ValueError('history must contain at most 12 messages')
    output = []
    total = 0
    for message in history:
        if not isinstance(message, dict) or set(message) != {'role', 'content'}:
            raise ValueError('History messages require only role and content')
        if not isinstance(message['role'], str) or message['role'] not in {'user', 'assistant'}:
            raise ValueError('Invalid history role')
        content = message['content']
        if not isinstance(content, str) or not content.strip() or len(content) > MAX_MESSAGE_CHARS:
            raise ValueError('Invalid history content')
        total += len(content)
        if total > MAX_HISTORY_CHARS:
            raise ValueError('Conversation context is too long')
        output.append({'role': message['role'], 'content': content})
    return output
