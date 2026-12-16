# Resolve Studio controls and mode configuration

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for Studio controls and mode configuration (step 9). One item is open: deciding one model for
the two Studio camera-saving buttons, Keep View and Save Camera, then checking every orbiting mode's round trip.

## Index

- [Step 9. Studio controls and mode configuration](#step-9-studio-controls-and-mode-configuration)

### Step 9. Studio controls and mode configuration

**Open work**

- [ ] Studio camera saving has two buttons (operator, 28 Nov, later work): "I think there is duplication in save
  camera. The save camera button works well but there is a second button that claims to be involved with saving a
  camera (And tick mark glyph I think?) which is either useless or poorly explained." The second is the toolbar's
  tick, `keepViewButton` ("Keep View", `StudioShell.qml` `id: keepViewButton`, `controller.keep_view`). It commits the
  previewed lens (FOV) as an undoable edit, and the orbit only when the store's camera policy allows; dolly and pan
  stay previews. Save Camera (`saveCameraButton`, `controller.saveCamera`) writes the preset's starting camera.
  Decide one model: either fold Keep View into Save Camera, or give it a name and tooltip that say what it keeps and
  how that differs. Then check every orbiting mode's round trip (`test_framed_camera_home_round_trip.py`).
