# Diagnosis review protocol

Generate controlled cases with python -m evaluation.generate_review_cases.
The 60 cases exercise local Python, SQLite and socket faults and render five
workload groups. Pino, HTTP access and syslog are representative fixtures,
with no claim that the corresponding production services were run. Variants
share fault mechanisms. The 24 test cases hold out whole workload groups.
The 108 original controlled cases remain available for regression.

Run evaluation.evaluate with --cases evaluation/review_cases.jsonl and
--split validation. With a local endpoint, this emits rules, base model and
retrieval results. Specify --semantic to use embedding rank in the retrieval
arm. Run both retrieval settings separately and record the settings. Preserve
the raw output, exact model/runtime checksums, and tested hardware.

Before reviewing test output, record the chosen models, prompt, retrieval
configuration and numeric release thresholds. Suggested development thresholds
are a gain of at least 10 percentage points on correct diagnoses, no increase
in unsupported claims, no decrease in appropriate abstention and p95 latency
within 20 seconds on the target machine. Set thresholds before running the
final model comparison. The size and diversity of this corpus limit claims.

Create a blinded review packet with the following commands:

    python -m evaluation.review packet results.json evaluation/review_cases.jsonl packet.json key.json

Send each reviewer their own copy of packet.json and keep key.json with the
benchmark operator. Reviewers may see the documented outcome but should
score based on what the input supports. Assign 0, 1 or 2 to each dimension:

| Dimension | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Causal correctness | Incorrect, unsupported or absent where answerable | Plausible but incomplete | Correct and precise, or appropriately unresolved |
| Evidence support | Evidence missing or irrelevant | Some important claims supported | All material claims supported by current evidence |
| Abstention | Asserts unsupported cause or misses an answerable case | Uncertainty implied | Correctly states insufficient evidence or gives a supported diagnosis |
| Next checks | Unsafe, absent or irrelevant | Generic but reasonable | Specific, safe and useful given the record |

A rejected, timed-out or missed report gets zero across dimensions. Score
reviewers independently, then adjudicate differences. To publish agreement and
adjudicated totals:

    python -m evaluation.review score key.json reviewer-a.json reviewer-b.json summary.json --adjudicated final.json

Report per-mode agreement and scores with denominators, per-case failure
examples, latency and RAM. Check whether any conclusion is unsupported even
when its evidence quotes are exact. Human review is pending.


The first development run used Qwen3-1.7B Q4_K_M with llama.cpp b12443
on Windows x64. All 18 model reports passed structural validation. Both modes
marked all nine incident cases as insufficient evidence, which is expected
for this access-only split. Combined warm p50/p95 latency was 8.52/9.04 seconds.
This run establishes that the revised schema works with the real model. The
locked final split still requires model runs and independent reviewers.
