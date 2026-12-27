# QoL Suggestions

Non-critical improvements noticed during work, kept here so they are not forgotten.

The operator marks each one. Accepted entries move to `Docs/Tasks/QoL.md` as boxes and leave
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

(Numbers 1 to 10 were decided by 24 Dec 2026; the next number is 12.)

### 11. Put only the Visualizers back to their defaults

Suggestion: Settings can only reset everything at once. Until April there was a button for the Visualizers alone; now
somebody who has tuned a mode into a corner loses the rest of their settings with it (themes, layout, transitions;
folders, feeds and Custom presets are kept), or repairs it setting by setting. One line on the Visualizers page: this
mode, or all modes, back to the default; Custom presets stay. Area: `ui/tabs/visualizers_tab.py`,
`core/settings/settings_manager.py`.

- [ ] Accept
- [ ] Reject

Comment (optional):
