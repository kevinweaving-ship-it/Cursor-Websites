# Google News publication (Publisher Center)

Google News **no longer uses RSS or web locations submitted in Publisher Center** (change completed March 2025). Publication pages are generated automatically from crawled content, favicon, and site name.

https://support.google.com/news/publisher-center/answer/15898024

## What we ship on live

| Piece | URL / file |
| --- | --- |
| Permanent news section with HTML links | https://sailingsa.co.za/sailing-roundup/ |
| News sitemap (last 48h) | https://sailingsa.co.za/sitemap-news.xml |
| Roundup RSS + WebSub | https://sailingsa.co.za/roundups.rss |
| Live results RSS | https://sailingsa.co.za/regattas.rss |
| Publisher JSON-LD | `NewsMediaOrganization` on home + hub + articles |
| Favicon for Google News logo | `/favicon-48.png` |
| Site name | `SailingSA` |
| Googlebot-News | `robots.txt` Allow `/sailing-roundup/` and `/regatta/` |
| Instant ping | `/var/www/sailingsa/deploy/notify_google_publication.py` |

Builder: `sailingsa/deploy/google_news_publisher.py`

## Publisher Center (Google account)

Open https://publishercenter.google.com/ signed in as the Search Console owner for `sc-domain:sailingsa.co.za`.

Still useful there:

- Confirm the property is this domain
- News Showcase / Reader Revenue Manager **if** Google offers them in ZA
- Global distribution (leave worldwide unless you must restrict)

Do **not** spend time pasting RSS URLs into Publisher Center. Google ignores those feeds for Google News now.

## Rebuild

```bash
/var/www/sailingsa/api/venv/bin/python3 /var/www/sailingsa/deploy/google_news_publisher.py --web-root /var/www/sailingsa
/var/www/sailingsa/api/venv/bin/python3 /var/www/sailingsa/deploy/notify_google_publication.py --auto-live
```
