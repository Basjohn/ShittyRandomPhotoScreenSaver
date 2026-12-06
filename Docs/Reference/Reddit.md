# Reddit acquisition and setup

Reddit 1 and Reddit 2 keep separate subreddit, reservoir, runtime model and
placement settings. The family shares provider and appearance settings. Settings
exposes the shared provider above the two member sections; Guided Setup stages
each selected member's subreddit independently through `SettingsDraft`.

## Arctic Shift restoration (3 December 2026)

The existing provider seam is `core/reddit_post_provider.py`; transport remains
`core.network.http.bounded_request`, while `core/reddit_preparation.py` owns the
last-good reservoir and `widgets/reddit_runtime.py` owns cadence and retirement.
Arctic Shift is an explicit provider, using its documented `/api/posts/search`
endpoint, `subreddit`, bounded `limit` and `sort=desc` (creation time). It supplies
title, Reddit discussion URL, score and creation epoch to the existing normalizer.
Archive indexing can lag Reddit; the displayed age remains the post's creation age.

Primary API contract: [Arctic Shift API](https://github.com/ArthurHeitmann/arctic_shift/blob/master/api/README.md).
The supplied `/search?fun=posts_search...` address is the human search UI, not
the JSON endpoint. No uptime guarantee is offered by the service. The new provider
does not silently switch to another provider; failure retains the existing reservoir.
A remote failure (any HTTP error, a timeout, a body that is not JSON) is raised as
`RedditProviderUnavailableError`, the expected outcome the runtime logs as a warning,
like the chain providers' exhaustion; it is not a Reddit block, so Reddit's shared
cooldown is untouched. Arctic Shift has answered an undocumented HTTP 422 for a large
subreddit (7 Dec); its README's documented failure is a query timeout a retry may clear.
It becomes the canonical default for new profiles, while explicit saved choices
remain respected.

Settings places shared provider selection above Reddit 1/2 sections. Enabled FEEDS
cards can select registered publishers or author custom names/addresses and
List/Grid/Compact mode in the existing conditional Widget Setup page, with layout
examples in the page. These controls remain draft-only and perform no network
work on construction or editing. See [Guided Setup](Guided_Setup.md).

Bounded HTTP proof on 3 December 2026 returned Arctic Shift HTTP 200 with 25
`Games` rows, including creation epochs and discussion permalinks. The same probe
received Reddit RSS HTTP 404 and PullPush HTTP 200; this does not establish that
PullPush's response is fresh or usable. Evidence is retained under the task's
ignored handover journal rather than treated as a permanent service-health claim.
