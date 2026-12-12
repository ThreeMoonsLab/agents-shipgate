"""One engine, many distribution surfaces — and a test that they agree (#497).

`docs/distribution-surfaces.md` is the human-readable registry: each surface,
what it claims, and which test proves the claim. This module is the machine
half. The two are checked against each other, so neither can be edited alone.

The invariant, in both halves:

    Every surface that answers a question the engine also answers must give
    the engine's answer, or say in the registry what it does not answer.

`#485` is why this exists. After `#431` taught the CLI to read an MCP server's
tool surface out of TypeScript, Go or Python source, `tools/shipgate-detect.py` — the
documented zero-install front door — went on answering ``is_agent_project:
false`` for the vendor MCP servers the CLI now accepts, and CI stayed green: the
existing parity test compares the two on ``samples/``, and no sample contained
one. The fixtures under ``tests/fixtures/distribution_parity/`` are that missing
case, minimized, and they are shared with `#485`'s conformance corpus.

**Known gaps are rows, not omissions.** A surface allowed to diverge gets an
entry in :data:`KNOWN_GAPS`, a row in the registry's *Known parity gaps* table
with an owning issue, and ``xfail(strict=True)`` on the parity row. It fails
today; the day the owning fix lands the row starts passing, the strict marker
turns that into a failure, and the gap has to be retired. A gap cannot rot here
unnoticed, which is the property the previous arrangement lacked.

That is not a hypothetical. Three gaps were registered when this module was
written — the detector's missing ``mcp_server_source`` route (#485) and two
unpublished-pin gaps (#506) — and both fixes landed while this branch was open.
Every row flipped to ``XPASS``, every strict marker failed, and the exemptions
had to be removed to get back to green. :data:`KNOWN_GAPS` is empty because it
worked.

**Deriving beats duplicating, including here.** #506 shipped
``agents_shipgate.published_release`` and ``tests/test_adopter_pins_resolve.py``
while this branch held its own copy of the same table and pin shapes. The copy
is gone: the release constants are imported, the pin shapes are imported, and
what remains is the half that file does not reach — pins **committed** under a
registered surface, found by path rather than from a list, so an example or a
runbook added later is covered without anyone remembering to enumerate it.

**Offline by construction.** Resolvability is judged against committed release
metadata (``.well-known/agents-shipgate.json``), never the network. The live
check that the claimed tag exists on origin is the ``release-tag-consistency``
job in ``.github/workflows/ci.yml``.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import pytest
import yaml

from agents_shipgate import __version__
from agents_shipgate.cli.discovery import detect_workspace
from agents_shipgate.cli.discovery.agent_instructions.adoption_kit import _render_template
from agents_shipgate.cli.discovery.placeholders import placeholder_owner
from agents_shipgate.cli.setup_control import _PLACEHOLDER_REVIEW_TAIL
from agents_shipgate.published_release import (
    LATEST_PUBLISHED_CONTRACT_VERSION,
    LATEST_PUBLISHED_VERSION,
)
from agents_shipgate.schemas.contract import (
    MERGE_VERDICTS,
    RELEASE_DECISIONS,
    build_contract_payload,
)

# One definition of the shapes an adopter's machine has to resolve. #506 owns
# that rule and `tests/test_adopter_pins_resolve.py` owns the shapes; importing
# them is the whole point of this module, which exists to stop a second
# implementation of an answer the repository already gives. The same file owns
# the reader-blank allowlist, so `@v<NEW>` cannot be mistaken for a bad ref.
from tests.test_adopter_pins_resolve import (
    PIN_SHAPES,
    PRE_COMMIT_REV_PATTERN,
    READER_BLANK_REFS,
    _expected,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_DOC = REPO_ROOT / "docs" / "distribution-surfaces.md"
DETECTOR_SCRIPT = REPO_ROOT / "tools" / "shipgate-detect.py"
CORPUS_ROOT = REPO_ROOT / "tests" / "fixtures" / "distribution_parity"
SAMPLES_ROOT = REPO_ROOT / "samples"
WELL_KNOWN = REPO_ROOT / ".well-known" / "agents-shipgate.json"


# --------------------------------------------------------------------------
# The registry, in code. The mirror of `docs/distribution-surfaces.md`.
# --------------------------------------------------------------------------

#: Every claim a surface may make. Closed set: a surface that answers something
#: outside it is answering a question the engine does not, which is a product
#: decision and not a parity question.
CLAIMS = frozenset(
    {
        "agent_project_verdict",
        "merge_verdict_vocabulary",
        "release_decision_vocabulary",
        "placeholder_ownership",
        "executable_pin",
        "contract_floor",
        "report_schema_pin",
        "agent_schema_pin",
    }
)


@dataclass(frozen=True)
class Surface:
    """One distribution surface and the engine answers it restates."""

    id: str
    #: Repo-relative paths. A surface with no claims still declares its roots —
    #: that is what keeps the top-level classifier honest.
    roots: tuple[str, ...]
    #: Claim → the tests that prove it *for this surface*. A claim with no test
    #: is an advertisement, so the mapping is claim-keyed rather than a flat
    #: set: it is impossible to register the claim and forget the proof.
    claims: dict[str, tuple[str, ...]]

    def paths(self) -> list[Path]:
        return [REPO_ROOT / root for root in self.roots]


#: A claim may be proved by a test in another module. `#506` owns the pins and
#: contract floors of everything `init` emits, and naming its tests here is the
#: point: the registry records which test proves a claim, not which test *this
#: file* happens to contain. `test_every_claim_names_a_test_that_exists` resolves
#: names in either module.
_ADOPTER_PINS = "tests/test_adopter_pins_resolve.py"
_OWNER_APPROVAL_TESTS = "integrations/owner-approval/tests/test_verifier.py"

_PIN = (
    "test_executable_pin_resolves_in_a_published_channel",
    f"{_ADOPTER_PINS}::test_every_pin_init_writes_into_an_adopter_repo_names_the_published_release",
)
_OWNERSHIP = ("test_surface_routes_human_owned_placeholders_to_a_human",)
_FLOOR = (
    f"{_ADOPTER_PINS}::test_the_shipped_floor_is_decided_against_the_release_the_prompts_pin",
)
_VOCABULARY = ("test_surface_enumerations_match_the_engine_vocabulary",)

#: Surfaces that restate which report schema this build emits. A reader
#: validates their `report.json` against the file these name, so a stale one
#: sends them to a schema the engine does not produce.
_REPORT_SCHEMA = ("test_surface_names_the_current_report_schema",)
_AGENT_SCHEMA = ("test_surface_names_the_current_agent_schemas",)

SURFACES: tuple[Surface, ...] = (
    Surface(
        "owner_approval",
        ("integrations/owner-approval",),
        {"contract_floor": (
            f"{_OWNER_APPROVAL_TESTS}::test_real_engine_and_receipt_validation_on_clean_checkout",
        )},
    ),
    Surface(
        "human_review_decision",
        ("docs/human-review-decision.md",),
        {"release_decision_vocabulary": _VOCABULARY},
    ),
    Surface(
        "human_review_request",
        ("docs/human-review-request.md",),
        {"release_decision_vocabulary": _VOCABULARY},
    ),
    Surface(
        "github_action",
        ("action.yml", "scripts/github_action_outputs.py", "scripts/github_action_application.py"),
        {
            "merge_verdict_vocabulary": (
                "test_action_input_enumerates_engine_merge_verdicts",
                "test_action_output_script_shares_the_engine_merge_verdicts",
            )
        },
    ),
    Surface(
        "application_diff",
        (
            "src/agents_shipgate/cli/application_diff.py",
            "src/agents_shipgate/cli/application_caveats.py",
            "src/agents_shipgate/cli/application_evidence.py",
            "src/agents_shipgate/cli/application_uses.py",
            "src/agents_shipgate/cli/application_scope.py",
            "src/agents_shipgate/cli/application_summary.py",
            "src/agents_shipgate/inputs/tool_reach.py",
        ),
        # Advisory source-wiring comparison, not host drift or an engine verdict.
        # No release permission, declared authority, pin or root reachability claim.
        # Its per-side `excluded_tests` list (#876) names test files the
        # comparison did not read, a path fact about its own inputs, and its
        # unread-construction limits (an SDK construction it cannot read, an
        # ADK agent subclass) only turn `compared` into `partial`; neither
        # restates an engine answer, so neither adds a claim.
        # `tests/test_application_diff_unobserved.py` holds both.
        # A side's `reach` (#872) is what the tool's own code sends, and its
        # `effect_evidence` is `assess_tool_semantics` itself over that tool —
        # the engine's one effect model, called, not restated — so neither adds
        # a claim either (`tests/test_application_diff_tool_reach.py`). Its
        # `effects` (#913), what the code reaches through a recognised library
        # beyond HTTP, are one more structural source of that same assessment
        # (`source_library_call`), so they add no claim
        # (`tests/test_tool_reach_effects.py`).
        # A side's `bound_when` (#909) is the source text of the condition a
        # list member is held under, read and never evaluated: a fact about the
        # source, not an engine answer, so it adds no claim
        # (`tests/test_list_expressions.py`).
        # A side's `object` (#910) is what a tool bound as an object is — an
        # MCP server's transport, host and credential names, a wrapped agent, a
        # built-in's name — read from source by import identity, and its
        # `object_evidence` where the wrapped agent lives: facts about the
        # source, not an engine answer, so neither adds a claim
        # (`tests/test_object_bound_tools.py`).
        # Its additive `summary` (#914) reads the rows and states nothing a row
        # does not: no row, status, gap or exit code moves, and it is left out
        # of the benchmark's `answer_id`, so it adds no claim either
        # (`tests/test_application_summary.py`).
        # Its optional `read_same` (#1146) claims, per agent, that each named
        # binding's compared meaning was read from what is bound and is equal
        # on both sides, and that its only doubts are whether the agent holds
        # it or which file an import search reaches; such a binding is no row
        # and the answer stays `partial`. A row's `doubts` names why equal
        # sides are no such reading. Both are the comparator's own equality
        # and its readers' doubt kinds, not an engine verdict, release or
        # merge answer, so neither is one of the claims checked here
        # (`tests/test_application_read_same.py`).
        # A row whose every reason is a whole-program doubt states its change
        # with those reasons as `caveats` (#1147, D1); the reasons are the
        # readers' own, moved from `uncertainty`, and keep the answer
        # `partial`, so they add no claim (`tests/test_application_observed_rows.py`).
        # A proof stop the whole-repository evidence search answers (#1147, part
        # 2) is dropped without evidence and kept as a caveat with it; writes
        # to an agent's lists withhold or caveat its rows; what no search
        # answers is one `assumptions` entry. A read-only reading of the
        # repository's source restating no engine answer: no claim
        # (`tests/test_application_evidence.py`).
        {},
    ),
    Surface(
        "capability_diff",
        (
            "src/agents_shipgate/cli/diff.py",
            "src/agents_shipgate/core/capability_diff_rows.py",
            "src/agents_shipgate/core/host_comparison.py",
            "src/agents_shipgate/report/host_comparison.py",
            "src/agents_shipgate/core/unread_inputs.py",
            "src/agents_shipgate/cli/verify/changed_inputs.py",
        ),
        # Default host mode only; application_diff is registered separately.
        # No claims on purpose: this surface restates none of the engine's
        # answers. It projects the drift payload the engine produced, which
        # is why it cannot disagree with it. Its text joins only the rows the
        # engine linked (#795), and publishes that joining, the rule's
        # disposition, the counters, the question and the reproduction command
        # beside the rows, so the text and `--json` state one set of facts
        # about one comparison rather than two; the block is one projection of
        # the same `review_changes`, adds no row and changes no row value, and
        # is refused unless it accounts for every published row once, so it
        # cannot become a second answer. Its reference lines name the compared commits,
        # the version of the build that produced the output, and an unpinned
        # `agents-shipgate diff --base <sha>`: the version records what ran,
        # which may be an unreleased tree, and is not a pin, floor or ref for
        # a reader to install, so the surface makes no `executable_pin` claim.
        # Its MCP text repeats a URL only in the sanitized form the engine
        # published and says `url not shown` otherwise; that is a redaction
        # rule of the text, not an answer, and is held in
        # `tests/test_host_diff_review_changes.py`. Its coverage block (#812)
        # restates no engine answer either: it names, per source, facts the
        # comparator already computed (rows, artifact changes, observed sides,
        # blocking issues, and a Git byte identity answer, identical, differs or
        # neither, which is not published) and asserts no verdict,
        # pin or vocabulary, so it adds no claim. Ranking those facts by how a
        # reviewer can act on them, before a cap this surface already had,
        # decides what is printed and not what is true, and the block states
        # its own boundary rather than claiming coverage of the change, so the
        # #812 follow-up adds no claim either;
        # `tests/test_host_comparison_coverage.py` holds diff, verify and the
        # PR comment to the same object. A setting row naming its setting and
        # value, and a Claude Code setting's `why` quoting the engine's one
        # setting table (#827), restate the grant the engine published and
        # the rating it gave, the same one `check` raises its violation at,
        # so they add no claim; `tests/test_prompt_disabling_settings.py`
        # holds every route to that one rating. Naming the changed inputs this
        # entry does not read (#821) is a filename-and-member-text fact about
        # the comparison's own change set, never a grant, verdict, pin, floor
        # or vocabulary the engine answers, so it adds no claim; the rules are
        # held to `docs/host-boundary-support.md` and every route to the same
        # object by `tests/test_unread_changed_inputs.py`. A `partial`
        # comparison (#808) restates no engine answer either: it publishes the
        # rows the same comparator established outside plugin directories the
        # reader's reference graph bounds, names those directories as the
        # reserved coverage `scope`, and is read as incomparable by every
        # control route, so it adds no claim; every route to the same object,
        # and every refusal it must keep, is held by
        # `tests/test_partial_host_comparison.py`. A plain instruction
        # document withheld as its own `scope` (#973) is the same projection:
        # the reader publishes no grant for that profile, so no compared row
        # depends on its text, and the identity sentence a two-sided blocking
        # limit's `detail` ends with is the Git byte fact coverage already
        # asked; neither is a verdict, pin or vocabulary, so they add no
        # claim; `tests/test_oversized_instruction_document_partial.py` holds
        # diff, verify, the PR comment, `check` and the envelope to it.
        # Naming an unchanged limit
        # the reader reached through an in-tree link (#822) rests on a Git
        # identity fact about the link and the file it lands on, the proof
        # every unchanged limit already rested on, so it restates no engine
        # answer and adds no claim; `tests/test_linked_unchanged_limits.py`
        # holds diff, verify, the PR comment and `check` to it, including the
        # shared plugin-reference limits `check` leaves out by the same proof.
        # Naming an unchanged in-tree directory link the reader leaves unread
        # (#1004) rests on Git identity facts too (the link's blob, the tree
        # object it names) and on the boundary registry's own patterns for
        # where a host reads configuration, so it restates no engine answer
        # and adds no claim; `tests/test_unchanged_link_limits.py` holds
        # diff, verify, the PR comment and `check` to it.
        # A hook row's inline-allow note (#826) renders the display-only
        # `inline_allow` the engine published on a Claude Code `PreToolUse`
        # handler, left out of grant equality, the inventory digests and saved
        # baselines, so it restates no answer and moves no row, severity or
        # `check` decision; `tests/test_inline_hook_allow.py` holds diff,
        # verify, the PR comment and check to it.
        # A hook row's matcher-reach `why` and note (#940) read the
        # display-only `matcher_reach` the engine published on a Claude Code
        # tool event's handler, left out of grant equality, the inventory
        # digests and saved baselines; the expansion signal is the engine's own
        # `host_grant_expansion_signals`, which counts the handlers that fact
        # says a tool call may run, so every route restates one answer and
        # `check`'s decision does not move; `tests/test_hook_matcher_reach.py`
        # holds diff, verify, the PR comment, check, drift and preflight to it.
        # A hook row's `args` and setting text (#972, #971) renders the
        # display-only script path, argument digest and documented settings the
        # engine published on each handler, which hold no other argument text
        # and are left out of grant equality, the inventory digests and saved
        # baselines, so it restates no answer and moves no row;
        # `tests/test_hook_args_and_settings.py` holds diff, verify, the PR
        # comment, check, drift and preflight to the same entry.
        # A changed inline command's structure text (#934) renders the
        # display-only `command.shape` or `shape_limit` the engine published,
        # read from the text the digest holds and left out of grant equality,
        # the inventory digests and saved baselines, so it restates no answer
        # and moves no row, direction, severity or expansion signal;
        # `tests/test_hook_command_shape.py` holds diff, verify, the PR
        # comment, check and drift to the same entry.
        # Its agent-launch cells and note (#823) restate no answer: direction
        # comes from the engine's
        # `workflow_agent_widened_*` expansion signal, itself read off the
        # `widening_rules` the engine published on each launch; the `why`'s
        # moved, unread-before and setting-before sentences read the same
        # `agent_rule_gains` the signal is computed from, and the note reads the
        # triggers, write scopes, secrets and checkout refs the engine already
        # published on the grant, so it adds no claim;
        # `tests/test_workflow_agent_launches.py` holds diff, verify, the PR
        # comment, check and the control envelope to the same row. A
        # workflow's coverage line naming what its grant does not read, in
        # place of the redacted-values note, is fixed text chosen by the
        # source's kind the inventory gives its path, and decides nothing, so
        # it adds no claim either.
        # Its hook and MCP-argument
        # text (#819) renders the handlers, package and argument digest the
        # engine published on the grant, which hold no command or argument
        # text: a display of what `config_sha256` binds, left out of grant
        # equality and the inventory digests, so it restates no answer and
        # moves no row; `tests/test_hook_mcp_detail_fields.py` holds every
        # route to the same entry.
        # A hook script's byte comparison (#702) restates no engine answer:
        # its row, `script_inputs`-derived `why` and change, the script's
        # coverage lines, the `partial` scope or `unchanged_limits` entry a
        # script limit becomes, and the `script_not_resolved` item are facts
        # the comparator computed from what the reader published, never a
        # verdict, pin or vocabulary, and a script-only change is never an
        # expansion; `check`'s routing of a selected script reuses the
        # protected-surface rule. `tests/test_hook_script_capture.py`,
        # `tests/test_hook_script_comparison_limits.py` and
        # `tests/test_hook_script_routing.py` hold diff, verify and `check`.
        # A workflow row's token-scope wording (#920, #921, #924) restates the
        # engine: `access`, the ceiling a same-repository callee's own
        # permissions reduce (`callee_permissions`, `callee_write_scopes`) and
        # the inherited-secret recipients are computed where the grant and its
        # `expansion_signals` are built, and the row reads them back, so it
        # adds no claim; `tests/test_actions_token_scope.py` holds diff,
        # verify, check, the control envelope and drift to the same row.
        # Placing a widened workflow change outside every agent job (#1011)
        # is the engine's `workflow_widening_outside_agent_jobs`, computed
        # beside those signals; the row's `why` clause and `diff`'s split
        # count read it back and move no `expands`, direction, severity,
        # signal or gate, so they add no claim;
        # `tests/test_workflow_job_scoped_widening.py` holds diff, verify,
        # check, drift and the Stop hook to the same row.
        # An MCP row's launch-source note (#825) renders the display-only
        # `launch_source` pin the engine published on the grant, left out of
        # grant equality, the inventory digests and saved baselines, so it
        # restates no answer and moves no row, severity or `check` decision;
        # `tests/test_mcp_launch_source.py` holds diff, verify, the PR comment
        # and check to it. Its unversioned-`npx` wording (#933) renders the
        # display-only `resolution` beside that pin, and a removed MCP row's
        # bounded wording (#929) restates the #821 unread-input discovery the
        # comparator already ran, matching no server and pairing no row, so
        # neither adds a claim or moves a row, severity or `check` decision;
        # `tests/test_mcp_row_bounded_wording.py` holds diff, verify, the PR
        # comment and both `check` routes to them.
        # An MCP row's `env_vars` names (#795) render the display-only
        # `env_var_names` the engine published on the grant, plain names only
        # and never a value, left out of grant equality, the inventory digests
        # and saved baselines, so they restate no answer and move no row,
        # severity or `check` decision; `tests/test_mcp_env_var_names.py` holds
        # diff, verify, the PR comment and check to the same entry.
        # An MCP row's subject and `why` naming the host whose declaration
        # selects its `.mcp.json`, or no host for one the inventory published
        # under `unknown` (#936), restate the inventory's attribution, the
        # same one `check`'s `affected_hosts` reads, and move no direction,
        # severity or decision, so they add no claim;
        # `tests/test_mcp_host_attribution.py` holds diff, verify, check and
        # audit to it.
        # A Claude Code permission rule row's direction, `expands` and `why`
        # (#918, #941, #969, #974, #938), and the `respelled` change the text
        # joins, read the engine's one rule model
        # (`core/claude_permission_rules.py`) — the same reading drift's
        # `expansion_signals` and `check`'s violations come from — so they
        # restate no answer and add no claim;
        # `tests/test_claude_permission_rule_model.py` holds diff, verify,
        # check and drift to one table. A rule's cell is the text the settings
        # reader published (#922), a URL in it redacted there with its
        # delimiters, trailing wildcard and a digest kept, so it restates no
        # answer; `tests/test_permission_rule_url_redaction.py` holds every
        # route to two rows for two rules that publish alike. A removed deny
        # or ask rule a rule of its source still holds, and the severity of a
        # row that lifts one, are the same model's and the engine's
        # `lifted_restriction_risk` (#1036), so they add no claim either;
        # `tests/test_host_diff_permission_direction.py` holds the routes to
        # one answer.
        {},
    ),
    Surface(
        "zero_install_detector",
        ("tools/shipgate-detect.py",),
        {
            "agent_project_verdict": ("test_detector_verdict_matches_cli",),
            # Its docstring tells a reader which ref to fetch it from (#1032).
            "executable_pin": ("test_every_detector_fetch_names_the_published_release",),
        },
    ),
    Surface(
        "emitted_ci_workflow",
        ("src/agents_shipgate/cli/discovery/ci_workflow.py",),
        {
            "executable_pin": (
                f"{_ADOPTER_PINS}::test_the_emitted_workflow_pins_the_release_and_not_the_source_tree",
                "tests/test_release_source.py::test_candidate_workflow_uses_immutable_source_before_and_after_publication",
            )
        },
    ),
    Surface(
        "prompts",
        ("prompts",),
        {
            "executable_pin": _PIN,
            "contract_floor": _FLOOR,
            "release_decision_vocabulary": _VOCABULARY,
            "placeholder_ownership": _OWNERSHIP,
        },
    ),
    Surface(
        "skills",
        ("skills",),
        {
            "executable_pin": _PIN,
            "contract_floor": _FLOOR,
            "release_decision_vocabulary": _VOCABULARY,
            "placeholder_ownership": _OWNERSHIP,
            "agent_schema_pin": _AGENT_SCHEMA,
            "report_schema_pin": _REPORT_SCHEMA,
        },
    ),
    Surface(
        "plugins",
        ("plugins",),
        {
            "executable_pin": _PIN,
            "contract_floor": _FLOOR,
            "release_decision_vocabulary": _VOCABULARY,
            "placeholder_ownership": _OWNERSHIP,
            "agent_schema_pin": _AGENT_SCHEMA,
            "report_schema_pin": _REPORT_SCHEMA,
        },
    ),
    Surface(
        "adoption_kits",
        ("adoption-kits",),
        {
            # The renderer's input is the only surface a release-stamped wheel
            # renders differently (#781); the checked-in mirrors are source
            # renderings, so the stamped proofs belong to this row alone.
            "executable_pin": (
                *_PIN,
                "tests/test_release_source.py::test_a_stamped_wheel_kit_pins_its_own_release_not_the_previous_one",
                "tests/test_packaging.py::test_a_stamped_installed_wheel_kit_does_not_downgrade_or_stop_at_the_floor",
            ),
            "contract_floor": (
                *_FLOOR,
                "tests/test_release_source.py::test_a_stamped_engine_below_the_floor_states_its_own_gap",
            ),
            "release_decision_vocabulary": _VOCABULARY,
            "placeholder_ownership": _OWNERSHIP,
            "agent_schema_pin": _AGENT_SCHEMA,
            "report_schema_pin": _REPORT_SCHEMA,
        },
    ),
    Surface(
        "pre_commit_hook",
        (".pre-commit-hooks.yaml",),
        # The manifest pre-commit reads from this repository's root. It carries
        # one executable pin, the `rev:` of the copyable consumer example in its
        # header (#796); the hook ids, `entry:` commands and `files:` regex are
        # held to the trigger catalog by `tests/test_public_surface_contract.py`.
        {"executable_pin": ("test_executable_pin_resolves_in_a_published_channel",)},
    ),
    Surface(
        "examples",
        ("examples",),
        {
            "executable_pin": _PIN,
            "merge_verdict_vocabulary": _VOCABULARY,
            "agent_schema_pin": _AGENT_SCHEMA,
        },
    ),
    Surface("policies", ("policies",), {}),
    Surface(
        "harness",
        ("harness",),
        {
            "merge_verdict_vocabulary": (
                "test_harness_holds_no_drifted_copy_of_the_engine_vocabularies",
            ),
            "release_decision_vocabulary": (
                "test_harness_holds_no_drifted_copy_of_the_engine_vocabularies",
            ),
        },
    ),
    Surface("mcp_server", ("src/agents_shipgate/mcp_server",), {}),
    Surface(
        "design_partner_runbook",
        ("docs/design-partner-verifier-pilot.md",),
        {
            "executable_pin": _PIN,
            "contract_floor": (
                "test_runbook_channel_table_states_the_released_contract_correctly",
            ),
            "placeholder_ownership": _OWNERSHIP,
        },
    ),
    Surface(
        "human_entry_path",
        ("README.md", "docs/quickstart.md"),
        {
            "executable_pin": ("test_executable_pin_resolves_in_a_published_channel",),
            "contract_floor": (
                "test_the_human_entry_path_states_what_the_published_build_provides",
            ),
            "placeholder_ownership": _OWNERSHIP,
            "merge_verdict_vocabulary": _VOCABULARY,
            "release_decision_vocabulary": _VOCABULARY,
            "report_schema_pin": _REPORT_SCHEMA,
        },
    ),
    Surface(
        "agent_instructions",
        (
            "AGENTS.md",
            "docs/agent-recipes.md",
            "docs/agents",
            "docs/target-repo-agent-snippets.md",
        ),
        {
            "executable_pin": ("test_executable_pin_resolves_in_a_published_channel",),
            "placeholder_ownership": _OWNERSHIP,
            "agent_schema_pin": _AGENT_SCHEMA,
            "report_schema_pin": _REPORT_SCHEMA,
        },
    ),
)

SURFACES_BY_ID = {surface.id: surface for surface in SURFACES}


@dataclass(frozen=True)
class ParityGap:
    """A surface allowed to disagree with the engine, with an owner."""

    id: str
    #: Every surface the gap covers. The rendered-prompt pin spans four, and a
    #: single id here would have named one of them in the xfail reason a reader
    #: sees for files on the other three.
    surfaces: tuple[str, ...]
    issue: int


#: Empty, and it earned that. Three gaps were registered here when this branch
#: opened — the detector's missing ``mcp_server_source`` route (#485) and two
#: unpublished-pin gaps (#506) — each an ``xfail(strict=True)`` row that would
#: fail the moment its fix landed. Both fixes landed while the branch was open,
#: every row flipped to XPASS, the strict markers failed, and the exemptions had
#: to be removed to get back to green. That is the mechanism working; the record
#: is in `docs/distribution-surfaces.md` § Known parity gaps.
KNOWN_GAPS: tuple[ParityGap, ...] = ()

GAPS_BY_ID = {gap.id: gap for gap in KNOWN_GAPS}


#: Every tracked top-level repository entry that is *not* part of a distribution
#: surface, with the reason. An entry that is neither here nor the first
#: component of some ``Surface.roots`` entry fails
#: :func:`test_every_top_level_entry_is_classified` — which is how a new
#: directory becomes visible instead of silently unwatched.
NOT_A_DISTRIBUTION_SURFACE: dict[str, str] = {
    ".agents": "this repository's own adoption of the kits; the shipped copies are skills/, plugins/ and adoption-kits/",
    ".claude": "this repository's own Claude Code configuration (dogfood)",
    ".claude-plugin": "this repository's own plugin marketplace entry (dogfood)",
    ".cursor": "this repository's own Cursor rules (dogfood)",
    ".cursorrules": "this repository's own Cursor rules (dogfood)",
    ".github": "this repository's CI and issue templates; not shipped to an adopter",
    ".gitattributes": "repository mechanics",
    ".gitignore": "repository mechanics",
    ".well-known": "the channel metadata this registry reads; the source of truth for executable_pin, not a restatement of it",
    "ADOPTERS.md": "the opt-in public adopters registry; it publishes self-reported adopter claims, not an engine answer, and is pinned by tests/test_adopters_registry.py",
    "CHANGELOG.md": "repository documentation, pinned by tests/test_public_surface_contract.py",
    "CLAUDE.md": "repository documentation, pinned by tests/test_public_surface_contract.py",
    "CODE_OF_CONDUCT.md": "repository documentation",
    "CONTRIBUTING.md": "repository documentation",
    "LICENSE": "repository documentation",
    "MAINTAINERS.md": "maintenance and support responsibilities; no runtime engine answer or release authority",
    "ROADMAP.md": "repository documentation, pinned by tests/test_public_surface_contract.py",
    "SECURITY.md": "repository documentation",
    "STABILITY.md": "repository documentation",
    "action.yml": "the github_action surface's own root",
    "assets": "images",
    "benchmark": "the accuracy corpus; an input to measurement, not a published answer",
    "ci_sharding.py": "test-run mechanics",
    "ci_timing.py": "test-run timing observation; no runtime engine answer or distributed command",
    "conftest.py": "test-run mechanics",
    "constraints": "hash-locked dependency pins",
    "hatch_build.py": "build-only source provenance producer; no runtime engine answer, covered by tests/test_wheel_candidate_build.py",
    "llms-full.txt": "generated agent-discovery text, pinned by tests/test_public_surface_contract.py",
    "llms.txt": "hand-maintained agent-discovery text (only llms-full.txt is generated), pinned by tests/test_public_surface_contract.py",
    "pyproject.toml": "packaging",
    "samples": "fixture workspaces the engine is run against, not surfaces that answer",
    "shipgate": "the repository launcher",
    "shipgate-self.yaml": "this repository's own manifest (dogfood)",
    "shipgate.yaml": "this repository's own manifest (dogfood)",
    "tests": "this suite",
}


# --------------------------------------------------------------------------
# Release channels. Read from the package, not re-derived here.
# --------------------------------------------------------------------------
#
# `agents_shipgate.published_release` is the source of truth for what a
# stranger can actually fetch — `LATEST_PUBLISHED_VERSION` and the
# `CONTRACT_VERSION` that release emits — and `tests/test_adopter_pins_resolve.py`
# binds both to this repository's tag history and to `.well-known`. This module
# held its own copy of that table for one review round; #506 landed the real one
# while this branch was open, and carrying the second would have been the exact
# defect the registry exists to catch.


# --------------------------------------------------------------------------
# Registry integrity: the doc and the code are one another's guard.
# --------------------------------------------------------------------------

_NOT_STATED = "—"


def _registry_text() -> str:
    return REGISTRY_DOC.read_text(encoding="utf-8")


def _registry_section(heading: str, *, stop_at_subsection: bool = False) -> str:
    """The body of one ``##`` section.

    ``stop_at_subsection`` stops at the first ``###`` too. The gaps section needs
    it: its live table is what the code is checked against, while the ``###
    Closed`` table below is history — a record of three exemptions that expired
    on their own — and reading history as a live gap would resurrect all three.
    """

    text = _registry_text()
    marker = f"\n## {heading}\n"
    start = text.find(marker)
    assert start != -1, (
        f"docs/distribution-surfaces.md has no '## {heading}' section. Renaming "
        "a heading breaks the code that reads it — rename it in both places."
    )
    rest = text[start + 1 :]
    ends = [offset for offset in (rest.find("\n## ", 1),) if offset != -1]
    if stop_at_subsection:
        ends += [offset for offset in (rest.find("\n### ", 1),) if offset != -1]
    return rest if not ends else rest[: min(ends)]


def _table_rows(section: str) -> list[list[str]]:
    """Body cells of the one Markdown table in ``section``, header excluded."""

    rows: list[list[str]] = []
    for line in section.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if all(set(cell) <= {"-", ":"} and cell for cell in cells):
            continue  # the `| --- |` separator
        rows.append(cells)
    assert rows, f"no table found in section:\n{section[:200]}"
    return rows[1:]  # drop the header


def _backticked(cell: str) -> set[str]:
    """The backticked identifiers in one table cell; empty for ``—``."""

    if cell.strip() == _NOT_STATED:
        return set()
    return set(re.findall(r"`([^`]+)`", cell))


def _documented_surfaces() -> dict[str, dict[str, set[str]]]:
    """The registry table, as ``{id: {"roots": …, "claims": …, "tests": …}}``."""

    documented: dict[str, dict[str, set[str]]] = {}
    for cells in _table_rows(_registry_section("The registry")):
        assert len(cells) == 5, f"unexpected registry row shape: {cells!r}"
        surface_id, root, claims, proven_by, _narrower = cells
        ids = _backticked(surface_id)
        assert len(ids) == 1, f"registry row must open with one `id`: {cells!r}"
        documented[ids.pop()] = {
            # Roots are written with a trailing slash for directories, which is
            # legible in a table and not how a path is spelled in code.
            "roots": {value.rstrip("/") for value in _backticked(root)},
            "claims": _backticked(claims),
            "tests": _backticked(proven_by),
        }
    return documented


def _documented_gaps() -> dict[str, set[str]]:
    """The *live* gap table, as ``{gap id: surface ids}``. Empty is a valid state."""

    section = _registry_section("Known parity gaps", stop_at_subsection=True)
    if not any(line.strip().startswith("|") for line in section.splitlines()):
        return {}
    documented: dict[str, set[str]] = {}
    for cells in _table_rows(section):
        assert len(cells) == 4, f"unexpected gap row shape: {cells!r}"
        ids = _backticked(cells[0])
        assert len(ids) == 1, f"gap row must open with one `id`: {cells!r}"
        documented[ids.pop()] = _backticked(cells[1])
    return documented


def _test_names_in(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    }


def _defined_test_names() -> set[str]:
    """Every proving-test name a registry row may use.

    Bare names are this module's own. A ``<module path>::<name>`` entry names a
    test in another file — which the registry has to allow, because a claim is
    proved by whichever test actually proves it, and #506 owns the pins and
    floors of everything ``init`` emits. Both forms are resolved against real
    source, so neither can name a function that is not there.
    """

    names = set(_test_names_in(Path(__file__)))
    for relpath in {_ADOPTER_PINS, _OWNER_APPROVAL_TESTS,
                    "tests/test_release_source.py", "tests/test_packaging.py"}:
        module = REPO_ROOT / relpath
        assert module.is_file(), f"registry names tests in {relpath}, which is gone"
        names |= {f"{relpath}::{name}" for name in _test_names_in(module)}
    return names


def test_registry_document_exists_and_is_referenced_from_contributing():
    """A registry nobody is pointed at is a registry nobody reads."""

    assert REGISTRY_DOC.is_file(), f"{REGISTRY_DOC} is missing"
    contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "docs/distribution-surfaces.md" in contributing, (
        "CONTRIBUTING.md must point at docs/distribution-surfaces.md — surface "
        "discipline governs whether a new surface may exist, the registry "
        "governs what an existing one is allowed to say."
    )


def test_registry_document_lists_exactly_the_registered_surfaces():
    """The doc and :data:`SURFACES` are one list, kept in two places."""

    documented = set(_documented_surfaces())
    registered = set(SURFACES_BY_ID)
    assert documented == registered, (
        "docs/distribution-surfaces.md and SURFACES disagree about which "
        f"surfaces exist: only in the doc {sorted(documented - registered)}, "
        f"only in code {sorted(registered - documented)}."
    )


def test_registry_rows_use_the_closed_claims_vocabulary():
    for surface in SURFACES:
        unknown = set(surface.claims) - CLAIMS
        assert not unknown, (
            f"{surface.id} claims {sorted(unknown)}, which is outside the closed "
            "vocabulary. Add it to CLAIMS and to the registry's claims table, or "
            "spell the claim with an existing name."
        )


@pytest.mark.parametrize("surface", SURFACES, ids=lambda s: s.id)
def test_registry_row_agrees_with_the_code_in_both_directions(surface: Surface):
    """Roots, claims and proving tests are compared as *sets*, not one way.

    A one-directional check lets the document advertise a claim the code does
    not register, so a reader is told a surface is audited when nothing audits
    it and the suite stays green. The registry is only worth reading if it
    cannot say more than the code does.
    """

    row = _documented_surfaces()[surface.id]
    assert row["roots"] == set(surface.roots), (
        f"{surface.id}: the registry's Root column and Surface.roots disagree — "
        f"only in the doc {sorted(row['roots'] - set(surface.roots))}, only in "
        f"code {sorted(set(surface.roots) - row['roots'])}."
    )
    assert row["claims"] == set(surface.claims), (
        f"{surface.id}: the registry's Claims column and Surface.claims disagree "
        f"— only in the doc {sorted(row['claims'] - set(surface.claims))}, only "
        f"in code {sorted(set(surface.claims) - row['claims'])}."
    )
    proving = {name for names in surface.claims.values() for name in names}
    assert row["tests"] == proving, (
        f"{surface.id}: the registry's 'Proven by' column and the tests "
        f"registered per claim disagree — only in the doc "
        f"{sorted(row['tests'] - proving)}, only in code "
        f"{sorted(proving - row['tests'])}."
    )


def test_every_claim_names_a_test_that_exists():
    """A row's proving test is the registry's whole product.

    It shipped stale on the first draft of this change: the `harness` row named
    ``test_surface_states_only_engine_merge_verdicts`` after that test had been
    replaced, so the document's central promise was already false and nothing
    noticed. Names are checked against this module's own definitions, so a
    rename fails here instead of rotting in a table.
    """

    defined = _defined_test_names()
    for surface in SURFACES:
        for claim, names in surface.claims.items():
            assert names, (
                f"{surface.id} registers claim {claim!r} with no proving test. A "
                "claim nothing proves is an advertisement: add the test, or drop "
                "the claim and say so in the row's last column."
            )
            missing = set(names) - defined
            assert not missing, (
                f"{surface.id}'s {claim!r} claim names {sorted(missing)}, which "
                f"is not defined in {Path(__file__).name}."
            )


def test_registered_surface_roots_exist():
    for surface in SURFACES:
        for path in surface.paths():
            assert path.exists(), f"{surface.id} names a missing root: {path}"


def _tracked_top_level_entries() -> set[str]:
    return {rel.split("/", 1)[0] for rel in _tracked_files()}


def _unclassified(entries: set[str], surfaces: tuple[Surface, ...]) -> set[str]:
    """Top-level entries that are neither a surface root nor declared out of scope."""

    covered = {root.split("/", 1)[0] for surface in surfaces for root in surface.roots}
    return entries - covered - set(NOT_A_DISTRIBUTION_SURFACE)


def test_every_top_level_entry_is_classified():
    """A new top-level directory is unwatched until somebody says what it is.

    That is the state most of the ten surfaces were in when #497 was filed. This
    is the guard that makes the next one visible on the pull request that adds
    it, rather than on the day an adopter hits it.
    """

    unclassified = _unclassified(_tracked_top_level_entries(), SURFACES)
    assert not unclassified, (
        f"unclassified top-level entries: {sorted(unclassified)}. Register each "
        "as a distribution surface in SURFACES (and in "
        "docs/distribution-surfaces.md), or record why it is not one in "
        "NOT_A_DISTRIBUTION_SURFACE."
    )


def test_classifier_rejects_an_unregistered_top_level_entry():
    """Negative control for the guard above."""

    entries = _tracked_top_level_entries() | {"brand-new-surface"}
    assert _unclassified(entries, SURFACES) == {"brand-new-surface"}


def test_stale_classifications_are_removed():
    """A reason for a path that no longer exists is a reason nobody can check."""

    entries = _tracked_top_level_entries()
    stale = set(NOT_A_DISTRIBUTION_SURFACE) - entries
    assert not stale, (
        f"NOT_A_DISTRIBUTION_SURFACE names entries that are gone: {sorted(stale)}."
    )


def test_known_gaps_are_documented_with_an_owner():
    section = _registry_section("Known parity gaps", stop_at_subsection=True)
    documented = _documented_gaps()
    for gap in KNOWN_GAPS:
        unregistered = set(gap.surfaces) - set(SURFACES_BY_ID)
        assert not unregistered, (
            f"gap {gap.id!r} names unregistered surfaces {sorted(unregistered)}"
        )
        assert gap.id in documented, (
            f"gap {gap.id!r} has no row in the registry's Known parity gaps table"
        )
        assert documented[gap.id] == set(gap.surfaces), (
            f"gap {gap.id!r} covers {sorted(gap.surfaces)} in code but "
            f"{sorted(documented[gap.id])} in the registry. The xfail reason a "
            "reader sees names these surfaces, so a disagreement points them at "
            "the wrong place."
        )
        assert f"/issues/{gap.issue}" in section, (
            f"gap {gap.id!r} names #{gap.issue}, which the registry's gap table "
            "does not link. A gap without a reachable owner is a defect."
        )


def test_registry_documents_no_gap_the_code_has_retired():
    documented_ids = set(_documented_gaps())
    assert documented_ids == set(GAPS_BY_ID), (
        "the registry's gap table and KNOWN_GAPS disagree: only in the doc "
        f"{sorted(documented_ids - set(GAPS_BY_ID))}, only in code "
        f"{sorted(set(GAPS_BY_ID) - documented_ids)}."
    )


# --------------------------------------------------------------------------
# agent_project_verdict — the detector script against the CLI.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ParityWorkspace:
    """One workspace both implementations are asked about."""

    id: str
    path: Path
    #: The gap that explains a disagreement, when one is expected.
    gap: str | None = None


PARITY_WORKSPACES: tuple[ParityWorkspace, ...] = (
    # Shapes both implementations already agree on. Without these the gap rows
    # below would be the whole test, and a comparator that always reported a
    # divergence would look correct.
    ParityWorkspace("sample_mcp_only_server", SAMPLES_ROOT / "mcp_only_server"),
    ParityWorkspace("sample_support_refund_agent", SAMPLES_ROOT / "support_refund_agent"),
    ParityWorkspace("sample_simple_langchain_agent", SAMPLES_ROOT / "simple_langchain_agent"),
    # #485's exact case, minimized: an MCP server whose tool surface exists only
    # as registration sites in TypeScript / Go source.
    ParityWorkspace(
        "sample_mcp_source_only_server", SAMPLES_ROOT / "mcp_source_only_server"
    ),
    ParityWorkspace(
        "go_tool_struct_positive", CORPUS_ROOT / "go_tool_struct_positive"
    ),
    # The provenance gate: the registration idiom is spelled exactly, but the
    # repository declares no MCP dependency, so neither implementation may claim
    # a tool surface. Both answer `false`, and they must go on doing so after
    # #485 lands — otherwise the port fails open on a coincidence of spelling.
    ParityWorkspace(
        "ts_no_mcp_dependency_negative",
        CORPUS_ROOT / "ts_no_mcp_dependency_negative",
    ),
)


def _load_detector_script() -> Any:
    spec = importlib.util.spec_from_file_location(
        "shipgate_detect_distribution_parity", DETECTOR_SCRIPT
    )
    if spec is None or spec.loader is None:  # pragma: no cover - packaging accident
        raise RuntimeError(f"Could not load {DETECTOR_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def detector() -> Any:
    return _load_detector_script()


def detector_divergences(
    script_result: dict[str, Any], cli_result: dict[str, Any]
) -> list[str]:
    """Every way the two answers differ, in the reader's terms.

    Structural parity, not byte parity: the script is documented as a subset
    (no ``diagnostics[]``, no ``next_actions[]``, simplified evidence strings).
    What has to agree is what a first-contact evaluator acts on — whether this
    is an agent project, which frameworks fired, and which sources are in or out.
    """

    divergences: list[str] = []
    if script_result["is_agent_project"] != cli_result["is_agent_project"]:
        divergences.append(
            "is_agent_project: script="
            f"{script_result['is_agent_project']!r} cli={cli_result['is_agent_project']!r}"
        )
    for key in ("frameworks",):
        script_types = sorted(entry["type"] for entry in script_result[key])
        cli_types = sorted(entry["type"] for entry in cli_result[key])
        if script_types != cli_types:
            divergences.append(f"{key}: script={script_types!r} cli={cli_types!r}")
    for key in ("suggested_sources", "excluded_sources"):
        script_pairs = sorted((e["type"], e["path"]) for e in script_result[key])
        cli_pairs = sorted((e["type"], e["path"]) for e in cli_result[key])
        if script_pairs != cli_pairs:
            divergences.append(f"{key}: script={script_pairs!r} cli={cli_pairs!r}")
    for key in ("host_boundary_candidates", "host_discovery_incomplete_paths"):
        if script_result.get(key) != cli_result.get(key):
            divergences.append(f"{key}: script={script_result.get(key)!r} cli={cli_result.get(key)!r}")
    return divergences


@pytest.mark.parametrize(
    "workspace", PARITY_WORKSPACES, ids=lambda w: w.id
)
def test_detector_verdict_matches_cli(detector: Any, workspace: ParityWorkspace):
    """`tools/shipgate-detect.py` answers what `detect` answers.

    The script cannot import the package — being importable-free is its entire
    value, since it is what an agent curls onto a repository that has not
    adopted anything. So it keeps its own implementation and takes this test as
    its contract.
    """

    script_result = detector.detect(workspace.path)
    cli_result = detect_workspace(workspace.path.resolve()).model_dump(mode="json")
    divergences = detector_divergences(script_result, cli_result)
    assert not divergences, (
        f"{workspace.id}: the zero-install detector and the CLI disagree:\n  "
        + "\n  ".join(divergences)
    )


def test_detector_comparison_reports_a_seeded_divergence():
    """Negative control: the comparator is not vacuously empty."""

    empty: dict[str, Any] = {
        "is_agent_project": False,
        "frameworks": [],
        "suggested_sources": [],
        "excluded_sources": [],
        "host_boundary_candidates": [],
        "host_discovery_incomplete_paths": [],
    }
    changed = {
        "is_agent_project": True,
        "frameworks": [{"type": "mcp_server_source"}],
        "suggested_sources": [{"type": "mcp_server_source", "path": "src"}],
        "excluded_sources": [],
        # Seeded too: comparing two payloads that are empty here would leave
        # the host rows agreeing by absence, which is the shape of a guard
        # that cannot fail.
        "host_boundary_candidates": [
            {"path": ".mcp.json", "hosts": ["claude-code"], "file_type": "file"}
        ],
        "host_discovery_incomplete_paths": ["docs"],
    }
    divergences = detector_divergences(empty, changed)
    assert len(divergences) == 5, divergences
    assert not detector_divergences(changed, changed)


@pytest.mark.parametrize(
    "shape",
    ["host_config_file", "host_config_directory", "unreadable_directory"],
)
def test_detector_verdict_matches_cli_on_host_only_shapes(
    detector: Any, tmp_path: Path, shape: str
):
    """The committed corpus has no host-only workspace, and cannot have one.

    A `.mcp.json` under `tests/` would be a host boundary candidate of *this*
    repository — `**/.mcp.json` matches at any depth — so the shapes that make
    the two new comparison rows non-vacuous are built here instead of
    committed. Without them the rows compare `[] == []` on every row of the
    corpus, which is a guard that cannot fail.
    """

    (tmp_path / "notes.txt").write_text("x\n", encoding="utf-8")
    guard: Path | None = None
    if shape == "host_config_file":
        (tmp_path / ".mcp.json").write_text("{}\n", encoding="utf-8")
    elif shape == "host_config_directory":
        (tmp_path / ".mcp.json").mkdir()
    else:
        guard = tmp_path / "secret"
        guard.mkdir()
        guard.chmod(0o000)
        if os.access(guard, os.R_OK):
            pytest.skip("directory permissions are not enforced here")

    try:
        script_result = detector.detect(tmp_path)
        cli_result = detect_workspace(tmp_path.resolve()).model_dump(mode="json")
        assert (
            script_result["host_boundary_candidates"]
            or script_result["host_discovery_incomplete_paths"]
        ), "the shape under test produced neither row, so it compares nothing"
        assert not detector_divergences(script_result, cli_result)
    finally:
        if guard is not None:
            guard.chmod(0o755)


def test_parity_corpus_covers_the_registration_site_route():
    """The corpus has to contain the case, not merely a case.

    A row both implementations happen to agree on proves nothing about #485.
    Two shapes have to be present: the TypeScript one, now a committed sample,
    and the Go one, which `samples/` still has none of. When these rows were
    added the detector answered `false` for both and they were registered gaps;
    #485 landed, they turned green, and the gaps were retired.
    """

    positives = [
        w
        for w in PARITY_WORKSPACES
        if w.id in {"sample_mcp_source_only_server", "go_tool_struct_positive"}
    ]
    assert len(positives) == 2, "want a TypeScript and a Go registration-site case"
    for workspace in positives:
        cli_result = detect_workspace(workspace.path.resolve()).model_dump(mode="json")
        assert cli_result["is_agent_project"] is True, workspace.id
        assert [f["type"] for f in cli_result["frameworks"]] == ["mcp_server_source"], (
            f"{workspace.id} must exercise the mcp_server_source route specifically"
        )


def test_parity_corpus_negative_is_rejected_by_the_provenance_gate():
    """The negative case is negative for the *right* reason.

    It spells the TypeScript SDK idiom exactly and declares no MCP dependency,
    so a reader that claimed a tool surface from it would be resting a proof on
    a spelling — the fail-open shape #393 named. The CLI refuses it today, and
    #485's port has to refuse it too.
    """

    workspace = CORPUS_ROOT / "ts_no_mcp_dependency_negative"
    source = (workspace / "src" / "server.ts").read_text(encoding="utf-8")
    assert ".registerTool(" in source, "the negative case must spell the idiom"
    manifest = json.loads((workspace / "package.json").read_text(encoding="utf-8"))
    declared = " ".join(manifest.get("dependencies", {}))
    assert "modelcontextprotocol" not in declared and "mcp" not in declared
    cli_result = detect_workspace(workspace.resolve()).model_dump(mode="json")
    assert cli_result["is_agent_project"] is False


# --------------------------------------------------------------------------
# merge_verdict_vocabulary — surfaces that enumerate the engine's verdicts.
# --------------------------------------------------------------------------

_ACTION_SUPPORTED_VALUES = re.compile(r"Supported values:\s*([a-z_,\s]+)\.")


def _action_input_description(name: str) -> str:
    action = yaml.safe_load((REPO_ROOT / "action.yml").read_text(encoding="utf-8"))
    return str(action["inputs"][name]["description"])


def verdict_tokens(text: str) -> set[str]:
    """The merge verdicts an ``action.yml`` ``Supported values:`` clause names."""

    match = _ACTION_SUPPORTED_VALUES.search(text)
    assert match, f"no 'Supported values:' clause in {text!r}"
    return {token.strip() for token in match.group(1).split(",") if token.strip()}


def test_action_input_enumerates_engine_merge_verdicts():
    """`fail_on_merge_verdicts` is what a caller gates on. Its list is the engine's.

    An enumeration is the strongest kind of parity row available on a
    documentation surface: adding a verdict to the engine fails here until the
    published input catches up, rather than shipping an input that silently
    rejects the new value.
    """

    documented = verdict_tokens(_action_input_description("fail_on_merge_verdicts"))
    assert documented == set(MERGE_VERDICTS), (
        "action.yml's fail_on_merge_verdicts input and "
        "agents_shipgate.schemas.contract.MERGE_VERDICTS disagree: only "
        f"documented {sorted(documented - set(MERGE_VERDICTS))}, only in the "
        f"engine {sorted(set(MERGE_VERDICTS) - documented)}."
    )


def test_action_output_script_shares_the_engine_merge_verdicts():
    """The Action's extraction script must accept exactly what the engine emits."""

    from scripts.github_action_outputs import MERGE_VERDICTS as SCRIPT_MERGE_VERDICTS

    assert SCRIPT_MERGE_VERDICTS == set(MERGE_VERDICTS), (
        "scripts/github_action_outputs.py holds a second copy of the merge "
        "verdict vocabulary and it has drifted from "
        "agents_shipgate.schemas.contract.MERGE_VERDICTS."
    )


@pytest.mark.parametrize("tools", ["[lookup, execute]", "[lookup]", "load_tools()"])
def test_action_application_review_matches_the_cli_without_verdict(tmp_path, tools):
    from typer.testing import CliRunner

    from agents_shipgate.cli.main import app
    from scripts.github_action_application import render
    from tests.test_application_diff import SDK, commit, git, run

    git(tmp_path, "init", "-q", "-b", "main")
    base = commit(tmp_path, {"agent.py": SDK.replace("TOOLS", "[lookup]")})
    head = commit(tmp_path, {"agent.py": SDK.replace("TOOLS", tools)})
    payload = run(tmp_path, base, head)
    cli = CliRunner().invoke(app, ["diff", "--application", "--workspace", str(tmp_path),
                                  "--base", base, "--head", head])
    assert cli.exit_code == 0
    assert render(payload) == cli.output
    assert not {"control", "decision", "merge_verdict", "release_decision"} & payload.keys()


def test_verdict_token_parser_rejects_a_seeded_extra_value():
    """Negative control for the enumeration comparison."""

    seeded = "Supported values: blocked, human_review_required, needs_a_wizard."
    assert verdict_tokens(seeded) != set(MERGE_VERDICTS)
    assert "needs_a_wizard" in verdict_tokens(seeded)


def test_well_known_publishes_the_engine_vocabularies():
    """The discovery document is read by consumers that never import the package."""

    payload = json.loads(WELL_KNOWN.read_text(encoding="utf-8"))
    assert payload["merge_verdicts"] == list(MERGE_VERDICTS)
    assert payload["release_decisions"] == list(RELEASE_DECISIONS)


@lru_cache(maxsize=1)
def _tracked_files() -> tuple[str, ...]:
    """Every tracked path, once. Collection asks for this dozens of times."""

    out = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return tuple(line for line in out.splitlines() if line)


def _surface_files(surface: Surface, suffixes: tuple[str, ...]) -> list[Path]:
    """Tracked files under a surface's roots, filtered by suffix.

    Tracked, not walked: the classifier reads ``git ls-files`` and the file
    scanners must read the same repository, or an untracked scratch file under
    ``prompts/`` becomes a parametrised row and fails the suite for a reason
    nobody else can reproduce.
    """

    prefixes = tuple(root.rstrip("/") for root in surface.roots)
    return [
        REPO_ROOT / rel
        for rel in sorted(_tracked_files())
        if Path(rel).suffix in suffixes
        and any(rel == prefix or rel.startswith(f"{prefix}/") for prefix in prefixes)
    ]


def _alternation(pattern: re.Pattern[str]) -> set[str]:
    """The literal alternatives a ``\\b(a|b|c)\\b`` pattern accepts."""

    match = re.search(r"\(([a-z_|]+)\)", pattern.pattern)
    assert match, f"not a simple alternation: {pattern.pattern!r}"
    return set(match.group(1).split("|"))


def _assert_current_agent_schema_references(paths: list[Path]) -> None:
    contract = build_contract_payload()
    versions = (
        (r"shipgate\.agent_boundary_result/v\d+", contract.agent_boundary_result_schema_version),
        (
            r"agent-boundary-result-schema\.v\d+\.json",
            Path(contract.agent_boundary_result_schema_path).name,
        ),
        (r'verifier_schema_version["\`]?\s*:\s*["\`]?(\d+\.\d+)', contract.verifier_schema_version),
        (r"verifier-schema\.v(\d+\.\d+)\.json", contract.verifier_schema_version),
    )
    found = False
    errors = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for pattern, current in versions:
            values = set(re.findall(pattern, text))
            found |= bool(values)
            errors.extend(
                f"{path.relative_to(REPO_ROOT)} names {value!r}, expected {current!r}"
                for value in sorted(values - {current})
            )
    assert found, "No agent schema references found in this surface"
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize(
    "surface",
    [surface for surface in SURFACES if "agent_schema_pin" in surface.claims],
    ids=lambda surface: surface.id,
)
def test_surface_names_the_current_agent_schemas(surface: Surface) -> None:
    _assert_current_agent_schema_references(
        _surface_files(surface, (".md", ".txt", ".mdc", ".json"))
    )


def test_repository_agent_mirrors_name_the_current_agent_schemas() -> None:
    prefixes = (".agents/skills/", ".claude/commands/", ".claude/skills/")
    _assert_current_agent_schema_references([
        REPO_ROOT / path
        for path in _tracked_files()
        if path in {"llms.txt", "llms-full.txt"}
        or (path.startswith(prefixes) and path.endswith(".md"))
    ])


_REPORT_SCHEMA_FILE = re.compile(r"report-schema\.v(\d+\.\d+)\.json")


@pytest.mark.parametrize(
    "surface",
    [s for s in SURFACES if "report_schema_pin" in s.claims],
    ids=lambda s: s.id,
)
def test_surface_names_the_current_report_schema(surface: Surface):
    """A surface that points a reader at a schema points at the one we emit.

    Five distribution surfaces restate which ``report-schema.v<X>.json`` a
    reader should validate against. That is an engine answer --
    ``contract --json`` publishes it -- so it belongs in the registry rather
    than in five hand-maintained per-file lists (#569).

    Two directions, because a pin drifts both ways. **Behind:** the surface
    still names a superseded schema as current, and a reader validates fresh
    reports against a document that no longer describes them. **Ahead:** the
    surface names a version this build does not emit, and the file it sends a
    reader to does not exist yet.

    Older versions are *not* an error: `AGENTS.md` keeps a frozen-reference
    table by design, and freezing them is what makes archived reports
    validatable. Only naming nothing current, or naming something newer than
    current, is.
    """

    from agents_shipgate.schemas.report import ReadinessReport

    current = str(ReadinessReport.model_fields["report_schema_version"].default)
    current_parts = tuple(int(part) for part in current.split("."))

    named: dict[str, list[str]] = {}
    for path in _surface_files(surface, (".md", ".json", ".txt", ".mdc", ".yml")):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):  # pragma: no cover - binary asset
            continue
        for version in _REPORT_SCHEMA_FILE.findall(text):
            named.setdefault(version, []).append(str(path.relative_to(REPO_ROOT)))

    assert named, (
        f"{surface.id} registers the `report_schema_pin` claim but names no "
        "report schema at all. Drop the claim, or restore the pin."
    )
    assert current in named, (
        f"{surface.id} names report schemas {sorted(named)} but not the "
        f"{current} this build emits. A reader validating a fresh report "
        "against any of those is validating against the wrong document; "
        f"update it in the same change as the schema bump."
    )
    ahead = sorted(
        version
        for version in named
        if tuple(int(part) for part in version.split(".")) > current_parts
    )
    assert not ahead, (
        f"{surface.id} names report schema(s) {ahead}, which this build does "
        f"not emit (it emits {current}). Files: "
        + ", ".join(sorted({f for v in ahead for f in named[v]}))
    )


def test_harness_holds_no_drifted_copy_of_the_engine_vocabularies():
    """The adoption harness classifies runs by verdict, from its own constants.

    It cannot import the report it reads — it grades artifacts produced by
    whatever build the cell ran — so it carries literal vocabularies. Each one
    is derivable from the engine's, and this is where that derivation is
    checked: adding a verdict fails here until the grader knows about it, rather
    than silently grading the new value as "not blocking".
    """

    from agents_shipgate.schemas.verifier import map_merge_verdict
    from harness.adoption.matrix import EXPECTED_BLOCK_VERDICTS
    from harness.adoption.scorer.rules import (
        _BLOCKING_VERDICTS,
        _DECISION_TO_MERGE_VERDICT,
        DECISION_VALUE_RE,
        MERGE_VERDICT_VALUE_RE,
    )

    assert _alternation(MERGE_VERDICT_VALUE_RE) == set(MERGE_VERDICTS)
    assert _alternation(DECISION_VALUE_RE) == set(RELEASE_DECISIONS)
    # Everything that is not `mergeable` stops the agent. Spelled as a
    # derivation so a sixth verdict lands on the stopping side by default,
    # which is the fail-closed direction.
    assert _BLOCKING_VERDICTS == set(MERGE_VERDICTS) - {"mergeable"}
    assert EXPECTED_BLOCK_VERDICTS <= _BLOCKING_VERDICTS
    assert _DECISION_TO_MERGE_VERDICT == {
        decision: map_merge_verdict(decision) for decision in RELEASE_DECISIONS
    }


def test_harness_knows_every_control_state_the_engine_emits():
    """The scorer's control-state vocabulary is the shared union plus preflight's.

    A state it does not know is reconstructed from booleans, and #610's
    ``planning_only`` read that way as an ``agent_action_required`` obligation
    no command could satisfy, failing every run that consulted preflight.
    """

    from pydantic import TypeAdapter

    from agents_shipgate.schemas.agent_control import AGENT_CONTROL_ADAPTER
    from agents_shipgate.schemas.preflight import PreflightControl
    from harness.adoption.scorer.rules import _CONTROL_STATES

    def states(schema: dict) -> set[str]:
        return set(schema["discriminator"]["mapping"])

    assert _CONTROL_STATES == states(AGENT_CONTROL_ADAPTER.json_schema()) | states(
        TypeAdapter(PreflightControl).json_schema()
    )


def test_alternation_reader_sees_a_seeded_extra_value():
    """Negative control: the reader above is not returning the engine's own set."""

    assert _alternation(re.compile(r"\b(mergeable|needs_a_wizard)\b")) == {
        "mergeable",
        "needs_a_wizard",
    }


def _rendered(path: Path) -> str:
    """A kit template as the adopter receives it.

    ``adoption-kits/`` is the renderer's *input*: its pins are
    ``{{ shipgate_version }}``, so reading the literal would check a template
    variable rather than the ref a reader runs. Substituted through the
    package's own renderer, not a copy of it — a harness that re-implemented
    rendering to check for second implementations would be the joke it sounds
    like, and would go on passing after the real renderer changed. Untemplated
    files pass through unchanged.
    """

    return _render_template(path.read_text(encoding="utf-8"))


def test_rendering_here_is_the_packages_own_rendering():
    """Pin the helper above to the renderer, so a context change reaches it.

    ``shipgate_version`` renders the newest *published* release, not this tree's
    version — that is #506's fix, and asserting it here is what would have
    caught this helper still substituting ``__version__`` after the rule moved.
    """

    assert _render_template("{{ shipgate_version }}") == LATEST_PUBLISHED_VERSION
    assert _render_template("no placeholders here") == "no placeholders here"
    if LATEST_PUBLISHED_VERSION == __version__:
        pytest.skip(
            f"the source tree and the newest published release are both "
            f"{__version__}, so rendering one cannot be told apart from rendering "
            "the other. That is the state right after a release; the assertion "
            "below re-arms at the next version bump."
        )
    assert _render_template("{{ shipgate_version }}") != __version__, (
        "the helper rendered this tree's version where the newest published "
        "release belongs (#506)."
    )


#: A braced set literal, the one shape that is unambiguously a surface saying
#: "these are the values" — ``decision ∈ {"blocked", "review_required", …}``.
#: A comma- or slash-joined run is *not* enough: "the `blocked`/`review_required`
#: decisions" and "fails CI on `blocked`, `review_required`, `insufficient_evidence`"
#: are correct partial statements, and a rule that flagged them would force
#: prose to be reworded to satisfy a test rather than a reader.
_SET_LITERAL = re.compile(r"\{[^{}\n]{0,300}\}")

_ALL_VOCABULARY_TOKENS: frozenset[str] = frozenset(MERGE_VERDICTS) | frozenset(
    RELEASE_DECISIONS
)


def _first_column_sets(text: str) -> list[set[str]]:
    """Every Markdown table whose first column enumerates an engine vocabulary.

    The other shape a surface uses to state a set, and the only one the human
    entry path uses: a reference table with one row per verdict and a *Meaning*
    / *Next action* column beside it. #498 put the reader in front of those two
    tables, and the braced-literal reader below cannot see either — so a table
    that dropped ``unknown`` would teach a reader four of five cases while the
    registry claimed exact vocabulary parity. That is this guard's own failure,
    wearing Markdown instead of braces.

    The header row is skipped: it names the column, not a member. The trailing
    newline is optional, because a table that ends the file has none and its
    last row is still a row — requiring one dropped the final verdict and
    failed a document that was correct.
    """

    sets: list[set[str]] = []
    for block in re.findall(r"(?:^\|.*\|[ \t]*(?:\n|\Z))+", text, flags=re.M):
        rows = [
            [cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in block.splitlines()
        ]
        members = {
            row[0].strip().strip("`*_").strip()
            for row in rows[1:]
            if row and row[0].strip() and set(row[0].strip()) - set("-: ")
        }
        if len(members & _ALL_VOCABULARY_TOKENS) >= 2:
            sets.append(members)
    return sets


def documented_vocabulary_sets(text: str) -> list[set[str]]:
    """Every literal that reads as a statement of an engine vocabulary.

    Two shapes, because the surfaces use both: a braced set —
    ``decision ∈ {"blocked", …}`` — and a Markdown reference table with one row
    per value. A comma- or slash-joined *run* is neither.

    **All** members come back, including ones the engine does not define. An
    earlier version projected each literal onto the expected values before
    comparing, which made an invented verdict vanish: adding ``needs_a_wizard``
    to the setup prompt's otherwise-complete release-decision set still compared
    equal, so a surface could advertise a value the engine never emits while the
    registry claimed exact vocabulary parity.

    A literal is a candidate when two or more of its members are engine tokens.
    Membership in *which* vocabulary is then the caller's comparison, so a
    literal mixing the two fails rather than being skipped by both — the
    skip was the other half of the same fail-open.
    """

    sets: list[set[str]] = []
    for match in _SET_LITERAL.finditer(text):
        members = {
            member.strip().strip("`\"'").strip()
            for member in match.group(0)[1:-1].split(",")
        }
        members.discard("")
        if len(members & _ALL_VOCABULARY_TOKENS) < 2:
            continue
        sets.append(members)
    sets.extend(_first_column_sets(text))
    return sets


_MERGE_VERDICT_COMPARISON = re.compile(
    r"""merge_verdict\s*[=!]=\s*['"]([a-z_]+)['"]"""
)


def _surfaces_proven_by(test_name: str) -> list[Surface]:
    return [
        surface
        for surface in SURFACES
        if any(test_name in names for names in surface.claims.values())
    ]


def _vocabulary_surface_files() -> list[Any]:
    return [
        pytest.param(path, id=str(path.relative_to(REPO_ROOT)))
        for surface in _surfaces_proven_by(
            "test_surface_enumerations_match_the_engine_vocabulary"
        )
        for path in _surface_files(surface, (".md", ".yml", ".yaml"))
    ]


@pytest.mark.parametrize("path", _vocabulary_surface_files())
def test_surface_enumerations_match_the_engine_vocabulary(path: Path):
    """A surface that spells the engine's vocabulary as a set must spell all of it.

    Listing four of five teaches a reader to handle four cases, and the dropped
    one is what their workflow then falls through on. A passing mention is left
    alone — that is a reference, not a claim about the set.

    The same test catches a stale literal from the other side: a workflow that
    compares ``merge_verdict`` against a token the engine never emits gates on a
    condition that can never be true.
    """

    text = _rendered(path)
    relpath = path.relative_to(REPO_ROOT)
    accepted = (set(MERGE_VERDICTS), set(RELEASE_DECISIONS))
    for listed in documented_vocabulary_sets(text):
        assert listed in accepted, (
            f"{relpath} spells a verdict set as {sorted(listed)}, which is "
            f"neither MERGE_VERDICTS {sorted(MERGE_VERDICTS)} nor "
            f"RELEASE_DECISIONS {sorted(RELEASE_DECISIONS)}. "
            f"Not in either: {sorted(listed - set(MERGE_VERDICTS) - set(RELEASE_DECISIONS))}. "
            f"Missing from the nearest match: "
            f"{sorted(min(accepted, key=lambda v: len(v ^ listed)) - listed)}."
        )
    for token in set(_MERGE_VERDICT_COMPARISON.findall(text)):
        assert token in set(MERGE_VERDICTS), (
            f"{relpath} compares merge_verdict against {token!r}, which the "
            "engine never emits, so the condition can never be true."
        )


def test_vocabulary_guard_is_not_vacuous():
    """Both halves of the guard must find something to check.

    A regex that matches nothing reads exactly like a regex that found no
    problem. The first draft of this module shipped such a scan — it looked for
    ``merge_verdict == "…"`` in Python across seven surface roots and matched in
    none of them.
    """

    literals = 0
    comparisons = 0
    for surface in _surfaces_proven_by(
        "test_surface_enumerations_match_the_engine_vocabulary"
    ):
        for path in _surface_files(surface, (".md", ".yml", ".yaml")):
            text = _rendered(path)
            literals += len(documented_vocabulary_sets(text))
            comparisons += len(_MERGE_VERDICT_COMPARISON.findall(text))
    assert literals >= 4, (
        f"only {literals} vocabulary set literals found on the surfaces that "
        "claim to state one; the setup prompt spells the release decisions in "
        "four shipped copies."
    )
    assert comparisons >= 1, (
        "no `merge_verdict == '…'` comparison found on any registered surface, "
        "so that half of the guard is checking nothing."
    )


def _vocabulary_set_verdicts(text: str) -> list[bool]:
    """Whether each candidate set in ``text`` is one the guard accepts."""

    accepted = (set(MERGE_VERDICTS), set(RELEASE_DECISIONS))
    return [listed in accepted for listed in documented_vocabulary_sets(text)]


def test_vocabulary_reader_judges_a_set_by_all_of_its_members():
    """Negative controls, including the two fail-open shapes review found.

    An extra unsupported value used to vanish, because each literal was
    projected onto the expected vocabulary before being compared; and a literal
    mixing the two vocabularies was skipped by both, so it was checked by
    neither. Both now fail.
    """

    complete = '`decision` ∈ `{"blocked", "review_required", "insufficient_evidence", "passed"}`'
    assert documented_vocabulary_sets(complete) == [set(RELEASE_DECISIONS)]
    assert _vocabulary_set_verdicts(complete) == [True]

    # A complete, valid set plus one value the engine never emits.
    invented = (
        '{"blocked", "review_required", "insufficient_evidence", "passed", '
        '"needs_a_wizard"}'
    )
    assert documented_vocabulary_sets(invented) == [
        set(RELEASE_DECISIONS) | {"needs_a_wizard"}
    ]
    assert _vocabulary_set_verdicts(invented) == [False]

    # Short, and mixed. Neither may pass, and neither may be skipped.
    assert _vocabulary_set_verdicts('{"blocked", "review_required", "passed"}') == [False]
    assert _vocabulary_set_verdicts('{"mergeable", "passed"}') == [False]

    # A Markdown reference table states the set too, and its header row is a
    # column name rather than a member. This is the only shape the human entry
    # path uses; before #498 taught the reader about it, both of that surface's
    # tables were invisible here.
    table = (
        "| Merge verdict | Meaning |\n"
        "| --- | --- |\n"
        + "".join(f"| `{verdict}` | … |\n" for verdict in MERGE_VERDICTS)
    )
    assert documented_vocabulary_sets(table) == [set(MERGE_VERDICTS)]
    assert _vocabulary_set_verdicts(table) == [True]
    short_table = table.replace("| `unknown` | … |\n", "")
    assert _vocabulary_set_verdicts(short_table) == [False]

    # A table whose first column is something else entirely is not a claim
    # about the vocabulary, however many verdicts appear in its other columns.
    assert (
        documented_vocabulary_sets(
            "| Output | Meaning |\n"
            "| --- | --- |\n"
            "| `decision` | `blocked`, `review_required`, `passed` |\n"
            "| `merge_verdict` | `mergeable`, `blocked` |\n"
        )
        == []
    )

    # A passing mention, and a correct partial statement in prose, are not
    # claims about the set.
    assert documented_vocabulary_sets("treat it as review_required.") == []
    assert (
        documented_vocabulary_sets(
            "fails CI on `blocked`, `review_required`, `insufficient_evidence`"
        )
        == []
    )
    # The complete merge-verdict set is accepted on its own terms, not read as
    # an over-long release-decision set.
    assert _vocabulary_set_verdicts("{" + ", ".join(MERGE_VERDICTS) + "}") == [True]


# --------------------------------------------------------------------------
# placeholder_ownership — who may fill a manifest placeholder.
# --------------------------------------------------------------------------

#: Phrases the engine itself uses when it routes a placeholder to a person. A
#: surface that names a human-owned field must quote one of them, so a reader
#: gets the same answer from the prompt and from the tool. Asserted below to be
#: substrings of the engine's own message, which is what makes this a binding
#: rather than an independent paraphrase that can drift.
ENGINE_HUMAN_OWNERSHIP_PHRASES: tuple[str, ...] = (
    "must be supplied by a human",
    "Shipgate never invents",
    "a declaration nobody made",
)

#: Manifest paths a distribution surface is likely to name. Their owner comes
#: from the engine, never from this list. Dotted paths only: a bare block name
#: like ``permissions`` reads as ordinary prose (``control.permissions.edit``),
#: and a rule that fired on it would flag the sentences that *do* route
#: correctly. The blanket-instruction rule below is what covers the rest.
NAMEABLE_PLACEHOLDER_PATHS: tuple[str, ...] = (
    "agent.name",
    "agent.declared_purpose",
    "agent.prohibited_actions",
    "project.name",
)

#: An instruction to fill placeholders *as a class* — "replace every CHANGE_ME",
#: "replace CHANGE_ME values". It names no field, so it cannot distinguish the
#: two owners, and the manifest has human-owned blocks in it. This is the exact
#: wording that shipped in the design-partner runbook and the Codex kit.
_BLANKET_PLACEHOLDER_INSTRUCTION = re.compile(
    r"\b(?:replace|resolve|fill(?:\s+in)?|set)\b[^.\n]{0,80}?\b(?:every|all|any)\b"
    r"[^.\n]{0,80}?CHANGE_ME"
    r"|\b(?:replace|resolve|fill(?:\s+in)?|set)\b[^.\n]{0,40}?`?CHANGE_ME`?\s+values",
    re.IGNORECASE,
)

#: How far after a mention the human-routing phrase may sit. One long paragraph.
_OWNERSHIP_WINDOW = 1200


def test_engine_ownership_phrases_come_from_the_engine():
    """The phrases above are the engine's words, not this test's."""

    for phrase in ENGINE_HUMAN_OWNERSHIP_PHRASES:
        assert phrase in _PLACEHOLDER_REVIEW_TAIL, (
            f"{phrase!r} is no longer in the message the CLI publishes when it "
            "routes a placeholder to a human. The engine reworded, so every "
            "surface quoting it has to be re-checked — update both together."
        )


def _routed(text: str, start: int) -> bool:
    window = text[start : start + _OWNERSHIP_WINDOW]
    return any(phrase in window for phrase in ENGINE_HUMAN_OWNERSHIP_PHRASES)


def human_owned_mentions_without_routing(text: str) -> list[str]:
    """Every way this text hands a human-owned placeholder to a coding agent.

    Two shapes, because the surfaces used both. Naming the field
    (``agent.declared_purpose``) and naming the class (``replace every
    CHANGE_ME``) are the same instruction; only the first is greppable, and the
    second is the one that shipped in the design-partner runbook.
    """

    unrouted: list[str] = []
    for field in NAMEABLE_PLACEHOLDER_PATHS:
        if placeholder_owner(field) != "human":
            continue
        for match in re.finditer(rf"\b{re.escape(field)}\b", text):
            if not _routed(text, match.start()):
                unrouted.append(f"{field} at offset {match.start()}")
                break
    for match in _BLANKET_PLACEHOLDER_INSTRUCTION.finditer(text):
        if not _routed(text, match.start()):
            unrouted.append(
                f"blanket placeholder instruction at offset {match.start()}: "
                f"{match.group(0)!r}"
            )
    return unrouted


def _placeholder_surfaces() -> list[Path]:
    """Every Markdown file on a surface that claims ``placeholder_ownership``.

    Deliberately *not* filtered to files containing the literal ``CHANGE_ME``.
    That filter was the first draft's, and it made the guard vacuous for the
    shape it most needed to catch: a prompt that says "set
    `agent.declared_purpose` from the README" without ever writing the
    placeholder literal drops out of the parametrisation entirely. A guard
    scoped to one spelling is no guard for any other.
    """

    return [
        path
        for surface in SURFACES
        if "placeholder_ownership" in surface.claims
        for path in _surface_files(surface, (".md",))
    ]


@pytest.mark.parametrize(
    "path", _placeholder_surfaces(), ids=lambda p: str(p.relative_to(REPO_ROOT))
)
def test_surface_routes_human_owned_placeholders_to_a_human(path: Path):
    """Purpose, effect, authority and binding are a person's to declare.

    ``init`` already routes them: while one is unresolved it returns
    ``control.next_action.actor: "human"`` and ``permissions.edit: false``. A
    bundled prompt that tells the coding agent to derive
    ``agent.declared_purpose`` from the README contradicts the gate it is
    installing — and the surface is the copy the agent actually reads.
    """

    unrouted = human_owned_mentions_without_routing(path.read_text(encoding="utf-8"))
    assert not unrouted, (
        f"{path.relative_to(REPO_ROOT)} names human-owned manifest fields "
        f"without routing them to a person: {unrouted}. The engine's own "
        f"wording is: {_PLACEHOLDER_REVIEW_TAIL.strip()}"
    )


def test_placeholder_ownership_guard_is_not_vacuous():
    """The scan must find human-owned fields to have an opinion about.

    Widening it to every Markdown file on the surface removed the ``CHANGE_ME``
    filter but could just as easily have left it with nothing to look at. Seven
    files name ``agent.declared_purpose``; if a rewording drops that below the
    handful the shipped prompts carry, this is the row that says so rather than
    the guard quietly passing on an empty set.
    """

    human = [
        field
        for field in NAMEABLE_PLACEHOLDER_PATHS
        if placeholder_owner(field) == "human"
    ]
    assert human, "no human-owned field in the scanned vocabulary"
    mentions = sum(
        len(re.findall(rf"\b{re.escape(field)}\b", path.read_text(encoding="utf-8")))
        for path in _placeholder_surfaces()
        for field in human
    )
    assert mentions >= 5, (
        f"only {mentions} human-owned field mentions across the surfaces that "
        "claim placeholder_ownership; the setup prompt names "
        "agent.declared_purpose in four shipped copies, and the runbook and both "
        "recipe pages name it too."
    )


def test_placeholder_routing_check_catches_a_blanket_instruction():
    """Negative control: the wording that was actually shipped must fail."""

    shipped_before = (
        "Replace every CHANGE_ME value in shipgate.yaml using the agent's "
        "system prompt, README, main agent module, or owner-provided context. "
        "Set agent.declared_purpose from the repository."
    )
    assert human_owned_mentions_without_routing(shipped_before)
    repaired = shipped_before + (
        " agent.declared_purpose must be supplied by a human."
    )
    assert not human_owned_mentions_without_routing(repaired)


def test_agent_owned_placeholders_are_not_routed_to_a_human():
    """The rule is ownership, not caution.

    Sending ``agent.name`` to a person stops a turn for work the agent owns,
    which is the failure in the other direction and just as real.
    """

    assert placeholder_owner("agent.name") == "coding_agent"
    assert not human_owned_mentions_without_routing(
        "Replace agent.name with the agent's actual role, read from the source."
    )


#: The engine's own words when it drops locations from the routing prose. A
#: surface that teaches a reader to act on `why` has to say this happens, or it
#: teaches a partition the payload does not support. Asserted below to be the
#: engine's string rather than a paraphrase, the same way the ownership phrases
#: are.
_ELISION_MARKER = "more in placeholders[]"


def test_the_elision_marker_comes_from_the_engine():
    """The phrase above is what `_placeholder_review_why` actually writes."""

    from agents_shipgate.cli.setup_control import _placeholder_review_why

    crowded = _placeholder_review_why(
        [
            {"path": f"agent.prohibited_actions[{index}]", "current": "CHANGE_ME",
             "line": 10 + index}
            for index in range(12)
        ],
        "shipgate.yaml",
    )
    assert _ELISION_MARKER in crowded, (
        "the engine no longer says "
        f"{_ELISION_MARKER!r} when it drops locations from the routing prose. "
        "Every surface warning a reader about that elision has to be re-checked "
        "— update both together."
    )


#: Naming the bounded prose field is what puts a surface in scope. `actor` is a
#: turn-level signal and does not elide; `why` is the sentence that does. A
#: surface enumerating the human-owned fields by name, as the setup prompts and
#: the runbook do, is not deriving ownership from it and is not in scope.
_BOUNDED_PROSE_FIELDS = ("next_action.why", "`why`")


def _routing_prose_surfaces() -> list[Path]:
    """Surface files that tell a reader to act on the routing prose itself."""

    return [
        path
        for path in _placeholder_surfaces()
        if "placeholders[]" in (text := path.read_text(encoding="utf-8"))
        and any(field in text for field in _BOUNDED_PROSE_FIELDS)
    ]


@pytest.mark.parametrize(
    "path", _routing_prose_surfaces(), ids=lambda p: str(p.relative_to(REPO_ROOT))
)
def test_surfaces_say_the_routing_prose_elides(path: Path):
    """`why` is where to start, not what is yours.

    It is fitted to the envelope's prose budget: seven unresolved declarations
    produce three named paths and ``and 4 more in placeholders[]``, and the four
    it dropped are human-owned too. A surface that says "the fields `why` names
    go to a person, the rest are yours" therefore hands real declarations to the
    coding agent — the fail-open this document's ownership rule exists to
    prevent, reintroduced by the sentence that fixed it (#498 review).
    """

    assert _ELISION_MARKER in path.read_text(encoding="utf-8"), (
        f"{path.relative_to(REPO_ROOT)} tells a reader to act on "
        "`control.next_action` without saying that its prose elides locations "
        f"({_ELISION_MARKER!r}). Absence from that sentence grants a coding "
        "agent nothing; say so, or stop routing on it."
    )


def test_routing_prose_guard_is_not_vacuous():
    """Something must be teaching the routing for this rule to have a subject."""

    assert _routing_prose_surfaces(), (
        "no registered surface names both `control.next_action` and "
        "`placeholders[]`, so this guard is checking nothing."
    )


# --------------------------------------------------------------------------
# executable_pin — a ref a reader will actually run.
# --------------------------------------------------------------------------
#
# `tests/test_adopter_pins_resolve.py` owns everything `init` *emits*: it
# renders the workflow and every `--agent-instructions` target and sweeps them.
# This checks the other half — the pins **committed** under a registered
# surface, found by path rather than from a list, so a CI example or a runbook
# added later is covered without anyone remembering to enumerate it. The shapes
# are imported rather than restated; a second copy of them here is the defect
# this module was written to catch.

#: ``pip install -U "agents-shipgate>=X.Y"`` — a *floor*, not a pin, so the rule
#: is reachability rather than equality. Not one of #506's shapes because
#: nothing `init` emits carries one; the design-partner runbook does.
INSTALL_FLOOR_PATTERN = re.compile(r"agents-shipgate>=(\d+(?:\.\d+){1,2})")


def _release(version: str) -> tuple[int, ...]:
    """A dotted version as a comparable 3-tuple; ``0.15`` is ``(0, 15, 0)``."""

    components = re.split(r"[.]", version)[:3]
    assert all(part.isdigit() for part in components), (
        f"{version!r} is not a plain release version. Install floors are "
        "compared against the published release, which is a stable tag."
    )
    return tuple([int(part) for part in components] + [0] * (3 - len(components)))


def unresolvable_pins(text: str) -> list[tuple[str, str]]:
    """Every pin or floor in ``text`` a reader could not resolve today.

    A pin must name the published release; a floor must be at or below it. Both
    fail the same way for the reader — the install errors — so both are
    reported. Reader blanks (``@v<NEW>``) are the prompts teaching an adopter
    which line to edit, and #506 enumerates them rather than pattern-matching
    them, so an allowlist here cannot drift from that one.
    """

    found: list[tuple[str, str]] = []
    for label, pattern, _why in PIN_SHAPES:
        for match in pattern.finditer(text):
            value = match.group(1)
            if value in READER_BLANK_REFS:
                continue
            if value != _expected(label):
                found.append((label, value))
    for match in INSTALL_FLOOR_PATTERN.finditer(text):
        if _release(match.group(1)) > _release(LATEST_PUBLISHED_VERSION):
            found.append(("pip floor", match.group(1)))
    for match in PRE_COMMIT_REV_PATTERN.finditer(text):
        value = match.group(1)
        if value in READER_BLANK_REFS or value == f"v{LATEST_PUBLISHED_VERSION}":
            continue
        found.append(("pre-commit rev", value))
    return found


#: Refs a committed example deliberately leaves unpinned, and the ref it uses.
#: ``@main`` resolves — it is a branch — so this is not #506's defect, and it is
#: the alternative #497 allows: "a resolvable supported path **or an explicit
#: version/contract incompatibility**". None is excused today:
#: ``examples/github-actions/10-check-run-annotations.yml`` targeted ``@main``
#: while ``check_run_policy`` postdated the newest release, and has pinned the
#: newest published release since ``v1.0.0`` carried it.
#:
#: Enumerated, never inferred, for the same reason #506 enumerates reader
#: blanks: an allowlist that guessed at "looks deliberate" is one bad guess away
#: from excusing a silent ``@main`` somewhere nobody meant it.
DECLARED_UNPINNED_REFS: dict[str, str] = {}


def test_declared_unpinned_refs_explain_themselves():
    """An exception is only an exception if the file says why, in the file.

    Both ends are held: the ref named here is the one actually present, and the
    file states the incompatibility that makes pinning impossible. An entry that
    stopped being true would otherwise go on excusing whatever the file now says.
    """

    for relpath, ref in DECLARED_UNPINNED_REFS.items():
        path = REPO_ROOT / relpath
        assert path.is_file(), f"{relpath} is listed but does not exist"
        text = path.read_text(encoding="utf-8")
        assert f"agents-shipgate@{ref}" in text, (
            f"{relpath} is excused for `@{ref}`, which it does not use."
        )
        assert f"newer than v{LATEST_PUBLISHED_VERSION}" in text, (
            f"{relpath} leaves a ref unpinned without stating which capability "
            f"postdates v{LATEST_PUBLISHED_VERSION}. An unexplained `@{ref}` is "
            "the unpinned-ref defect, not an exception to it."
        )
        assert "After release, pin" in text, (
            f"{relpath} must say what to do once a release carries the feature, "
            "or the exception has no end."
        )


def _pin_bearing_paths() -> list[Path]:
    """Every registered surface file that names a version a reader would run."""

    paths: list[Path] = []
    for surface in SURFACES:
        if "executable_pin" not in surface.claims:
            continue
        for path in _surface_files(surface, (".md", ".yml", ".yaml", ".json", ".txt")):
            rendered = _rendered(path)
            if (
                any(pattern.search(rendered) for _label, pattern, _why in PIN_SHAPES)
                or INSTALL_FLOOR_PATTERN.search(rendered)
                or PRE_COMMIT_REV_PATTERN.search(rendered)
            ):
                paths.append(path)
    return paths


@pytest.mark.parametrize(
    "path", _pin_bearing_paths(), ids=lambda p: str(p.relative_to(REPO_ROOT))
)
def test_executable_pin_resolves_in_a_published_channel(path: Path):
    """A ref a stranger executes must exist on the day it is written.

    That is strictly stronger than reproducibility-by-pinning and implies it. A
    pin to the emitting build is reproducible and still 404s for the whole
    window in which the tree is ahead of the newest tag — 56 days, at the point
    #506 was filed.
    """

    relpath = str(path.relative_to(REPO_ROOT))
    declared = DECLARED_UNPINNED_REFS.get(relpath)
    offenders = [
        (label, value)
        for label, value in unresolvable_pins(_rendered(path))
        if not (label == "action ref" and value == declared)
    ]
    assert not offenders, (
        f"{path.relative_to(REPO_ROOT)} names "
        + ", ".join(f"{label} {value}" for label, value in offenders)
        + f"; the newest published release is {LATEST_PUBLISHED_VERSION}. Name a "
        "published ref, or mark the route as the preview channel it is — see "
        "docs/distribution-surfaces.md § Release channels."
    )


def test_pin_scanner_catches_a_seeded_wrong_ref():
    """Negative control: a wrong ref, and a wrong package version beside a good ref.

    The second case is the one a ref-only scanner misses: `action.yml` installs
    `agents-shipgate==${{ inputs.shipgate_version }}`, so a workflow can pass
    Action-ref resolution and then fail at `pip install`.
    """

    assert unresolvable_pins("uses: ThreeMoonsLab/agents-shipgate@v9.9.9") == [
        ("action ref", "v9.9.9")
    ]
    assert not unresolvable_pins(
        f"uses: ThreeMoonsLab/agents-shipgate@v{LATEST_PUBLISHED_VERSION}"
    )
    good_ref_bad_version = (
        f"      - uses: ThreeMoonsLab/agents-shipgate@v{LATEST_PUBLISHED_VERSION}\n"
        "        with:\n"
        "          shipgate_version: '9.9.9'\n"
    )
    assert unresolvable_pins(good_ref_bad_version) == [
        ("shipgate_version input", "9.9.9")
    ]
    # A reader blank is a blank, not a bad ref.
    assert not unresolvable_pins("uses: ThreeMoonsLab/agents-shipgate@v<NEW>")


def test_pin_scanner_catches_an_unreachable_install_floor():
    """A floor is judged reachable, not equal — a pin's rule would misread it."""

    assert not unresolvable_pins('pip install -U "agents-shipgate>=0.15"')
    assert not unresolvable_pins('pip install -U "agents-shipgate>=0.13"')
    assert unresolvable_pins('pip install -U "agents-shipgate>=9.9"') == [
        ("pip floor", "9.9")
    ]
    assert _release("0.15") == (0, 15, 0) == _release("0.15.0")


def test_pin_scanner_catches_a_stale_pre_commit_rev():
    """Negative control for the `rev:` of a pre-commit consumer example (#796).

    `.pre-commit-hooks.yaml` named `v0.12.0` and two docs named `v1.0.0` while
    the published release moved to `v1.2.0`, because no pin shape looked at a
    `rev:` line. The repo URL anchors the match, so another project's `rev:` is
    not judged, and the `rev: v<NEW>` blank the upgrade prompt prints is not a
    ref.
    """

    current = f"v{LATEST_PUBLISHED_VERSION}"
    repo = "https://github.com/ThreeMoonsLab/agents-shipgate"
    assert unresolvable_pins(f"- repo: {repo}\n  rev: v0.12.0\n") == [
        ("pre-commit rev", "v0.12.0")
    ]
    # The example inside the hook manifest's header comment.
    assert unresolvable_pins(f"#     - repo: {repo}\n#       rev: v1.0.0\n") == [
        ("pre-commit rev", "v1.0.0")
    ]
    assert unresolvable_pins(f"- repo: {repo}\n  rev: main\n") == [
        ("pre-commit rev", "main")
    ]
    assert not unresolvable_pins(f"- repo: {repo}\n  rev: {current}\n")
    assert not unresolvable_pins(f"- repo: {repo}\n  rev: v<NEW>\n")
    assert not unresolvable_pins(
        "- repo: https://github.com/astral-sh/ruff-pre-commit\n  rev: v0.12.0\n"
    )


#: The files that carried a stale pre-commit `rev:` when #796 was filed. The
#: sweep below is repo-wide; this only keeps it from going vacuous if all three
#: were reworded away from the pattern.
_PRE_COMMIT_REV_FILES = (
    ".pre-commit-hooks.yaml",
    "docs/integrations.md",
    "examples/pre-commit/README.md",
)


def _pre_commit_rev_files() -> dict[str, list[str]]:
    """Every tracked file that names a `rev:` for this repository, and the revs.

    Repository-wide rather than per registered surface: `docs/integrations.md`
    is not a registered surface and still tells a reader which tag to clone.
    `CHANGELOG.md` is history; it may quote a tag a release once recommended.
    """

    found: dict[str, list[str]] = {}
    for rel in _tracked_files():
        if rel == "CHANGELOG.md":
            continue
        try:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        revs = [m.group(1) for m in PRE_COMMIT_REV_PATTERN.finditer(text)]
        if revs:
            found[rel] = revs
    return found


def test_every_pre_commit_example_rev_names_the_published_release():
    """A `rev:` a reader pastes into `.pre-commit-config.yaml` must be a real tag.

    #796: the hook manifest's own example said `v0.12.0` and two docs said
    `v1.0.0` after `v1.2.0` was published, outside every existing pin check.
    The release runbook's step 8 needs no list of these: this fails once per
    file until each moves with `LATEST_PUBLISHED_VERSION`.
    """

    found = _pre_commit_rev_files()
    missing = [rel for rel in _PRE_COMMIT_REV_FILES if rel not in found]
    assert not missing, (
        f"{missing} no longer carry a pre-commit `rev:` example this sweep can "
        "see; the sweep over them is vacuous. Update _PRE_COMMIT_REV_FILES if "
        "the example moved."
    )
    expected = f"v{LATEST_PUBLISHED_VERSION}"
    offenders = [
        f"{rel}: rev {rev!r}"
        for rel, revs in sorted(found.items())
        for rev in revs
        if rev != expected and rev not in READER_BLANK_REFS
    ]
    assert not offenders, (
        f"pre-commit examples name a ref other than the published release "
        f"{expected}: {offenders}. pre-commit clones this tag; move it with "
        "the other pins (docs/release-runbook.md step 8)."
    )


#: The files that fetched the zero-install detector from `main` when #1032 was
#: filed. The sweep below is repo-wide; this only keeps it from going vacuous
#: if every one of them were reworded away from the URL.
_DETECTOR_FETCH_FILES = (
    ".cursorrules",
    ".well-known/agents-shipgate.json",
    "README.md",
    "docs/ai-search-summary.md",
    "docs/quickstart.md",
    "docs/zero-install.md",
    "llms.txt",
    "tools/shipgate-detect.py",
)


def _detector_fetch_refs() -> dict[str, list[str]]:
    """Every tracked file that fetches the detector by URL, and the refs it names.

    Repository-wide rather than per registered surface: `llms.txt`,
    `.cursorrules` and `.well-known` are not registered surfaces and still tell
    a reader, or an agent, which detector to run. The changelogs are history.
    """

    [(_label, pattern, _why)] = [
        shape for shape in PIN_SHAPES if shape[0] == "detector fetch ref"
    ]
    found: dict[str, list[str]] = {}
    for rel in _tracked_files():
        if rel == "CHANGELOG.md" or rel.startswith("docs/changelog/"):
            continue
        try:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        refs = [match.group(1) for match in pattern.finditer(text)]
        if refs:
            found[rel] = refs
    return found


def test_every_detector_fetch_names_the_published_release():
    """The detector a page fetches is the one from the release it installs (#1032).

    `main` served a detector ahead of the published CLI, and the two disagreed
    on `.shipgate/openshell.json`. Step 8 of the release runbook needs no list
    of these: this fails once per file until each moves with the release.
    """

    found = _detector_fetch_refs()
    missing = [rel for rel in _DETECTOR_FETCH_FILES if rel not in found]
    assert not missing, (
        f"{missing} no longer fetch the detector by a URL this sweep can see; the "
        "sweep over them is vacuous. Update _DETECTOR_FETCH_FILES if the command moved."
    )
    expected = _expected("detector fetch ref")
    offenders = [
        f"{rel}: {ref!r}"
        for rel, refs in sorted(found.items())
        for ref in refs
        if ref != expected
    ]
    assert not offenders, (
        f"zero-install detector URLs name a ref other than the published release "
        f"{expected}: {offenders}. Move them with the other pins "
        "(docs/release-runbook.md step 8)."
    )


def test_pin_scanner_catches_a_detector_fetched_from_another_ref():
    """Negative control for the detector URL shape."""

    url = "https://raw.githubusercontent.com/ThreeMoonsLab/agents-shipgate/{}/tools/shipgate-detect.py"
    current = f"v{LATEST_PUBLISHED_VERSION}"
    assert unresolvable_pins(f"curl -sSL {url.format('main')} \\") == [
        ("detector fetch ref", "main")
    ]
    assert unresolvable_pins(f'"zero_install_detector_url": "{url.format("v1.0.0")}"') == [
        ("detector fetch ref", "v1.0.0")
    ]
    assert not unresolvable_pins(f"`curl -sSL {url.format(current)} | python3 - --json`")
    # Another file at `main`, or another project's detector, is not this pin.
    assert not unresolvable_pins(
        "https://raw.githubusercontent.com/ThreeMoonsLab/agents-shipgate/main/docs/triggers.json"
    )
    assert not unresolvable_pins(
        "https://raw.githubusercontent.com/example/other/main/tools/shipgate-detect.py"
    )


def test_the_committed_sweep_adds_files_the_emitted_sweep_cannot_see():
    """This module earns its place only where #506's does not reach.

    #506 renders what `init` writes; these are files a reader opens in the
    repository, which that sweep never sees. If this set ever empties, the
    scanner here is redundant and should go.
    """

    scanned = {str(path.relative_to(REPO_ROOT)) for path in _pin_bearing_paths()}
    committed_only = {rel for rel in scanned if rel.startswith(("examples/", "docs/"))}
    assert committed_only, (
        "no committed-only surface carries a pin any more; #506's emitted sweep "
        "would then cover everything this scanner does."
    )


# --------------------------------------------------------------------------
# contract_floor — a floor the named build can actually reach.
# --------------------------------------------------------------------------
#
# The prompts' floor is no longer a literal to scan for. #506 made it a rendered
# statement — `contract_floor_prose` decides, in one place, whether the release
# the prompt pins reports the floor the prompt demands, and writes the honest
# sentence either way — and `test_adopter_pins_resolve.py` proves it against the
# tag. This module had a regex scan for the older prose; it is deleted rather
# than kept beside the real rule, and the registry points the claim at the test
# that owns it.
#
# What remains here is the one surface #506 does not render: the design-partner
# runbook states, in a channel table a human reads, which contract the published
# release implements. Nothing else checks that number.


#: A channel table's row for the published release: its *How a reader gets it*
#: cell, then the runtime contract it implements. Both surfaces that carry such
#: a table spell the row the same way, so one reader serves both.
_PUBLISHED_CHANNEL_ROW = re.compile(
    rf"\|\s*Published release `v{re.escape(LATEST_PUBLISHED_VERSION)}`\s*\|"
    rf"[^|]*\|\s*(\d+)\s*\|"
)


def _published_channel_contract(relpath: str) -> str:
    """The contract ``relpath``'s channel table says the published build implements."""

    text = (REPO_ROOT / relpath).read_text(encoding="utf-8")
    row = _PUBLISHED_CHANNEL_ROW.search(text)
    assert row, (
        f"{relpath} must carry a channel row for the published release "
        f"v{LATEST_PUBLISHED_VERSION} naming the contract it implements."
    )
    return row.group(1)


def test_runbook_channel_table_states_the_released_contract_correctly():
    """The design-partner runbook names one channel per partner, with its contract.

    It used to teach a v0.15.0 route that needed "runtime contract 14" — a
    number the named build does not reach and never did — while its read order
    named `control.state`, which that build does not emit at all.
    """

    relpath = "docs/design-partner-verifier-pilot.md"
    stated = _published_channel_contract(relpath)
    assert stated == LATEST_PUBLISHED_CONTRACT_VERSION, (
        f"the runbook says the published release implements contract "
        f"{stated}; agents_shipgate.published_release records "
        f"{LATEST_PUBLISHED_CONTRACT_VERSION}."
    )


#: The ``--format`` the human entry path teaches for ``shipgate check``. The
#: value is the engine's, not this test's: it is the one the installed CLI
#: documents, and the guard below reads what the *published* build accepts out
#: of the tag rather than trusting either.
_TAUGHT_CHECK_FORMAT = "agent-boundary-json"


def _published_check_formats(tag: str | None = None) -> frozenset[str]:
    """The ``--format`` values ``check`` accepts in the newest published release.

    Read out of the tag, the way #506 reads that release's ``CONTRACT_VERSION``
    rather than asserting about it. The number this guard exists for is the
    *difference*: this tree accepts three, ``v0.15.0`` accepts one, and the
    entry path told a reader to install ``v0.15.0`` and then run a ``--format``
    that build rejects outright — an unresolvable pin's exact failure, spelled
    as a flag instead of a version.

    ``tag`` reads an earlier release instead, for the non-vacuity witness below.
    """

    tag = tag or f"v{LATEST_PUBLISHED_VERSION}"
    relpath = "src/agents_shipgate/cli/check.py"
    result = subprocess.run(
        ["git", "show", f"{tag}:{relpath}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:  # pragma: no cover - shallow or tagless checkout
        pytest.skip(
            f"Could not read {relpath} at {tag}: {result.stderr.strip()}. "
            "The job needs `fetch-depth: 0` and `fetch-tags: true`."
        )
    module = ast.parse(result.stdout)
    accepted: set[str] = set()
    for node in ast.walk(module):
        # `format_ != "codex-boundary-json"` / `format_ == "agent-json"` and the
        # `typer.Option("codex-boundary-json", "--format", …)` default. Both
        # shapes name the value as a literal beside the option's own name, which
        # is what makes this readable without importing the release.
        if isinstance(node, ast.Compare) and _names_format(node.left):
            accepted.update(_format_literals(node.comparators, module))
        if isinstance(node, ast.Call) and any(
            isinstance(arg, ast.Constant) and arg.value == "--format" for arg in node.args
        ):
            accepted.update(
                arg.value
                for arg in node.args
                if isinstance(arg, ast.Constant)
                and isinstance(arg.value, str)
                and arg.value != "--format"
            )
    assert accepted, (
        f"read no `--format` value out of {tag}:{relpath}. The release spells "
        "the option differently from every shape this reader knows, so it is "
        "reporting 'no problem' while checking nothing — teach it the new shape "
        "rather than deleting the guard."
    )
    # `agent-json` is named at that tag only to reject it with a removal notice.
    return frozenset(accepted) - {"agent-json"}


def _names_format(node: ast.expr) -> bool:
    return isinstance(node, ast.Name) and node.id in {"format_", "format"}


def _format_literals(comparators: list[ast.expr], module: ast.Module) -> set[str]:
    """The string values ``format_`` is compared against, resolving one name.

    ``v0.15.0`` compares against literals; this tree writes
    ``format_ not in CHECK_FORMATS``, and the next release will be one or the
    other. A reader that understood only literals would return the option's
    default alone from such a release — a *partial* set, which is worse than an
    empty one: the emptiness assertion would not fire, and
    :func:`test_the_published_format_reader_sees_the_difference_it_exists_for`
    could no longer tell that the entry path's caveat had gone stale. So a name
    is resolved when its module-level binding is a set of string constants, and
    anything else raises rather than being read as "no values".
    """

    values: set[str] = set()
    for node in comparators:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            values.add(node.value)
        elif isinstance(node, ast.Name):
            values |= _module_level_string_set(node.id, module)
    return values


def _module_level_string_set(name: str, module: ast.Module) -> set[str]:
    """A module-level ``NAME = {"a", "b"}`` / ``frozenset({...})`` as a set.

    An unpacked ``*OTHER`` member is resolved the same way: ``v1.0.0`` spells
    ``CHECK_FORMATS = frozenset({*_CURRENT_BOUNDARY_FORMATS, "codex-boundary-json"})``.
    """

    for node in module.body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AnnAssign)
            else []
        )
        if not any(isinstance(t, ast.Name) and t.id == name for t in targets):
            continue
        value = node.value
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
            # `frozenset({...})` / `set({...})` — one argument, the literal.
            value = value.args[0] if len(value.args) == 1 else None
        if isinstance(value, ast.Set | ast.Tuple | ast.List):
            members: set[str] = set()
            for element in value.elts:
                if isinstance(element, ast.Constant) and isinstance(element.value, str):
                    members.add(element.value)
                elif isinstance(element, ast.Starred) and isinstance(element.value, ast.Name):
                    members |= _module_level_string_set(element.value.id, module)
                else:
                    break
            else:
                return members
        raise AssertionError(
            f"`{name}` is compared against `format_` in the published release, "
            "and it is not a module-level set of string literals this reader "
            "can resolve. Teach it that shape rather than letting the sweep "
            "return a partial set — a partial set passes the emptiness check "
            "and silently stops detecting a stale caveat."
        )
    raise AssertionError(
        f"`{name}` is compared against `format_` in the published release but "
        "has no module-level binding in the same file. The reader cannot say "
        "which values that build accepts; teach it where to look."
    )


def test_the_human_entry_path_states_what_the_published_build_provides():
    """The page that says "install this" must say what that build can do.

    Both halves failed at once before #498: the quickstart's first command was
    `check --format agent-boundary-json`, which `v0.15.0` rejects outright, and
    the read order it taught named `control.state`, which that build does not
    emit. Neither page mentioned a channel. A reader following it got an error
    from the build the same page told them to install.
    """

    stated = _published_channel_contract("docs/quickstart.md")
    assert stated == LATEST_PUBLISHED_CONTRACT_VERSION, (
        f"docs/quickstart.md says the published release implements contract "
        f"{stated}; agents_shipgate.published_release records "
        f"{LATEST_PUBLISHED_CONTRACT_VERSION}."
    )

    # Collapsed, because a hard-wrapped line is a formatting choice and not a
    # different claim; the first draft of this guard failed on its own README.
    readme = re.sub(r"\s+", " ", (REPO_ROOT / "README.md").read_text(encoding="utf-8"))
    assert (
        f"newest published release is `v{LATEST_PUBLISHED_VERSION}`" in readme
        and f"runtime contract `{LATEST_PUBLISHED_CONTRACT_VERSION}`" in readme
    ), (
        "README.md must name the newest published release and the contract it "
        f"implements (v{LATEST_PUBLISHED_VERSION}, contract "
        f"{LATEST_PUBLISHED_CONTRACT_VERSION}) beside its install step, so a "
        "reader learns which build they are about to get."
    )

    published = _published_check_formats()
    quickstart = re.sub(
        r"\s+", " ", (REPO_ROOT / "docs" / "quickstart.md").read_text(encoding="utf-8")
    )
    # Bounded, and non-greedy: over whitespace-collapsed text an unbounded
    # `[^\n]*` spans the whole file and backtracks to the last `--format`, so
    # the sweep would report one value however many the page teaches.
    taught_here = {
        match.group(1)
        for match in re.finditer(r"check[^`\n]{0,80}?--format\s+`?([a-z-]+)", quickstart)
    }
    assert taught_here, (
        "docs/quickstart.md no longer shows `check --format …` at all, so this "
        "half of the guard is checking nothing."
    )
    accepted_here = ", ".join(f"`--format {value}`" for value in sorted(published))
    for taught in sorted(taught_here - published):
        assert f"accepts only {accepted_here}" in quickstart, (
            f"docs/quickstart.md teaches `check --format {taught}`, which "
            f"v{LATEST_PUBLISHED_VERSION} does not accept (it takes "
            f"{sorted(published)}), without saying so. State it as "
            f"\"accepts only {accepted_here}\", or name the channel that provides "
            "it — see docs/distribution-surfaces.md § Release channels."
        )


#: An immutable release tag that accepts fewer ``check --format`` values than
#: this tree. Every release since ``v1.0.0`` carries the current option set, so
#: the newest release can no longer witness the difference the reader exists to
#: see; this tag can.
_FORMAT_READER_WITNESS_TAG = "v0.15.0"


def test_the_published_format_reader_sees_the_difference_it_exists_for():
    """Non-vacuous: the reader really does see a release that accepts less.

    A reader that returned the source tree's answer would pass the guard above
    on any page, which is the state #498 found. ``v1.0.0`` is the first release
    to carry the current option set, so the difference is now witnessed on an
    immutable earlier tag rather than by loosening the reader. The caveat half
    is held directly: once the published build accepts what the entry path
    teaches, the entry path's row for that build must stop saying otherwise.
    """

    from agents_shipgate.cli.check import CHECK_FORMATS

    witness = _published_check_formats(_FORMAT_READER_WITNESS_TAG)
    assert witness < set(CHECK_FORMATS), (
        f"{_FORMAT_READER_WITNESS_TAG} reads as accepting {sorted(witness)} and "
        f"this tree accepts {sorted(CHECK_FORMATS)}; a tag known to accept less "
        "reads as accepting no less, so the reader returns the tree's answer."
    )
    assert _TAUGHT_CHECK_FORMAT not in witness, (
        f"{_FORMAT_READER_WITNESS_TAG} reads as accepting {_TAUGHT_CHECK_FORMAT!r}, "
        "which that release rejects outright."
    )

    published = _published_check_formats()
    assert published, "no published --format value read"
    if _TAUGHT_CHECK_FORMAT in published:
        quickstart = (REPO_ROOT / "docs" / "quickstart.md").read_text(encoding="utf-8")
        row = next(
            (
                line
                for line in quickstart.splitlines()
                if line.startswith(f"| Published release `v{LATEST_PUBLISHED_VERSION}`")
            ),
            "",
        )
        assert "accepts only" not in row, (
            f"v{LATEST_PUBLISHED_VERSION} accepts {_TAUGHT_CHECK_FORMAT!r}, but "
            "docs/quickstart.md's channel row for that build still says it "
            "accepts only less. Remove that caveat."
        )


def test_resolvability_is_judged_offline():
    """This harness reads committed metadata, never the network (#497).

    ``release-tag-consistency`` already wrote down why the live check belongs to
    a push-triggered job rather than to the suite: the PyPI index is CDN-cached
    and lags publish by minutes, so a query here would false-fail right after a
    legitimate release. Pinning the property stops a later "just check PyPI"
    from turning a deterministic check into a flaky one.
    """

    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    networked = imported & {"urllib", "http", "socket", "requests", "httpx", "ftplib"}
    assert not networked, (
        f"the parity harness imports {sorted(networked)}. Resolvability is "
        "judged against committed release metadata; the live tag check belongs "
        "to .github/workflows/ci.yml's release-tag-consistency job."
    )
