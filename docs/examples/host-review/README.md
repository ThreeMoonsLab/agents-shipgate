# Three host-review cards — prepared assets for #798

- [Claude shell rule](shell/card.md)
- [Remote MCP declaration](mcp/card.md)
- [Workflow token permissions](workflow/card.md)
- [60-second HTML demonstration](demo.html) (github.com shows its source; open the file locally or serve it to play it), [transcript](transcript.md), [PNG still](still.png) and [SVG source](still.svg)
- [Captured provenance](provenance.json)
- [Replay with the published 1.3.0 wheel](replay-1.3.0.md)

The examples are constructed. The released 1.1.0 wheel (contract 40) was freshly installed into a temporary target; existing environment dependencies were reused. No manifest, policy, baseline, legacy skill, CI installation or account was used for comparison. No hook, workflow or MCP endpoint was executed.

Readiness: assets prepared, and a coding agent played the HTML demonstration in a browser (see below); a person's visual review and product review are still required. This documentation change prepares assets for review; it does not start distribution or a study. The capture scripts used during preparation are not a new product command or fixture framework.

Owner: awaiting assignment. Channels: none selected (at most two). Start date and day-30 checkpoint: unset until the owner selects an authorized experiment. No distribution, recruitment, qualified attempt or unaided first-value observation has occurred. Record any future actual attempts and all failures in the existing #653/#571 pilot records; fixture passes and demo views do not count as first value.

## Restore the exact example history

Each card includes `history.git-export`, a Git data stream (not a shell script). In an empty temporary directory, import the selected card's history, then check out its `change` branch:

```sh
git init
git fast-import < /absolute/path/to/the/card/history.git-export
git checkout change
agents-shipgate diff --base main
```

All three exports were imported into fresh local repositories and their base/head commit IDs matched provenance.json exactly. The captured JSON `workspace` and the provenance `imported_module` are temporary paths on the capture machine; a replay reports its own paths there, which is not a mismatch. The demo JavaScript passed a syntax check. The SVG was rendered with a static image renderer and the resulting PNG was visually inspected for readability and clipping. On 2026-11-29 a coding agent served this directory with a local static HTTP server and played `demo.html` in the Claude desktop app's built-in browser pane (Chrome 156).

The first run played the page through without seeking during playback and logged no errors. A review of the script then found a bug: a frame timestamp earlier than the last Play or seek could move elapsed time backwards. A second browser run reproduced it by dragging the position slider back to 0 during playback. That threw a console error and froze playback at 0 seconds, with the button stuck on Pause. The script now never lets a frame move elapsed time backwards.

The fixed page was then played again. In that run:

- The five scenes appeared at 0, 8, 18, 35 and 48 seconds. The first shows the changed allow rule, and the last offers the same review on the reader's own branch.
- Play and pause worked, and so did the position slider, including three drags back to 0 during playback.
- Playback stopped at 60 seconds and offered Replay, which restarted it from 0.
- The console logged no errors.
- The demo's three footer links loaded, and so did `still.png`.

No person has reviewed the playback yet, and no other browser was tried. Review it before publication.

## Compare the malformed-source control

In the imported shell example, replace `.claude/settings.json` with the exact bytes in [malformed-input.txt](shell/malformed-input.txt), then run the same comparison against `main`. [Captured text](shell/malformed-output.txt) and [JSON](shell/malformed-output.json) show `incomparable`; advisory exit 0 is not a covered no-change answer. Restore the imported head afterward with `git restore -- .claude/settings.json`. This control is an uncommitted modification of the recorded shell head, not another committed revision.

The wheel digest was checked against [PyPI's version-specific release metadata](https://pypi.org/pypi/agents-shipgate/1.1.0/json). The exact download URL and upload timestamp are in provenance.json. Package version alone does not identify a source checkout that also reports 1.1.0; these assets record contract 40 and the installed wheel hash.
