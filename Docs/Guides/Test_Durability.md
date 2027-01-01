# Writing and Maintaining Tests

**Read before adding or changing tests.** This guide owns test design: behavioural coverage, independent expected
results, mutable inputs, fixture isolation and proportionate cost. For execution commands, platform/backend admission
and what a passing run establishes, return to the [Test Suite Guide](../TestSuite.md). Existing links keep the stable
`Test_Durability.md` path.

SRPSS tests are strict about **contracts** and tolerant of **authored data that may change**. A regression bar fails
when product behaviour regresses, not because the operator changed a default, added a Visualizer mode or renamed or
retuned a preset. This page owns how tests are written to stay true; [TestSuite](../TestSuite.md) owns which evidence
counts and where each subject's tests are. Production source and the canonical settings and registries are what tests
consume.

## Hard pre-creation prohibition: authored means mutable

**Before writing or changing a test, find where its expected result comes from.** Operator-authored presets, theme
files, current Settings, editable defaults, colours, sliders, positions, geometric choices and catalog membership are
mutable by definition. No test asserts their current contents, filenames, values, colours, hashes, count, order or
preferred choice, "known" curated presets and named themes included, even when auditing that very asset. There are no
protected artistic presets or palettes: a test of curated quality uses test-owned samples or real functional and
geometry properties. When a routine art edit breaks a test, the test is defective. Do not change production code,
presets or defaults to satisfy a copied expectation. `EXACT-VALUE INVARIANT` never exempts editable artistic content.

**Permitted:** test-owned configuration and the exact round trip of what the test itself wrote; schema, type, range and
parse contracts; migration from an explicitly owned historical fixture; a functional change in response to chosen
inputs; consumers agreeing with the canonical default authority read at run time; fixed wire, protocol and safety
invariants. Readability and accessibility of authored themes may be an optional visual review, never a test that blocks
art changes. When a test fails on authored data, remove or rewrite the invalid assertion and keep the real functional
coverage. The compiler's built-in fallback and protocol schemas are technical contracts; they do not authorize pinning
authored files.

The red guard is `tools/test_durability_audit.py` with its self-tests (`tests/test_test_suite_durability.py`). Static
analysis is not complete: review the provenance of every new expected value yourself (section 5 lists the commands).

## Presentation recipes are not contracts (material/opacity trap)

A visual treatment written as a literal in QML, Python, a theme resolver or a runtime property (`legibilityPanel`,
`tintAlphaScale`, opacity, colour, font multiplier, surface material, initial enabled state) is not a requirement, code
authored or operator editable.

- Author both test inputs (on and off, alternate values, normal and material fallback) and assert activation,
  persistence, projection, visibility and contrast, not the current default; read the canonical default at run time.
- For child materials assert shared backdrop ownership, the semantic colour role, material admission and recovery of the
  unmaterialed surface; opacity and contrast as a relation or safety bound against test-owned inputs.
- A source assertion such as `assert "legibilityPanel: false" in qml` is fragile, and so is its replacement with the new
  value or with `"legibilityPanel:" in qml`. Source assertions are for ownership and forbidden paths. Remove a
  low-signal pin only when functional coverage remains.
- Exact optical values are acceptable only as a test-owned input, a measurable legibility, clipping or safety bound, or
  a documented compatibility requirement, proved by an independent oracle or a negative control.

`tools/test_oracle_review.py` lists potential `presentation-recipe-oracle` assertions for review; the blocking
`mutable-presentation-recipe-pin` guard rejects hard-coded recipe comparisons without a test-owned setup.

## 1. The rule: who owns the expected value

Before an exact assertion, ask what owns the expected value. Mutable product authority: **read or derive from it**. Test
fixture: **assert it exactly**. Deliberate protocol, compatibility, golden, safety or negative-control invariant:
**assert it exactly and say why**. A test that changes whenever normal authoring progresses is a smell.

### Before creating or deleting an assertion

**A literal number, pixel value, string, enum or colour does not make an assertion good or bad. Ask who can change it
without editing code.**

- **Operator-authored** (Defaults Foundry choices, canonical defaults, presets, theme roles, fonts, Settings): inputs,
  never hard-coded answers. Test producer and consumer agreement, explicit test-owned changes, preservation,
  propagation, schema and round trip.
- **Code-owned** (geometry, orientation, clipping, hit targets, collision guards, animation and lifetime, protocol
  constants): exact numbers are fine when they detect a functional defect; a code-defined 4 px offset is not
  operator-authored. Prefer measuring behaviour to searching for one source expression.
- **Test-owned** samples are checked exactly for save and reload, transformation, migration and non-mutation.
- **Disposable presentation** (a decorative colour, a font multiplier) is rarely worth an assertion; remove it only
  after checking that no geometry, containment, contrast, safety or behaviour is lost.

Before deleting a test, name the failure it was to catch, find overlapping coverage and keep the behavioural checks
(crossfade stacking and clipping, one-shot Lock handoff). A failing test of native pixels or music response is not stale
by default.

## 2. Mutable authorities must not be copied

**Canonical defaults and limits.** Do not repeat today's value: assert
`settings.get(key) == require_canonical_default(key)`, or better the schema or relation when the value is not the
point. A limit is imported or read from what enforces it, never typed (a test held the core to 48 passes long after the
core allowed 128). Tests of the default authority itself may compare every consumer with the canonical source.

**Registries and catalogs** (modes, transitions, providers, preset catalogs) are discovered from their owner:
`for mode in VISUALIZER_MODE_IDS`, semantic subsets from capabilities. No current count unless the count is a fixed
requirement. Derive the whole oracle: loop totals, release counts, final owners and ordering from the same authority,
not just the input list.

**Curated presets and authored assets** are tested for schema, slot and index ownership, admission, parsed values, round
trip and preservation of current edits. Use a test-owned temporary preset, a registry query with schema assertions, or a
shipped-asset audit of the tree. A golden replay keeps its input apart from authored presets: a frozen test-owned
configuration, never re-resolved from shipped presets, with behavioural or metamorphic assertions; pixel images are
review artefacts unless bitwise identity is a real protocol. Never bless new artistic choices to make a golden pass, and
never regenerate expected data from the current curated preset (R-112). The same holds for themes, layout slots and
other authored content.

**Documentation prose is not a behaviour oracle.** Never open a Markdown file to prove a contract; exercise the
behaviour. A generated document that is itself the product output may be tested, annotated
`# DOCUMENT-CONTENT INVARIANT: ...`. Passing a Markdown path into packaging or path selection is not a prose assertion.

## 3. Exact brittleness is sometimes the contract

Exact assertions are right for compatibility and migration, protocol and binary formats, hard capacity bounds, accepted
goldens and negative controls, Bubble's temporal and reactivity guardrails, exact geometry, pixel and state restoration,
fixture-owned round trips and cardinality that is the architecture ("exactly one callback"). Where the audit might read
one as a copy, annotate it above the assertion:

```python
# EXACT-VALUE INVARIANT: binary record version is part of the on-disk protocol.
assert version == 1
```

or `# DURABILITY: exact - compatibility mapping for already-shipped persisted input.` The marker records why; it is no
waiver.

## 4. Ordering

Assert order only when it has behaviour (cycling, z or draw order, priority and fallback, serialization, an
intentionally ordered catalog); otherwise compare sets or keyed mappings. Select a UI choice by stable item data or
token, not a combo index, unless index semantics are the contract.

## 5. Two audit layers

**Blocking, high-confidence** (and the preflight before submitting a new test):

```powershell
python tools/test_durability_audit.py
python -m pytest tests/test_test_suite_durability.py tests/test_default_pin_scan.py tests/test_test_oracle_review.py -q
```

It flags canonical defaults or their snapshots compared to copied literals (also through local aliases), behaviour tests
opening a named shipped preset, fixed counts over extensible registries, hand-copied mode or transition catalogs
(mapping keys too), prose as a runtime oracle and finite monitor catalogs. A new recurring smell is added when it can
tell authority copying from legitimate fixture exactness: add a narrow adversarial example with the rule.

**Review only:** `python tools/default_pin_scan.py [--summary]`. It hides values the same test authored as a literal
`{key: value}`; computed mappings and setters stay for human review. Do not rewrite hits mechanically: many are
migration, geometry or negative-control contracts, control-setter round trips, or literals that collide with unrelated
default keys. A schema repair's output follows its canonical target defaults (keep the stale signature as fixture data,
compare repaired fields with the authority, retune the target with test-owned values); a default monitor route is `ALL`
or a positive integer, never a list of connected displays.

## 5.1 Source-string and UI-copy oracles are review-only by default

A source test is valuable when the presence or absence of a construct is itself the contract (no polling call, no
retired import, no per-frame Settings read), and brittle when it freezes a method name, caption, layout or helper call.
Prefer behaviour where a cheap seam exists. Annotate intended spelling: `# SOURCE-ORACLE INVARIANT: ...`,
`UI-COPY INVARIANT`. `tools/test_oracle_review.py` also lists potentially intrusive window operations. A finding never
justifies a skip, xfail, deselection or stopping a run, and asks nothing of the operator.

## 5.2 Tests should not punish the operator

The development machine is also the operator's acceptance machine. On Windows a test process is never on his desktop
(TestSuite 3.0); sound and his clipboard are still his. Use the simplest surface that proves the contract:

1. no top-level window for pure model, signal or geometry tests;
2. `QT_QPA_PLATFORM=offscreen`, handed to a child process a test launches, for tests without a native window path (never
   for Studio tests or the suite: TestSuite 3.0);
3. a real native window that is shown where initialization needs it; a Qt Quick one through
   `tests._invisible_windows.keep_off_screen()`;
4. real focus, OS input routing, taskbar/DWM behaviour and physical pixels do not exist on the test desktop: that is a
   physical gate, not a test.

Never replace a real GPU test with software or offscreen rendering, or skip one, to hide it.

## 5.3 Async/runtime-shaped fixtures must preserve callback topology

A fake may do expensive work at once but never invents re-entrancy production lacks: queue completions and drain them
(`drain_one()`, `drain()`). Calling completion from inside `submit_*` can make impossible nested transitions or turn
serialized admission into recursion. Assert state boundaries, not incidental callback counts.

## 5.4 What happens, not a number the machine decides

Operator, 16 December 2026: "testing an exact number is often foolish rather than functionality/activity". Assert that a
thing fades, stops, returns or is freed, and in what order. A step size, duration or frame count on a running clock
measures how busy the machine was.

- Say the fault and assert its absence: a cut is "fully shown to hidden with nothing between", not "a step over 0.5".
- Where the owner reads time through a seam (`transition_clock`), the test answers it and a stall counts as one frame
  (`_FrameClock` in `tests/test_visualizer_pause_session_renewal.py`): a function the owner calls, in the test only,
  never a timer, poll, sleep or product change.
- Read "the frame on screen" after what freezes it has settled; one more may be on its way.

## 6. Review questions

1. What behaviour does this test protect?
2. Who owns the expected value: defaults, registry, descriptor, fixture, compatibility table, protocol, golden?
3. Would an intentional authoring change break it while the behaviour stays correct? Then it is brittle.
4. Can it be a relation: consumer equals authority, every registered item takes part, a disabled item stays dormant, a
   round trip keeps the fixture?
5. If exactness is intended, will the reason survive the next cleanup?

## 7. New feature checklist

Extend the canonical source first; parametrize from the registry so family-wide tests pick the feature up; add tests
only for its own behaviour; update no unrelated lists or counts to get green; use self-owned fixtures; keep
shipped-asset checks apart from behaviour; run the blocking audit before handoff.

### Keep regression protection useful and proportionate

- Before adding a test, name the regression it must catch and inspect the existing owner tests. Extend an existing
  test or parametrization when the setup and behavioural contract match. Use a separate test for independent state,
  a distinct failure mode or a lifecycle boundary; do not create one long scenario that hides failures behind earlier
  steps. Test count and line count are not coverage measures.
- For a new or changed Visualizer, separate the new contract from existing family-wide coverage. Exercise changed
  drawing through the real native renderer, changed music response through controlled audio and the real response
  path, and settings ownership through its owning boundary. A pure calculation or mapping check need not launch
  Studio or replay an entire clip. Keep real integration coverage for the boundaries the change can affect; do not
  repeat a whole playback/render matrix for a helper change or an editable artistic adjustment.
- Reuse deterministic input preparation when equivalent work is repeated: decoding a frozen recording, constructing
  immutable test data or computing an independent reference. Keep mutable outputs and runtime owners fresh. Share
  only with bounded lifetime and memory, restore patched globals, and prove standalone and reordered execution.
  Preserve explicit cold-start, device/thread ownership, invalidation and teardown cases; a warm cache cannot prove
  them. Do not introduce a new cache or fixture framework for negligible savings.
- Add cases for meaningful behavioural boundaries, not every combination of equivalent inputs. Keep contrasting
  inputs, refusal/negative controls and an oracle independent of the operation under test. For expensive replay,
  rendering or process-based additions, explain why the chosen duration and repetitions are needed and report a
  focused timing; a named case or assertion should explain each additional expensive run.
- Optimizing tests must remove repeated work without reducing meaningful inputs or assertions, loosening tolerances,
  hiding warnings, substituting a fallback or moving cost into production. For substantial fixture reuse, measure
  comparable before/after runs, check restoration/resource lifetime and show that a representative broken behaviour
  is still rejected. Individual duration savings do not establish whole-suite wall-clock savings.

## Optional-tool test scope

No routine GUI, styling, geometry, interaction, usability, artistic-preview or visual-golden tests for subjective or
disposable side tools (Border Studio). A tool earns maintained tests only when it changes critical project state or
data, and they protect schema, single source of truth, transformation correctness and rollback integrity with test-owned
inputs.
