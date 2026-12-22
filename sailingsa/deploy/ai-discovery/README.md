# SailingSA AI discovery

This is a standalone read-only public HTML-to-Markdown service. It does not change api.py, database records, logged-in visibility, results sheets or existing HTML URLs.

## URL contract

- /llms.txt (frontend root): curated machine-readable directory following https://github.com/AnswerDotAI/llms-txt.
- /index.md for the homepage; /events.md for extensionless pages; /guides/example/index.md for trailing-slash pages.
- Accept: text/markdown on the original public canonical URL also requests Markdown. HTML responses advertise the alternate and describedby link relations. Markdown returns the canonical HTML Link header. Explicit .md representations set noindex, follow to avoid a second Google index.
- The current sitemap index and its child sitemaps define authorized canonical paths; new published pages become eligible automatically. No per-sailor dump, DB access or bulk crawl. Only anonymous upstream HTML is fetched; hidden controls, scripts, forms, private links and gated information are excluded. JavaScript-only/locked pages have public metadata and any visible HTML, not sensitive results from hidden state. Unknown, private and noncanonical paths fail closed.
- Bounded 2 concurrent upstream fetches, 45-second cache, 128 entries/8 MiB max, request/response bounds, Nginx rate limits, no forwarded authentication or client cookies.

## Search-agent rules

Search/user-initiated agents are verified with the official published IP feeds and capped together at 1 request per second. GPTBot, ClaudeBot and other training/SEO scrapers remain blocked. Google/Bing verified search rules and live API protection are unchanged.
The daily range refresh verifies CIDRs and preserves the last good ranges on failure. No broad CIDRs or proxy trust changes.

Sources:
- https://github.com/AnswerDotAI/llms-txt
- https://developers.openai.com/api/docs/bots
- https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler
- https://docs.perplexity.ai/docs/resources/perplexity-crawlers
- https://developers.cloudflare.com/fundamentals/reference/markdown-for-agents/
- https://developers.google.com/search/docs/fundamentals/ai-optimization-guide (Google does not use llms.txt as a ranking feature.)

## Scoped operations

See the repository SSH and production rules before making changes; Nginx vhost is immutable. Only an expressly approved temporary unlock/relock allows modification. The API remains locked. This directory is a deployment source, not a public frontend directory.
1. Stage files in a private directory, compare against production, run the tests with the existing API venv (does not import or modify api.py).
2. Install markdown_server.py into /opt/sailingsa-markdown (root-owned, 0644) and the standalone systemd unit into /etc/systemd/system. Start and verify its loopback port before publishing.
3. Install range refresh executable into /usr/local/sbin/sailingsa-refresh-ai-ranges.py and fetch verified ranges with --initial. Install the daily cron entry into /etc/cron.d/sailingsa_ai_ranges.
4. Back up the exact live vhost, 01-ssa-search-bots.conf, robots.txt and llms.txt. Install the two HTTP-context maps and the server-context Markdown snippet in their named /etc/nginx/conf.d and /etc/nginx/snippets locations. Integrate the verified search gate in the existing search-bot map (remove just the search/user UAs from the scraper list and add $ssa_fake_ai to the existing four-digit block map). Add the AI rate limit at server context and to each location that defines its own limit_req, then include the Markdown location snippet directly after the existing bot gate.
5. Immediately relock the vhost; nginx -t before reload; rollback the scoped files if either check or public smoke fails. Enable only the new systemd service; never restart the API for this feature.
6. Publish frontend llms.txt and robots.txt only after public Markdown smoke. Verify public HTML, Markdown, canonical/alternate headers, spoofed bot rejection, training bot rejection, 404 for a nonexistent Markdown URL and live API health.

Tests: python -m unittest -v test_markdown.py (requires httpx and lxml).
