"""Integration test against an installed trusted engine, enabled explicitly by its path."""

import json
import os
import subprocess
from pathlib import Path

import pytest
from test_approval import policy

from shipgate_owner_approval.evidence import classify
from shipgate_owner_approval.models import Refused
from shipgate_owner_approval.verifier import Verifier


def test_real_engine_and_receipt_validation_on_clean_checkout(tmp_path):
    engine = os.environ.get("SHIPGATE_TEST_ENGINE")
    if not engine and os.environ.get("SHIPGATE_REQUIRE_ENGINE_TEST"):
        pytest.fail("SHIPGATE_REQUIRE_ENGINE_TEST is set and SHIPGATE_TEST_ENGINE is empty")
    if not engine:
        pytest.skip("set SHIPGATE_TEST_ENGINE to an independently installed engine's Python")
    contract = json.loads(subprocess.check_output(
        [engine, "-I", "-m", "agents_shipgate", "contract", "--json"], text=True))
    assert int(contract["contract_version"]) >= 42
    repository = Path(__file__).resolve().parents[3]
    def git(*args, cwd=repository):
        return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()
    # CI pins a range, so a later commit on main that this narrow route does not
    # support cannot turn the job red for every open pull request.
    tip = os.environ.get("SHIPGATE_TEST_HEAD", "origin/main")
    head, base, tree = (git("rev-parse", ref) for ref in (tip, tip + "~1", tip + "^{tree}"))
    data = tmp_path / "service"
    checkout = data / "checkouts" / (head + "-" + base)
    checkout.parent.mkdir(parents=True)
    git("clone", "--quiet", "--no-hardlinks", str(repository), str(checkout))
    git("remote", "set-url", "origin", "https://github.com/ThreeMoonsLab/agents-shipgate.git", cwd=checkout)
    helper = repository / "integrations/owner-approval/src/shipgate_owner_approval/engine_reader.py"
    identity = subprocess.check_output([engine, "-I", str(helper), "identity"], text=True).strip()
    p = policy().model_copy(update={"repository": "ThreeMoonsLab/agents-shipgate", "engine_id": identity})

    class OfflineVerifier(Verifier):
        def run(self, argv, cwd, timeout=180):
            if "fetch" in argv:
                # The fixture clone already holds these exact objects. All analysis,
                # subprocess isolation, receipt checks and freshness checks are real.
                return ""
            return super().run(argv, cwd, timeout)

    verifier = OfflineVerifier(p, Path(engine), data, Path("/usr/bin/git"))
    observed = {"head_sha": head, "head_tree": tree, "base_sha": base}
    evidence = verifier.check(observed)
    assert evidence["identity"]["subject"]["git"]["snapshot_kind"] == "committed_tree"
    assert evidence["receipt"]["subject_id"] == evidence["identity"]["subject"]["subject_id"]
    assert evidence["boundary"]["input_coverage"] == "complete"
    classify(evidence["report"], evidence["verifier"], evidence["boundary"])
    # Evidence identity must remain stable through independent verifier reruns.
    assert verifier.check(observed)["identity"] == evidence["identity"]


@pytest.mark.parametrize("mode", ["120000", "160000"])
def test_candidate_links_refused_before_checkout_or_engine(tmp_path, mode):
    invoked = []
    class LinkedVerifier(Verifier):
        def run(self, argv, cwd, timeout=180):
            invoked.append([str(x) for x in argv])
            if "identity" in argv:
                return self.policy.engine_id
            if "ls-tree" in argv:
                return mode + " blob " + "f" * 40 + "\tshipgate.yaml\0"
            return ""
    verifier = LinkedVerifier(policy(), Path("/opt/trusted/python"), tmp_path, Path("/usr/bin/git"))
    with pytest.raises(Refused, match="symlinks_or_submodules"):
        verifier.check({"base_sha": "b"*40, "head_sha": "a"*40, "head_tree": "c"*40})
    assert not any("checkout" in argv or "verify" in argv for argv in invoked)


def test_only_the_current_checkout_is_kept(tmp_path):
    class Stopped(Verifier):
        def run(self, argv, cwd, timeout=180):
            if "identity" in argv:
                return self.policy.engine_id
            raise Refused("stop_after_checkout_selection")
    stale = tmp_path / "checkouts" / ("d" * 40 + "-" + "e" * 40)
    (stale / ".git").mkdir(parents=True)
    (stale / "file").write_text("old range")
    current = tmp_path / "checkouts" / ("a" * 40 + "-" + "b" * 40)
    (current / ".git").mkdir(parents=True)
    (current / ".git" / "keep").write_text("fetched objects")
    verifier = Stopped(policy(), Path("/opt/trusted/python"), tmp_path, Path("/usr/bin/git"))
    with pytest.raises(Refused, match="stop_after_checkout_selection"):
        verifier.check({"base_sha": "b" * 40, "head_sha": "a" * 40, "head_tree": "c" * 40})
    assert not stale.exists()
    assert (current / ".git" / "keep").read_text() == "fetched objects"
