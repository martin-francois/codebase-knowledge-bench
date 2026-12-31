from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_benchmark  # noqa: E402


class NoModelToolSmokeSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = json.loads(
            (ROOT / "schemas/no-model-tool-smoke.schema.json").read_text(encoding="utf-8")
        )
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def _emit_receipt(self, tmpdir: str) -> dict[str, object]:
        root = Path(tmpdir)
        repo = root / "repo"
        run_dir = root / "run"
        codex_home = root / "codex_home"
        repo.mkdir()
        run_dir.mkdir()
        codex_home.mkdir()
        (codex_home / "config.toml").write_text(
            f'[projects."{repo.resolve()}"]\ntrust_level = "trusted"\n',
            encoding="utf-8",
        )
        (run_dir / "tool-smoke.jsonl").write_text('{"ok": true}\n', encoding="utf-8")
        (root / "command-network-guard-proof.json").write_text(
            json.dumps({"passed": True}),
            encoding="utf-8",
        )
        tool = mock.Mock()
        tool.name = "baseline-none"
        tool.run_id = "run-001"
        tool.repo = repo
        tool.run_dir = run_dir
        tool.tool_smoke_passed = True
        tool.tool_smoke_invoked = True
        tool.tool_smoke_issue_relevance_passed = True
        tool.tool_smoke_state_restored = True
        with (
            mock.patch.object(run_benchmark, "COMPARISON_ROOT", root),
            mock.patch.object(run_benchmark, "child_codex_home", return_value=codex_home),
            mock.patch.object(run_benchmark, "exact_project_trust", return_value=True),
        ):
            return run_benchmark.write_no_model_smoke_receipt(
                tool,
                event_count=1,
                model_turn_count=0,
                app_server_journal_present=False,
            )

    def test_emitted_receipt_matches_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            receipt = self._emit_receipt(tmpdir)
        self.validator.validate(receipt)

    def test_rejects_missing_or_invalid_network_guard_fields_and_extra_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = self._emit_receipt(tmpdir)

        for field in ("command_network_guard_proof_sha256", "command_network_guard_passed"):
            broken = dict(base)
            broken.pop(field)
            with self.assertRaises(ValidationError):
                self.validator.validate(broken)

        bad_flag = dict(base, command_network_guard_passed=False)
        with self.assertRaises(ValidationError):
            self.validator.validate(bad_flag)

        bad_hash = dict(base, command_network_guard_proof_sha256="not-a-sha256")
        with self.assertRaises(ValidationError):
            self.validator.validate(bad_hash)

        extra = dict(base, unexpected_extra=True)
        with self.assertRaises(ValidationError):
            self.validator.validate(extra)


if __name__ == "__main__":
    unittest.main()
