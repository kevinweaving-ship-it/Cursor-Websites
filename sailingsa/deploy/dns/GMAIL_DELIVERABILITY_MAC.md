# Gmail delivery — Mac morning runbook

Do this on **This Mac**. Do not move nameservers. Do not git-overwrite live `api.py`.

## What is actually broken

- Box already sends mail (Postfix) and already DKIM-signs (`ssa2026`).
- Other inboxes often accept that mail.
- Gmail personal accounts (`@gmail.com`) require SPF **or** DKIM in **public** DNS ([Google sender guidelines](https://support.google.com/mail/answer/81126)). Failure is `550 5.7.26`.
- Public DNS still only has Google site verification. No SPF. No `ssa2026._domainkey`. DMARC is already `p=quarantine`, which makes Gmail harsher when SPF/DKIM are missing.
- Website A record is already correct (`102.218.215.253`). Mail stays on this box. We only publish the two auth records into the **same** DNS that already answers for the website.

Do **not** point the domain at BIND on the box. That can take the site down. BIND on the box is a backup copy only.

## Step 1 — Publish two TXT records (the fix)

Open the domain DNS manager for `sailingsa.co.za` (the UI that already has the A record and `google-site-verification`).

Add. Do **not** delete the Google verification TXT. Do **not** add a second SPF.

**SPF** (root `@`)

- Type: `TXT`
- Name: `@`
- Value: `v=spf1 ip4:102.218.215.253 ~all`

**DKIM**

- Type: `TXT`
- Name: `ssa2026._domainkey`
- Value (one string):

```
v=DKIM1; h=sha256; k=rsa; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAqd9tnuKuQsCzJ/Zgg7C1zauL822sEXIRafIQ3DT4AXL3iH9h86TOqWpg4uDF7kNKMJxg8mUA4+YnLuRw4Ds43J5vvSqJkGU1Qu/gmPw53fsD8ssd2oCGAbvV1H18sYfC+ACEVl+uIuhX3cjlDGrrKpGi/w5Orj9xk1YxiwXKuzQxCOh+OPDU1gLUwqSkSkYX/UTTUIoe59XU7MO+c1K6kcFMwkWuTuJC/543ZJ/gNWKl0Zz5qgzC93U28cVrddlc6IYY4EzNdqd7zKqeHPOtyrTyHvwWFLRgzTBOqVBWFjh+c/zFfg9HuYITHYwTLrang4wPKG7JD1U+FXyMZxJXiQIDAQAB
```

Optional same visit: MX `10 sailingsa.co.za` so inbound mail has a home. Do not touch the A record.

Wait 5–15 minutes. Check:

```
dig +short TXT sailingsa.co.za
dig +short TXT ssa2026._domainkey.sailingsa.co.za
```

SPF and DKIM values must show. Google verification TXT must still be there.

## Step 2 — Reverse DNS (stops the next Gmail bounce)

Google also wants PTR: `102.218.215.253` → a hostname that A-records back to that IP.

Today PTR is the Host Africa default `vm103zuex.yourlocaldomain.com`.

In Host Africa (or a ticket): set PTR for `102.218.215.253` to `sailingsa.co.za`. Can take hours.

## Step 3 — Prove Gmail takes it

From the box:

```
printf 'Subject: SailingSA Gmail test\nFrom: SailingSA <noreply@sailingsa.co.za>\n\nping\n' \
  | sendmail -f noreply@sailingsa.co.za -- YOU@gmail.com
```

Watch `/var/log/mail.log` for `status=sent` to `gmail-smtp-in`. Inbox, not 5.7.26.

Also send to a mail-tester address if you want a score.

## Do not do

- Do not change nameservers to `ns1.sailingsa.co.za`.
- Do not add a second SPF TXT (invalid).
- Do not delete `google-site-verification`.
- Do not send SailingSA mail through Gmail SMTP / Workspace unless Step 1 is impossible.
- Do not clobber live `api.py` from git.

## If the DNS UI is locked

On the Mac, create a DNS API key in that same domain account and PATCH the two TXT records. Same values as Step 1. Still do not change nameservers.
