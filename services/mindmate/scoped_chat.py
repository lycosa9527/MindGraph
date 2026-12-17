"""Keep private MindMate conversations outside the user's global Dify identities."""

import hashlib
import hmac
import re
from dataclasses import dataclass

from utils.auth.jwt_secret import get_jwt_secret

_REFERENCE = re.compile(r"([1-3])\.([a-zA-Z0-9_-]{1,100})\.[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class ScopedChat:
    """Server-selected Dify identity and signed continuations, including the owning server."""

    dify_user_id: str

    def sign_conversation(self, conversation_id: str, server: int | None) -> str:
        """Bind an upstream id to this exact scope before returning it to the browser."""
        ref = f"{server or 1}.{conversation_id}"
        payload = f"mindgraph:scoped-chat:v1:{self.dify_user_id}:{ref}".encode()
        signature = hmac.new(get_jwt_secret().encode(), payload, hashlib.sha256).hexdigest()
        return f"{ref}.{signature}"

    def resume(self, reference: str | None) -> tuple[str | None, int | None]:
        """Never accept bare Dify ids, a different owner or a changed server slot."""
        if reference is None:
            return None, None
        match = _REFERENCE.fullmatch(reference)
        if match:
            server = int(match[1])
            conversation_id = match[2]
            expected = self.sign_conversation(conversation_id, server)
            if hmac.compare_digest(reference, expected):
                return conversation_id, server
        raise ValueError("Invalid conversation reference")
