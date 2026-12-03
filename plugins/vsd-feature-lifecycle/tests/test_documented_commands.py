"""The commands the step files tell people and agents to run must work as written,
from the repo root, once <skill folder> is replaced by the skill's folder."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills" / "feature-lifecycle"
RELEASE_SKILL = SKILL.parent / "lifecycle-release"


def command_lines(step_file: str, needle: str, base: Path = SKILL / "steps") -> list[str]:
    text = (base / step_file).read_text(encoding="utf-8")
    blocks = re.findall(r"```bash\n(.*?)```", text, flags=re.S)
    return [line.strip() for block in blocks for line in block.splitlines() if needle in line]


def git(cwd, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd, check=True, capture_output=True,
    )


class DocumentedCommandsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        (self.repo / "README.md").write_text("start\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-qm", "start")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        entry = self.repo / "docs" / "release-notes" / "unreleased" / "TAG-1.md"
        entry.parent.mkdir(parents=True)
        entry.write_text("---\nproduct: mobi\ntype: fix\nissue: TAG-1\naudience: users\n---\nFixed the export.\n")
        tag_entry = entry.parent / "TAG-2.md"
        tag_entry.write_text("---\nproduct: tag\ntype: fix\nissue: TAG-2\naudience: users\n---\nFixed the status caption.\n")
        git(self.repo, "add", "docs")
        git(self.repo, "commit", "-qm", "entry")
        self.pr_body = self.tmp / "pr-body.md"
        self.pr_body.write_text("## What\nA fix.\n")

    def run_documented(self, line: str, skill: Path = SKILL):
        line = (
            line.replace("<skill folder>", str(skill))
            .replace("<version>", "13.6")
            .replace("/tmp/", f"{self.tmp}/")
            .replace("<PR description file>", str(self.pr_body))
            .replace("<ISSUE-ID>", "TAG-1")
        )
        self.assertNotIn("<", line, f"unfilled placeholder in: {line}")
        env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "VSD_CUSTOMER_NAMES": "Zeta Industries"}
        return subprocess.run(["bash", "-c", line], cwd=self.repo, env=env, capture_output=True, text=True)

    def test_prove_name_check_runs_from_repo_root(self):
        lines = command_lines("prove.md", "check_customer_names.py")
        self.assertEqual(len(lines), 1)
        result = self.run_documented(lines[0])
        self.assertNotIn("can't open file", result.stderr)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_docs_release_note_validate_runs_from_repo_root(self):
        lines = command_lines("docs.md", "release_notes.py")
        self.assertEqual(len(lines), 1)
        result = self.run_documented(lines[0])
        self.assertNotIn("can't open file", result.stderr)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_release_tag_gather_runs_from_repo_root(self):
        lines = command_lines("SKILL.md", "release_notes.py", base=RELEASE_SKILL)
        self.assertEqual(len(lines), 2)
        draft, apply = lines
        self.assertNotIn("--apply", draft)
        self.assertIn("--apply", apply)
        result = self.run_documented(draft, skill=RELEASE_SKILL)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        notes = (self.tmp / "release-notes-tag-13.6.md").read_text()
        self.assertIn("Fixed the status caption.", notes)
        self.assertNotIn("Fixed the export.", notes)
        result = self.run_documented(apply, skill=RELEASE_SKILL)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        released = self.repo / "docs" / "release-notes" / "13.6"
        self.assertEqual([p.name for p in released.iterdir()], ["TAG-2.md"])

    def test_release_skill_never_gathers_mobi_with_python(self):
        for line in command_lines("SKILL.md", "release_notes.py", base=RELEASE_SKILL):
            self.assertIn("--product tag", line)


if __name__ == "__main__":
    unittest.main()
