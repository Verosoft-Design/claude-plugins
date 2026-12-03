import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "lifecycle-release"
    / "release_notes.py"
)


def load_module():
    spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["release_notes"] = module
    spec.loader.exec_module(module)
    return module


def write_entry(directory, issue, product="tag", type_="fix", audience="users",
                body="Fixed the status caption.", filename=None, extra=""):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (filename or f"{issue}.md")
    path.write_text(
        f"---\nproduct: {product}\ntype: {type_}\nissue: {issue}\n"
        f"audience: {audience}\n{extra}---\n{body}\n",
        encoding="utf-8",
    )
    return path


HIGHLIGHT = (
    "You can now pick each agent's voice, and play a sample before you save.\n\n"
    "In [Agents](/ai/agents), open **Edit agent** and go to **Voice**. Pick a voice. "
    "Pick a pace. Play a sample.\n\n"
    "The voice belongs to the agent. It follows it everywhere. Anyone who can edit it can change it."
)


def run_script(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True
    )


class ValidateTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.dir = Path(tempfile.mkdtemp())

    def problems(self, **kwargs):
        return self.mod.validate_entry(write_entry(self.dir, **kwargs))

    def test_valid_entry_passes(self):
        self.assertEqual(self.problems(issue="TAG-12"), [])

    def test_filename_must_match_issue(self):
        problems = self.problems(issue="TAG-13", filename="TAG-12.md")
        self.assertEqual(len(problems), 1)
        self.assertIn("file name", problems[0])

    def test_rejects_lowercase_issue(self):
        problems = self.problems(issue="tag-12")
        self.assertTrue(any("issue" in p for p in problems), problems)

    def test_rejects_unknown_product(self):
        problems = self.problems(issue="TAG-12", product="hub")
        self.assertTrue(any("product" in p for p in problems), problems)

    def test_accepts_trax_and_verovia(self):
        self.assertEqual(self.problems(issue="VERO-12", product="trax"), [])
        self.assertEqual(self.problems(issue="VERO-13", product="verovia"), [])

    def test_accepts_a_comma_separated_product_list(self):
        self.assertEqual(self.problems(issue="VERO-12", product="mobi, trax, verovia"), [])

    def test_rejects_an_unknown_product_in_a_list(self):
        problems = self.problems(issue="VERO-12", product="trax, Hub")
        self.assertEqual(problems, ["product must be one of mobi, tag, trax, verovia, not Hub"])

    def test_rejects_an_empty_product_list(self):
        problems = self.problems(issue="VERO-12", product=" , ")
        self.assertIn("missing product", problems)

    def test_highlight_skips_the_line_limits(self):
        extra = "title: Choose how each agent sounds\nimage: VERO-12.webp\n"
        problems = self.problems(issue="VERO-12", product="trax, verovia", type_="feature",
                                 body=HIGHLIGHT, extra=extra)
        self.assertEqual(problems, [])

    def test_highlight_title_at_most_32_characters(self):
        extra = "title: " + "x" * 33 + "\n"
        problems = self.problems(issue="VERO-12", product="trax", body=HIGHLIGHT, extra=extra)
        self.assertEqual(problems, ["title is longer than 32 characters"])

    def test_rejects_more_than_three_sentences(self):
        problems = self.problems(issue="TAG-12", body="One. Two. Three. Four.")
        self.assertTrue(any("sentences" in p for p in problems), problems)

    def test_rejects_empty_body(self):
        problems = self.problems(issue="TAG-12", body="")
        self.assertTrue(any("empty" in p for p in problems), problems)

    def test_leaves_mobi_fields_to_mobi(self):
        extra = ("title: Crews on work orders\nimage-mobi: TAG-12.webp\n"
                 "image-mobi-dark: TAG-12-dark.webp\ntext-mobi: Only true in Mobi.\n")
        self.assertEqual(self.problems(issue="TAG-12", product="mobi", type_="feature",
                                       body=HIGHLIGHT, extra=extra), [])

    def test_validate_skips_entries_mobi_already_released(self):
        for folder in ("mobi", "trax-verovia"):
            released = self.dir / "docs" / "release-notes" / folder / "14.1.1130"
            old = write_entry(released, "TAG-7", type_="improvement")
            result = run_script("validate", str(old))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertIn("skipped", result.stderr)

    def test_validate_still_checks_a_tag_version_folder(self):
        released = self.dir / "docs" / "release-notes" / "13.6"
        old = write_entry(released, "TAG-7", type_="improvement")
        self.assertEqual(run_script("validate", str(old)).returncode, 1)

    def test_validate_cli_exit_codes(self):
        good = write_entry(self.dir, "TAG-1")
        bad = write_entry(self.dir, "TAG-2", product="hub")
        self.assertEqual(run_script("validate", str(good)).returncode, 0)
        result = run_script("validate", str(good), str(bad))
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"{bad}: ", result.stdout)


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.dir = Path(tempfile.mkdtemp())

    def entry(self, issue, **kwargs):
        return self.mod.parse_entry(write_entry(self.dir, issue, **kwargs))

    def test_render_groups_and_orders(self):
        entries = [
            self.entry("TAG-10", type_="fix", body="Ten fixed."),
            self.entry("TAG-2", type_="fix", body="Two fixed."),
            self.entry("TAG-5", type_="feature", body="Five added."),
            self.entry("TAG-7", type_="change", audience="consultants", body="Seven changed."),
        ]
        self.assertEqual(
            self.mod.render(entries, "13.6"),
            "## 13.6\n\n"
            "### New\n\n- Five added.\n\n"
            "### Fixed\n\n- Two fixed.\n- Ten fixed.\n\n"
            "### For consultants\n\n- Seven changed.\n",
        )

    def test_render_gives_a_highlights_first_paragraph(self):
        entry = self.entry("VERO-9", product="mobi, trax", type_="feature", body=HIGHLIGHT,
                           extra="title: Choose how each agent sounds\n")
        self.assertEqual(
            self.mod.render([entry], "1.0"),
            "## 1.0\n\n### New\n\n"
            "- You can now pick each agent's voice, and play a sample before you save.\n",
        )

    def test_render_prefixes_admins(self):
        entries = [self.entry("TAG-3", audience="admins", body="Admins can reset it.")]
        self.assertIn("- **For admins:** Admins can reset it.", self.mod.render(entries, "1.0"))


class GatherTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.unreleased = self.root / "unreleased"

    def test_gather_filters_product(self):
        write_entry(self.unreleased, "TAG-1", product="tag", body="Tag body.")
        write_entry(self.unreleased, "TAG-2", product="mobi", body="Mobi body.")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag", "--version", "13.6")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Tag body.", result.stdout)
        self.assertNotIn("Mobi body.", result.stdout)

    def test_gather_apply_moves_files(self):
        write_entry(self.unreleased, "TAG-2")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag",
                            "--version", "13.6", "--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.root / "13.6" / "TAG-2.md").exists())
        self.assertFalse((self.unreleased / "TAG-2.md").exists())

    def test_gather_invalid_entry_moves_nothing(self):
        write_entry(self.unreleased, "TAG-1")
        write_entry(self.unreleased, "TAG-2", body="")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag",
                            "--version", "13.6", "--apply")
        self.assertEqual(result.returncode, 1)
        self.assertTrue((self.unreleased / "TAG-1.md").exists())
        self.assertTrue((self.unreleased / "TAG-2.md").exists())
        self.assertFalse((self.root / "13.6").exists())

    def test_gather_blocks_on_an_entry_with_an_unknown_product(self):
        write_entry(self.unreleased, "TAG-1", product="tag")
        write_entry(self.unreleased, "TAG-2", product="Tag")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag",
                            "--version", "1.0", "--apply")
        self.assertEqual(result.returncode, 1)
        self.assertIn("TAG-2.md", result.stderr)
        self.assertIn("product", result.stderr)
        self.assertTrue((self.unreleased / "TAG-1.md").exists())

    def test_gather_for_another_product_still_blocks_on_an_unknown_product(self):
        write_entry(self.unreleased, "TAG-2", product="Mobi")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag", "--version", "1.0")
        self.assertEqual(result.returncode, 1)
        self.assertIn("TAG-2.md", result.stderr)

    def test_gather_takes_entries_that_also_name_tag(self):
        write_entry(self.unreleased, "TAG-1", product="tag, mobi", body="Shared body.")
        write_entry(self.unreleased, "TAG-2", product="mobi", body="Mobi body.")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag",
                            "--version", "1.0", "--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Shared body.", result.stdout)
        self.assertNotIn("Mobi body.", result.stdout)
        self.assertTrue((self.root / "1.0" / "TAG-1.md").exists())
        self.assertTrue((self.unreleased / "TAG-2.md").exists())

    def test_gather_is_not_blocked_by_a_mobi_or_trax_entry(self):
        write_entry(self.unreleased, "TAG-1", product="tag", body="Tag body.")
        write_entry(self.unreleased, "TAG-2", product="mobi", body="One. Two. Three. Four.")
        write_entry(self.unreleased, "VERO-3", product="trax", body="One. Two. Three. Four.")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag", "--version", "1.0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Tag body.", result.stdout)

    def test_gather_refuses_trax_and_verovia(self):
        result = run_script("gather", "--dir", str(self.root), "--product", "trax", "--version", "1.0")
        self.assertEqual(result.returncode, 2)
        self.assertIn("bun run release:trax-verovia", result.stderr)

    def test_gather_points_mobi_to_its_release_step(self):
        write_entry(self.unreleased, "TAG-1", product="mobi")
        result = run_script("gather", "--dir", str(self.root), "--product", "mobi",
                            "--version", "14.1.1299", "--apply")
        self.assertEqual(result.returncode, 2)
        self.assertIn("bun run release:mobi", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertTrue((self.unreleased / "TAG-1.md").exists())
        self.assertFalse((self.root / "14.1.1299").exists())

    def test_gather_never_reads_what_mobi_released(self):
        write_entry(self.unreleased, "TAG-1", product="tag", body="Tag body.")
        old = write_entry(self.root / "mobi" / "14.1.1130", "TAG-2", product="tag", type_="improvement")
        trax = write_entry(self.root / "trax-verovia" / "1.49.0", "VERO-3", product="tag", body="")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag",
                            "--version", "1.0", "--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("TAG-2", result.stdout + result.stderr)
        self.assertTrue(old.exists())
        self.assertTrue(trax.exists())
        self.assertEqual(sorted(p.name for p in (self.root / "1.0").iterdir()), ["TAG-1.md"])

    def test_gather_refuses_a_version_that_names_another_folder(self):
        write_entry(self.unreleased, "TAG-1", product="tag")
        for version in ("mobi", "trax-verovia", "unreleased", "../1.0", "1.0/x"):
            result = run_script("gather", "--dir", str(self.root), "--product", "tag",
                                "--version", version, "--apply")
            self.assertEqual(result.returncode, 2, version)
            self.assertTrue((self.unreleased / "TAG-1.md").exists(), version)

    def test_gather_ignores_the_folder_readme(self):
        self.unreleased.mkdir(parents=True)
        (self.unreleased / "README.md").write_text("# How to write an entry\n")
        write_entry(self.unreleased, "TAG-3", product="tag", body="Tag fix.")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag",
                            "--version", "1.0", "--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.unreleased / "README.md").exists())
        self.assertTrue((self.root / "1.0" / "TAG-3.md").exists())

    def test_gather_problems_go_to_stderr(self):
        write_entry(self.unreleased, "TAG-4", body="")
        result = run_script("gather", "--dir", str(self.root), "--product", "tag", "--version", "1.0")
        self.assertEqual(result.returncode, 1)
        self.assertIn("TAG-4.md", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_gather_no_entries(self):
        result = run_script("gather", "--dir", str(self.root), "--product", "tag", "--version", "1.0")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "No unreleased entries for tag.")


if __name__ == "__main__":
    unittest.main()
