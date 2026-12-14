# Wellows Site Audit Kit

Pass a domain and get a client-ready **Technical SEO, AEO, GEO and LLM accessibility** report. The report is Wellows-branded, has a reading-progress bar and filters, and gives every check an evidenced verdict.

New to the kit? Read `START-HERE.md`: install, run, change and update, in plain steps.

## Setup (once)

1. Install Python 3.10+, Git and Claude Code (terminal, desktop Code tab, or IDE).
2. Download the kit:
   ```
   cd ~
   git clone https://github.com/muhammadhassan-commits/Client-audit-report.git wellows-site-audit
   ```
3. Run the setup: double-click `setup-windows.bat` (Windows) or `setup-mac.command` (Mac), or run `python scripts/setup_kit.py`. It installs the packages and Chromium, writes `.env`, asks for a PageSpeed Insights key (optional, for speed data) and checks HTTPS from this computer.
4. Open Claude Code **in this folder**, so it reads `CLAUDE.md` and the `/audit` command:
   ```
   cd ~/wellows-site-audit
   claude
   ```

Updates: `git pull` in the kit folder, then run the setup again.

## Run an audit

In Claude Code:
```
/audit example.com Example Ltd
```

In any Claude setup without slash commands, paste:
```
Run the Wellows site audit for example.com (client name: Example Ltd). Follow CLAUDE.md in this folder exactly, end to end, until the report is built.
```

Claude installs the dependencies, collects the evidence, writes the findings and builds the report. Output:
```
out/example.com/report/example.com-technical-audit.html   <- send this to the client
out/example.com/report/summary.md
out/example.com/findings.json                             <- every verdict
out/example.com/data/                                     <- raw evidence
```

## Run the scripts yourself (optional)

```
python3 -m pip install -r requirements.txt
python3 scripts/run_all.py example.com --max-pages 50 --link-check 120
# write out/example.com/findings.json (see framework/findings-schema.md)
python3 scripts/build_report.py example.com
```

## What it checks

134 checks in 18 areas, listed in `framework/checks.md`:
- LLM and search crawler access for 28 agents (robots.txt, HTTP status, challenge pages, opt-outs, llms.txt)
- Crawlability, URLs, canonicals, meta, headings, content, media and links
- Structured data and entity, and social tags
- Core Web Vitals and Lighthouse
- Security, exposed paths, and injected or cloaked code
- Rendering parity and content parsing
- AEO, GEO, and monitoring and operations

## Run it as a service (Render)

`webapp/main.py` wraps the collectors in a small HTTP API so audits can be started and
collected remotely. An audit runs far longer than any request timeout, so each run happens
in a background thread and the caller polls.

**What the service does and does not do.** It collects evidence and builds the report from a
findings file. It does **not** write `findings.json`: that is a judgement step made against the
evidence. Upload the file and the service validates and builds, or returns the validation errors.

```
POST /audits                      {"domain": "example.com"}  -> job id
GET  /audits/<id>                 status, log tail, evidence file list
GET  /audits/<id>/files/<path>    any file under out/<domain>/
POST /audits/<id>/findings        upload findings.json, builds or returns errors
GET  /audits/<id>/report          the built client report
GET  /healthz                     unauthenticated, for the health check
```

People sign in at `/` with an email and password from `AUDIT_USERS`, which returns a
session signed with HMAC-SHA256 and good for 7 days. Every route except `/healthz` and
`/login` needs that session as `Authorization: Bearer <session>`, or the optional
`AUDIT_API_TOKEN` for scripted callers. Changing a password invalidates every session
signed under the old one.

**Deploy.** Point Render at this repo with Blueprints > New (it reads `render.yaml`), then set:

| Variable | Required | Value |
|---|---|---|
| `AUDIT_USERS` | Yes | Sign-in accounts as `email:password`, comma separated. A password may contain `:` but not `,`. The service returns 503 with no accounts and no token. |
| `AUDIT_API_TOKEN` | No | A token for scripts and CI that cannot use the sign-in form. |
| `AUDIT_ALLOWED_DOMAINS` | Yes | Comma-separated hosts you may audit. A host matches itself and its subdomains. The service refuses every audit without it, so it cannot be used as an open crawler. |
| `PSI_API_KEY` | No | PageSpeed Insights key. Without it the K checks can rate-limit. |
| `AUDIT_OUT_DIR` | Set by the blueprint | `/data/out`, on the mounted disk. |
| `AUDIT_MAX_CONCURRENT` | No | Parallel audits, default 1. |

**Two things to know before you deploy.** Everyone signed in sees every report on the
instance: there is no per-account separation. And `render.yaml` asks
for a 1 GB disk, which needs a paid plan: on the free plan evidence and reports are lost
whenever the instance restarts.

Run it locally the same way:

```
python3 -m pip install -r requirements.txt -r requirements-web.txt
AUDIT_USERS=you@wellows.com:devpassword AUDIT_ALLOWED_DOMAINS=example.com uvicorn webapp.main:app --reload
```

## Limits to know

- **Network:** crawler tests use each vendor's user agent from your network, not from the crawler's IPs. How the CDN treats the real crawlers needs the client's CDN logs; the report lists this as a data request.
- **Request rate:** 2 requests per second, 50 important pages by default. Exposed-path checks are one GET each. No logins, forms or exploitation.
- **Client data:** Search Console, Bing Webmaster Tools, CDN and analytics data must come from the client. Each item names the exact dashboard.
- **Permission:** run it only on domains you own or are engaged to audit.

## Updating

- Crawler user agents: `framework/agents.json`
- Checks and benchmarks: `framework/checks.md` (the builder requires every ID to be reported)
- Branding: `templates/report.html`
