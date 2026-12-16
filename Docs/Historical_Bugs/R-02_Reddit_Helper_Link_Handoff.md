# R-02 — 2026-04-08 / 2026-04-09 — Reddit Helper Link Handoff Fails In Real Screensaver Runtime (Resolved)

## Classification

- [ ] COMPLETELY FUCKED
- [ ] PARTIAL
- [ ] AWAITING VALIDATION
- [x] SOLVED

- **Final resolved state:** real runtime success now holds with a durable reusable scheduled task named
  `SRPSS_RedditHelper`, interactive-only launch authority, normal saver exit, helper-side shell polling, and
  post-handoff self-exit. The queue/clipboard fallback behavior remains secondary.
- **2026-07-28 recovery follow-up:** the original launch-authority fix remains healthy: the installed task is still
  interactive-only, its latest observed result was `0`, and recent queued links reached the helper. A separate
  recovery/ownership family is now active in `Current_Plan.md`: both helper log writers are unbounded, `.bridge_ready`
  is rewritten as a hard availability gate, runtime-created ProgramData paths do not have an installer-owned
  least-privilege ACL contract, and queue terminal/debris retention is incomplete. The current healthy machine snapshot
  has a broad inherited `BUILTIN\Users` write shape across the shared tree; regardless of how that ACL arose, it is not
  an acceptable packaged repair because the same tree contains the helper executable and an `open_settings` command
  spool. Keep Task Scheduler authority intact while P0 replaces the fragile storage/recovery layer.
- **What finally worked:** the winning launch-authority model is:
  - saver writes queue entries and exits normally
  - saver may refresh a benign ProgramData session ticket while active, but that ticket never gates saver shutdown
  - Windows Task Scheduler owns helper launch authority in the logged-in user desktop
  - the task definition is durable and reusable; only the helper process is ephemeral
  - helper waits for shell readiness independently, opens the URL, and exits itself
- **Actual final technical solution:** Task Scheduler registration uses native COM XML registration with
  `InteractiveToken`.
  - the XML owns the principal `UserId`
  - the COM registration call passes empty user/password variants
  - runtime starts the task with `schtasks /Run`
  - helper/browser launch remains shell-native (`os.startfile` first)
- **Why the final solution worked:** it cleanly separated responsibilities.
  - saver no longer tries to birth or manage the helper from the active saver desktop
  - helper no longer influences saver exit timing
  - Task Scheduler provides the user-desktop launch authority without a 24/7 resident process, token tricks, or repeated
    runtime prompts
- **Key failed methods worth preserving:**
  - persistent Windows-login helper: rejected because it kept the helper alive outside actual screensaver use
  - click-path helper bootstrap on the same Reddit exit click: regressed into a black/dark-grey cursor-only trap while
    helper waited for shell readiness
  - saver-desktop preload/spawn, even detached: still regressed into black-screen/dead-Winlogon behavior
  - `schtasks /Create` as the registration authority: kept pulling user-task registration back toward password-oriented
    semantics and failed for this product shape
  - COM XML registration with `encoding="UTF-8"` in the XML declaration: failed because the XML was being passed as a
    Unicode COM string
  - COM XML registration while also passing user/password args into `RegisterTask(..., TASK_LOGON_INTERACTIVE_TOKEN)`:
    failed with credential/logon errors because the XML already owned the principal
- **Useful supporting work that remained part of the fix:**
  - removed the app-driven shutdown race that could kill the session helper before deferred URLs became eligible
  - removed the legacy `HKCU\Run` startup helper path
  - kept MC direct-open behavior separate from real SCR helper authority
  - added ProgramData breadcrumb logging for packaged diagnosis
  - added a best-effort clipboard copy of clicked Reddit URLs as a non-blocking fallback only
  - shortened secure-desktop queue delay from `11.0s` to `3.0s`
  - shortened helper shell-settle wait from `1.0s` to `0.75s`
- **Repo-side proof/harness now available:**
  `python tools\reddit_helper_task_harness.py --action smoke-test --task-name SRPSS_TaskHarness_Test`
  - this locally proved register/query/run/delete of the same native task-authority layer used by the installer/runtime
- **Observed final validation evidence:**
  - installed task now queries successfully as `\SRPSS_RedditHelper`
  - task is `Interactive only`
  - real runtime success has been observed
- **Takeaways:**
  - do not let helper state leak back into saver teardown logic
  - do not trust preview/script success as proof of real SCR behavior
  - for this feature family, Windows launch authority matters more than queue semantics once queueing already works

## 16 Dec: the same trap from Settings and the Diagnostic build, and another way round (tested, not used)

- The launcher told a secure desktop from `SESSIONNAME`, which can read `Console` there, and took a Diagnostic build to
  be on the user's desktop always. So a Settings link, and any link in a Diagnostic build, asked for the direct route on
  the saver's own desktop. Four links in Settings also called Qt or `webbrowser` themselves. Fixed with R-291: the
  thread's desktop name decides, and both take the hand-off there. The routes themselves are unchanged.
- **Asking the user's own Explorer works from a private desktop.** `Shell.Application` ->
  `Windows().FindWindowSW(desktop)` -> `Document.Application.ShellExecute` started a hidden command on `Default` as a
  child of `explorer.exe`, outside the saver's process tree and job. Not used: the helper is proven in real runs, the
  call blocks while Explorer hangs, a SYSTEM saver has no Explorer to ask, and the real Winlogon desktop is untested. It
  is the fallback to try if the helper's task ever fails.
- **Folders behave as the browser did (measured 16 Dec, private desktop).** `openUrl` on a folder, and
  `explorer.exe FOLDER`, both make Windows start a second Explorer on the caller's desktop:
  `explorer.exe /factory,{...} -Embedding`, a child of the COM service and so outside the saver's job. The folder shows
  there, the call reports success, and that Explorer was still running after the job was ended. Why: Explorer's folder
  host has `RunAs=Interactive User` and `AppIDFlags=1`, which Microsoft documents as "bind to or launch the server on
  the client's desktop" (<https://learn.microsoft.com/en-us/windows/win32/com/appidflags>). The list of open shell
  windows (`ShellWindows`) has no such flag and is served from `Default`, which is why asking the user's own Explorer,
  Raymond Chen's method (<https://devblogs.microsoft.com/oldnewthing/20131118-00/?p=2643>), reaches the user: the folder
  opened on `Default` in 0.9 s and stayed after the job was ended. The method's page is about elevation and says nothing
  about desktops; that part is this measurement.
- **A private desktop cannot clear a route for Winlogon (operator's question, 16 Dec).** The bad route did not kill
  anything there either: it only left its Explorer behind. So a route that passes there is shown to reach the user's
  desktop and no more. Why a process left on the saver's desktop ended in a black screen was never established, here or
  in a web search (16 Dec); what is known is which routes did it (above) and that the helper's does not. So on a secure
  desktop Settings' folder buttons start nothing and copy the path (`secure_url_launcher.open_folder`, fixed 16 Dec). Qt
  alone loses that text when the saver is ended; with `OleFlushClipboard` it was still there for a process on another
  desktop of the same window station (measured in a window station of its own, so no one's clipboard was touched);
  asking the user's Explorer stays unused, and the helper is not extended to folders (operator, 16 Dec: it "works and is
  fragile").

## Record Provenance

This standalone file preserves the complete former inline `R-02` record from `Docs/Historical_Bugs.md`. The chronology
and technical claims are retained from that source; only heading normalization, standalone-link retargeting, and removal
of monolith-only section dividers were applied during extraction.
