import unittest
from unittest.mock import Mock, patch

from app import app
from copilot_service import CopilotResponseError, CopilotService, CopilotUnavailableError


class PromptApiTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_homepage_renders_prompt_workspace(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Prompt Desk", response.data)

    def test_sample_prompts_are_served_as_json(self):
        with self.client.get("/static/sample_prompts.json") as response:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json), 6)
            self.assertTrue(all(sample["content"] for sample in response.json))

    def test_generate_requires_a_non_empty_message(self):
        response = self.client.post("/api/prompts", json={"message": " "})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["error"], "Enter an idea or request.")

    def test_generate_returns_copilot_result_and_conversation_context(self):
        expected = {
            "status": "ready",
            "message": "Here is a prompt.",
            "questions": [],
            "prompts": [
                {
                    "title": "Weekly update",
                    "description": "Draft an update.",
                    "content": "Write a concise weekly update.",
                    "category": "Writing",
                    "tags": ["update"],
                }
            ],
        }
        service = Mock()
        service.generate.return_value = expected

        with patch("app.get_copilot_service", return_value=service):
            response = self.client.post(
                "/api/prompts",
                json={
                    "message": "Make it shorter.",
                    "history": [{"role": "user", "content": "Create a weekly update."}],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, expected)
        service.generate.assert_called_once_with(
            "Conversation so far:\n\nUser: Create a weekly update.\n\nUser: Make it shorter."
        )

    def test_generate_reports_provider_unavailability(self):
        service = Mock()
        service.generate.side_effect = CopilotUnavailableError("runtime unavailable")

        with patch("app.get_copilot_service", return_value=service):
            response = self.client.post("/api/prompts", json={"message": "Create a prompt."})

        self.assertEqual(response.status_code, 503)
        self.assertIn("Copilot is unavailable", response.json["error"])

    def test_response_parser_rejects_non_json(self):
        with self.assertRaises(CopilotResponseError):
            CopilotService._parse_response("not json")

    def test_response_parser_accepts_prompt_json(self):
        response = (
            '{"status":"ready","message":"Here is a prompt.","questions":[],'
            '"prompts":[{"title":"Title","description":"Summary","content":"Prompt",'
            '"category":"Writing","tags":["drafting"]}]}'
        )

        parsed = CopilotService._parse_response(response)

        self.assertEqual(parsed["status"], "ready")
        self.assertEqual(parsed["prompts"][0]["content"], "Prompt")


if __name__ == "__main__":
    unittest.main()
