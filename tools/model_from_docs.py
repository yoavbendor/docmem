#!/usr/bin/env python3
"""One command from a folder of documents to a checked rsysdsl model.

    tools/model_from_docs.py --docs ~/specs/pump_line --product "the P-series pumps" \\
        --work ~/work/pumps --provider anthropic --model claude-haiku-5-5

Steps (each skipped when its output already exists, so a rerun continues):
  1. KB: `docmem scan <docs> --reader all` (markdown, HTML, reST, PDF, CSV, ...) and `docmem index` into
     <work>/kb, then a scope over every document (`docmem scope save <name> --uri-prefix <docs>`).
  2. Model: the modeling loop (tools/modeling_agent_loop.py) into <work>/model with logs in <work>/logs.
  3. Report: emit the .sysml, then `rsysdsl check` and `rsysdsl lint` (markdown) into <work>/report.

Extra arguments after `--` go to the modeling loop unchanged (e.g. `-- --max-steps 60 --exclude-note "..."`).
The rsysdsl checkout is --rsysdsl-repo, else $RSYSDSL_REPO, else a sibling `rsysdsl` folder.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def run(cmd, **kw):
    print("+ " + " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docs", type=Path, required=True, help="folder of source documents")
    ap.add_argument("--product", required=True, help='the product (line), e.g. "the P-series pumps"')
    ap.add_argument("--work", type=Path, required=True, help="work folder (kb/, model/, logs/, report/)")
    ap.add_argument("--name", default=None, help="snake_case crate and scope name (default: from --product)")
    ap.add_argument("--provider", choices=("openai", "anthropic"), default="anthropic")
    ap.add_argument("--model", required=True)
    ap.add_argument("--api-base", default=None)
    ap.add_argument("--rsysdsl-repo", type=Path, default=None)
    ap.add_argument("--reader", action="append", default=None,
                    help="docmem readers for non-markdown files (default: all; `none` for markdown only)")
    a = ap.parse_args(argv)

    docmem = Path(sys.executable).parent / "docmem"
    docmem_cmd = [docmem] if docmem.exists() else [sys.executable, "-m", "docmem"]
    rsys = a.rsysdsl_repo or Path(os.environ.get("RSYSDSL_REPO") or REPO.parent / "rsysdsl")
    name = a.name or (re.sub(r"[^a-z0-9]+", "_", re.sub(r"^the\s+", "", a.product.lower())).strip("_") or "model")
    kb, model, logs, report = (a.work / d for d in ("kb", "model", "logs", "report"))
    a.work.mkdir(parents=True, exist_ok=True)

    # 1. knowledge base and scope
    if not kb.exists():
        readers = a.reader or ["all"]
        scan = docmem_cmd + ["scan", a.docs] + ([] if readers == ["none"] else
                                                [x for r in readers for x in ("--reader", r)])
        jsonl = a.work / "scan.jsonl"
        with jsonl.open("w") as out:
            run(scan, stdout=out)
        with jsonl.open() as inp:
            run(docmem_cmd + ["index", "--db", kb, "--hierarchy", "--no-enrich"], stdin=inp)
        run(docmem_cmd + ["scope", "--db", kb, "save", name, "--uri-prefix", a.docs.resolve().as_uri()],
            stdout=subprocess.DEVNULL)

    # 2. modeling loop
    if not (logs / "agent_trace.jsonl").exists():
        loop = [sys.executable, REPO / "tools" / "modeling_agent_loop.py", "--provider", a.provider, "--model", a.model,
                "--kb", kb, "--scope", name, "--crate-dir", model, "--crate-name", name, "--rsysdsl-repo", rsys,
                "--log-dir", logs, "--product", a.product, "--max-steps", "40"]
        if a.api_base:
            loop += ["--api-base", a.api_base]
        run(loop + extra)

    # 3. report
    report.mkdir(exist_ok=True)
    sysml = report / f"{name}.sysml"
    bin_name = "emit-" + name.replace("_", "-")
    run(["cargo", "run", "-q", "--manifest-path", model / "Cargo.toml", "--bin", bin_name, "--", "-o", sysml,
         "--omit-std"])
    rbin = rsys / "target" / "release" / "rsysdsl"
    rcmd = [rbin] if rbin.exists() else ["cargo", "run", "-q", "--manifest-path", rsys / "Cargo.toml", "--bin",
                                         "rsysdsl", "--"]
    for cmd, out in ((["check", model, "--format", "markdown"], "check.md"),
                     (["lint", "--files", sysml, "--format", "markdown"], "lint.md"),
                     (["tbd", "--files", sysml, "--format", "markdown"], "tbd.md")):
        with (report / out).open("w") as fh:
            subprocess.run([str(c) for c in rcmd + cmd], stdout=fh, stderr=subprocess.STDOUT)
    print(f"\nModel: {model}\nSysML: {sysml}\nReports: {report}/check.md, lint.md, tbd.md")


if __name__ == "__main__":
    main()
