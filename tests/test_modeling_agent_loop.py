"""Unit tests for the modeling loop's v3 helpers (no LLM, no cargo)."""
import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "modeling_agent_loop", Path(__file__).resolve().parents[1] / "tools" / "modeling_agent_loop.py")
loop = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(loop)


SEEN = {"German submarine U-96 (1940) › Design", "Submarine snorkel › Operational limitations"}
READ = "The boat had a displacement of 769 t when at the surface and 871 t while submerged."


def test_grounding_accepts_exact_path_and_quote():
    code = '/// Source: German submarine U-96 (1940) › Design (line 9): "displacement of 769 t when at the surface"'
    assert loop._grounding_issues(code, SEEN, READ) == []


def test_grounding_flags_path_without_parenthesised_title_and_suggests_it():
    code = '/// Source: German submarine U-96 › Design (line 9): "displacement of 769 t"'
    issues = loop._grounding_issues(code, SEEN, READ)
    assert len(issues) == 1
    assert "German submarine U-96 (1940) › Design" in issues[0]


def test_grounding_flags_paraphrased_quote():
    code = '/// Source: German submarine U-96 (1940) › Design (line 9): "the boat displaced 769 tonnes surfaced"'
    issues = loop._grounding_issues(code, SEEN, READ)
    assert any("Quote not found" in i for i in issues)


def test_grounding_reads_rationale_paths_without_quotes():
    code = '#[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): limited to six knots")]'
    assert loop._grounding_issues(code, SEEN, READ) == []


def test_reference_topics(tmp_path):
    ref = tmp_path / ".agents" / "skills" / "rsysdsl-modeling" / "references"
    ref.mkdir(parents=True)
    (ref / "REFERENCE.md").write_text("# T\n\n## skeleton\n\nfirst\n\n## multiplicity\n\nuse mult\n", encoding="utf-8")
    assert loop._rsysdsl_reference(tmp_path, "Multiplicity") == "## multiplicity\n\nuse mult"
    assert loop._rsysdsl_reference(tmp_path, "skeleton") == "## skeleton\n\nfirst"
    assert "Topics: skeleton, multiplicity" in loop._rsysdsl_reference(tmp_path, "nope")


def test_v3_tools_and_prompt():
    names = [t["name"] for t in loop.TOOLS_ANTHROPIC_V3]
    assert names == ["run_docmem", "rsysdsl_reference", "write_files", "edit_file", "finish"]
    prompt = loop._build_system_prompt(Path("/kb"), "s", "goal", "", 3, None)
    assert "Skeleton phase" in prompt and "write_and_test_model" not in prompt
    assert "write_and_test_model" in loop._build_system_prompt(Path("/kb"), "s", "goal", "", 2, None)
