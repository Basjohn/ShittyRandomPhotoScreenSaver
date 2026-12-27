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

## Arctic Shift

The provider seam is `core/reddit_post_provider.py`; transport is `core.network.http.bounded_request`,
`core/reddit_preparation.py` owns the last-good reservoir and `widgets/reddit_runtime.py` cadence and retirement. Arctic
Shift is an explicit provider and the canonical default for new profiles (saved choices are respected), using
`/api/posts/search` with `subreddit`, a bounded `limit` and `sort=desc`
([API](https://github.com/ArthurHeitmann/arctic_shift/blob/master/api/README.md); the `/search?fun=...` address is the
human page). Archive indexing may lag; the age shown is the post's. It never silently switches provider: a failure keeps
the reservoir. Any remote failure (HTTP error, timeout, a body that is not JSON) raises
`RedditProviderUnavailableError`, logged as a warning; it is not a Reddit block, so the shared cooldown is untouched.
Arctic Shift has answered an undocumented HTTP 422 for a large subreddit.
