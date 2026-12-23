"""Regression tests for packaging paths documented by the project."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PackagingPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        spec = importlib.util.spec_from_file_location("app_build_exe", ROOT / "packaging" / "build_exe.py")
        cls.build_exe = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(cls.build_exe)

    def test_output_directory_matches_docs_and_gitignore(self) -> None:
        output_dir = Path(self.build_exe.OUTPUT_DIR)
        self.assertEqual(output_dir, ROOT / "3DPrintTaximeterAPP")
        self.assertEqual(Path(self.build_exe.OUTPUT_EXE).parent, output_dir)
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/3DPrintTaximeterAPP/", gitignore)


if __name__ == "__main__":
    unittest.main()
