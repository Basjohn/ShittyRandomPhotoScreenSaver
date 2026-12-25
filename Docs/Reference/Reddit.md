# Reddit acquisition and setup

Reddit 1 and Reddit 2 keep separate subreddit, reservoir, runtime model and
placement settings. The family shares provider and appearance settings. Settings
exposes the shared provider above the two member sections; Guided Setup stages
each selected member's subreddit independently through `SettingsDraft`.

## Every source is down, and most of them for good (asked of each on 26 December 2026)

It is them, not our reading: every address was asked with the app's own headers and by hand.

| Source | Its answer on 26 Dec | For good? |
| --- | --- | --- |
| Reddit's feed (`rss`) | 404, an empty feed named "Not Found", from every address of it tried | Yes: Reddit ended its feeds in November 2026 |
| Reddit's page and JSON (`html`, `public_json`) | 403, a page that asks to sign in | Yes, without an account |
| PullPush | 200, but its newest post is 73 days old | It has taken nothing in since mid-October |
| Arctic Shift, our default | 500 "Technical difficulties"; the site redirects to itself without end | Unknown: Reddit blocked its collecting on 17 Dec, the server broke on 21 Dec, and its [maintainer](https://github.com/ArthurHeitmann/arctic_shift/issues/99) is away and gives no date ("we just have to wait") |

Reddit is closing its public API as well: by several reports new requests ended on 31 October 2026, and what is left
ends in March 2027 ([an overview](https://contextbolt.com/blog/reddit-rss/)). So a key of our own or of the user's is no
way out. What still answers without an account, and what the Feeds card can already read: Lemmy communities
(`https://lemmy.world/feeds/c/technology.xml?sort=Hot`), Hacker News, Lobsters.

What a user sees today: a card with stored posts keeps them, without a word that they are old; one without shows the
technical error itself. The card stays as it is until Arctic Shift's maintainer is back (operator, 26 Dec; a box in
[QoL](../Tasks/QoL.md)).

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
