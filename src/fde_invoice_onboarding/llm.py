"""The only file that talks to a language model.

There are two choices: a free model on this computer (Ollama), or Claude, which
costs money. Both take and return the same kind of data, so nothing else in the
project needs to know which one is used. Every answer is saved and reused.
"""

import fcntl
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import anthropic

from .sources import ROOT

LOCAL_MODEL = "qwen3.5:9b"
LOCAL_ADDRESS = "http://127.0.0.1:11434/api/chat"
LOCAL_CONTEXT = 8_192  # tokens the local model can hold; more needs more memory
PAID_MODEL = "claude-opus-5-6"
PRICES = {  # US dollars per million tokens: input, output. Checked 25 December 2026.
    "claude-opus-5-6": (4.00, 20.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
FOLDER = ROOT / "data/ai"


class AiProblem(RuntimeError):
    """No usable AI answer. The tool continues without AI and asks a person."""


class AiUnavailable(AiProblem):
    """AI is off, out of budget or unreachable, so further calls would fail too."""


class LanguageModel:
    """Shared part: saved answers and checks. Without a subclass, AI is switched off."""

    def __init__(self, model: str = "none", folder: Path = FOLDER):
        self.model, self.answers = model, folder / "answers"
        self.answers.mkdir(parents=True, exist_ok=True)
        self.seconds = 0.0  # time spent by the local model, also counted for saved answers

    def call(self, request: dict) -> dict:
        raise AiUnavailable("AI is switched off.")

    def send(self, max_tokens: int = 16000, **request) -> dict:
        request = {"model": self.model, "max_tokens": max_tokens, **request}
        text = json.dumps(request, sort_keys=True, ensure_ascii=False)
        saved = self.answers / f"{hashlib.sha256(text.encode()).hexdigest()}.json"
        if saved.exists():
            answer = json.loads(saved.read_text(encoding="utf-8"))
            self.seconds += answer.get("seconds", 0)
            return answer
        answer = self.call(request)
        self.seconds += answer.get("seconds", 0)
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
            result = json.loads(texts[-1])
        except (IndexError, ValueError) as error:
            raise AiProblem("The AI answer was not readable.") from error
        if not fits(result, schema):
            raise AiProblem("The AI answer did not have the agreed shape.")
        return result


class LocalModel(LanguageModel):
    """A free model run by Ollama on this computer. Nothing is sent to the internet."""

    def __init__(self, model: str = LOCAL_MODEL, folder: Path = FOLDER, think: bool = False):
        super().__init__(model, folder)
        self.think = think

    def send(self, max_tokens: int = 6000, **request) -> dict:
        # The settings are part of the request, so changing one never reuses an old answer.
        options = {
            "temperature": 0,  # always pick the most likely word, so repeated runs agree
            "presence_penalty": 0,  # lists repeat the same words, which is fine here
            "seed": 1,
            "num_ctx": LOCAL_CONTEXT,
            "num_predict": max_tokens,
        }
        return super().send(max_tokens, think=self.think, options=options, **request)

    def call(self, request: dict) -> dict:
        body = {
            "model": self.model,
            "messages": self.messages(request),
            "stream": False,
            "think": self.think,
            "options": request["options"],
        }
        if shape := request.get("output_config", {}).get("format"):
            body["format"] = shape["schema"]
        if tools := request.get("tools"):
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["input_schema"],
                    },
                }
                for t in tools
            ]
        started = time.monotonic()
        reply = self.post(body)
        return self.answer(reply, time.monotonic() - started)

    def post(self, body: dict) -> dict:
        request = urllib.request.Request(
            LOCAL_ADDRESS, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            detail = error.read()[:200].decode(errors="replace")
            raise AiUnavailable(f"The local model returned an error: {detail}") from error
        except OSError as error:
            raise AiUnavailable("The local model is not running. Start `ollama serve`.") from error

    @staticmethod
    def messages(request: dict) -> list[dict]:
        """Rewrite the conversation in the form Ollama expects."""
        result, tool_names = [{"role": "system", "content": request["system"]}], {}
        for message in request["messages"]:
            if isinstance(message["content"], str):
                result.append(message)
                continue
            text, calls = "", []
            for block in message["content"]:
                if block["type"] == "text":
                    text += block["text"]
                elif block["type"] == "tool_use":
                    tool_names[block["id"]] = block["name"]
                    calls.append({"function": {"name": block["name"], "arguments": block["input"]}})
                elif block["type"] == "tool_result":
                    name = tool_names[block["tool_use_id"]]
                    content = (
                        f"Error: {block['content']}" if block["is_error"] else block["content"]
                    )
                    result.append({"role": "tool", "tool_name": name, "content": content})
            if message["role"] == "assistant":
                result.append({"role": "assistant", "content": text, "tool_calls": calls})
        return result

    @staticmethod
    def answer(reply: dict, seconds: float) -> dict:
        message = reply["message"]
        content = [{"type": "text", "text": message.get("content", "")}]
        for number, call in enumerate(message.get("tool_calls") or []):
            function = call["function"]
            block = {"type": "tool_use", "id": f"call_{number}", "name": function["name"]}
            content.append(block | {"input": function["arguments"]})
        reason = "tool_use" if len(content) > 1 else "end_turn"
        if reply.get("done_reason") == "length":
            reason = "max_tokens"
        used = {
            "input_tokens": reply.get("prompt_eval_count", 0),
            "output_tokens": reply.get("eval_count", 0),
        }
        if sum(used.values()) >= LOCAL_CONTEXT:
            reason = "max_tokens"  # the start of the conversation may have been forgotten
        return {
            "stop_reason": reason, "content": content, "usage": used, "seconds": round(seconds, 2)
        }  # fmt: skip


class PaidModel(LanguageModel):
    """Claude. A call is refused if its highest possible cost could pass the limit."""

    def __init__(self, client, model=PAID_MODEL, limit_usd=0.0, folder: Path = FOLDER):
        super().__init__(model, folder)
        self.client, self.limit, self.ledger = client, limit_usd, folder / "spent.json"

    @property
    def spent(self) -> float:
        return json.loads(self.ledger.read_text())["usd"] if self.ledger.exists() else 0.0

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        price_in, price_out = PRICES[self.model]
        return (tokens_in * price_in + tokens_out * price_out) / 1_000_000

    def book(self, amount: float) -> None:
        """Add to the ledger. The lock lets only one thread or program do this at a time."""
        with open(self.ledger.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            total = self.spent + amount
            if amount > 0 and not total <= self.limit:  # written so that "nan" also stops here
                raise AiUnavailable(f"This call could pass the ${self.limit:.2f} spending limit.")
            self.ledger.write_text(json.dumps({"usd": total}))

    def call(self, request: dict) -> dict:
        size = len(json.dumps(request, ensure_ascii=False).encode())
        # One token per byte is far more than real text uses, so this is a true upper limit.
        # It is booked before the call and corrected afterwards, so parallel calls cannot overspend.
        highest = self.cost(size, request["max_tokens"])
        self.book(highest)
        try:
            answer = self.client.messages.create(**request).to_dict()
        except anthropic.APIConnectionError as error:  # it may still be billed, so stay booked
            raise AiUnavailable("Could not reach the AI service.") from error
        except anthropic.APIStatusError as error:
            self.book(-highest)
            raise AiUnavailable(f"The AI service returned error {error.status_code}.") from error
        except (anthropic.AnthropicError, TypeError) as error:
            self.book(-highest)
            raise AiUnavailable("Could not reach the AI service. Check the sign-in.") from error
        used = answer["usage"]
        self.book(self.cost(used["input_tokens"], used["output_tokens"]) - highest)
        return answer


def from_environment() -> LanguageModel:
    choice = os.environ.get("AI", "off")
    if choice == "local":
        return LocalModel(
            os.environ.get("LLM_MODEL", LOCAL_MODEL), think=os.environ.get("THINK") == "yes"
        )
    if choice == "paid":
        limit = float(os.environ.get("AI_LIMIT_USD", "0"))
        client = anthropic.Anthropic(max_retries=0)  # a hidden repeat could be billed twice
        return PaidModel(client, os.environ.get("LLM_MODEL", PAID_MODEL), limit)
    return LanguageModel()


def fits(value, schema: dict) -> bool:
    """Check an answer against the small part of JSON schema that this project uses."""
    if "enum" in schema and value not in schema["enum"]:
        return False
    if schema["type"] == "object":
        parts = schema["properties"]
        return (
            isinstance(value, dict)
            and set(value) == set(parts)
            and all(fits(value[name], part) for name, part in parts.items())
        )
    if schema["type"] == "array":
        return isinstance(value, list) and all(fits(item, schema["items"]) for item in value)
    if schema["type"] == "boolean":
        return isinstance(value, bool)
    kind = {"string": str, "integer": int}[schema["type"]]
    return isinstance(value, kind) and not isinstance(value, bool)


def shape(properties: dict) -> dict:
    """A JSON schema object in which every property is required and no other is allowed."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
