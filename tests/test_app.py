import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app import app
from copilot_service import CopilotResponseError, CopilotService, CopilotUnavailableError


class PromptApiTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database = app.config["DATABASE"]
        app.config["DATABASE"] = str(Path(self.temp_dir.name) / "prompts.sqlite3")
        self.client = app.test_client()

    def tearDown(self):
        app.config["DATABASE"] = self.original_database
        self.temp_dir.cleanup()

    def test_homepage_renders_prompt_workspace(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Prompt Desk", response.data)

    def test_sample_prompts_are_served_as_json(self):
        with self.client.get("/static/sample_prompts.json") as response:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json), 12)
            self.assertTrue(all(sample["content"] for sample in response.json))

    def test_generate_requires_a_non_empty_message(self):
        response = self.client.post("/api/generate", json={"message": " "})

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
                "/api/generate",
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

        with self.assertLogs("app", level="ERROR"):
            with patch("app.get_copilot_service", return_value=service):
                response = self.client.post(
                    "/api/generate", json={"message": "Create a prompt."}
                )

        self.assertEqual(response.status_code, 503)
        self.assertIn("Copilot is unavailable", response.json["error"])

    def test_prompts_can_be_saved_listed_and_deleted(self):
        prompt = {
            "title": "Weekly update",
            "description": "A concise update.",
            "content": "Write the update from these notes.",
            "category": "Writing",
            "tags": ["weekly", "product"],
        }

        created = self.client.post("/api/prompts", json=prompt)

        self.assertEqual(created.status_code, 201)
        saved = created.json["prompt"]
        self.assertEqual(saved["title"], prompt["title"])
        self.assertEqual(saved["tags"], prompt["tags"])
        self.assertIn("created_at", saved)

        listed = self.client.get("/api/prompts")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json["prompts"], [saved])

        deleted = self.client.delete(f"/api/prompts/{saved['id']}")
        self.assertEqual(deleted.status_code, 204)
        missing = self.client.delete(f"/api/prompts/{saved['id']}")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(self.client.get("/api/prompts").json["prompts"], [])

    def test_save_rejects_empty_prompt_content(self):
        response = self.client.post(
            "/api/prompts",
            json={
                "title": "Empty",
                "description": "",
                "content": " ",
                "category": "Writing",
                "tags": [],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("cannot be empty", response.json["error"])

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
