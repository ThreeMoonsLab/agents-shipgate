# Development replay of SDK list handling · 2026-12-11 to 2026-12-12

**Six of 49 PRs have at least one stated change.** Of the 70 statements,
58 describe bindings in one PR. The new reader recovered two occurrences of
the same function change. Five older statements still lack evidence.
These are nonblind engineering checks. Q1 and Q2 await independent source
review. The frozen holdout was left unevaluated.

## What ran

The three-PR stack ends at
[705178c46e](https://github.com/ThreeMoonsLab/agents-shipgate/pull/1252).
The four local wheels below bear the source version 1.3.0 and contract 43.
Their SHA-256 digests distinguish the local changes.

- Optimized SDK with bounded lexical indexes, `6ba4d4954e4327ead48eaf1318e4575a40a86238aed4adbfc3e9cba25a14389b`
- Integrated SDK and ADK with factory-defined tools, `83d3915945d004de77bdc9f24495b54c869142b6abe66d6bd73d41ea0b47f118`
- Shared caller-limit exception, `1a672c3f51945f661eb60084c03c48da72ec1041678f29a34350f318dfbe16a0`
- Early refusal on unsafe helper parameters, `8f80f54d128061141b68649cfcddb85e1edfbf33317a0fb2bd855f2a72e346af`

The [released build](2026-11-08-04fc9ced.md) is a separate measurement.

| Reader | Results | Timed out | Compared | Partial | Not established | Stated rows | With caveats | Withheld |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Stack | 48 | 1 | 1 | 41 | 6 | 68 | 7 | 245 |
| Intermediate SDK | 46 | 3 | 1 | 39 | 6 | 70 | 9 | 243 |
| Optimized SDK | 49 | 0 | 1 | 42 | 6 | 70 | 9 | 243 |
| Integrated SDK and ADK | 49 | 0 | 1 | 42 | 6 | 70 | 9 | 243 |
| Shared caller-limit exception | 49 | 0 | 1 | 42 | 6 | 70 | 9 | 243 |
| Early refusal on unsafe helper parameters | 49 | 0 | 1 | 42 | 6 | 70 | 9 | 243 |

Every run used the same [49 pinned pairs](../development.json), default
scope, Python 3.12.13 and a 900-second limit per member. The stack timed
out on alliance-genome/agr_ai_curation #860. The intermediate run timed
out on #842, #858 and #860. The optimized SDK completed them in 495.9,
596.3 and 635.3 seconds. The integrated wheel took 391.0, 461.1 and
476.0 seconds. No prior result filled a timeout. The runs had three, five,
three, three, five and six workers respectively, with other local jobs running.
Use the timings as observations under load. All 46 common results of the
intermediate and optimized builds matched on both answer and presentation
IDs. All 49 pairs matched on the same two IDs before and after adding
the factory reader. The shared exception and parameter check each kept
both IDs on all 49 pairs. This comparison excludes engine metadata.
The parameter check can refuse early when a helper already uses an
argument in a way the reader cannot prove read-only. It leaves forwarding,
constructor ownership and strict container checks on the full path.

Under load the last wheel took 65.6 seconds to scan and 95.0 seconds
to compare the [dense 100-module fixture](../../perf/README.md#application-scaling).
A lighter repeat took 33.0 and 52.3 seconds, with identical comparison
bytes. In the dense 300-module test both commands exceeded 90 seconds.
The 60-second target remains open. No run establishes a hosted CI budget.

The factory change helps the paired fixtures, with no measured gain in
this sample. [Vesta #58](https://github.com/mezgoodle/Vesta/pull/58)
remains partial with no rows. Its caller census exceeds the candidate
bound. Its nested functions also capture runtime values, outside the
[factory proof](../../../docs/engineering/caller-supplied-agent-lists.md#functions-defined-inside-the-factory).

## Review against the stack

Fourteen PRs have at least one row. The median is zero. The optimized
reader states nine additions and 61 changes. No removal is stated.
Nine statements carry caveats. All 49 results validate against the
[application schema](../../../docs/application-comparison-schema.v0.5.json).

- [MIS_TALENT #7](https://github.com/Tiendat2703/MIS_TALENT/pull/7)
  now reports `load_and_validate` changed on both `Finance_Agent` and
  `Finance_Agent_Preflight`, plus `load_service_catalog` added on the
  latter. In `app/tools/FinanceAgent/tools.py:162–169` the list includes
  the changed function, spread at `app/Agent/financeAgent.py:100`.
  [#8](https://github.com/Tiendat2703/MIS_TALENT/pull/8) has the same
  recovered binding. An agent copy at `app/service/approval.py:428`
  still requires a caveat. Both answers are partial.
- [MIS_TALENT #6](https://github.com/Tiendat2703/MIS_TALENT/pull/6)
  retains two additions on Preflight. Its coverage explanation changed.
  In #5 the reason for withholding `prepare_finance_handoff` changed.
  Nine other PRs gained a cross-reference to the host comparison without
  a change to their rows.
- [attest #3](https://github.com/jpka/attest/pull/3) adds both memory
  tools. It is the sole `compared` result. The static comparison leaves
  their outbound reach unresolved. [ADK tutorial #9](https://github.com/cuppibla/adk_tutorial/pull/9)
  adds `update_plan` on `refiner_agent`.
- [O.R.I.O.N #126](https://github.com/VidulaWickramasinghe/O.R.I.O.N/pull/126)
  accounts for 16 statements on `api_main.py` and 14 each on `main.py`,
  `voice_main.py` and `wake_main.py`. Compare by source file as well as
  agent name, tool and direction to preserve these distinct bindings.

## Historical statements still withheld

Replaying the CRM and MIS_TALENT pairs at `0e58e6ff`, `86ed18ef` and
`7c160cfb` isolates the change to the caller-supplied list work in #963.
Of the [October 5 ledger's](2026-10-05-0e58e6ff.md) 74 stated rows,
69 remain stated. The other five still have named candidates.

| PR | Change in the earlier ledger | Evidence still missing |
|---|---|---|
| [CRM #5](https://github.com/kkmiecik-coder/CRM/pull/5) | `Wycena.wyslij_obraz` added | Shared list ownership and dynamic access at `e2e/replay.py:263,267` |
| CRM #5 | `Wycena.policz_wycene` changed | Same unresolved caller of the shared tool list |
| CRM #5 | `Wycena.policz_wysylke` changed | Same unresolved caller of the shared tool list |
| CRM #5 | `Wycena.znajdz_klienta` changed | Same unresolved caller of the shared tool list |
| [hepagent #72](https://github.com/xju2/hepagent/pull/72) | `Skilled Agent.request_slurm_interactive` changed | A clone replaces tools at `main.py:154` and the caller in `agents/cli_repl.py:473` remains unresolved |

## Repeat with a chosen build

Use the [offline replay procedure](../README.md#what-a-run-is). With a
clean installation of the chosen wheel, existing clones and a new output
directory, run the following from the repository root.

```sh
python benchmark/application-q2/run.py --engine "$ENGINE" \
  --corpus benchmark/application-q2/development.json --clones "$CLONES" \
  --out "$OUT" --jobs 3 --retain-run
python benchmark/application-q2/release_review.py sheet development "$OUT" > review.json
```

Keep the entire output directory, including failures. Give each scorer a
separate blank worksheet and preserve both readings. A human must check
the scope for omissions before a case qualifies.
