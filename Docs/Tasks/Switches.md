# Step 6. Attribute first-entry stalls

[Return to the live plan](../../Current_Plan.md) · Temporary checklist

## Summary

The temporary checklist for step 6: stalls at a mode's first entry. It asks that
Waveform's floor decode and Neon Lake's basin mesh be moved off the GUI edge at their owners, proved by the longest GUI
stall before and after on Display 1, and that a cached copy of the basin mesh be dropped or slimmed. Cadence, swap
interval and the Quick pacer stay untouched.

## Index

- [Checks](#checks)

## Checks

- [ ] The first-entry resource work on the GUI edge: Waveform's floor PNG/slope decode and Shockwave Grid's basin
     mesh (83 ms at most, R-281). Move each off the GUI edge at its owner and prove the switch's longest GUI stall
     before and after on D1 (`live_check_mode_switch.py`). Cadence, swap interval and the Quick pacer remain untouched.

The latest D1 switch figures are in [Shared runtime and mode
switching](Performance.md#shared-runtime-and-mode-switching).
