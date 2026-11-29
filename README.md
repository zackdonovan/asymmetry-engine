# asymmetry engine

a local-first dashboard for deciding which bets are worth your time. describe a situation, draft a few outcomes, and compare it with what you’d do instead. starter ideas come from templates matched to your input, not a model or a live opportunity search.

## run locally

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

open [localhost:8000](http://localhost:8000), click **load example**, then set discretionary hours to six. switch between **highest central value** and **best under pessimistic assumptions** to see how the planner changes. the demo scenarios, odds, and payoffs are fictional.

## how it works

- score each bet against a fallback using user-entered probability ranges and weighted outcomes. compare the value of acting now against running a cheap test first.
- search every feasible subset of up to 16 unpinned bets. pinned commitments stay in, and variants of the same bet are mutually exclusive.
- split the remaining budget across flexible activities by maximizing capped, diminishing returns. the planner prices displaced time through that allocator rather than charging for it twice.

the scores describe your assumptions, not forecasts. the planner assumes additive payoffs, needs a feasible zero-score fallback, and compares a finite set of preference profiles and pessimistic scenarios. time caps apply to the whole plan; cash caps apply per bet, not to the whole week.

there’s no backend, analytics, or account. the page reads the included demo file and keeps saved shortlists in this browser’s local storage for this origin. imported files are read on-device. source contains no saved shortlists.

## checks

```sh
node --test tests/*.test.cjs
```

## reproducibility

```sh
node scripts/baseline.cjs
```

Use Node 24. The command reports the six-hour fictional example and two synthetic 16-candidate workloads as JSON. An optional positive integer argument sets the timing sample count. See [Project audit](PROJECT_AUDIT.md) and [Research roadmap](ROADMAP.md) for the measured baseline, assumptions and evaluation plan.

## decision science research

The research benchmarks progress from [fixed allocation](research/RESULTS.md)
to [targeted information acquisition](research/acquisition/README.md) and
[sequential opportunity decisions](research/sequential/README.md). Each includes
a protocol, seeded experiments, validation and results.
