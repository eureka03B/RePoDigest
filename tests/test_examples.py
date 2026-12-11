import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from pipeline.config import load_schema, validate_files

ROOT = Path(__file__).resolve().parents[1]


class ExampleValidationTests(unittest.TestCase):
    def test_runtime_config_examples_validate(self) -> None:
        errors = validate_files(
            ROOT / "config.example.yaml",
            ROOT / "categories.example.yaml",
        )
        self.assertEqual(errors, [])

    def test_projects_example_validates(self) -> None:
        document = json.loads(
            (ROOT / "data" / "projects.example.json").read_text(encoding="utf-8")
        )
        validator = Draft202012Validator(load_schema("projects.schema.json"))
        self.assertEqual(list(validator.iter_errors(document)), [])

    def test_ai_output_schema_accepts_translated_payload(self) -> None:
        validator = Draft202012Validator(load_schema("ai-output.schema.json"))
        document = {
            "category": "ai-agents",
            "score": 0.82,
            "summary_original": "A compact agent runtime with tool calling.",
            "translated": True,
            "summary_zh": "一个支持工具调用的轻量 Agent 运行时。",
            "reason": "Fits the agent category and is actively maintained.",
        }
        self.assertEqual(list(validator.iter_errors(document)), [])

    def test_ai_output_schema_rejects_missing_translation(self) -> None:
        validator = Draft202012Validator(load_schema("ai-output.schema.json"))
        document = {
            "category": "ai-agents",
            "score": 0.82,
            "summary_original": "A compact agent runtime with tool calling.",
            "translated": True,
            "summary_zh": None,
        }
        self.assertNotEqual(list(validator.iter_errors(document)), [])


if __name__ == "__main__":
    unittest.main()
