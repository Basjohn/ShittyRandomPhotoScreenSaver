# Review Bubble rendering and side defect

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## 8. Accepted Bubble: open reviews and side defect

**Context**

- The operator accepted Bubble's drift, motion, ambient, direction and occlusion rules
  (`Docs/Guardrails/Bubble_Temporal_Fidelity.md` at efac1a046, section 23; retired 11 Dec 2026); do not reopen them.
- Bubble's performance work is the native "Bubble GPU optimisation" box in item 8b (section 1's Order, step 8).

- [ ] Side defect (21 Nov, under the operator's game plus agents' runs, 77-96 % CPU): the
  live check's engine worker timed out on its first configure and the saver fell back to in-process. In the same
  conditions an OpenGL control drew 12 fps. Reproduce under a measured CPU load, then find the worker's configure
  deadline and why the in-process fallback runs so slowly. A slow but loaded machine must degrade gracefully, never
  fall to 12 fps.

#### R-170 lead review

**Context**

- Evidence: `Docs/Historical_Bugs/R-170_Bubble_Shape_Dependent_Speed_And_Aspect_Modifiers.md`.

- [~] Lead review on rendered WebPs at each card size: Bubble on a tall card, a wide card and the TV card moves and
  sizes like the canonical card, and is denser on large cards.

#### Side defect (found during R-170, not fixed)

- [ ] `_apply_bubble_collision_response` smooth mode multiplies `max_disp *= 0.72` inside the per-bubble loop, so the
  in-view correction cap compounds down the list (order-dependent). Fixing it changes canonical Bubble output, so it
  needs an explicit operator decision on the stored Bubble references first.

#### Particle glow (awaiting the lead's review)

- [~] Awaiting validation. Regenerate native 4× crops and flicker strips alongside the
  [headroom sweep](NativeModes.md). The local `.artifacts/evidence/visualizers/bubble/particle_glow/20261107_particle_glow/`
  contains measurements and logs only. Inspect the hot core, monotonic halo and drifting sub-pixel cores for
  a dark moat or twinkle before accepting.
