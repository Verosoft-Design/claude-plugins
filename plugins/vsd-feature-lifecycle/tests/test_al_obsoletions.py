import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RELEASE_SKILL = Path(__file__).resolve().parents[1] / "skills" / "lifecycle-release"
SCRIPT = RELEASE_SKILL / "al_obsoletions.py"


def load_module():
    spec = importlib.util.spec_from_file_location("al_obsoletions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["al_obsoletions"] = module
    spec.loader.exec_module(module)
    return module


def git(cwd, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd, check=True, capture_output=True,
    )


TABLE_BEFORE = """table 50100 "TAG Thing"
{
    fields
    {
        field(1; "No."; Code[20]) { }
        field(2; "Start Date"; Date) { }
        field(3; "Old Flag"; Boolean) { }
        field(4; "Legacy Text"; Text[50])
        {
            ObsoleteState = Pending;
            ObsoleteReason = 'Not used';
        }
        field(5; "Gone Field"; Integer) { }
        field(6; "Lookup"; Integer)
        {
            TableRelation = Field."No." WHERE(TableNo = const(18), ObsoleteState = filter(<> Removed));
        }
#if not CLEAN2
        field(7; "Clean Field"; Integer)
        {
            ObsoleteState = Pending;
            ObsoleteReason = 'Use "No."';
        }
#endif
        field(8; "Start Datetime"; DateTime) { }
    }

    procedure Bar()
    begin
    end;

    procedure Foo(a: Integer; b: Text)
    begin
    end;

    local procedure Helper()
    begin
    end;
}
"""

TABLE_AFTER = """table 50100 "TAG Thing"
{
    fields
    {
        field(1; "No."; Code[20]) { }
        field(2; "Start Date"; Date)
        {
            // ObsoleteState = Removed; in a comment doesn't count
            ObsoleteState = Pending;
            ObsoleteReason = 'Replaced by "Start Datetime".';
            ObsoleteTag = '1.1';
        }
        field(3; "Old Flag"; Boolean)
        {
            ObsoleteState = Pending;
            ObsoleteReason = 'Not used; it does nothing.';
        }
        field(4; "Legacy Text"; Text[50])
        {
            ObsoleteState = Removed;
            ObsoleteReason = 'Not used';
        }
        field(6; "Lookup"; Integer)
        {
            TableRelation = Field."No." WHERE(TableNo = const(18), ObsoleteState = filter(<> Removed));
        }
#if not CLEAN2
        field(7; "Clean Field"; Integer)
        {
            ObsoleteState = Pending;
            ObsoleteReason = 'Use "No."';
        }
#endif
        field(8; "Start Datetime"; DateTime) { }
    }

    [Obsolete('Use Baz instead', '1.1')]
    procedure Bar()
    begin
    end;

    procedure Baz()
    begin
    end;
}
"""

PAGE_AFTER = """page 50101 "TAG Thing Card"
{
    ObsoleteState = Pending;
    ObsoleteReason = 'Moved to "TAG Thing List".';

    layout
    {
        area(Content)
        {
            field("No."; Rec."No.") { }
        }
    }
}
"""


class AlObsoletionsTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.repo = Path(tempfile.mkdtemp()) / "tag-bc"
        app = self.repo / "App"
        app.mkdir(parents=True)
        git(self.repo, "init", "-q")
        self.write("App/app.json", json.dumps({"version": "1.0.0.0", "preprocessorSymbols": ["CLEAN1"]}))
        self.write("App/Table 50100 - TAG Thing.al", TABLE_BEFORE)
        self.write("Test/Codeunit 50200 - TAG Thing Test.al", "codeunit 50200 \"TAG Thing Test\"\n{\n    Subtype = Test;\n}\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "1.0")
        git(self.repo, "tag", "1.0.0.0")
        git(self.repo, "tag", "0.9.0.0")
        self.write("App/app.json", json.dumps({"version": "1.1.0.0", "preprocessorSymbols": ["CLEAN1", "CLEAN2"]}))
        self.write("App/Table 50100 - TAG Thing.al", TABLE_AFTER)
        self.write("App/Page 50101 - TAG Thing Card.al", PAGE_AFTER)
        (self.repo / "Test/Codeunit 50200 - TAG Thing Test.al").unlink()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "1.1")

    def write(self, path, text):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def run_script(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True
        )

    def sections(self, output):
        obsolete, _, removed = output.partition("### Removed since")
        return obsolete, removed

    def test_since_defaults_to_the_newest_lower_tag(self):
        result = self.run_script("--version", "1.1.0.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("### Obsolete since 1.0.0.0", result.stdout)
        self.assertIn("### Removed since 1.0.0.0", result.stdout)

    def test_pending_members_with_their_replacement(self):
        obsolete, _ = self.sections(self.run_script("--version", "1.1.0.0").stdout)
        self.assertIn(
            'Table 50100 "TAG Thing", field 2 "Start Date". Replaced by: "Start Datetime". '
            'Reason: Replaced by "Start Datetime". Tag 1.1.',
            obsolete,
        )
        self.assertIn('procedure Bar(). Replaced by: Baz.', obsolete)

    def test_pending_without_a_replacement_is_flagged(self):
        obsolete, _ = self.sections(self.run_script("--version", "1.1.0.0").stdout)
        line = next(l for l in obsolete.splitlines() if '"Old Flag"' in l)
        self.assertIn("**No replacement found.** ⚠", line)

    def test_an_obsolete_object_stands_for_its_members(self):
        obsolete, _ = self.sections(self.run_script("--version", "1.1.0.0").stdout)
        self.assertIn('- Page 50101 "TAG Thing Card". Replaced by: "TAG Thing List".', obsolete)
        self.assertNotIn('Page 50101 "TAG Thing Card", field', obsolete)

    def test_removed_and_deleted_members(self):
        _, removed = self.sections(self.run_script("--version", "1.1.0.0").stdout)
        self.assertIn('field 4 "Legacy Text": Removed (was Pending). Reason: Not used.', removed)
        self.assertIn('field 5 "Gone Field": deleted.', removed)
        self.assertIn('procedure Foo(a: Integer; b: Text): deleted.', removed)
        self.assertIn('field 7 "Clean Field": deleted (was Pending).', removed)

    def test_unchanged_comments_filters_local_procedures_and_tests_are_left_out(self):
        output = self.run_script("--version", "1.1.0.0").stdout
        self.assertNotIn('"Start Date": Removed', output)
        self.assertNotIn('"No."; Code', output)
        self.assertNotIn('"Lookup"', output)
        self.assertNotIn("Helper", output)
        self.assertNotIn("TAG Thing Test", output)
        self.assertNotIn("procedure Baz", output)

    def test_nothing_changed_prints_nothing(self):
        result = self.run_script("--version", "1.1.0.0", "--since", "HEAD")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("Nothing was made obsolete or removed", result.stderr)

    def test_root_layout_before_the_test_app_split(self):
        old = Path(tempfile.mkdtemp()) / "old"
        old.mkdir()
        git(old, "init", "-q")
        (old / "app.json").write_text(json.dumps({"preprocessorSymbols": []}))
        (old / "Table 50100 - TAG Thing.al").write_text(TABLE_BEFORE)
        (old / "Tests").mkdir()
        (old / "Tests" / "Codeunit 50200.al").write_text("codeunit 50200 \"T\"\n{\n    procedure X()\n    begin\n    end;\n}\n")
        git(old, "add", ".")
        git(old, "commit", "-qm", "old")
        found = self.mod.scan(str(old), "HEAD")
        self.assertIn(("table", "50100", "field", "7"), found)
        self.assertFalse(any(k[0] == "codeunit" for k in found))

    def test_version_must_look_like_a_tag_without_since(self):
        result = self.run_script("--version", "next")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pass --since", result.stderr)

    def test_documented_command_runs_from_repo_root(self):
        text = (RELEASE_SKILL / "SKILL.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```bash\n(.*?)```", text, flags=re.S)
        lines = [l.strip() for b in blocks for l in b.splitlines() if "al_obsoletions.py" in l]
        self.assertEqual(len(lines), 1)
        notes = self.repo.parent / "notes.md"
        line = (
            lines[0].replace("<skill folder>", str(RELEASE_SKILL))
            .replace("<version>", "1.1.0.0")
            .replace("/tmp/release-notes-tag-1.1.0.0.md", str(notes))
            .replace("python3 ", f"{sys.executable} ", 1)
        )
        self.assertNotIn("<", line)
        result = subprocess.run(["bash", "-c", line], cwd=self.repo, capture_output=True, text=True,
                                env={"PATH": os.environ["PATH"]})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("### Obsolete since 1.0.0.0", notes.read_text())


if __name__ == "__main__":
    unittest.main()
