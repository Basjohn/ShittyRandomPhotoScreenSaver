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

### 1. Settings dialog theme objects outlive the dialog

Suggestion: in the operator's 04:49 session, the heap frozen at the second reveal held 242,531 objects against
190,067 at the first, 28,563 of them `ui.settings_theme_spec.Rgba`. The settings dialog's theme values survive its
close and are frozen into the permanent generation. Each settings visit keeps them in memory (not frame time). Find
the holder and release them with the dialog.
Area: `ui/settings_theme_spec.py` and whatever caches its `Rgba` values; evidence in
`.artifacts/evidence/performance/native_audit/20261130_operator_session_0449/logs/screensaver.log`
(`[GC_POLICY] heap at reveal`).

- [ ] Accept
- [ ] Reject

Comment (optional):
