import unittest

import helpers  # noqa: F401  (puts src/lib on sys.path)
from tem import compact


class CheckDetectionTests(unittest.TestCase):
    def test_real_test_commands(self):
        for cmd in ["python -m unittest discover -s tests", "cd src && python -m pytest -q 2>&1 | tail -5",
                    "npm test", "FOO=1 pytest tests/test_x.py", "timeout 60 cargo test", "npx tsc --noEmit"]:
            self.assertTrue(compact.check_segment(cmd), cmd)

    def test_segment_is_reported_not_the_whole_command(self):
        seg = compact.check_segment('cd "C:/repo" && python -m unittest discover -s tests 2>&1 | tail -12')
        self.assertEqual(seg, "python -m unittest discover -s tests 2>&1")

    def test_false_positives_ignored(self):
        for cmd in ["cat > notes.txt <<'EOF'\npython -m unittest\nEOF", "python - <<'EOF'\nimport pytest\nEOF",
                    "grep -rn pytest src/", "sed -i 's/jest/vitest/' package.json", "echo run tsc later",
                    "git commit -m 'fix eslint config'"]:
            self.assertIsNone(compact.check_segment(cmd), cmd)


class PathTests(unittest.TestCase):
    def test_inside_and_outside_project(self):
        self.assertEqual(compact._rel("C:\\repo\\src\\a.py", "C:/repo"), "src/a.py")
        self.assertEqual(compact._rel("C:/Users/x/.claude/memory/m.md", "C:/repo"), "(outside project) …/memory/m.md")


if __name__ == "__main__":
    unittest.main()
