# Release / README animated media

The README's animations were a one-off (operator, 20 Dec 2026): there is no animation catalogue to keep, maintain or
regenerate, before a release or after graphics change. `tools/release_media.py` makes one showcase when one is asked
for (a primitive's or a transition's look); the rest of this page is how it draws one.

`tools/release_media.py` owns animated WebP generation. Output never enters product QRCs, persisted Settings, the normal
GODZIP, or runtime asset trees. Without `--output-dir` it goes to ignored folders: `assets/webp/trans/` for transitions,
`assets/webp/viz/` for Visualizers. Another folder is an ignored one under `logs/`, or outside the repository.

```powershell
python tools/release_media.py --list
python tools/release_media.py --kind transition --id jigsaw      # -> assets/webp/trans
python tools/release_media.py --kind visualizer --clip logs/visualizer_recordings/dontyouseemetrying_mixed.jsonl --start-seconds 5 --output-dir logs/release_media
```

Filter deliberately with `--kind`, `--id` and `--variant` using values returned by `--list`. `--duration-seconds`
overrides the capture interval (maximum 30 seconds); absent that override, transitions use their canonical authored
duration and Visualizer motion uses four seconds. Transitions add a 100 ms before/after endpoint hold, recorded
separately from motion duration and included in the manifest's total animation duration. No window, microphone/loopback
device, product run, environment override, timer or realtime cadence starts. The existing deterministic replay clock
owns recorded-feature timing.

The native Visualizer capture prepares a mode as the screensaver does, a record's budget at a time, and offers its one
snapshot again until it draws. Asked for whole in one record, whatever the core's threads had not compiled was compiled
inside that one hidden frame
([R-314](../Historical_Bugs/R-314_A_Capture_Compiled_A_New_Program_Inside_One_Hidden_Frame.md)). Captured output does
not measure live startup or pipeline-warming timing.

Workerless Extruded Bubble capture enters the existing private geometry-arena context and retires it after the
native capture closes, including failure paths. Modes declaring raw musical signals enter current PCM reanalysis;
their recording must contain usable PCM history. Waveform replay receives the showcase's logical viewport and
actual resolved presentation before simulation, so its generated geometry and drawn camera agree exactly.
Select a passage after history priming with `--start-seconds`; an unready or mismatched Waveform snapshot fails
immediately with its index and reason. The tool never silently skips selected frames or bypasses native readiness.

Transition identities come from `rendering.transition_registry`; unavailable identities are excluded. Frames go through
`tools.native_transition_capture.NativeTransitionCapture` (the native core's frame, as the product draws it) and
production request parameter resolution. The same authored seed and deterministic fixture images are reused; lossless
endpoint captures must exactly match those photographs. Canonical appearance is captured for every identity; Blinds'
authored styles and Block Spins' edge-glass options are additionally enumerated from their canonical option owners. This
does not claim exhaustive surface-control combinations or physical appearance approval.

**Transition showcase contract:** the tool loads every Windows-local original `assets/usu/scenes/UsuScene<N>.png`
(`tools/usu_scenes.py`). Missing originals fail loudly; fixtures are never substituted for published artwork. Each
regeneration picks and records a dark-and-bright scene pair (mean luma at least `usu_scenes.CONTRAST` apart, either
order) and seeds, so successive showcases cycle through the scenes, crops to 16:9 without stretching,
and captures A→B, a 700 ms rest, then B→A with a changed direction/order. Both loop ends hold A for 350 ms.
Capture at twice publication size; publish at **480×270, 24 fps, authored speed**, quality 92, encoder method 4 with
keyframes every 150 frames. About 10 MB is comfortable, not a cap; do not squeeze a good showcase to meet that number.
An explicit `--max-bytes` request admits the tool's bounded quality reduction and loud failure below its quality floor.
Scene pairs/seeds remain stable in the manifest for unchanged entries; random choice does not itself stale a capture.

Both default folders are excluded from normal Godzips. Generation happens only on explicit request, never after new or
changed graphics. Guided Setup's still images are maintained separately. The tool's list leaves out Warp Dissolve,
Particle and Blinds Flat (`SHOWCASE_TRANSITION_EXCLUSIONS`). These transition publication rules do not change Visualizer
capture/encoding rules below.

Visualizer identities come from the active canonical mode registry and each mode's actual curated preset catalogue;
Custom is excluded. The filename-derived variant survives sparse authored slots. The tool accepts only non-archived,
schema-2 operator recordings under `logs/visualizer_recordings`; synthetic fixtures and archived takes are rejected.
Select an active passage with populated recorded features (and recorded PCM history for modes that consume it); a schema
number alone does not establish a representative musical signal. It replays the passage's pre-roll through the existing
`ReplayBeatEngine`, production logical ticks, immutable capture, mailbox and `QuickVisualizerPresentationSync`, then
draws published snapshots through the native route (`NativeFrameCapture`, the process's hidden host). The authored
preset stays intact. The capture pins Scene3D High quality, draws on a plain dark grey (`VISUALIZER_BACKGROUND`,
operator 2026-10-17; no photograph behind the card), supplies the fixture photograph to reflection-capable modes, and
places the canonical card (`showcase_presentation`: the canonical card height at the capture's aspect, uniformly scaled)
in a centered stage with room for 3D overflow. A framed 3D mode's lens is authored against the canonical card height, so
enlarging the card's world extent instead of scaling the card would reveal more scene than the preset's starting view
frames; the replay's own activation applies that starting view as the product does. The frames are then cropped to the
union over the run of every pixel the mode drew (`content_box`, a 1% margin, even dimensions), so no showcase carries
empty space around its content and nothing a frame drew is cut. This is a production-renderer showcase, not a
full-desktop or mixed-refresh acceptance test. The capture runs on the product default, Vulkan, so the Vulkan-only modes
and features capture as the product draws them. Three rules keep the native route's frame exact: the stage's item lies
on whole pixels at any capture width (the route refuses a half pixel); a sparse capture hands Extruded Bubble at most
the renderer's drift window (`STEP_HISTORY`, `tools/visualizer_replay/driver.py`), so a first snapshot seconds into the
clip restarts drift as the product's renderer does after a long gap; and a frame is read only once its texture uploads
committed (`DrawWatch(settled=True)`). `tests/test_capture_studio_vulkan_gpu.py` captures Extruded Bubble through the
Capture Studio's own path.

**A wallpaper behind a capture** (operator, 4 Dec): `--wallpaper PICTURE` (Visualizers only) puts a picture behind the
card in place of the grey, decoded and Fill-cropped as the product fits a wallpaper (`fit_wallpaper`);
reflection-capable modes mirror that same picture. The kept part has the frame's own shape and closes in on what the
mode drew (`round_the_mode`); cropped to the mode, only a rim of the picture would be left. Release showcases pass none
and stay on grey. The Visualizer Capture Studio (`tools/visualizer_capture_studio.py`) passes
`assets/usu/Usu_Underwater_Lab_1440p.png` by default (`usu_scenes.UNDERWATER_LAB`: Windows-local and never bundled, like
the Usu scenes). Its Wallpaper row also offers the Usu scenes, any picture, and Plain dark grey. A missing picture stops
the capture with its path and what to do. Bar: `tests/test_capture_studio_wallpaper.py`.

**A scene fills the picture** (operator, 24 Dec: the wallpaper round an opaque mode "adds an extra chunk ... like a
massive border"): with `--fill-scenes`, on by default in the Capture Studio, a look that is a whole scene of its own is
drawn edge to edge, without wallpaper. The look is drawn small over black and over white at three moments
(`scene_bare`): where more than half of what stands behind shows, it is bare; up to 5 % bare is a scene. Nothing is
declared per mode or preset, so an edited look is judged as it is. The two kinds lie far apart: a scene bares nothing,
bars, layers and figures about half and more.

**A film that is played round and round** (23 Dec): `--loop-ms N` draws N ms more than are shown and fades them into the
beginning (`close_loop`, light mixed as light): the first picture then is the natural next one after the last. With
`--orbit` the camera swings out and back once in the film's length by the mode's own easing (`swing_auto_rotate`,
`tools/visualizer_replay/driver.py`), with degrees below zero to the other side. Such a film is encoded by
`encode_film`: every picture whole, a little grain, the best quality that fits the size; its report carries the measured
jump from the last picture to the first beside the film's usual and largest step. `--edge-to-edge` makes a mode the
whole picture, `--close-in PART` keeps the frame's shape and lets the mode take that part of its width or height, above
1 more than the picture holds.

## The showcase that makes itself

A release's top picture (stills of the whole saver, cross-faded, bordered, under 10 MB) and the close-ups of its new
Visualizer presets come from Border Studio's **Showcase** page (Godzip Foundry's card "Showcase Maker"; operator, 23
Dec: "I still have to do the captures and arrangements and cycling"). `PY tools/srpss_border_studio.py`, Showcase: it
proposes more slides than the show needs; the operator keeps, orders and changes them, then presses **Make the show**.
The finished WebP and a ready `<img>` line come out; nothing is uploaded. Each slide fades into the next, and the last
into the first, in two pictures of 100 ms as in the published ones: more of them cost the width at which the cards can
be read. The same without a window: `PY tools/showcase_core.py propose`, `make --webp`, `webp`.

- **The stills are the saver itself.** One run of `tools/d1_run.py --private-desktop --showcase-session` shows every
  slide in turn (`tools/showcase_session.py`): theme, preset and arrangement go through the product's own owners, the
  arrangement as a loaded layout slot, and the picture is read from the window's own swap chain once every card has its
  content. Nothing appears on a display, nothing sounds, and nothing outside the run's own folder is written.
- **The arrangements are the operator's own**, the saved layout slots of their Dashboard profile, straight or mirrored.
  A card without content gives its place to one that has some. Every slide's note says so.
- **The operator chooses the Visualizer's moment** (operator, 23 Dec). Each slide has its Visualizer and preset, picked
  from their pictures, its own recording (`logs/visualizer_recordings`) and **Seconds in** (20 at first), all kept in
  its recipe, so a show can be made again. The music starts anew for every slide, 14 to 24 s before the chosen second
  (`showcase_previews.music_start`): water, bubbles and ribbons have their run-in. The second is counted from the first
  sound the slide's session heard, and the frame is read when it is reached (`show.json` says how far off it was). **Try
  another moment** draws the seconds round it as the slide's own card shows them (its saved extent, turn and size on the
  display, the music begun at the same place): the still is that picture. The fullest picture is marked, a click takes
  one.
- **A proposal looks before it proposes** (`showcase_core.Looks`): it draws the slide's Visualizer in the slide's own
  card at its own seconds (once, 5 to 30 s for each; the pictures are kept) and goes by what stands there. The colours
  of that second count, not the preset's name or its usual picture. A figure that stands alone (sphere, Lissajous) wants
  a place of its own shape, and one that fills less than three tenths of its card is refused, as are bars and lines that
  reach over less than six tenths of theirs; so is a layout whose Visualizer has less than 6 % of the display. A preset
  whose colours wander with the clock is never proposed, for no picture tells what the show will catch. A proposal stays
  at 20 s unless that moment is blown out, nearly empty or covered by one thing the other seconds have not; then it
  takes the nearest good one between 16 and 26 s, and the slide's caption says so and why. A second the operator chose
  never moves. The saver draws its bubbles anew in every run, so a look can miss what only the show's own run brings
  before the lens. Plain Spectrum bars are proposed only where no other mode has the colours.
- **The text is fit for a public page** (`tools/showcase_text.py`): gaming, tech and anime news and gaming subreddits.
  Every other source is left out until its tick on the page (`--also KEY` without a window) brings its card back. Lines
  that are only an address or a site's name, offers, politics, violence and other languages are dropped.
- **A card is full first**, 85 % of the rows that fit or more (23 Dec: nobody reads a repeated line at three seconds a
  slide, everybody sees an empty card). Lines no slide has yet are used first, then those that stood at least two slides
  away, the least shown first, then, only up to those 85 %, a neighbour's; never one twice on a slide
  (`showcase_data.Turns`). The followed games go the same way. A show goes round, so its last slide is its first one's
  neighbour. A card that would have fewer than three lines gives up its place. Give-aways, sales, deals, free weekends,
  polls and adverts help out only up to two thirds of a card: one of them is worse than a gap of a line or two, and
  Reddit's rows grow to fill their card anyway. The run counts what each card shows and what would fit (`filled` in
  `show.json`) and tells every card that stays under 85 %. **Fetch fresh headlines** (`tools/showcase_headlines.py`)
  reads the publishers chosen in the app's settings once, through the app's own feed reader, into the tool's own folder;
  it runs only when it is pressed, and it is the one part that uses the network.
- **System Stats shows a calm example**, not the load of the machine making the show. The time zone under the day is
  off: it says where the operator lives.
- **No two slides tell the same.** Achievement Pulse shows another of the operator's games on every slide: one with a
  cover and an unlocked achievement, first those whose name fits the card's title (`TITLE_LETTERS`), of these the ones
  whose achievements' names are on disk, so that there is something to list, then by how much is unlocked; the oldest,
  with no game before it to name, comes after its equals. Steam gives those names only while the card shows that game;
  where they are missing the list stays away. The forgotten-games card draws again by its own rules, Friend Pulse shows
  other friends. They are real, with their avatars; those who are online come first, and someone Steam calls away or
  asleep at the machine counts as online.
- **The data is real, from copies** (`tools/showcase_data.py`). Copied is only what its list names: feeds and their
  pictures, Reddit posts, weather, the Steam cards' records and pictures. Credentials, keys and tokens are refused by
  name and by content, and mail is never opened: the mail card shows invented mail (`tools/showcase_authored.json`). In
  the copies the newest story of every source is minutes old; stories with a picture on disk lead; the forgotten-games
  card draws only games whose cover is there and that are not for adults only. The run has no network. The songs are
  invented too, each with a cover cut from another wallpaper, and no show plays one twice.
- **How the parts are matched** (`tools/showcase_match.py`): plain colour arithmetic in OKLab, no model. A wallpaper, a
  theme and a preset (from a small picture of each preset, `tools/showcase_previews.py`, drawn once) each have a profile
  of their hues weighted by how colourful they are. Two agree by the share of hues they have in common, or, worth less,
  by hues opposite each other; between greys hue hardly counts. A theme whose cards are much lighter or darker than
  those of the operator's starred themes loses points. Display-wide, a preset that draws a whole scene wins over bars or
  a figure, and the theme's card border must go with it: the toast's edge is all one sees of the theme there.
- **At most two slides of one Visualizer mode**, cards and display-wide together, as long as another mode has a preset
  left (`showcase_core.MODE_SLIDES`). By hand any mode can be chosen as often as one likes.
- **The order:** the strongest slide opens, unless it has the fullest arrangement, and a display-wide one ends the show:
  the last is what one remembers. Every fourth slide is display-wide, and no two of one Visualizer or two display-wide
  ones stand side by side, nor two of one arrangement where that can be helped (one saved twice, like the operator's 1
  and 5, counts as one). Arrangements of ten cards or fewer are used first, because they still read at a release page's
  width, and of two saved alike one comes last. The operator orders as they like.
- **Cards are left out until the subject breathes** (`showcase_core.leave_out`): while a slide has more than ten, or
  they cover more than 62 % of the display, or less than 85 % of a boxed figure shows, the card goes whose place frees
  most, four at the most, never the Visualizer, the player or a clock. The caption names them; **Other cards** offers
  the same slide with one more or one less.
- **Where the cards may lie:** a map of what the eye goes to (patches unlike the picture's mean colour, and fine detail)
  says how much of the wallpaper's subject an arrangement hides. The upper end of the subject, a figure's head, counts
  for more than half, and a figure cut off by the top edge costs room. The arrangement is mirrored when that leaves more
  free. The clock counts where the layout's display shows it: each face has a place of its own. Where a wallpaper has
  **boxes** round its faces and figures (`tools/showcase_subjects.py`), they decide instead: no card or clock on a face,
  no clock on a figure, most of a figure visible and in one piece. Somebody small may stand wholly behind a card, but
  not behind a Visualizer one sees through (bars, lines, a figure without a scene of its own). A third kind of box marks
  **writing**, an address or a signature: such a wallpaper is never proposed and is no song's cover, but it can be
  chosen by hand, and the caption says so. A wallpaper that leaves an arrangement no such room is not proposed for it;
  one nobody has looked at is only taken where every other one is refused, for an address may stand on it, and the
  caption says so (a glance with **Mark the subject** and no box settles it). Wallpapers with black bars are left out.
  **Mark the subject** opens the wallpaper with the slide's cards over it to draw the boxes with the mouse; they are
  kept in `subjects.json` beside the shows, never committed. A picture unfit for a release stays the operator's to see
  (**Never this wallpaper**; **Allow one again** beside it brings it back).
- **It remembers:** each show is a folder under `.artifacts/evidence/media/showcase/` with its slides (`show.json`) and
  stills; a proposal avoids the wallpapers, themes and presets of the last three. The page's own state is `page.json`
  beside them.

**Close-ups** (Border Studio's third page, or `PY tools/showcase_closeups.py list` / `make`): every curated preset that
the last version tag does not hold, each ticked; a preset that only got another number is not new. Each goes through the
Capture Studio's own path (`visualizer_capture_core.capture_webp`): six seconds of the chosen recording, 960x540 (drawn
at least twice as wide, for smooth edges), no frame, under 10 MB, closed as a film that is played round and round.
**Which six seconds** each preset decides by itself unless a second is given: `showcase_previews.liveliness` draws it
small through the whole recording once and `strong_passage` takes the stretch that is lively throughout and ends as
strongly as it begins. A preset that draws a whole scene is the whole picture; any other is closed in on until it
reaches the picture's edge, on the wallpaper whose colours agree with it best and whose middle holds no face or figure;
all of them on the Underwater Lab, another picture or plain grey is the other choice. Where asked and where the mode
can, the camera swings out and back, faster than a mode circles by itself: at that speed six seconds would hardly show
it. It swings to the side where the picture's light lies: a sun comes to the middle instead of leaving. The log tells
each film's jump at its seam beside its own largest step. They land in `.artifacts/evidence/media/showcase_closeups/`.

Tests: `tests/test_showcase_data.py`, `tests/test_showcase_text.py`, `tests/test_showcase_core.py`,
`tests/test_showcase_page.py`, `tests/test_showcase_closeups.py`.

## Capture and encoding rules

Capture defaults to lossless 1280×720 PNG frames at 30 fps. WebPs start at 960×540, quality 92, loop forever, and carry
no EXIF/ICC/XMP metadata. The explicit encoding policy reduces fps and dimensions while retaining quality; each
attempted combination is recorded. A still image or an asset that exceeds the configured budget fails loudly without
substituting a renderer or lowering image quality. Temporary lossless frames are removed after encoding. Default budget
is 10 MiB; `--max-bytes` can choose a smaller review budget. GitHub currently allows at most 1000 assets per release,
each under 2 GiB. The tool enforces the per-file ceiling and manifest asset count; publishing and admission alongside
existing release assets remain separate operations. [GitHub release
limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

`release_media.json` maps `kind/identity/variant` to filename, curated source file, clip/hash/start, duration,
dimensions, fps, encoding attempts, asset hash and pre-capture Git revision/status/source-tree digest. The source digest
includes JSON settings/presets. Regeneration occurs only when capture inputs/source bytes differ or the output is
missing/corrupt; a commit alone does not stale unchanged source bytes. A source change conservatively stales the
catalogue rather than guessing dependency ownership. Source hashes are checked before each case and after
capture/encoding; changes against the catalogue's initial source or during capture fail loudly and discard the new
artifact. Recorded input bytes are checked again before publication too. Rerun at a stable checkpoint; there is no
mixed-source fallback. Existing files without manifest ownership are refused. Successful entries are persisted after
each case; failures are printed and saved to `release_media_failures.json`, and the command exits nonzero.

Focused regression authority is `tests/test_release_media.py` and `tests/test_release_media_transition_loop.py` (scene
pairs stable and varied, 480 px wide at the composition's aspect, missing scenes refused, the loop's frame count, exact
ends and rest): canonical enumeration, real WebP loop/duration/metadata, quality-preserving size reduction,
stale/corrupt output admission, recorded-clip restrictions and Extruded Spectrum's registered production replay/snapshot
path, endpoint-hold duration, discarding media when source changes, and camera parity (every framed preset that authors
a starting view resolves the same eye, offset and lens through the showcase as through the product's activation, Home
pose and default card; negative controls drop the starting view and enlarge the card's world extent). A bounded local
offscreen sample proves artifact generation on the current GPU; there is no release gate on these files.

## Pictures in the release notes

`gh` cannot attach a picture to a release's text; only the signed-in web page can. So the notes' pictures lie on the
branch `release-media`, a folder a version, which shares no history with `main` and never merges into it. The notes link
each by its commit: `https://raw.githubusercontent.com/<owner>/<repository>/<commit>/<version>/<file>.webp`, in an
`<img width="70%" alt="…" src="…" />`. A new version adds its folder as one more commit on top. **Never delete or
rewrite this branch:** published notes show their pictures from it. Every edit of a draft gives it a new address, so the
last one is the one to hand over.
