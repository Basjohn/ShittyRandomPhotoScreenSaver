# Preparing a release: from the merged work to a draft

The whole way to a draft on GitHub that the operator only finishes and publishes. First done for 5.2.2 (29 Dec 2026).

**Whose word:** the build, the draft and the upload of the built files each need the operator's own yes. **Publishing is
always theirs**, and so are the slideshow, the opening line and the sign-off. A draft is private; the picture branch
(step 6) is not.

`PY` is the repository's Python (`.venv/Scripts/python.exe`), `V` the version (`5.2.3`). The commands are for Git Bash,
in the main checkout.

| Step | Done when |
| --- | --- |
| [1. Is the work ready](#1-is-the-work-ready) | everything merged and tested, no significant bug open |
| [2. The shader list](#2-the-shader-list) | `shader_recipes.py --check` says it is this build's |
| [3. The build](#3-the-build) | five packages in `release/gitpack` |
| [4. The trial](#4-the-trial) | every run clean **and every picture looked at** |
| [5. The text](#5-the-text) | `logs/release_media/V/notes.md` |
| [6. The pictures](#6-the-pictures) | GitHub serves the same bytes |
| [7. The draft](#7-the-draft) | the draft holds text and pictures |
| [8. The files](#8-the-files) | GitHub's five hashes are ours |
| [9. Handing over](#9-handing-over) | the operator has the last address and what is left |

## 1. Is the work ready

- `main` is `origin/main`, clean, and [the whole suite](../TestSuite.md#whole-suite) has passed on it, started early and
  in the background. No significant bug is open: one that is found later, in the build or its trial, stops the release,
  and steps 2 to 4 are done again.
- The version (`versioning.py`) is the next one. A build that replaces an unpublished one keeps its number: put the
  older packages out of reach, or two different builds carry one name.

## 2. The shader list

Made last, when everything is merged, for any change of a preset, a pack or the core makes it stale: [the shader
list](GitHub_Remote_Build.md#the-shader-list-before-a-release). It ships in the packages, so it is committed and on
`main` before the build.

## 3. The build

```
PY -u tools/build_runner.py --mode github --run > logs/lead/product_build.log 2>&1
```

- **Without `--select`:** the runner's own choice is the whole release (both products and installers, the Linux
  Dashboard, both native cores, the Reddit helper when it is stale). Its log lists it, and what it could not select and
  why: read that line before leaving it alone.

- About 40 minutes, in the background; its end is notice enough. GitHub builds the pushed `origin/main`; the log's first
  line names the commit. Write it down: step 7 needs it.
- **Nothing is merged to `main` until it has ended:** the installers are compiled here, after the download.
- Afterwards `release/gitpack` holds two Windows installers and the Linux Dashboard as AppImage, `.tar.gz` and `.deb`.
- More: [GitHub Remote builds](GitHub_Remote_Build.md).

## 4. The trial

`tools/built_product_run.py` runs a built program unseen and silent. In each of the three folders the `probe` goes
first:

```
PY tools/built_product_run.py release/screensaver --display 1 --scene probe
PY tools/built_product_run.py release/screensaver --display 1 --scene saver --seconds 40
PY tools/built_product_run.py release/screensaver --display 1 --scene mode --mode concrete_rain --preset 2 --seconds 45
PY tools/built_product_run.py release/screensaver --display 1 --scene settings
```

- `release/screensaver`, `release/dashboard` and `release/diagnostic`, one after the other within a folder, the three
  folders side by side. `guided` on the Dashboard. A `mode` run for what is new and for the heaviest scenes.
- Clean means: `code=0`, no `violations`, no `faults`, `nothing left running`, contents without `missing` or `unwanted`.
- **Then look at every picture.** The first 5.2.2 passed every report with Concrete Rain's street missing
  ([R-321](../Historical_Bugs/R-321_A_Slow_First_Start_Left_Concrete_Rains_Street_Black.md)).
- **A first start is slow only once.** A new build has empty caches in its first run and in no later one, so the first
  `mode` run is the heaviest scene. From source, `tools/d1_run.py --salt` makes any start a first one.
- It cannot try the installers, sound, a real lock or the Linux packages. Say so in the hand-over.

## 5. The text

`logs/release_media/V/notes.md`, not in Git. Read the last three releases first (`gh release view 5.2.1`) and
`git log <last tag>..main` for what changed.

- Tag and title are the bare number: `5.2.3`.
- A line or two, the slideshow, then `# Heading` for each theme, the most visible first, with short `-` points; pictures
  under the point they show; keys in backticks; small things under `# Fixes`; last, where to report trouble.
- For users: what they will see or feel, in plain words, no file names, no internals, no figures nobody measured. A
  change of something they rely on (a key, a preset that is gone, what an update overwrites) is told, not hidden.
- Every sentence is true of **the built program**. After a new build, read it again.
- The operator's voice is theirs: do not imitate it. Plain text, and hidden marks where theirs goes:
  `<!-- YOUR OPENING LINE HERE -->`, `<!-- IMAGE 1: your slideshow -->`, `<!-- YOUR SIGN-OFF HERE -->`.

## 6. The pictures

Made by `tools/release_media.py` and Border Studio's Showcase and Close-ups pages ([Release
Media](../Reference/Release_Media.md)), about 10 MB each at most. They lie beside `notes.md`. Look at them in motion.

`gh` cannot attach a picture to a text; only the signed-in web page can. So they lie on the branch **`release-media`**,
a folder a version. It shares no history with `main`, is never merged and **never deleted or rewritten: published notes
show their pictures from it.** It is public as soon as it is pushed. This adds a folder without touching any checkout:

```
V=5.2.3; git fetch origin release-media; export GIT_INDEX_FILE="$(git rev-parse --absolute-git-dir)/release-media.index"
git read-tree FETCH_HEAD
for f in logs/release_media/$V/*.webp; do git update-index --add --cacheinfo "100644,$(git hash-object -w --no-filters "$f"),$V/$(basename "$f")"; done
C=$(git commit-tree "$(git write-tree)" -p FETCH_HEAD -m "The pictures of the $V release notes"); rm "$GIT_INDEX_FILE"; unset GIT_INDEX_FILE
git ls-tree -r --name-only $C; echo $C
```

The list must show the older versions' folders and the new one. Then push it with
`git push origin $C:refs/heads/release-media` and put each picture into the text by its commit, so that it can never
change:

```
<img width="70%" alt="NAME" src="https://raw.githubusercontent.com/Basjohn/ShittyRandomPhotoScreenSaver/COMMIT/V/NAME.webp" />
```

Fetch each address once and compare: `curl -s ADDRESS | sha256sum` against the file's own.

## 7. The draft

```
gh release create $V --draft --title $V --target FULL_COMMIT_OF_THE_BUILD --notes-file logs/release_media/$V/notes.md
```

- `--target` is the commit from step 3, in full. The tag is made when the operator publishes, and without this it would
  land on whatever `main` is by then.
- **To change the text later,** read the draft first, for the operator may have written in it:
  `gh release view $V --json body -q .body | tr -d '\r' | diff - logs/release_media/$V/notes.md`. (5.2.2: they had,
  within two hours.) Theirs wins, what they struck out included: take it into the file, then change that.
  `gh release edit $V --draft --notes-file …`; without `--draft` you risk a public release.
- **Every edit gives the draft a new address** and the older ones stop working.

## 8. The files

On the operator's yes; 1 GB took under two minutes:

```
gh release upload $V release/gitpack/*
gh api 'repos/Basjohn/ShittyRandomPhotoScreenSaver/releases?per_page=5' -q '.[]|select(.draft)|"\(.tag_name) \(.target_commitish) \(.html_url)",(.assets[]|"\(.state) \(.digest) \(.name)")'
sha256sum release/gitpack/*
```

Five files, each `uploaded`, each hash the same. After a new build: the same line with `--clobber`, and compare again.

## 9. Handing over

- The address to give is the `html_url` just read, with `/edit/` in place of `/tag/`. Read it last of all.
- Say what is left for them: slideshow, opening line, sign-off, publish. Say what was not tried (step 4).
- `handoff.md`: version, commit, the draft's address, what is open. After publishing, `gh release view $V --json
  isDraft,tagName,assets` shows it public with five files.
- Then clear up: scratch, trial sandboxes, packages of a build that was replaced (to the Recycle Bin, on their word).
