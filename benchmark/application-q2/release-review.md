# Application release evidence

The [October 6 application clause](https://github.com/ThreeMoonsLab/agents-shipgate/issues/830#issuecomment-6029851971)
governs application outreach. The host study retains its own V1 requirements.
The calculator performs arithmetic and checks file consistency. The owner
still verifies wheel provenance, installation isolation, scorer independence
and the source readings. Local files can be rewritten together. Preserve the
originals in the release evidence store.

## Before the release

Use only the development pins. A source run, local wheel or historical
ledger can help diagnose regressions. None qualifies as a released build.
Do not open the holdout for tuning. To prepare a development worksheet
after a retained run, set `DEV_RUN` to that output directory and run

```sh
python benchmark/application-q2/release_review.py sheet development "$DEV_RUN" > development-review.json
```

No score is inferred. Failed members stay in the sheet. If no release is
available at the December 13, 2026 checkpoint, record a dated shortfall on
#868 and #830 through the maintainer. Keep pending scores blank.

## At the designated release event

1. Use a clean environment for the approved PyPI wheel. Verify the exact
   download against PyPI and the release evidence. Retain the wheel, the
   install report, Python version, dependencies and OS. Set `ENGINE` to
   its absolute console script, `WHEEL` to that wheel, `CLONES` to the
   prepared clone directory and `ROOT` to a new evidence directory. Use
   the same installation and offline pins for both measurements.
2. Save `"$ENGINE" contract --json > "$ROOT/contract.json"`. Create
   `$ROOT/build.json` using the recorded evidence. The fields are
   `source` (the string `PyPI`), `clean_install` (boolean), `version`,
   `contract_version` (string), `contract_sha256`, `wheel_sha256`,
   `launcher_sha256` (each a lowercase hex digest of the exact file)
   and `engine_requirement_id` (the `sha256:…` string from a comparison
   by that installation). Compare that identity with both retained runs.
   A local checkout carrying the same version number cannot qualify.
3. Set `ROUND=first` and run each sample once. Retain every failure and
   inspect the run index even when the runner exits nonzero. Keep the two
   samples separate. After **at least 24 hours from completion** set
   `ROUND=repeat` and repeat the same commands once. Keep every original
   directory. The repeat checks reproducibility only. Do not rescore the
   holdout, change its members, or retry into a passing sample.

```sh
for SAMPLE in development holdout
do
    python benchmark/application-q2/run.py --engine "$ENGINE" \
        --corpus "benchmark/application-q2/$SAMPLE.json" --clones "$CLONES" \
        --out "$ROOT/$SAMPLE/$ROUND" --retain-run
done
```

4. Give each of two independent scorers a separate blank sheet per sample
   from `release_review.py sheet "$SAMPLE" "$ROOT/$SAMPLE/first"`. Save their
   private responses as `$ROOT/$SAMPLE/a.json` and `b.json`. Preserve the
   IDs in the generated files. Capture the exact text output with the same
   wheel and refs for the first-five-lines check. Bind that text and its
   hash to the private review. The summary digest identifies the JSON
   presentation and cannot independently verify what a reviewer saw.
5. Each scorer records their identifier, a level from `irrelevant`, `Q0`,
   `Q1`, `Q2` under the [source rubric](README.md#scoring-protocol),
   `source_lines` with both refs and the rationale, and explicit booleans
   for `false_complete`, `false_established` and `manual_only`. Supply
   the one-based `qualifying_line` for each Q2. An unobservable change
   or material omission prevents Q1. A manual finding earns no Q2.
   Preserve both readings of any disagreement. The lower level applies
   pending source adjudication.
6. Run the calculator and retain its JSON and exit status.

```sh
python benchmark/application-q2/release_review.py evaluate "$ROOT" "$WHEEL"
```

A missing receipt, altered artifact, stale score or early repeat gives
`incomplete`. A measured failure gives `shortfall`. Both exit nonzero.
Holdout execution requires a valid answer or a structured refusal with an
action and zero tracebacks. Neither sample may contain a false complete
answer. No established holdout row may be false. The holdout needs at
least six Q2 cases in at least four repositories and the two samples
together need ten. The output reports an exact two-sided 95% binomial
interval for holdout yield. Inspect both medians (at most ten rows),
line positions (at most five), execution gaps, disagreements and answer
identity changes. Review any structured refusals against their original
diagnostics. Record a failure on the original denominator.

`ready_for_owner_review` grants no permission to contact anyone. Stage 2
is limited to five individually approved notes. Stop on a factual error
report. The [reviewer pilot](../../docs/application-review-pilot.md) has its
own consent, observation and publication requirements.
