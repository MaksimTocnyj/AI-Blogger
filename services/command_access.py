"""Centralized authorization checks for bot slash commands."""

OWNER_ONLY_COMMANDS = frozenset({
    "/ai", "/giga", "/train", "/moderate", "/tickets",
    "/bind", "/bind_tg", "/bind_vk", "/finance", "/broadcast",
})

OWNER_ONLY_CALLBACK_PREFIXES = (
    "/approve_ad_", "/reject_ad_", "/reply_ticket_", "/close_ticket_",
)


def normalize_command(text):
    """Return the first slash-command token without a bot username suffix."""
    if not isinstance(text, str) or not text.strip():
        return ""
    token = text.strip().split(maxsplit=1)[0]
    return token.split("@", 1)[0].lower()


def is_owner_only_command(text):
    command = normalize_command(text)
    return command in OWNER_ONLY_COMMANDS or any(
        command.startswith(prefix) for prefix in OWNER_ONLY_CALLBACK_PREFIXES
    )


OWNER_ONLY_EXACT_STATES = frozenset({
    "waiting_for_ai_rule",
    "waiting_for_broadcast",
    "waiting_for_bind_tg",
    "waiting_for_bind_vk",
})
OWNER_ONLY_STATE_PREFIXES = ("waiting_for_ticket_reply_",)


def is_owner_only_state(state):
    """Protect persisted workflows even if the user's role/session changes."""
    if not isinstance(state, str) or not state:
        return False
    return state in OWNER_ONLY_EXACT_STATES or any(
        state.startswith(prefix) for prefix in OWNER_ONLY_STATE_PREFIXES
    )
