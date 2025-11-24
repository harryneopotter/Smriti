import unittest
import tempfile
import os
from pathlib import Path

from smriti_analyze import discover_files, _ext_set, _default_excludes, build_summary, collect_file_stats, auto_init_integrations, render_template, rotate_memory_log, compute_diff, load_config, merge_cfg_args, write_metrics_entry, write_diff_json, compute_semantics

class TestSmritiAnalyze(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "src").mkdir()
        (self.root / "src" / "a.ts").write_text("line1\nline2\n", encoding="utf-8")
        (self.root / "src" / "b.js").write_text("console.log('x')\n", encoding="utf-8")
        (self.root / "src" / "c.txt").write_text("x\n", encoding="utf-8")
        (self.root / "src" / "node_modules").mkdir()
        (self.root / "src" / "node_modules" / "nm.js").write_text("nm\n", encoding="utf-8")
        (self.root / "src" / "dist").mkdir()
        (self.root / "src" / "dist" / "d.ts").write_text("d\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_discover_files_respects_ext_and_excludes(self):
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root / "src", include_ext, exclude_dirs)
        rels = {str(Path(f).relative_to(self.root / "src")) for f in files}
        self.assertIn("a.ts", rels)
        self.assertIn("b.js", rels)
        self.assertNotIn("c.txt", rels)
        self.assertNotIn("node_modules/nm.js", rels)
        self.assertNotIn("dist/d.ts", rels)

    def test_build_summary_includes_counts(self):
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root / "src", include_ext, exclude_dirs)
        items, _, _ = collect_file_stats(files)
        summary, payload = build_summary(self.root / "src", items, 0.001)
        self.assertIn("# Project Summary", summary)
        self.assertIn("a.ts", summary)
        self.assertIn("b.js", summary)
        self.assertGreaterEqual(payload["total_lines"], 3)

    def test_auto_init_cursor_rules(self):
        (self.root / ".cursor" / "rules").mkdir(parents=True)
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root, include_ext, exclude_dirs)
        items, _, _ = collect_file_stats(files)
        _, payload = build_summary(self.root, items, 0.001)
        changed = auto_init_integrations(self.root, payload, dry_run=False)
        self.assertTrue(any(p.endswith("smriti-context.mdc") for p in changed))

    def test_auto_init_windsurf_rules(self):
        (self.root / ".windsurf" / "rules").mkdir(parents=True)
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root, include_ext, exclude_dirs)
        items, _, _ = collect_file_stats(files)
        _, payload = build_summary(self.root, items, 0.001)
        changed = auto_init_integrations(self.root, payload, dry_run=False)
        self.assertTrue(any(p.endswith("smriti-context.md") for p in changed))

    def test_default_fallback_copilot(self):
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root, include_ext, exclude_dirs)
        items, _, _ = collect_file_stats(files)
        _, payload = build_summary(self.root, items, 0.001)
        changed = auto_init_integrations(self.root, payload, dry_run=False)
        self.assertTrue(any(p.endswith(".github\\copilot-instructions.md") or p.endswith(".github/copotilot-instructions.md") for p in changed))

    def test_append_agents_md(self):
        (self.root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root, include_ext, exclude_dirs)
        items, _, _ = collect_file_stats(files)
        _, payload = build_summary(self.root, items, 0.001)
        changed = auto_init_integrations(self.root, payload, dry_run=False)
        p = self.root / "AGENTS.md"
        txt = p.read_text(encoding="utf-8")
        self.assertIn("SMRITI_CONTEXT_MARKER", txt)
        self.assertTrue(any(x.endswith("AGENTS.md") for x in changed))

    def test_templates_override(self):
        td = self.root / "tpls"
        td.mkdir()
        (self.root / ".cursor" / "rules").mkdir(parents=True)
        (td / "cursor.mdc.tpl").write_text("---\ndescription: Tpl\nalwaysApply: true\n---\n{{SMRITI_SUMMARY_PATH}} {{TOTAL_FILES}} {{TOTAL_LINES}} {{GENERATED_AT}} {{SMRITI_CONTEXT_MARKER}}", encoding="utf-8")
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root, include_ext, exclude_dirs)
        items, _, _ = collect_file_stats(files)
        _, payload = build_summary(self.root, items, 0.001)
        changed = auto_init_integrations(self.root, payload, dry_run=False, templates_dir=str(td))
        p = self.root / ".cursor" / "rules" / "smriti-context.mdc"
        txt = p.read_text(encoding="utf-8")
        self.assertIn(".smriti/context.md", txt)
        self.assertIn("SMRITI_CONTEXT_MARKER", txt)

    def test_rotate_memory_log(self):
        ml = self.root / ".smriti"
        ml.mkdir(exist_ok=True)
        f = ml / "memory.log"
        f.write_text("\n\n[SMRITI_UPDATE - t1]\nx\n\n[SMRITI_UPDATE - t2]\ny\n\n[SMRITI_UPDATE - t3]\nz", encoding="utf-8")
        old = os.getcwd()
        try:
            os.chdir(self.root)
            rotate_memory_log(2)
        finally:
            os.chdir(old)
        t = f.read_text(encoding="utf-8")
        self.assertIn("t2", t)
        self.assertIn("t3", t)
        self.assertNotIn("t1", t)

    def test_compute_diff(self):
        prev = {"files": [{"path": "a.ts", "lines": 1, "bytes": 1}, {"path": "b.js", "lines": 2, "bytes": 2}]}
        curr = {"files": [{"path": "a.ts", "lines": 1, "bytes": 1}, {"path": "b.js", "lines": 3, "bytes": 3}, {"path": "c.py", "lines": 4, "bytes": 4}]}
        a, r, m = compute_diff(prev, curr)
        self.assertEqual(a, 1)
        self.assertEqual(r, 0)
        self.assertEqual(m, 1)

    def test_config_merge_precedence(self):
        cfgfile = self.root / "smriti.config.json"
        cfgfile.write_text('{"root": "src", "include_ext": ".py", "verbose": true}', encoding="utf-8")
        cfg = load_config(str(cfgfile))
        class A: pass
        args = A()
        args.root = None
        args.include_ext = ".ts,.js"
        args.exclude_dir = None
        args.json = False
        args.quiet = False
        args.force = False
        args.feedback = None
        args.auto_init = False
        args.dry_run = False
        args.tools = None
        args.templates = None
        args.max_memory_updates = 50
        args.verbose = False
        args.diff = False
        args.metrics = False
        merged = merge_cfg_args(cfg, args)
        self.assertEqual(merged["include_ext"], ".ts,.js")
        self.assertEqual(merged["root"], "src")
        self.assertTrue(merged["verbose"]) 

    def test_metrics_and_diff_files(self):
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(self.root, include_ext, exclude_dirs)
        items, _, _ = collect_file_stats(files)
        _, payload = build_summary(self.root, items, 0.001)
        prev = {"files": []}
        old = os.getcwd()
        try:
            os.chdir(self.root)
            write_diff_json(prev, payload)
            self.assertTrue((self.root / ".smriti" / "diff.json").exists())
            write_metrics_entry(self.root, payload, 0.001, True, (0,0,0), 0, [])
            self.assertTrue((self.root / ".smriti" / "metrics.jsonl").exists())
        finally:
            os.chdir(old)

    def test_python_semantics(self):
        pr = self.root / "src"
        (pr / "m.py").write_text("""\n\"\"\"Module doc\"\"\"\n\ndef f():\n    \"\"\"fdoc\"\"\"\n    return 1\n\nclass C:\n    \"\"\"cdoc\"\"\"\n    def m(self):\n        \"\"\"mdoc\"\"\"\n        return 2\n""", encoding="utf-8")
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(pr, include_ext, exclude_dirs)
        sem = compute_semantics(pr, files)
        py = sem.get("python", [])
        self.assertTrue(any(x["path"].endswith("m.py") for x in py))
        m = [x for x in py if x["path"].endswith("m.py")][0]
        self.assertEqual(len(m["functions"]), 1)
        self.assertEqual(len(m["classes"]), 1)

    def test_typescript_semantics(self):
        pr = self.root / "src"
        (pr / "t.ts").write_text("""\n/** Doc for export */\nexport function foo(){}\nexport class Bar{}\nexport const baz = 1\nexport { qux, quux }\n""", encoding="utf-8")
        include_ext = _ext_set(".ts,.tsx,.js,.jsx,.py")
        exclude_dirs = _default_excludes()
        files = discover_files(pr, include_ext, exclude_dirs)
        sem = compute_semantics(pr, files)
        ts = sem.get("typescript", [])
        self.assertTrue(any(x["path"].endswith("t.ts") for x in ts))
        m = [x for x in ts if x["path"].endswith("t.ts")][0]
        names = [e["name"] for e in m["exports"]]
        print("TS names:", names)
        self.assertIn("foo", names)
        self.assertIn("Bar", names)
        self.assertIn("baz", names)
        self.assertIn("qux", names)

if __name__ == "__main__":
    unittest.main()