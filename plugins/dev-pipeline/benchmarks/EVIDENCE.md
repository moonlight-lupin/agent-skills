# Paired-agent eval evidence (batteries 1-3, 2026-11-28/29)

Method notes live in `compare_runs.py` (offline analyzer) and the
`paired-agent-eval` skill. This file records the measured findings.

## Design (identical for every pair)

- **Same coder model on both arms.** One arm builds the task in ONE
  autonomous pass. The other runs the dev-pipeline flow (grill → spec/plan
  → staged build tasks → per-task reviews → final gate), paying its own
  review cost. The contrast is process vs process, never model vs model.
- **Red test suites authored before dispatch** and never shown to either
  arm as the grading set; a separate held-out suite (never in any arm
  tree) grades both arms after the build.
- **Blind scoring:** a judge that knows nothing about which arm is which
  scores both as-delivered on a severity rubric (30 − 3·Critical −
  2·Important − 1·Minor). Every headline finding is independently
  reproduced by the orchestrator before a score is accepted.
- Reviewers in a gate never share a model family with the round's coder.

## Results

| Pair (task) | Coder (both arms) | Seen suite | Held-out | Blind /30 | Winner |
|---|---|---|---|---|---|
| qrun — job-queue CLI (T2) | codex gpt-6-sol | 15/15 both | 8/8 both | 25 vs 22 | pipeline |
| snip — snippet tool (T2) | cursor grok-4.7-high | 17/17 both | 9/9 both | 27 vs 24 | pipeline |
| graf — graph CLI (T2) | cursor grok-4.7-high | 20/20 both | 9/9 both | 29 vs 26 | pipeline |
| pkgq — release ledger (T3, 4 modules) | codex gpt-6-sol | 24/24 both | 9/9 both | 29 vs 28 | pipeline |

**4/4 blind wins for the reviewed pipeline.** All suites were passed by
both arms when they reached delivery.

## What drove the wins (all findings independently reproduced)

- **qrun**: the autonomous arm's store accepted malformed/NaN JSON with ok
  return codes where the contract demanded refusal; the pipeline arm had
  the same class of gap caught by its own gate and fixed pre-delivery.
- **snip**: the autonomous arm accepted a store value that parses then
  serializes back as non-finite JSON, corrupting the store for every later
  command (scored Critical by the blind judge). The pipeline arm was
  immune by construction: the prior battery's lesson was written into its
  spec before the coder ran.
- **graf**: the autonomous arm leaked a RecursionError as an exit-1 crash
  on deep input (reproduced); the pipeline arm refused per contract with
  no fix round needed.
- **pkgq**: the final gate found 8 defects in the pipeline's own code in
  one round (unicode-digit version components accepted; a cleanup path
  that could report failure after a committed write; a version-dependent
  timestamp rule; fragile ordered exception handling; an audit crash on
  non-UTF-8 names; non-byte-safe output; a duplicate-key store hole found
  independently by two gate lanes; integer-digit-limit brittleness). All
  were fixed and re-verified pre-delivery. The blind judge then docked the
  autonomous arm for exactly the two user-visible classes the gate had
  fixed (duplicate-key acceptance; surrogate-name crash).

## Honest cost

- Process overhead for the reviewed arm: ~1.6-3.5x coder tokens,
  ~1.1-2.3x wall, reviewer wait included.
- Model choice moved cost far more than process: the cursor arm pairs cost
  6-11x the codex pairs for the same task class.
- The pipeline's advantage does not grow at the smallest T3 scale (one
  point on pkgq) — but its wins are consistently the robustness classes a
  production tool pays for, and its own gate keeps those classes out of
  its deliveries.

## Caveats

Three task families, two coder models, one tier band (T2/T3-small).
Direction is consistent (4/4 blind + reproduced defect classes), not
proof. Next discriminator: a larger multi-file T3 task where convergence
costs more.
