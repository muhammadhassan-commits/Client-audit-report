# Audit lessons

Traps found on past Wellows audits. Each one put, or nearly put, a false Pass or a
false Issue into a client report. Read this file before writing findings, and
check the relevant lesson before writing the verdict it names.

Each lesson says what misleads and what to do instead. When an audit teaches a
new one, add it to the right section in the same form.

## 1. Running the audit

- **Put every live check on disk before the review.** Browser checks, engine
  answers, directory profiles and re-fetched pages go in
  `out/<domain>/data/manual_checks.json`, and saved page HTML in
  `out/<domain>/data/pages/`. A reviewer cannot verify a fact that exists only in
  the chat.
- **Check the size of every capture before citing it.** A failed first fetch can
  save an 18-byte 429 body under a page's name.
- **After any collector error, check who answered.** Run
  `openssl s_client -connect <host>:443 -servername <host>` and read the
  certificate subject before rerunning anything. A host firewall (cPGuard,
  MalCare, a CDN) can lock the site down mid-audit, and every run after that
  records the firewall, not the site.
- **Copy a data file aside before rerunning the collector that writes it.** A
  rerun during a lockdown overwrote a good `script_integrity.json` with an empty
  scan, and a re-render saved challenge pages into `data/shots/`.
- **Keep bad captures out of the report and deck.** Move them to
  `data/shots/_not_in_report/`. The report and deck read `data/shots/` without
  subfolders.
- **Dated copies:** the builders always write `<domain>-technical-audit.html` and
  `.pptx`. When a dated name is wanted, rename after the last build. Do not copy,
  or the reader sees two identical pairs and asks which one is real.

### Quality review (two judges)

Every client audit is checked by two independent reviewers before the report goes
out. It finds real errors the author and the kit miss: false Passes, fixes that
would cut an engine off, and many overstatements. It adds about 2 hours (1h40 to
3h40 on recent audits).

1. Build the draft from `findings.json` and keep a copy of it
   (`review/findings.draft.json`).
2. Write one brief for both judges: where each kind of evidence lives, this
   lessons file, the copy rules in `CLAUDE.md`, and a fixed output shape (a ruling
   per check, the problems found, complete replacement text, what was verified).
   Check the brief's evidence map yourself: a wrong map misleads both judges.
3. **Judge 1** rules on every check: UPHELD, AMEND, REJECT, or MISSED for a
   problem nobody reported. Run it as three parallel parts: AI to E, F to K, and L
   to N plus the executive summary. Name every section intro in the scope, or
   intros keep counts the rulings changed. Have each part write one small file per
   section. One reviewer covering all checks stalls.
4. **Judge 2** reviews Judge 1's rulings (UPHELD_J1 or OVERRIDE) and adds its own
   MISSED items. Start each Judge 2 part as soon as its Judge 1 part finishes.
5. Send a MISSED item about another part's check to the reviewer that owns that
   check. Apply it once, from the owner's ruling. Key MISSED ids by the part that
   wrote them, because two parts can use the same id.
6. Apply Judge 2's text where it overrode and Judge 1's where it was upheld. Run
   apply and build as one chained command (`apply && build`, no pipe), so a failed
   apply never builds the unjudged draft.
7. After the last part, read the summary, top issues and section intros against
   the final checks. Counts change during the review.

A reviewer that stops (session restart, "no progress") resumes with its context
when messaged again. Tell running reviewers about any file written during the
review, and their corrections apply to that file too.

## 2. Writing findings

- **Say exactly what was measured, never more.** Two reviewers found 17 of 28
  claims in one finding overstated: "identical" when six fields were compared,
  "every script" when two files were checked by host only, "which is why" for a
  cause nobody proved.
- **Test every impact sentence for a mechanism nobody measured.** nofollow is a
  hint, not "do not trust". Lighthouse unused code is unused during load, not code
  no visitor uses. A short cache means revalidation, not always a new download. A
  sitemap lists URLs; it does not tell engines to index them.
- **Test every fix for what it costs the client.** Never trade a safety control
  (reCAPTCHA, a firewall) for a lab number on a Low check.
- **Targets match the cited standard.** If the evidence cites Google's 2.5 s, the
  fix cannot say "under 4 seconds".
- **Say whether each recommendation is a Google rule or advice.**
- **Plain language for the manager who presents it.** Lead with the plain meaning,
  then the number. Explain each term the first time it appears in each check. Say
  what a median or p75 means. Start every fix step with who does the work (you,
  your developer, your host).
- **Name only the AI engines the audit actually ran.** Crawler names that were
  tested (PerplexityBot, Claude-SearchBot) stay.
- **Never describe a page from its title or word count.** A page called "Meet our
  specialists" turned out to be client testimonials with 23 videos. Fetch the page
  and read its visible text and media first.
- **Read the client's own pages against each other.** One page said "nobody
  publishes fees" while another said a rival publishes package pricing.
- **Lighthouse phone numbers are simulated.** Say "simulated" when quoting them.
  A fade-in theme gave a simulated 11 to 19 s and a real trace of 0.9 to 2.5 s.
- **Never tell a client to delete something that is still true,** such as an offer
  end date that has not passed.
- **Recommend Wikidata only if the subject meets its notability policy,** and say
  so in the fix.

### Markup advice needs a visible effect

Before any schema fix, check three things:
1. What the markup describes is visible on the page. Google says not to mark up
   content visitors cannot see.
2. The page type qualifies for the feature. VideoObject only gets a video result
   on a watch page, a page whose main purpose is one video. Google's event results
   need a physical location and one page per event.
3. The feature still shows where the impact line claims. Breadcrumbs show on
   desktop results only (since 23 January 2025). FAQ rich results ended for every
   site on 7 May 2026, so test FAQ markup with validator.schema.org and do not
   lower a severity on the old benefit.

Before naming a page as the model to copy, check that page is right itself.
`author.url` must identify one author, not a shared team page. `embedUrl` is the
player address (the iframe src), not the episode page. Do not backfill
`dateModified` with the publish date.

## 3. Before claiming something is absent

- **Search a loose stem and read every hit.** A regex that needed no colon missed
  "License Number: MQ17257". Search `licen`, `fee`, `insurance`, `privacy` across
  `data/pages/`.
- **Unicode hyphens hide terms.** Pages can write E-E-A-T with U+2011 hyphens, so
  an ASCII search finds nothing. Use a separator-tolerant pattern such as
  `E[^A-Za-z0-9]{0,3}E[^A-Za-z0-9]{0,3}A[^A-Za-z0-9]{0,3}T`, and make sure the
  class still allows a dot (`robots.{0,3}txt`).
- **Anchors can be `<a name="...">`.** Search for both `id=` and `name=` before
  calling a fragment target missing.
- **Script-filled pages** often carry their full text in a `data-react-props`
  attribute of the saved HTML. Parse it before calling a page empty.
- **Entity profiles:** a web search that finds no Crunchbase or Wikidata profile
  proves nothing. Open the likely profile URL in a browser, and query Wikidata
  (`https://www.wikidata.org/w/api.php?action=wbsearchentities&search=<name>&language=en`)
  for both spellings. The obvious slug can belong to a same-name company, so try
  the legal-name slug too, and report a collision as an entity-confusion risk.
  Compare the profile's legal name and founding year with the site's own
  Organization markup.
- **Stale facts trace to the site's history.** When an engine or a profile quotes
  a wrong price or plan, grep every saved page, both llms files and any papers
  before saying the site never states it. Then read the Wayback copy of the
  pricing page (`https://web.archive.org/cdx/search/cdx?url=<host>/pricing*&output=json&collapse=digest`).
  One price change had never reached 13 glossary pages.

## 4. Where the kit's own numbers mislead

| Evidence | The trap | Do instead |
|---|---|---|
| `server.json` missing security headers | A failed homepage probe looks the same as absent headers. A null `crawler_access.chrome_baseline.home` is the tell. | Confirm with `preflight.json` `home.headers` and `curl -sSI` on the homepage and one inner page. |
| `server.json` `alt_svc` (K11) | HTTPS-inspecting antivirus strips `alt-svc`, which looks like no HTTP/3. | Read HTTP versions and headers from an SSL Labs assessment run with `publish=off`. |
| crawl `ttfb_ms` (K4) | After the curl_cffi fallback it holds total time, not first byte. | Use Lighthouse `server-response-time`, and call it server response time: it excludes DNS and connection. |
| P1 landmarks | Counts only `<main>`, not `role="main"`. | Check for the ARIA role, and for a second nested `<main>`. |
| `main_word_share` on articles | Includes the sidebar when the theme's main wraps it. | Measure article text against the whole page. |
| `links.json` | Caps at 120 internal and 40 external links. | Check the rest yourself before H1 and H2. |
| `images_missing_alt` (G1) | Counts only images with no alt attribute. `alt=""` passes. | Inspect empty alts, sort decorative from informative, and check the logo's alt. |
| Visible dates (R3) | Counts JSON-LD, meta and `<time>` dates. | Read the rendered text for a date a visitor can see. |
| `empty_headings` (E3) | Flags headings under 3 characters, such as "21". | Read each flagged heading. |
| Visible dates and FAQ signals | Widgets can make every page match. | Check that the match is page content, not template. |
| `h2_first_para_words_median` (Q2) | Can measure template headings ("Related posts"). | Measure inside the article body. |
| crawl `iframes` | Counts embeds only, not self-hosted video. | Count `<video>`, `<source>` and `<track>`, and check `<track>` for captions. |
| Titles in `crawl.jsonl` | lxml drops `<br/>` from titles. | Read the raw `<title>` and og:title. |
| llms.txt link sample, soft-404 probe | Follow redirects, so links that 301 to the homepage read as 200. | Recheck without redirects when the soft-404 status is null or special files share the homepage's byte count. |
| Canonical rechecks | A pattern expecting `rel` before `href` misses `<link href=... rel="canonical">`. | Parse the tag, do not regex it. |
| `build_report.py` | Never prints method notes or the action plan. | Put anything the client must read into a check's evidence or the summary. |

### PageSpeed and Lighthouse 13

- Lighthouse 13 replaced `render-blocking-resources`, `third-party-summary`,
  `modern-image-formats` and `lcp-lazy-loaded`. The numbers now live in
  `render-blocking-insight`, `third-parties-insight`, `image-delivery-insight`,
  `lcp-discovery-insight` and `lcp-breakdown-insight`. Save the full
  lighthouseResult under `data/psi_full/` so the report can cite it.
- In `render-blocking-insight` the `wastedMs` column is labelled Duration: it is
  the file's load time, not a saving. The saving is the audit's `metricSavings`.
  Read `details.headings` before quoting a number.
- Chrome gives the first five large images Medium priority, so below-the-fold
  photos can finish before the LCP element. `image-delivery-insight` never lists
  SVGs: a Canva-style SVG can wrap a 2 to 3 MB photo. Read `total-byte-weight`.
- Lighthouse counts a platform's own scripts (Squarespace) as third party.
  Separate them before failing K12.
- Before calling a page empty or its images broken, open PageSpeed's
  `fullPageScreenshot`. A local network that resets a CDN (seen on Wix's image
  server) produces broken renders the real page does not have.

### Rendering

- `06_render.py` waits for network idle. Pages with reCAPTCHA, Cloudflare
  Turnstile, CMS loaders or video never go idle. Re-render with `load` or
  `domcontentloaded` plus an 8 to 12 s settle, block MP4 on video-heavy pages, and
  say so in the method notes.
- **`visible_h1: 0` can be timing.** A slider hides its H1 until it starts. Before
  saying an element is hidden, re-measure in a live browser after the page
  settles (`getBoundingClientRect()`, the nearest hidden ancestor, a screenshot).
- **Delay-until-interaction plugins hide everything from lab tools.** Hummingbird
  (`wphb-delay-type`, `data-wphbdelayedstyle`), WP Rocket (`rocket-delay`) and
  Perfmatters load scripts only on scroll or keypress. PageSpeed reads 100, renders
  show perfect parity, and forms, chat and analytics never load. Grep for those
  attributes, then read the live page at 6, 25 and 33 s without touching it and
  again after one scroll. Count font preloads too.
- A site's own code can skip tags when it sees Lighthouse or `navigator.webdriver`.
  Read the GTM container and the app's script chunks as text before saying which
  tool loads a tag.

## 5. Scripts and injected code (L9)

- **Cloaked malware hides from bots and headless desktop renders.** One injected
  script exited for 14 user-agent words (bot, crawler, headless, lighthouse, ...),
  built a daily domain from the date and ran whatever it received. The render's
  iPhone pass ran it, and PageSpeed caught it, because Lighthouse 13's phone user
  agent has no "lighthouse" token. Treat any render of a site with a flagged script
  as having run that script.
- **Obfuscation has many styles.** Not only `_0x` names: plain letters escaped as
  `\u` codes, character codes stored as sums like `(43+5)`, and browser objects read
  as `window[f(...)]`.
- **Name every unknown script host before writing Pass:**
  - `*.assetcdn.net` is the WPMU DEV CDN (Smush, Hummingbird).
  - `cdn.apigateway.co` and `www.cdnstyles.com` are Vendasta web chat and forms,
    often white-labelled by an agency. The lazy chunks name the vendor.
  - A `*.a.run.app` host called with `/events?cee=no` after the Meta pixel loads is
    the pixel's Conversions API Gateway. Read
    `https://connect.facebook.net/signals/config/<PIXEL_ID>` as text (never run it)
    and find the `openbridge` endpoint.

## 6. When the site or host blocks the audit

- **HTTPS-inspecting antivirus** (Kaspersky and similar) replaces certificates, so
  fetches fail with "self-signed certificate in certificate chain".
  `scripts/setup_kit.py` saves this computer's trusted certificates and points
  `REQUESTS_CA_BUNDLE` at them in `.env`. Never turn verification off for a client
  audit: the TLS checks would then be Not tested.
- **Hostinger CDN** (`server: hcdn`) checks crawlers by IP, so a Googlebot user
  agent from an office address gets an intermittent 787-byte 403 on cache misses.
  Report AI5 as an Issue lowered to Low with that reason, and send the client to
  Search Console > Settings > Crawl stats > By response.
- **MalCare** (WordPress) blocks an address across its whole network, often on the
  first request. Cached pages load; cache misses get "Blocked because of Malicious
  Activities". A new query string forces a miss and reproduces it. To show the
  block targets the audit's address, ask Google's Rich Results Test, ChatGPT and
  Claude to open the same post with their own new query strings. Grep 403 bodies
  for "MalCare" before writing H1, AI5 or A4.
- **cPGuard** (cPanel hosts) can lock the whole site down mid-audit: a self-signed
  certificate from `app.opsshield.com` and a "Security Check Required" page. Report
  it, and do not rerun collectors into it.
- **Shopify's edge returns 429 to scripted clients** on product and collection
  pages, whatever the user agent; a curl_cffi Chrome handshake gets 200. Report it
  under AI11 (Needs client data), not as a crawler block.
- **Never claim a real crawler is blocked from a user-agent test alone.** See the
  network limitation in `CLAUDE.md`.

## 7. Platform notes

### WordPress
- Rank Math "Autodetect Video" writes a VideoObject named after the post, with
  YouTube's slogan as its description. Check the real video with
  `https://www.youtube.com/oembed?url=<video URL>&format=json`. Fix: Rank Math >
  Titles & Meta > Posts > Autodetect Video off, and delete the Video schema per post.
- A theme's visible breadcrumb and the SEO plugin's BreadcrumbList can name
  different categories. Compare the names, not just that both exist.
- Contact Form 7 with reCAPTCHA loads reCAPTCHA on every page, not only the form.
- A Google Maps embed iframe needs no Maps JavaScript. Check which pages call the
  script before scoping a "load Maps only on the contact page" fix.

### Wix
- Wix serves crawlers a lighter page: same words, headings and links, fewer
  scripts. The AI5 size rule fails on bytes while the content matches, so compare
  words, headings and links instead.
- The crawler version adds FAQPage markup browsers never receive. Compare JSON-LD
  across the bot copies before writing I1 or Q3.
- Googlebot gets the phone layout, which can drop the desktop menu's sub-items.
  Pages linked only from that menu then have no internal links in Google's view
  (H8, M2).
- `/blank` is the homepage's own Wix address. Never tell the client to delete it.

### Webflow
- CMS fields inside custom code are HTML-escaped: `'` becomes `&#39;` and `&`
  becomes `&amp;` inside JSON-LD. A curly apostrophe passes through. Never retype
  "&" as "and" in titles; accept `&amp;` in the markup.
- Conditional visibility hides with a class, so a hidden embed's script still
  ships. Strip `.w-condition-invisible`, `.w-dyn-hide`, `.w-dyn-empty` and
  hide-utility classes before matching markup to visible text.
- Markup goes in one of two places: Page settings > Schema markup (no Reference
  fields), or Custom code > Inside head tag. Tell the developer one place per page.
- "Updated On" changes on every save, so it is the wrong source for
  `dateModified`. Recommend a "Last reviewed" date field.
- An empty CMS field prints as `""`, so an empty image gives `"image": [""]`.
- The CMS item action is "Queue for next site publish".
- Webflow's own help disagrees on WebP share images. Never write "not supported":
  have the client test one URL in LinkedIn Post Inspector.
- The favicon set often includes a 512x512 PNG: a ready square Organization logo.

### Squarespace
- Settings > Crawlers > "Block known artificial intelligence crawlers" only adds
  robots.txt lines. An edge 403 to a bot happens with the box off.
- Custom CSS can hide desktop or phone copies of a section. Locate a link by
  section and screen size.
- Real settings: an "HSTS secure" checkbox, Site Styles > Animations > None, form
  reCAPTCHA under the form's Storage tab.

### Shopify
- The CDN negotiates image format: a `.jpg` can arrive as AVIF. Fetch it as Chrome
  before failing G2.
- The Dawn theme outputs its own Organization (no `@id`, empty sameAs) and Article
  markup beside any custom graph.
- Prices follow the visitor's market. Fetch with the cookie
  `localization=US` (or the client's market) before comparing offers (I4), and
  count every offer set on the page and where each comes from.
- Compare whole JSON-LD graphs between sibling pages: two pages had swapped all
  their markup, not just the breadcrumb.
- An app embed `<div>` in the head closes the head early and pushes meta tags into
  the body. Report the served HTML and the rendered page separately.

### Any platform
- Google reads only the first 2 MB of a page's HTML for Search (it was 15 MB). Say
  what lies past the mark on a larger page.

## 8. The AI engine test (AI14, R8)

- Both are measurable in a browser. Do not leave AI14 Not tested or R8 as Needs
  client data when a browser is available.
- Use the same three prompts per engine: one category question without the brand,
  one brand-trust question, one price question.
- Record the citations, not just the answer: save each cited URL from the answer's
  links at test time. Count documents, not links, and note who else is on each
  cited page. Zero citations of the client's domain on category prompts is the R8
  finding.
- Sending a prompt accepts that service's terms. Get the user's OK for each named
  service first, and never create an account.
- Say in the method notes which country the test ran from: engines localise
  rankings.
- A cited page can be dead. Prove it with DNS over HTTPS and the Wayback CDX index
  before saying so, and never describe a dead page's content.
- A YouTube capture holds the title and description, never the transcript. Cite it
  for those only.

## 9. After delivery

- **Before answering a client question or re-sending a deliverable, fetch the
  live page.** Sites change: one client launched a new section two days after the
  audit, and the report's redirect fix would have broken it. Diff the live JSON-LD
  and every saved page (images, titles, descriptions) against the audit's copies.
- Date-stamp what changed ("on 11 December 2026 it returned 404"). The dated report
  stays the record of its own day.
- Revise companion files (a schema plan, a how-to guide) in the same pass as the
  report, and give a schema plan its own review.
- Split every client how-to by who does each step, number the steps, and keep
  code out of the client's own part.
