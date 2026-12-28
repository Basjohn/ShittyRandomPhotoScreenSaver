# Address startup and widget legibility

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for two runtime side requests: a prefetch batch asked for before the optional worker is ready is
not retried, and the Weather detail icons stay white on pale cards. Neither is begun.

## Index

- [4. Runtime side requests (operator, 5 Nov; run alongside the order
  above)](#4-runtime-side-requests-operator-5-nov-run-alongside-the-order-above)
  - [Slow startup (operator, 6 Nov)](#slow-startup-operator-6-nov)
  - [Widget theme legibility (open)](#widget-theme-legibility-open)

## 4. Runtime side requests (operator, 5 Nov; run alongside the order above)

#### Slow startup (operator, 6 Nov)

**Context**

- The held-lock rule is in `Docs/Guardrails/Performance_Optimization_Contract.md` section 5, the optional-worker start
  in its appendix.

- [ ] Side defect: a prefetch batch asked for before the optional image_prefetch child is ready fails as "not
  running" (a logged `[PREFETCH]` error); that batch is not retried.

#### Widget theme legibility (open)

- [ ] Theme the Weather detail asset icons: they remain white and become faint on pale cards
      (`rendering/quick/qml/WeatherPresentation.qml`: the pictures are drawn untinted). Done when they take the card's
      text role in every light theme.
