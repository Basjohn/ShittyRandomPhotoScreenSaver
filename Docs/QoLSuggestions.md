# QoL Suggestions

Non-critical improvements noticed during work, kept here so they are not forgotten.

The operator marks each one. Accepted entries move to `Current_Plan.md` as boxes (item 9, the QoL round) and leave
this file; rejected entries are deleted. Newest at the bottom.

Each entry is its own short block, so it reads cleanly when word-wrapped:

```
### N. Short name

Suggestion: one or two sentences.
Area: where it lives.

- [ ] Accept
- [ ] Reject

Comment (optional):
```

### 1. Explain build selection and package readiness

Suggestion: show a compact reason beside optional builds (shared input changed, platform-only change, or unchanged)
and distinguish compiled payload, assembled package and installed-check status. Link the existing provenance
receipts rather than making a second readiness database. This would make selective builds easier to trust and
avoid confusing a successful compilation with a tested installer.
Area: Build Foundry summary and existing artifact receipts.

- [ ] Accept
- [ ] Reject

### 2. Separate actionable build failures from infrastructure notices

Suggestion: group cache-save/network/visibility notices separately from compiler, dependency and smoke failures,
while keeping the original logs reachable. Offer the existing exact-run recovery command when dispatch visibility
is uncertain so agents do not accidentally queue a duplicate build.
Area: Build Foundry result presentation; reuse the existing dispatch identity owner.

- [ ] Accept
- [ ] Reject

### 3. Say why a Settings Undo or Redo did nothing

Suggestion: when Ctrl+Z or Ctrl+Y is refused (the settings were changed again since, an Arrange draft is unapplied,
Guided Setup is open) the dialog only logs it, so the key seems to do nothing. Show one short line at the dialog for a
few seconds saying why, in the Settings style.
Area: `ui/settings_undo.py` (`SettingsUndo._step`'s three refusals).

- [ ] Accept
- [ ] Reject

Comment (optional):
