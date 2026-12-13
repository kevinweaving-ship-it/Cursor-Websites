# Google URL notify (News24-style)

Every public URL create **or** content update must ping Google on live. Do not wait for the 6-hour sitemap cron.

## Command

```bash
/var/www/sailingsa/api/venv/bin/python3 /var/www/sailingsa/deploy/notify_google_publication.py \
  https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/ \
  https://sailingsa.co.za/regatta/2026-12-13-ldyc-mirror-nationals
```

`--auto-live` notifies the latest roundup issue plus regattas whose dates include today.

## What it does

1. Rebuilds `sitemap-news.xml` (last 48 hours) and `roundups.rss` / `regattas.rss`
2. Rebuilds `/sailing-roundup/` with HTML article links (`google_news_publisher.py`)
3. WebSub ping so feed subscribers refetch
4. Search Console PUT of `sitemap.xml` and `sitemap-news.xml`
5. URL Inspection on the URLs just published (read coverage; not the JobPosting Indexing API)

## Automatic paths

| Trigger | Path |
| --- | --- |
| New sailor / event / issue folder | minute watch → full sitemap → `notify_new_urls` |
| Live results or rewritten roundup HTML | minute watch → light `notify_google_publication.py --auto-live` |
| Weekend / live special publisher | `publish_weekend.py` → `notify_google_publication.py` |
| Agent added a URL | `.cursor/rules/google-url-notify.mdc` — SSH the notify script |

## Agent GSC

Use Search Console as `sc-domain:sailingsa.co.za` (siteOwner): PUT `sitemap.xml` and `sitemap-news.xml`, then inspect the URLs. Never ask the human to click Publisher Center.
