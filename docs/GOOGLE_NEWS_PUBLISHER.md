# Google News publication

The human vibes. Agents own live SSH (`sailingsa/deploy/SSH_LIVE.md`) and Google Search Console (`sc-domain:sailingsa.co.za`, siteOwner). Never ask them to open Publisher Center, Search Console, or Chrome.

Google News **no longer uses RSS or web locations submitted in Publisher Center** (March 2025). Publication pages are generated from crawled content, favicon, and site name.

https://support.google.com/news/publisher-center/answer/15898024

## What agents ship on live

| Piece | URL / file |
| --- | --- |
| Permanent news section with HTML links | https://sailingsa.co.za/sailing-roundup/ |
| News sitemap (last 48h) | https://sailingsa.co.za/sitemap-news.xml |
| Roundup RSS + WebSub | https://sailingsa.co.za/roundups.rss |
| Live results RSS | https://sailingsa.co.za/regattas.rss |
| Publisher JSON-LD | `NewsMediaOrganization` on home + hub + articles |
| Favicon (Google News logo) | `/favicon-48.png` |
| Site name | `SailingSA` |
| Googlebot-News | `robots.txt` Allow `/sailing-roundup/` and `/regatta/` |
| Instant ping | `/var/www/sailingsa/deploy/notify_google_publication.py` |
| GSC PUT + inspect | Search Console MCP / live `server_api.py` |

Builder: `sailingsa/deploy/google_news_publisher.py`

## Agent GSC steps (do not skip)

1. SSH notify: `notify_google_publication.py` with the new/updated URLs
2. MCP `submit_sitemap` for `https://sailingsa.co.za/sitemap.xml` and `https://sailingsa.co.za/sitemap-news.xml`
3. MCP `inspect_url` for each published URL
4. Do **not** enable the hourly Chrome Request-indexing cron (CPU lock). Do **not** write KEVIN-ACTION.txt into chat.

## Rebuild

```bash
/var/www/sailingsa/api/venv/bin/python3 /var/www/sailingsa/deploy/google_news_publisher.py --web-root /var/www/sailingsa
/var/www/sailingsa/api/venv/bin/python3 /var/www/sailingsa/deploy/notify_google_publication.py --auto-live
```
