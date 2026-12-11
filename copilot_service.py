import atexit
import asyncio
import json
import os
import threading
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
from pathlib import Path

from copilot import CopilotClient, RuntimeConnection
from copilot.session_events import AssistantMessageData


class CopilotUnavailableError(RuntimeError):
    pass


class CopilotTimeoutError(RuntimeError):
    pass


class CopilotResponseError(RuntimeError):
    pass


class CopilotService:
    def __init__(self):
        self._system_prompt = (
            Path(__file__).parent / "prompts" / "master_prompt.txt"
        ).read_text(encoding="utf-8")
        self._loop = asyncio.new_event_loop()
        self._loop_ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run_loop, name="copilot-sdk-loop", daemon=True
        )
        self._thread.start()
        self._loop_ready.wait()

        try:
            runtime_directory = Path(
                os.environ.get(
                    "COPILOT_RUNTIME_DIR",
                    Path.home() / ".cache" / "dashboard1" / "copilot",
                )
            ).expanduser()
            runtime_environment = os.environ.copy()
            runtime_path = runtime_environment.get("COPILOT_CLI_PATH")
            if runtime_path and not Path(runtime_path).with_name("runtime.node").is_file():
                runtime_environment.pop("COPILOT_CLI_PATH")
            self._client = CopilotClient(
                mode="empty",
                runtime=RuntimeConnection.for_spawned_stdio(
                    base_directory=str(runtime_directory),
                    env=runtime_environment,
                ),
            )
            self._submit(self._client.start()).result(timeout=120)
        except Exception as exc:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=5)
            raise CopilotUnavailableError("Unable to start the Copilot runtime.") from exc

        atexit.register(self.close)

    def _run_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop_ready.set()
        self._loop.run_forever()
        self._loop.close()

    def _submit(self, coroutine) -> Future:
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop)

    def generate(self, message):
        future = self._submit(self._generate(message))
        try:
            response_text = future.result(timeout=100)
        except FutureTimeoutError as exc:
            future.cancel()
            raise CopilotTimeoutError("Copilot request timed out.") from exc
        except CopilotResponseError:
            raise
        except Exception as exc:
            raise CopilotUnavailableError("Copilot request failed.") from exc

        return self._parse_response(response_text)

    async def _generate(self, message):
        session = await self._client.create_session(
            model="auto",
            system_message={"mode": "append", "content": self._system_prompt},
            tools={"available_tools": []},
        )
        try:
            response = await session.send_and_wait(message, timeout=90)
            if response is None or not isinstance(response.data, AssistantMessageData):
                raise CopilotResponseError("Copilot returned no assistant message.")
            return response.data.content
        finally:
            await session.disconnect()

    @staticmethod
    def _parse_response(response_text):
        try:
            result = json.loads(response_text)
        except (json.JSONDecodeError, TypeError) as exc:
            raise CopilotResponseError("Copilot response was not valid JSON.") from exc

        if not isinstance(result, dict) or set(result) != {
            "status",
            "message",
            "questions",
            "prompts",
        }:
            raise CopilotResponseError("Copilot response did not match the expected shape.")
        if not isinstance(result["message"], str) or not isinstance(
            result["questions"], list
        ):
            raise CopilotResponseError("Copilot response fields had invalid types.")
        if not isinstance(result["prompts"], list):
            raise CopilotResponseError("Copilot response fields had invalid types.")

        if result["status"] == "needs_input":
            if (
                not result["questions"]
                or len(result["questions"]) > 3
                or not all(isinstance(question, str) for question in result["questions"])
                or result["prompts"]
            ):
                raise CopilotResponseError("Copilot clarification response was invalid.")
        elif result["status"] == "ready":
            if result["questions"] or not result["prompts"] or len(result["prompts"]) > 5:
                raise CopilotResponseError("Copilot prompt response was invalid.")
            for prompt in result["prompts"]:
                if (
                    not isinstance(prompt, dict)
                    or set(prompt) != {"title", "description", "content", "category", "tags"}
                    or not all(
                        isinstance(prompt[field], str)
                        for field in ("title", "description", "content", "category")
                    )
                    or not isinstance(prompt["tags"], list)
                    or not all(isinstance(tag, str) for tag in prompt["tags"])
                ):
                    raise CopilotResponseError("Copilot prompt data was invalid.")
        else:
            raise CopilotResponseError("Copilot returned an unknown response status.")

        return result

    def close(self):
        if not self._thread.is_alive():
            return
        try:
            self._submit(self._client.stop()).result(timeout=10)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=10)
