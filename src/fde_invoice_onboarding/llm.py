"""The only file that talks to the language model.

Paid calls are off unless PAID_AI=yes. Every answer is saved, so repeating a
request is free. A call is refused if its highest possible cost could pass the limit.
"""

import hashlib
import json
import os
from pathlib import Path

import anthropic

from .sources import ROOT

PRICES = {  # US dollars per million tokens: input, output. Checked 25 December 2026.
    "claude-opus-5-6": (4.00, 20.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
DEFAULT_MODEL = "claude-opus-5-6"
FOLDER = ROOT / "data/ai"


class AiProblem(RuntimeError):
    """No usable AI answer. The tool continues without AI and asks a person."""


class AiUnavailable(AiProblem):
    """AI is off, out of budget or unreachable, so further calls would fail too."""


class LanguageModel:
    def __init__(self, client=None, model=DEFAULT_MODEL, limit_usd=0.0, folder: Path = FOLDER):
        self.client, self.model, self.limit = client, model, limit_usd
        self.answers, self.ledger = folder / "answers", folder / "spent.json"
        self.answers.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_environment(cls) -> "LanguageModel":
        paid = os.environ.get("PAID_AI") == "yes"
        return cls(
            client=anthropic.Anthropic() if paid else None,
            model=os.environ.get("LLM_MODEL", DEFAULT_MODEL),
            limit_usd=float(os.environ.get("AI_LIMIT_USD", "0")),
        )

    @property
    def spent(self) -> float:
        return json.loads(self.ledger.read_text())["usd"] if self.ledger.exists() else 0.0

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        price_in, price_out = PRICES[self.model]
        return (tokens_in * price_in + tokens_out * price_out) / 1_000_000

    def send(self, max_tokens: int = 16000, **request) -> dict:
        request = {"model": self.model, "max_tokens": max_tokens, **request}
        text = json.dumps(request, sort_keys=True, ensure_ascii=False)
        saved = self.answers / f"{hashlib.sha256(text.encode()).hexdigest()}.json"
        if saved.exists():
            return json.loads(saved.read_text(encoding="utf-8"))
        if self.client is None:
            raise AiUnavailable("AI is switched off and this answer was not saved.")
        # One token per byte is far more than real text uses, so this is a true upper limit.
        if self.spent + self.cost(len(text.encode()), max_tokens) > self.limit:
            raise AiUnavailable(f"This call could pass the ${self.limit:.2f} spending limit.")
        try:
            answer = self.client.messages.create(**request).to_dict()
        except anthropic.APIStatusError as error:
            raise AiUnavailable(f"The AI service returned error {error.status_code}.") from error
        except (anthropic.AnthropicError, TypeError) as error:
            raise AiUnavailable(
                "The AI service could not be reached. Check the sign-in."
            ) from error
        used = answer["usage"]
        total = self.spent + self.cost(used["input_tokens"], used["output_tokens"])
        self.ledger.write_text(json.dumps({"usd": total}))
        # A refused or cut-off answer is not saved, so it can be tried again.
        if answer["stop_reason"] in ("end_turn", "tool_use"):
            saved.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        return answer

    def ask(self, system: str, question: str, schema: dict, effort: str = "medium") -> dict:
        """Ask for an answer in a fixed shape. Code must still check the content."""
        answer = self.send(
            system=system,
            messages=[{"role": "user", "content": question}],
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        )
        # A refusal goes to a person, not to a second model, so results stay about one model.
        if answer["stop_reason"] != "end_turn":
            raise AiProblem(f"The AI gave no usable answer ({answer['stop_reason']}).")
        texts = [block["text"] for block in answer["content"] if block["type"] == "text"]
        try:
            return json.loads(texts[-1])
        except (IndexError, ValueError) as error:
            raise AiProblem("The AI answer was not readable.") from error


def shape(properties: dict) -> dict:
    """A JSON schema object in which every property is required and no other is allowed."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
