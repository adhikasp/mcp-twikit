import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSON_BLOCK_PATTERN = re.compile(r"```json\n(.*?)```", re.DOTALL)


class ReadmeConfigTests(unittest.TestCase):
    def test_json_examples_are_valid_mcp_configs(self):
        blocks = JSON_BLOCK_PATTERN.findall((ROOT / "README.md").read_text())

        self.assertTrue(blocks)
        for block in blocks:
            with self.subTest(block=block):
                config = json.loads(block)
                self.assertIn("mcpServers", config)
                self.assertIn("mcp-twikit", config["mcpServers"])


if __name__ == "__main__":
    unittest.main()
