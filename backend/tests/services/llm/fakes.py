from types import SimpleNamespace

from pydantic import BaseModel

MESSAGES = [{"role": "user", "content": "Who is the company?"}]


class Company(BaseModel):
    name: str


class FakeLLM:
    name = "fake"
    model = "fake-model"

    def __init__(self, load=None, check=None):
        self._load = load
        self._check = check
        self.closed = False

    async def load_model(self):
        if self._load:
            await self._load()

    async def check(self):
        if self._check:
            await self._check()

    async def close(self):
        self.closed = True


def claude_response(text="", stop_reason="end_turn", category=None):
    return SimpleNamespace(
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category=category) if category else None,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
    )
