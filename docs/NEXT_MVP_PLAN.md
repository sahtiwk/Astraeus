# Astraeus Windows MVP improvement plan

Proposed on 2026-11-18 for the release after 0.3.0 RC1. The target is a Windows
user who can install Astraeus, investigate an unfamiliar log and export a report
with traceable evidence. Keep file/folder import, optional local inference and
offline operation after setup.

| Order | Deliverable | Depends on |
| --- | --- | --- |
| 1 | Versioned log fixture corpus and import regression baseline | Current parser and RC1 behavior |
| 2 | New parsers, import diagnostics and sample walkthrough | Fixture corpus and normalized event contract |
| 3 | Blinded diagnosis review and ship decision | Frozen format adapters and review rubric |
| 4 | Windows first-run and upgrade verification, then publication | All applicable acceptance gates below |

First-run status and sample UI work can start alongside the parser. The
walkthrough and published compatibility claims use the final adapter results.

## 1. Broader real-world log support

**Scope.** Preserve ISO text, existing JSONL aliases, HDFS and stack traces.
Add three format groups in order:

1. Structured application JSONL from Python logging and Node/Pino. Cover
   nested error details and documented timestamp and numeric level variants.
2. Common and combined Apache/Nginx access logs. Preserve HTTP status and
   source line. Treat a burst of server errors as a detection signal with its
   own rules. Keep individual 4xx responses out of the default incident rule.
3. RFC 5424 syslog with explicit time zones. Retain priority, host and app
   name. Keep older syslog lines with ambiguous year or time zone visible
   as unsupported until their interpretation has a tested user workflow.

**Implementation.** Add format adapters behind src/parser.py. Keep the
normalization contract in src/schemas.py and the dispatch and import limits in
src/pipeline.py. Preserve existing record IDs on previous supported inputs and
add optional source and format metadata with defaults for older records. Keep
missing fields and ambiguous timestamps explicit. Track detected format by file,
preserve line references across multiline records, and cap previews and warnings.
Allow automatic detection with a per-file override. Label mixed, unsupported and
partially parsed input. Give file and folder imports the same format handling.
Enforce existing file, event and record limits while consuming input, including
oversized multiline entries. Report rejected files and keep valid ones visible.
Apply redaction before showing or persisting any newly extracted fields.

**Acceptance.** At least three distinct source configurations per format group
with permissioned redacted examples or reproducible logs from local services.
Include healthy traffic, mixed formats, malformed records, multiline input,
invalid dates, local offsets, and oversized inputs. Assert timestamps, severity
or HTTP status, source and line mapping, parse warnings, and incident boundaries.
Run the existing suite and measure parse time and peak process memory on a 50 MB
mixed input. Record the RC1 baseline first and investigate material regressions.
The app must show parsed and unparsed counts and let a user locate the source
of a representative incident after folder import.

## 2. Reviewed diagnosis evaluation

**Dataset.** Keep the existing 108 controlled cases for regression. Build a
second corpus with at least 60 cases across five application or stack groups.
Include healthy traffic, multiple plausible causes, and cases where the evidence
is insufficient. Establish causes using known fault injection or documented
resolution and store source provenance, expected evidence and answerability.
Use only redistributable material in the public pack. Split by application or
failure family, keeping near duplicates together. Reserve at least 20 cases as
a locked final test set. Keep the final examples and their answers out of the
retrieval index and prompt development.

**Candidates.** Run the same test inputs through a rules-based triage baseline,
Qwen3-1.7B alone and Qwen3-1.7B with retrieval. Measure lexical and semantic
retrieval separately. Add a larger local candidate only if it fits the tested
device budget. Keep current-input evidence and historical context distinct.
Add an explicit insufficient-evidence result so abstention can be scored directly.
Retain model checksum, prompt version, options, run failures, timings and hardware
for reproduction. Report detection misses separately and count them in end-to-end
results instead of scoring only cases the detector found.

**Review.** Freeze the rubric, sample split and selection rule before examining
final outputs. Export anonymized, shuffled review packets with case evidence and
documented outcomes. Score causal correctness, whether each claim follows from
the cited evidence, appropriateness of abstention, and usefulness of next checks.
Have two reviewers independently score the final set and adjudicate disagreements.
Report agreement, numerator and denominator by mode, and examples of misses.
Keep rejected, timed-out and unsupported reports in the published accounting.
Record detection precision and recall, diagnosis and abstention scores, and
per-mode p50/p95 latency and peak RAM on the same Windows machine.

**Decision.** An optional model or retrieval mode becomes the default only if
review shows a clear practical gain over the simpler baseline without worse
unsupported claims or abstention, within the measured device budget. Set numerical
quality and resource thresholds on the development split before final review.
If evidence is inconclusive, ship core triage and retain diagnosis as an
experimental opt-in. Revisit fine-tuning after the reviewed baseline identifies
a repeatable failure and there are enough independent training examples.

## 3. Smoother Windows first run

**Installer and launcher.** Keep the current ZIP and double-click entry points.
Show the Core, Search and Diagnosis profiles with measured download size and
required free space. Make stages visible and distinguish connectivity, checksum,
disk, memory, and port failures. Let users repair or add optional models later
without repeating a healthy core installation. Preserve saved projects on
retry or upgrade. Reuse the existing verified bootstrap and local status command.
Open the browser only when the loopback UI is responding. Show the local URL
and provide a direct core-mode recovery path if optional diagnosis fails.

**In-app onboarding.** Give the empty state two routes, Try sample and Import
logs. The sample should take the user from grouped events to source evidence and
export. Show local search and diagnosis readiness with the next actionable step.
Keep core investigation useful before optional model downloads are complete.
Document where projects and models live and how to back up and restore a project.

**Acceptance.** Validate the published ZIP on clean non-admin Windows x64 with
no system Python. Exercise a path containing spaces and a non-ASCII username,
interrupted setup and retry, missing model, occupied port, low memory and an
upgrade with existing project data. After one online setup, disable external
networking on a test machine and verify sample/file analysis, history search,
diagnosis, report reload and export. Time returning to a usable core app after
setup. Ask three first-time users to reach evidence and export from the sample
without help, target under two minutes after launch, and record where they stall.
Test a real 8 GiB Windows machine before advertising that configuration.

## Release evidence

Publish the Windows ZIP and SHA-256, clean Windows CI, a format support matrix,
the reviewed benchmark with limitations, and a short walkthrough from sample
import to evidence and export. Link the Windows download and review results
from the core README and public demo. Keep verified hardware and onboarding
claims scoped to the tested configurations. The parser and onboarding can ship
even if reviewed diagnosis remains experimental.

## Implementation status

- Implemented mixed-format adapters, bounded multiline parsing, an import
  override, partial folder results, evidence locations and incident JSON export.
  See LOG_FORMATS.md for the supported layouts.
- Added sample onboarding, setup stages, an optional-model repair path and
  launch readiness checks. Clean-machine usability sessions, a physical
  8 GiB machine and an OS-disconnected run are still pending.
- Added a 60-case controlled corpus, a rules baseline and blinded review tools.
  The development run is recorded in evaluation/results-development-v3.json.
  Independent scoring, a final model comparison, and a decision about the
  default diagnosis mode remain open.
- A single synthetic near-50 MiB mixed import contained 288,464 records. RC1
  processed it in 31.00 s with 216,348 warnings and 334.0 MiB sampled process
  RSS. The new parser processed it in 28.28 s with all records parsed, zero
  warnings and 333.9 MiB peak sampled RSS. The fixture was mostly healthy
  traffic. These single runs do not establish a speedup on production logs.
