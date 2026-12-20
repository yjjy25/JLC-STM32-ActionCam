import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from camcheck import reproduce
from camcheck.pins import read_io

ROOT = Path(__file__).resolve().parents[1]


def valid_plan():
    rows = read_io(ROOT / "design/io.csv")
    return {
        "pins": {row["net"]: row["gpio"] for row in rows},
        "j2": ["BAT", "GND"],
        "r7": "DNP",
        "cutoff_v": 3.3,
        "power": {"nominal": "PASS", "low": "HOLD", "burst": "HOLD"},
    }


class ReproduceTests(unittest.TestCase):
    def setUp(self):
        self.plan = valid_plan()
        self.text = json.dumps(self.plan)

    def test_common_response_envelopes(self):
        bare = reproduce.parse_answer(self.text)
        self.assertEqual(bare, self.plan)
        self.assertEqual(reproduce.parse_answer(f"```json\n{self.text}\n```"), self.plan)
        envelopes = [
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": self.text},
                    }
                ]
            },
            {
                "output": [
                    {"type": "reasoning", "summary": []},
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": self.text}],
                    },
                ],
                "status": "completed",
            },
            {
                "content": [{"type": "text", "text": self.text}],
                "role": "assistant",
                "stop_reason": "end_turn",
            },
            {
                "message": {"role": "assistant", "content": self.text},
                "done": True,
                "done_reason": "stop",
            },
            {
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"role": "model", "parts": [{"text": self.text}]},
                    }
                ]
            },
        ]
        for envelope in envelopes:
            with self.subTest(envelope=next(iter(envelope))):
                self.assertEqual(reproduce.parse_answer(json.dumps(envelope)), self.plan)

    def test_rejects_incomplete_or_ambiguous_answers(self):
        cases = [
            '{"pins": {"PCLK": "PA6", "PCLK": "PA7"}}',
            '{"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}',
            '{"choices": [{"message": {"content": "{}"}}, {"message": {"content": "{}"}}]}',
            '{"output_text": "{}", "output": []}',
            "```json\n{}\n```\n```json\n{}\n```",
            '{"cutoff_v": NaN}',
        ]
        for text in cases:
            with self.subTest(text=text), self.assertRaises((ValueError, TypeError)):
                    reproduce.parse_answer(text)

    def test_semantic_errors_are_hold(self):
        for field, value in (("j2", ["GND", "BAT"]), ("r7", "FIT"), ("cutoff_v", 3.4)):
            plan = json.loads(self.text)
            plan[field] = value
            result, _, _ = reproduce.check(plan)
            self.assertEqual(result["state"], "HOLD")
            self.assertTrue(result["issues"])

        plan = json.loads(self.text)
        plan["pins"]["D0"] = plan["pins"]["D1"]
        result, _, _ = reproduce.check(plan)
        self.assertEqual(result["state"], "HOLD")

    def test_reproduce_is_atomic_and_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "verified"
            result = reproduce.reproduce(self.text, target)
            self.assertEqual(result["state"], "PASS")
            self.assertTrue((target / "io.csv").is_file())
            with self.assertRaises(FileExistsError):
                reproduce.reproduce(self.text, target)

    def test_cli_and_stdin(self):
        proc = subprocess.run(
            [sys.executable, "-m", "camcheck", "reproduce", "--answer", "-"],
            input=(self.text + "\n").encode(),
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode())
        self.assertEqual(json.loads(proc.stdout)["state"], "PASS")

    def test_no_code_execution_path(self):
        with self.assertRaises((ValueError, TypeError)):
            reproduce.check(reproduce.parse_answer('{"__import__": "os", "pins": []}'))


if __name__ == "__main__":
    unittest.main()
