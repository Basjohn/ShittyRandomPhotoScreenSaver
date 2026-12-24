# Visualizer Preset Repair: data ownership and safety

`tools/visualizer_preset_repair.py` is the Foundry/CLI repair owner. It does not maintain a separate list of Visualizer
controls: `visualizer_presets.preset_artwork_keys()` reads the typed mode spec, and missing controls come from canonical
defaults. New drift gains, ray controls and camera metadata therefore follow the same path as existing artwork, and so
do the audio-analysis (technical) keys: they are spec controls in each mode's `technical` bucket, owned keys hidden from
Settings included, so a new one is filled and guarded like any other. Experimental values belonging to disabled
authoring choices remain stored.

## Admission and migration

- Shared preset section extraction reads direct `settings`, dotted SST settings, `spotify_visualizer`, and
  canonical `snapshot.widgets.spotify_visualizer`. Import and repair use the same extraction and migrations.
- Repair retains every output key of the shared migration, rather than a second hand-written rename list.
  In particular, old cosmetic Ray Flicker becomes Ray Shimmer with its authored value; defaults fill only missing
  values. An already authored Shimmer takes precedence over the old alias.
- Existing flat settings are repaired in place, without creating a second snapshot authority. A legacy
  backup-only payload migrates into one live snapshot section before its retired backup block is removed.
- Explicit preset mode mismatches are rejected before mutation. Starting-view metadata must pass its shared
  validator. Names, descriptions, starting views, unrelated widgets and operator metadata remain authored data.
  Reindex and Swap change filename slots and index/name metadata only; they do not sanitize artwork, and a file keeps
  its own shape in them too.
- Repair keeps each file's own shape: key order, top-level metadata, indentation, escaping and line endings.
  The merge, in-place patching and formatting live in `core/settings/visualizer_preset_file.py`, shared with the
  Studio's Save and Save To <Preset> (which write only edited keys and remove nothing).
  Save Camera uses the same patcher for the current evaluated starting view and its lens/Camera Position.
  A section key is removed only when it is a visualizer setting the shared migration retired, renamed or ruled
  foreign; inert authored entries (the view pose inside the artwork, `preset_<mode>` slot metadata, notes) stay.
  A missing control goes to its sorted place in a key-sorted section, otherwise right after its nearest registry
  predecessor already in the file. A preset with nothing to repair is backed up but its bytes are not rewritten.

## Mutation and recovery

Repair serializes and validates before replacing the source. It keeps its recoverable backup outside the curated
tree and compares source bytes before and after backup creation, refusing an observed newer edit. This is an
optimistic check, not a claim of cross-process compare-and-swap locking. Replacement uses the shared sibling-temp
atomic writer, so failure cannot leave a partially written source. Undo-history persistence uses the same writer.

Undo preflights every backup and expected destination hash, refuses a newly occupied original filename, and
reads all before-images before writing. It atomically restores complete backup bytes before deleting obsolete
destinations, retaining any path which is also another row's restored source. A failed multi-file action rolls
back its before-images; rollback failures are reported with retained backups required for recovery. Byte writes
preserve original line endings. Ordinary repair retains its existing two-backup rotation; paired transactions
keep unique backups referenced by Undo.

## Directory authority and explicit replacement

`core/visualizer_preset_tree.py` owns direct enumeration and explicit replacement. The retired preset inventory
manifest has no reader, writer, regeneration action or export entry. Runtime reads and reloads never prune files,
select a duplicate by mtime, or rewrite source presets. Duplicate runtime slots retain the reader's logged,
deterministic filename precedence; their files remain intact. An ambiguous incoming replacement is rejected.

Export snapshots the admitted directory files and writes their exact bytes; it never writes to its source.
Folder/archive import and source-to-release refresh validate every incoming file through the preset reader before
touching a target. Source bytes and metadata stay unchanged. Loose imports validate their entire batch and slot
uniqueness before any target mutation, retaining their existing canonicalization behavior.

Explicit replacement owns only numbered curated filenames in registered modes. Custom, unsupported-mode and
unnumbered operator files survive; a conflicting unnumbered target is refused. Every touched target has a byte-exact
before-image, checked again before promotion/deletion. Atomic individual writes are followed by stale-target removal;
a failure restores prior writes. Rollback refuses to overwrite an independently changed target and reports the
retained recovery directory containing before-images and their target paths. That directory is a
`srpss_preset_recovery_<timestamp>` folder under the data root's `preset_recovery/`
(`core.settings.storage_paths.get_preset_recovery_dir`, the one owner of data-root paths; never `%TEMP%`, which Windows
may empty). After a later replacement succeeds, only the newest `RECOVERY_KEEP` (3) recovery folders are kept and
older ones are pruned; a failed replacement and the startup bootstrap of the shared tree prune nothing, and no timer
or startup sweep exists. These checks are optimistic, not a cross-process filesystem transaction. No source directory
or preset is deleted.

A missing shared ProgramData tree may be bootstrapped once from validated bundled files. A failed bootstrap is loud and
creates no empty replacement authority. Existing SCR/Diagnostic/Dashboard shared catalogues are read directly, without
startup reconciliation or deletion. Onefile payloads include the preset directory through the normal data-directory
bundle; they do not get an independent inventory.

The two Inno installers retain their established explicit clean replacement of shipped ProgramData data and the
Dashboard application tree. This installer policy is separate from runtime/import ownership and is unchanged by manifest
retirement. Build Foundry validates source JSON without writing it. `tools/regenerate_visualizer_shipped_presets.py`
explicitly refreshes the release mirror; `--check`/`--dry-run` compare directory entries and bytes without writes.

Both installers grant ordinary users Modify on the shared `SRPSS/presets/visualizer_modes` data directory and its
descendants. Studio's atomic sibling-file replacement needs modification/deletion rights on existing shipped presets,
not just permission to create a file in their parent. The installed application/helper binaries and other ProgramData
trees retain their existing permissions. Runtime never changes ACLs or redirects failed saves to a second catalogue.

## Focused proof

`tests/test_visualizer_preset_repair_eb.py` crosses real repair/import/reindex/swap/Undo boundaries with test-owned
data: all newly added fields, default fill, rename precedence, payload shape, metadata, backups, idempotence,
failed atomic promotion, concurrent-edit rejection, wrong-mode rejection and multi-file Undo recovery.
`tests/test_visualizer_preset_repair_integrity.py` retains slot/collision/paired-Undo guards.

Read-only prospective repair of all80 current curated files preserved effective settings and starting views,
with zero source writes (`tmp/eb28_preset_repair_audit/readonly_catalog_receipt.json`). This receipt identifies
that audited source state; tests never pin mutable operator preset values. `--audit-curated` is the tool's
non-mutating structural audit; `--repair-all` is explicitly mutating and is not an audit substitute.

`tests/test_visualizer_preset_tree.py` proves invalid/ambiguous-source rejection before mutation, source immutability,
startup duplicate preservation, explicit deletion ownership, rollback/recovery and concurrent-edit protection.
