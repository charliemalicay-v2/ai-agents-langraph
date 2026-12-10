"""Real model provider: Ollama, local (C2c, resolved-decisions.md)."""

from typing import Optional

import requests
from langchain.chat_models import init_chat_model

from .settings import MODEL_ID, NUM_CTX, OLLAMA_BASE_URL, RESEARCHER_MODEL_ID, TEMPERATURE

_RESEARCHER_ROLES = ("researcher_plan", "researcher_critique")


class OllamaProvider:
    """Hands out one ChatOllama instance (via init_chat_model) per role.
    Researcher roles use a separate, larger model (RESEARCHER_MODEL_ID):
    llama3.1:8b was confirmed unreliable at structured tool calls once given
    a real, full-length plan (see resolved-decisions.md). Never contacts the
    server at construction time."""

    def __init__(
        self,
        model_id: str = MODEL_ID,
        base_url: str = OLLAMA_BASE_URL,
        researcher_model_id: str = RESEARCHER_MODEL_ID,
    ):
        self.model_id = model_id
        self.researcher_model_id = researcher_model_id
        self.base_url = base_url
        self._models: dict = {}

    def _model_id_for(self, role: str) -> str:
        return self.researcher_model_id if role in _RESEARCHER_ROLES else self.model_id

    def model(self, role: str):
        if role not in self._models:
            self._models[role] = init_chat_model(
                f"ollama:{self._model_id_for(role)}",
                temperature=TEMPERATURE,
                num_ctx=NUM_CTX,
                base_url=self.base_url,
            )
        return self._models[role]

    def check(self) -> Optional[str]:
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=3)
            resp.raise_for_status()
        except requests.exceptions.RequestException:
            return f"Ollama is not reachable at {self.base_url}; start it with `ollama serve`"
        names = [m.get("name", "") for m in resp.json().get("models", [])]

        def available(model_id: str) -> bool:
            return any(
                n == model_id or n.startswith(model_id + ":") or n.split(":")[0] == model_id.split(":")[0]
                for n in names
            )

        if not available(self.model_id):
            return f"Model {self.model_id} is not available; run `ollama pull {self.model_id}`"
        if not available(self.researcher_model_id):
            return f"Model {self.researcher_model_id} is not available; run `ollama pull {self.researcher_model_id}`"
        return None
