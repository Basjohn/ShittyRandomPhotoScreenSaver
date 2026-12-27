# Documentation Maintenance

SRPSS documents are organised by **what they answer today**, not by the phase that created them. A fresh reader should
find the present owner quickly; git and the historical bugs keep the rest.

## Roles

| Location | Role |
| --- | --- |
| `Index.md` | the way to every page |
| `Current_Plan.md` | the only place that admits work and orders it |
| `Docs/Tasks/` | temporary checklists of that plan; an exhausted one is deleted with its links |
| `Future_Work.md`, `Docs/Future_Work/` | the single router of deferred ideas and their designs; some designs hold decisions in force (their Scope says so) |
| `Spec.md` | what the product does and promises |
| `Docs/Contracts.md` | which module owns what, in which order, and what fails closed |
| `Docs/Architecture/` | how a subsystem is built and owned |
| `Docs/Guardrails.md`, `Docs/Guardrails/` | rules in force: the short preflight, and each subject's own |
| `Docs/Guides/` | how to do or change something |
| `Docs/Reference/` | looked up, never read through |
| `Docs/TestSuite.md`, `Docs/Guides/Test_Durability.md` | how tests run and which hold what; how a test is written |
| `Docs/Historical_Bugs.md`, `Docs/Historical_Bugs/` | regressions, root causes and failed methods, for good |
| `Docs/Historical_Work/` | finished work that later work will come back to ([Completed plans](#completed-plans)) |
| `Docs/Audits/` | dated evidence, never an authority |
| `Linux_Plan.md` | what is left for Linux; the rules are in `Docs/Guardrails/Linux_Compatibility.md`, the commands in `Docs/Guides/Linux_Guide.md` |

## One owner per rule

- **Every rule, method or contract has exactly one owning page.** Others link to it in a line and never restate it. If
  two pages contradict each other, the operator's newest word wins, and both are mended in the same change.
- **Before creating a page** look for its owner (`Index.md`, the table above), and read that page to its end. A new page
  is added to `Index.md` in the same commit and says which question it answers.
- **Pages describe what is true now.** No diaries, no "landed", no dates but for a decision of the operator's, no commit
  unless something depends on it. A page that describes a plan says "planned, not built".
- **Closing work removes its text at once:** the box goes, its contract moves to its owner, and what the change replaced
  goes from pages, docstrings and comments too.
- **A page that every builder must read is short;** a table that is only searched may be long.
- **Catalogues are not counted.** Modes, transitions, presets and providers grow: write "every registered mode", never
  "all ten". A number stands only where the number itself is the product's behaviour or a fixed bound.
- **Behaviour that looks wrong and is proven right** is noted at its nearest owner, so that nobody opens it again.
- Roles are named, never a model, a version or a provider ([the one
  table](Orchestrator_Handbook.md#which-model-takes-which-role)).

## Live plan and task checklists

A reader should be able to choose the next task from [Current Plan](../../Current_Plan.md) without loading the whole
backlog.

**Every plan, subplans included, starts with a rough summary and an index** (operator, 16 December 2026), directly under
its title: `## Summary`, two to five plain sentences on what it is for, roughly where it stands and what comes next,
with no figure or date that the next landing would make wrong; and `## Index`, written by
`python tools/plan_index.py --fix FILE`, never by hand. This covers `Current_Plan.md`, `Linux_Plan.md`, `Future_Work.md`
and everything under `Docs/Tasks/`, `Docs/Future_Work/` and `Docs/Historical_Work/`; without a file the tool checks them
all.

1. **Route the work.** Each admitted outcome is a short action with what holds it up and a link. A small fix is one box.
2. **Split by work someone can take independently,** into one page under [Docs/Tasks](../Tasks/) when investigation,
   evidence or acceptance steps would hide the next action. No page for every checkbox.
3. **Give each check one home:** the owning production path, what must remain true, the next action that could prove it
   wrong, and what completes it. A defect has its reproduction and negative control; a claim about looks or speed names
   its inputs, evidence and measure. Raw traces and journals stay out.
4. **Read selectively:** the live order, the assigned link and what it needs, then the code. Brief agents with that
   path.
5. **Close at verification.** A validated box is deleted in the landing change. `[~]` is an unaccepted candidate and
   names the evidence that is missing. An intermittent report without a test goes to the Watchlist with what reopens it.
   If two pages would both have to change for one status, one of them is wrong.
6. **Deferred work** is routed by [Future Work](../../Future_Work.md). On admission its source and evidence are checked
   again, and only the authorised part goes into the live order.

## Historical records

`Docs/Historical_Bugs.md` is the only index of the historical bugs. A record is justified by a hard investigation, real
learning about architecture, resources, timing or speed, or evidence that is hard to get again, not by an ordinary fix.
Never take their old QWidget or OpenGL details as today's owners. Exceptionally protected ones carry
`STRONG RETENTION VALUE DOCUMENT` near the top. They are never swept or consolidated.

When any other plan or report closes: rules in force move to their owner, a failed method or root cause to a historical
bug, and the rest is deleted; git keeps it. No parallel folders of old pages, and no live rule in `Docs/Audits/`.

### Completed plans

Operator, 16 December 2026. A completed plan is **deleted outright**, except one with likely follow-ups or with real
long-term value to compare against (measured figures, rejected ways and their reasons):

- it moves to `Docs/Historical_Work/` under its own file name, its title starting with `HISTORICAL WORK:`, and leaves
  every task list;
- it is cut to what was done, what was decided against and why, and where a follow-up would start;
- it holds no open box and no rule: those move first, in the same commit.

## When code and page disagree

Never make a page "consistent" by deleting an intended requirement that today's code fails. Clear product intent stays,
and the gap goes into the plan; a design that was replaced is rewritten; what is uncertain is looked up in code,
evidence and the operator's words before either is changed. A pass over pages and tools does not change product code,
settings or tests, and never turns a reading of the code into an acceptance.

For a change of ownership look at least at the plan, `Spec.md`, `Index.md`, `Docs/Contracts.md`, the subject's own page,
`Persisted_Input_Compatibility.md` when a stored shape retires, and `Docs/TestSuite.md` when tests move.

## Editing

Line endings are LF. `tools/doc_wrap.py --fix FILE` wraps the pages you touched (not `Index.md`, `Spec.md`,
`Tooling.md`); `tools/plan_index.py` holds the indexes. Before you rename or move a page or a heading, `grep` for its
name and its anchor in pages, tests, tools and code, and mend them in the same commit. Comments under `native/` that
name a moved page wait for the next core build, because any change there makes the built module look like another one;
the page keeps its file name for that.

Removing old output: list the folder first, stay inside the workspace, follow no junction, touch no tracked file, no
recording, preset or source of the operator's, and keep the receipts of checks that are still open.
