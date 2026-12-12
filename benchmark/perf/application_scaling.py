"""Measure static scan and committed application diff of the same SDK tree (#1046).

Run with an absolute checkout launcher or an installed binary. All files are
generated locally. Only the selected Agents Shipgate engine and Git run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

SIZES = (30, 100, 300)
BUDGET_SECONDS = 60
DENSE_LINES = 500
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "application_scaling"
MANIFEST = """version: "0.1"
project:
  name: application-scaling
agent:
  name: support
  declared_purpose: ["Handle locally generated test orders."]
environment:
  target: local
tool_sources:
  - id: sdk
    type: openai_agents_sdk
    path: agents_app
    mode: static
"""


def environment() -> dict[str, str]:
    # A caller's repository and index must never redirect a generated commit.
    clean = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    return {**clean, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=Benchmark", "-c", "user.email=bench@example.org",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
        cwd=root, capture_output=True, text=True, check=True,
        env=environment(),
    )
    return result.stdout.strip()


def sparse(package: Path, count: int) -> str:
    """A package, a chain of imported helpers, and one agent."""
    for index in range(count - 2):
        body = "def lookup(value: str) -> str:\n    return value\n"
        if index:
            body = f"from .helper{index - 1} import lookup as previous\n" + body.replace(
                "return value", "return previous(value)"
            )
        (package / f"helper{index}.py").write_text(body)
    return (FIXTURES / "sparse.py.in").read_text(encoding="utf-8")


def dense(package: Path, count: int) -> str:
    """500 lines, three SDK tools, one agent and four cross-imports per module.

    Each module imports helpers from the preceding four. Four tiny leaf modules
    start the chain without circular imports. Only the final agent changes.
    """
    template = (FIXTURES / "dense.py.in").read_text(encoding="utf-8")
    for i in range(4):
        (package / f"unit{i}.py").write_text(f"def normalize_{i}(value: str) -> str:\n    return value.strip()\n")
    for index in range(4, count + 4):
        last = index == count + 3
        agent = "support" if last else f"support_{index}"
        tools = ["get_order", "cancel_order", "list_orders"] if last else [
            f"{name}_{index}" for name in ("get_order", "cancel_order", "list_orders")
        ]
        neighbors = range(index - 4, index)
        fields = dict(
            imports="\n".join(f"from .unit{i} import normalize_{i}" for i in neighbors),
            index=index, tools=tools, neighbors=neighbors, agent=agent,
            bindings="TOOLS" if last else ", ".join(tools),
        )
        count_labels = DENSE_LINES - len(template.format(**fields, labels="").splitlines()) + 1
        labels = "\n".join(f'    "{i}": "order-{i}",' for i in range(count_labels))
        source = template.format(**fields, labels=labels)
        if last:
            return source
        (package / f"unit{index}.py").write_text(source)
    raise ValueError("dense fixture needs at least one agent")


def generate(root: Path, count: int, scenario: str = "sparse") -> tuple[str, str]:
    """Commit a one-line binding addition in a disposable repository."""
    if any(root.iterdir()):
        raise ValueError("fixture directory must be empty")
    git(root, "init", "-q", "-b", "main")
    package = root / "agents_app"
    package.mkdir()
    (root / "shipgate.yaml").write_text(MANIFEST)
    (package / "__init__.py").write_text("")
    source = {"sparse": sparse, "dense": dense}[scenario](package, count)
    pins = []
    initial = "get_order, list_orders" if scenario == "dense" else "get_order"
    for tools in (initial, f"{initial}, cancel_order"):
        (package / "app.py").write_text(source.replace("TOOLS", tools))
        git(root, "add", ".")
        git(root, "commit", "-qm", tools)
        pins.append(git(root, "rev-parse", "HEAD"))
    return pins[0], pins[1]


def measure(engine: Path, root: Path, count: int, scenario: str = "sparse", timeout: int = 300) -> dict:
    base, head = generate(root, count, scenario)
    results = {"scenario": scenario, "modules": count, "base": base, "head": head,
               "target_seconds": BUDGET_SECONDS, "timeout_seconds": timeout}
    for name, args in [
        ("scan", ["scan", "-c", "shipgate.yaml", "--format", "json"]),
        ("diff", ["diff", "--application", "--base", base, "--head", head, "--json"]),
    ]:
        started = time.monotonic()
        try:
            run = subprocess.run([str(engine), *args], cwd=root, text=True, capture_output=True,
                                 env=environment(), timeout=timeout)
        except subprocess.TimeoutExpired:
            results[name] = {"seconds": round(time.monotonic() - started, 3), "status": "timeout",
                             "within_budget": False, "output_sha256": None}
            continue
        elapsed = time.monotonic() - started
        if run.returncode != 0:
            raise RuntimeError(run.stderr[-1500:])
        output = (root / "agents-shipgate-reports" / "report.json").read_text() if name == "scan" else run.stdout
        payload = json.loads(output)
        if name == "diff" and not any(
            (row["agent"], row["tool"], row["change"]) == ("support", "cancel_order", "added")
            for row in payload["rows"]
        ):
            raise ValueError("comparison missed the changed binding")
        if name == "scan":
            # Check actual static observations. A benchmark does not assert the
            # deployed roots required to promote these into a release inventory.
            tools = {tool["name"] for tool in payload["tool_catalog"]}
            if "cancel_order" not in tools or (scenario == "dense" and len(tools) != 3 * count):
                raise ValueError("scan missed an expected tool")
        results[name] = {"seconds": round(elapsed, 3), "status": "ok", "within_budget": elapsed <= BUDGET_SECONDS,
                         "output_sha256": hashlib.sha256(output.encode()).hexdigest()}
        if name == "scan":
            results[name].update(catalog_tools=len(payload["tool_catalog"]), inventory_tools=len(payload["tool_inventory"]))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--scenario", choices=["sparse", "dense"], default="sparse")
    parser.add_argument("--sizes", nargs="+", type=int, choices=SIZES)
    parser.add_argument("--timeout", type=int, default=300, help="Per-command timeout in seconds (60–900)")
    args = parser.parse_args()
    if not BUDGET_SECONDS <= args.timeout <= 900:
        parser.error("timeout must be 60–900 seconds")
    passed = True
    for count in args.sizes or ((30,) if args.scenario == "dense" else SIZES):
        with tempfile.TemporaryDirectory() as folder:
            row = measure(args.engine.resolve(), Path(folder), count, args.scenario, args.timeout)
            print(json.dumps(row), flush=True)
            passed &= all(row[key]["within_budget"] for key in ("scan", "diff"))
            if args.scenario == "dense" and not passed:
                break
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
