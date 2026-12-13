from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.agent import AgentEngine
from app.config import AppSettings
from app.providers import GeminiProvider, OpenAICompatibleProvider, ProviderTurn, ToolCallRequest


class FakeToolProvider:
    """Deterministic multi-step LLM provider for testing tool loops and memory."""

    def __init__(self) -> None:
        self.calls: list[list[dict]] = []
        self._step = 0

    def build_messages(self, history, user_prompt):
        msgs = list(history)
        msgs.append({"role": "user", "text": user_prompt})
        return msgs

    def generate(self, messages, *, system_prompt, tools):
        self.calls.append(list(messages))
        self._step += 1
        if self._step == 1:
            return ProviderTurn(
                text="",
                tool_calls=[
                    ToolCallRequest(
                        id="call_calc",
                        name="calculate",
                        arguments={"expression": "12 * 12"},
                    )
                ],
                raw_message={"role": "assistant", "tool_call": "calculate"},
            )
        if self._step == 2:
            return ProviderTurn(
                text="12 ning kvadrati 144 ga teng.",
                tool_calls=[],
                raw_message={"role": "assistant", "text": "12 ning kvadrati 144 ga teng."},
            )
        return ProviderTurn(
            text="Oldingi suhbat esda saqlangan.",
            tool_calls=[],
            raw_message={"role": "assistant", "text": "Oldingi suhbat esda saqlangan."},
        )

    def build_tool_result_message(self, results):
        return [{"role": "tool", "results": results}]


class LoopingProvider(FakeToolProvider):
    def generate(self, messages, *, system_prompt, tools):
        return ProviderTurn(
            text="",
            tool_calls=[ToolCallRequest(id="c1", name="calculate", arguments={"expression": "1+1"})],
            raw_message={"role": "assistant"},
        )


class AgentEngineTestCase(unittest.TestCase):
    def test_multi_step_tool_loop_and_session_memory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(sandbox_dir=Path(tmp), data_dir=Path(tmp))
            provider = FakeToolProvider()
            events: list[dict] = []
            engine = AgentEngine(settings, provider=provider)

            first = engine.run_turn("12 * 12 nechchi?", on_event=events.append)
            self.assertEqual(first["reply"], "12 ning kvadrati 144 ga teng.")
            self.assertEqual(len(first["tool_steps"]), 1)
            self.assertEqual(first["tool_steps"][0]["name"], "calculate")
            self.assertEqual(first["tool_steps"][0]["output"]["result"], 144)

            event_types = [e["type"] for e in events]
            self.assertEqual(event_types, ["session", "thinking", "tool_start", "tool_result", "thinking", "done"])

            second = engine.run_turn("Yana nima deding?", session_id=first["session_id"])
            self.assertEqual(second["reply"], "Oldingi suhbat esda saqlangan.")
            self.assertEqual(len(provider.calls[-1]), 3)  # user1, assistant1, user2

    def test_max_tool_steps_stops_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(sandbox_dir=Path(tmp), data_dir=Path(tmp), max_tool_steps=2)
            engine = AgentEngine(settings, provider=LoopingProvider())
            res = engine.run_turn("loop test")
            self.assertEqual(len(res["tool_steps"]), 2)
            self.assertIn("Maksimal qadamlar", res["reply"])

    def test_gemini_provider_preserves_thought_signature_and_filters_thoughts(self) -> None:
        provider = GeminiProvider(api_key="test-key", model="gemini-3-flash-preview")
        raw_model_content = {
            "role": "model",
            "parts": [
                {"text": "Internal reasoning", "thought": True},
                {
                    "functionCall": {"name": "calculate", "args": {"expression": "2+2"}},
                    "thoughtSignature": "SIG_XYZ_123",
                },
            ],
        }

        with patch("app.providers._http_post_json") as mock_post:
            mock_post.return_value = {"candidates": [{"content": raw_model_content}]}
            turn = provider.generate(
                [{"role": "user", "parts": [{"text": "2+2?"}]}],
                system_prompt="sys",
                tools=[],
            )

        self.assertEqual(turn.text, "")
        self.assertEqual(len(turn.tool_calls), 1)
        self.assertEqual(turn.tool_calls[0].name, "calculate")
        self.assertEqual(turn.raw_message["parts"][1]["thoughtSignature"], "SIG_XYZ_123")

    def test_openai_compatible_provider_allows_local_ollama_without_key(self) -> None:
        provider = OpenAICompatibleProvider(
            api_key="",
            model="llama3.1",
            base_url="http://localhost:11434/v1",
        )
        with patch("app.providers._http_post_json") as mock_post:
            mock_post.return_value = {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "calculate",
                                        "arguments": '{"expression": "5 + 5"}',
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
            turn = provider.generate(
                [{"role": "user", "content": "5 + 5?"}],
                system_prompt="sys",
                tools=[],
            )

        self.assertEqual(len(turn.tool_calls), 1)
        self.assertEqual(turn.tool_calls[0].arguments, {"expression": "5 + 5"})


if __name__ == "__main__":
    unittest.main()
