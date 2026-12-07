"""Run under the separately installed trusted engine's Python, in isolated mode.

This helper reads the real current-control and receipt graph. No request accepts
caller-supplied reports. The service owns its interpreter, this helper and checkout.
"""

import hashlib
import importlib.metadata
import json
import sys
from pathlib import Path


def engine_id():
    import agents_shipgate
    root = Path(agents_shipgate.__file__).resolve().parent
    h = hashlib.sha256()
    h.update(sys.version.encode())
    h.update(hashlib.sha256(Path(sys.executable).resolve().read_bytes()).digest())
    dependencies = sorted((d.metadata["Name"], d.version) for d in importlib.metadata.distributions())
    h.update(json.dumps(dependencies, separators=(",", ":")).encode())
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            h.update(path.relative_to(root).as_posix().encode() + b"\0")
            h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def snapshot(root):
    from agents_shipgate.cli.current_workspace import live_workspace
    from agents_shipgate.core.current_control import read_current_control
    from agents_shipgate.core.verification_identity import load_validated_receipt_artifacts

    reports = root / "agents-shipgate-reports"
    current = read_current_control(reports, live=lambda: live_workspace(root, reports),
                                   capture=("report", "verifier", "verification_plan"))
    receipt, _ = load_validated_receipt_artifacts(
        receipt_path=reports / "verification-receipt.json", root=reports)
    plan = json.loads(current.artifacts["verification_plan"])
    return {"report": json.loads(current.artifacts["report"]),
            "verifier": json.loads(current.artifacts["verifier"]),
            "identity": {"subject": plan["subject"], "inputs": plan["inputs"],
                         "engine": plan["engine"]},
            "receipt": receipt.model_dump(mode="json")}


if __name__ == "__main__":
    if sys.argv[1:] == ["identity"]:
        print(engine_id())
    else:
        print(json.dumps(snapshot(Path(sys.argv[1]).resolve())))
