# Research report -- Append-only, point-in-time event log ingestion of GDELT 2.0 export files and government RSS feeds in Python with httpx and DuckDB, with safe XML parsing

Generated 2026-11-28T23:37:35.956Z by OSA. Researched by claude-code using its built-in web search. Time range: last 3 years.
Values marked [uncertain] could not be verified from a source the agent opened; they are repeated under *Open uncertainties*.

## Findings

### Official documentation: GDELT 2.0 Event Database
*Find the OFFICIAL documentation for "GDELT 2.0 Event Database": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

GDELT 2.0 is the current and only actively maintained version of the GDELT Event Database; there is no GDELT 3.0. For this build, the relevant official interface is not the live DOC API but the plain raw-file distribution at data.gdeltproject.org/gdeltv2/: a lastupdate.txt manifest listing the newest 15-minute Events/Mentions/GKG export files as '<size> <md5> <url>' lines, and the per-batch '*.export.CSV.zip' file itself, which unzips to a header-less, tab-delimited CSV. The GDELT Project's own data and about pages confirm attribution/citation requirements and an otherwise unrestricted-use policy, and the project's live site is reachable over HTTPS even though historical documentation and some third-party snippets show the URLs as http://. No rate-limit or 'courtesy interval' policy is stated on the official pages reviewed, and no breaking changes to the 2.0 export format were found on the official pages reviewed in the last 3 years.

**Key findings**
- GDELT 2.0 (launched 2015) remains the current, actively updated version; the GDELT Project's own blog post describes it as updating the Event and GKG datasets 'every 15 minutes' and this is still the live behavior (confirmed by fetching the live lastupdate.txt, which returned a batch timestamped 20261128231500).
- lastupdate.txt at https://data.gdeltproject.org/gdeltv2/lastupdate.txt contains exactly three lines, one each for export, mentions and gkg, in the form '<size-in-bytes> <md5> <url>'; confirmed by fetching the live file.
- The export filename pattern observed live is '<YYYYMMDDHHMMSS>.export.CSV.zip' (e.g. a batch dated 20261128231500), with parallel '.mentions.CSV.zip' and '.gkg.csv.zip' entries sharing the same timestamp.
- The gdeltproject.org data page distinguishes the raw CSV export files (for 'advanced users and those with unique use cases') from separate live realtime JSON APIs (DOC, GEO, TV); the raw export path, not any api.gdeltproject.org endpoint, is what this build must use per the locked constraints.
- The official GDELT Event Data Format Codebook V2.0 (data.gdeltproject.org/documentation/GDELT-Event_Codebook-V2.0.pdf) is the authoritative field reference; it documents a header-less, tab-delimited event file with DATEADDED (record-added timestamp) and SQLDATE (event date) fields. The commonly cited column count for the 2.0 event table is 61 fields [uncertain] — I could not get clean text out of this PDF via fetch to personally confirm the exact count or exact DATEADDED/SQLDATE string formats.
- gdeltproject.org/about.html states data is 'available for unlimited and unrestricted use for any academic, commercial, or governmental use of any kind without fee,' but 'any use or redistribution of the data must include a citation to the GDELT Project' and 'a link to this website (https://www.gdeltproject.org/)'.
- No officially stated rate limit, polling-frequency cap, or minimum request interval for the gdeltv2 raw-file endpoint was found on gdeltproject.org/data.html or on the GDELT 2.0 announcement blog post; the 5-second-between-requests behavior required by this build's acceptance criteria is a self-imposed courtesy margin, not a documented GDELT mandate.
- No breaking changes to the GDELT 2.0 raw export format were found in the official pages reviewed over the stated 3-year research window; the format described in the 2015 codebook matches the structure still being served live today.

**Recommendations**
- Treat data.gdeltproject.org/gdeltv2/lastupdate.txt as the single source of truth for the current batch each poll; never cache or hardcode a batch URL, since the manifest and its three URLs change every 15 minutes.
- Parse only the export.CSV.zip line from lastupdate.txt and ignore the mentions and gkg lines entirely, per the locked acceptance criteria restricting this build to the event export only.
- Always rewrite any http:// URL found in lastupdate.txt to https:// before requesting it, rather than assuming the manifest will already use https; do not rely on GDELT always publishing https links.
- Verify both the byte size and MD5 of the downloaded zip against the values in lastupdate.txt before unzipping or storing anything, and fail closed (no items stored, fetch attempt recorded as failed) on any mismatch.
- Do not call api.gdeltproject.org or any DOC/GEO/TV API endpoint; those are a separate live-search product from the project and are explicitly out of scope for this build.
- Store the publisher-provided DATEADDED/SQLDATE values from the CSV exactly as delivered rather than normalizing or reformatting them, consistent with the build's 'never replace a missing/non-standard timestamp with a generated value' requirement.
- Include the required GDELT Project citation and a link to gdeltproject.org in the build's attribution text, since the official terms require this for any use or redistribution of the data.
- Since no official rate limit is documented, keep the build's own 5-second minimum interval between GDELT requests as a safety margin rather than removing it on the assumption that GDELT permits faster polling.

**current version:** GDELT 2.0 (no GDELT 3.0 exists; this is the current and only actively updated raw event-export stream)

**api surface**
- GET https://data.gdeltproject.org/gdeltv2/lastupdate.txt — plaintext manifest, 3 lines of '<size> <md5> <url>' for export/mentions/gkg; re-fetch every poll, never cache the URL.
- GET the *.export.CSV.zip URL taken from that manifest only (not the mentions or gkg lines).
- Verify downloaded zip's byte size and MD5 against the manifest's values before trusting its contents.
- Unzip to a single header-less, tab-delimited CSV file containing the GDELT 2.0 event fields (commonly cited as 61 columns [uncertain], including GLOBALEVENTID, SQLDATE, DATEADDED, SOURCEURL per the official codebook) [uncertain].
- No use of api.gdeltproject.org (DOC/GEO/TV live APIs) — explicitly excluded by this build's constraints and not needed for the raw export path.

**pitfalls**
- URLs in the manifest or in older documentation/snippets may appear as http://; the live site is reachable over https, so the build must force https rather than trusting the scheme in lastupdate.txt.
- mentions.CSV.zip and gkg.csv.zip share the same 15-minute batch timestamp as export.CSV.zip and are easy to accidentally also fetch; only the export entry is in scope for this build.
- No official rate limit or minimum polling interval is documented for the raw gdeltv2 endpoint in the pages reviewed, so any interval enforced (e.g. 5 seconds between requests) is a self-imposed safety margin, not a documented GDELT requirement — don't cite GDELT docs as the source of that number.
- The raw export CSV has no header row, so column misalignment on format drift would be silent; verifying against the official codebook's field count/order is the only guard, and the exact current field count/format could not be independently confirmed from the PDF I could fetch cleanly.
- lastupdate.txt content changes every 15 minutes with no version marker beyond the embedded timestamp, so treating any cached copy as current will silently serve a stale batch.

*As of: Live lastupdate.txt observed 2026-11-28 (batch timestamp 20261128231500); GDELT 2.0 architecture and codebook unchanged since the project's 2015 GDELT 2.0 launch per the official announcement and current data page.*

**Sources**
- [Data: Querying, Analyzing and Downloading — The GDELT Project](https://gdeltproject.org/data.html) (official-docs) -- "GDELT also offers a number of live realtime JSON APIs ... [raw CSV download is for] Advanced users and those with unique use cases."
- [The GDELT Story — About the GDELT Project](https://gdeltproject.org/about.html) (official-docs) -- "All datasets released by the GDELT Project are available for unlimited and unrestricted use for any academic, commercial, or governmental use of any kind without fee ... any use or redistribution of the data must include a citation to the GDELT Project [and] a link to this website (https://www.gdeltproject.org/)."
- [GDELT 2.0 gdeltv2 last-update manifest (live file)](https://data.gdeltproject.org/gdeltv2/lastupdate.txt) (official-docs) -- "23767 37fa591fe960f00f54b249b3d450ccd5 [export CSV zip URL, batch 20261128231500]"
- [THE GDELT EVENT DATABASE DATA FORMAT CODEBOOK V2.0](https://data.gdeltproject.org/documentation/GDELT-Event_Codebook-V2.0.pdf) (official-docs) -- "DATEADDED: Represents the date when the event record was added to the GDELT database; SQLDATE: Provides the event date in SQL-compatible format."
- [GDELT 2.0: Our Global World in Realtime — The GDELT Project Blog](https://blog.gdeltproject.org/gdelt-2-0-our-global-world-in-realtime/) (official-docs) -- "Access the world's breaking events and reaction in near-realtime as both the GDELT Event and Global Knowledge Graph now update every 15 minutes."


### Official documentation: Federal Reserve RSS feeds
*Find the OFFICIAL documentation for "Federal Reserve RSS feeds": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

The Federal Reserve Board does not publish a conventional versioned API for its news content; it offers a documented, stable page of static RSS 2.0 XML feeds at https://www.federalreserve.gov/feeds/feeds.htm, including per-category press-release feeds (all releases, monetary policy, enforcement actions, banking orders, other announcements), speeches/testimony, research paper series, and statistical release announcements. Each feed is plain RSS 2.0 (UTF-8 declaration, <rss version="2.0"><channel>...<item>) with title, link, guid, description, category and RFC-822-format pubDate fields, verified directly on the live press_all.xml and press_monetary.xml feeds. 'Installation' is simply an HTTPS GET of a feed URL with a standard HTTP client -- no auth, SDK or API key. The domain has no robots.txt (404 on both www and apex), and the public disclaimer states content is in the public domain and may be copied/distributed without permission, with no documented rate limit, scraping policy, or API terms, so this build's 10 req/s SEC-style or courtesy throttling is a self-imposed choice for the Fed feeds, not a documented Fed requirement.

**Key findings**
- Official feed index page: https://www.federalreserve.gov/feeds/feeds.htm, listing News (Press Releases: All, Banking and Consumer Regulatory Policy, Enforcement Actions, Monetary Policy, Orders on Banking Applications, Other Announcements; Speeches and Testimony), Other feeds (Credit and Liquidity Programs, Current FAQs, Inspector General, Regulatory Reform, Board Meetings, Reporting Forms, Supervision and Regulation letters, COVID-19), Research Paper Feeds (FEDS, IFDP, FEDS Notes, all working papers), and 20+ statistical release feeds (H.10, H.15, H.3, H.8, G.19, Z.1, etc.).
- Confirmed by direct fetch: https://www.federalreserve.gov/feeds/press_all.xml and https://www.federalreserve.gov/feeds/press_monetary.xml are both well-formed RSS 2.0 (<?xml version="1.0" encoding="utf-8" ?><rss version="2.0"><channel>) with <item> elements containing title, link (CDATA-wrapped URL), guid (same URL, used as the stable identifier), description, category, and pubDate.
- pubDate is RFC 822 format, e.g. 'Tue, 24 Nov 2026 19:00:00 GMT' and 'Wed, 25 Nov 2026 20:00:00 GMT' -- always present and in GMT on the items inspected.
- https://www.federalreserve.gov/robots.txt and https://federalreserve.gov/robots.txt both return HTTP 404 -- no robots.txt file exists on the domain, so there is no documented crawl-delay or disallow rule to respect.
- https://www.federalreserve.gov/disclaimer.htm states Board website content is in the public domain and 'may be copied and distributed without permission' unless otherwise indicated; it permits hyperlinking but not framing, and states the site is 'subject to monitoring' for lawful government purposes. It does not mention automated access, scraping, bots, or rate limits.
- https://www.federalreserve.gov/website-linking-policies.htm addresses only inbound/outbound hyperlinking criteria (content relevance, no endorsement implied), not machine access to feeds.
- No evidence found of any Federal Reserve Board RSS feed being discontinued or restructured in the 2024-2026 window; the only nearby retirement found was the unrelated US Treasury OFAC RSS feed, retired 2025-01-31, which is a different agency and out of scope for this build.

**Recommendations**
- Treat the Fed feeds as a fixed, documented set of plain RSS 2.0 URLs under federalreserve.gov/feeds/*.xml; use guid (the article URL) as the stable per-item identifier for revision tracking, and store pubDate exactly as delivered (RFC 822 string) without reformatting or regenerating it if absent.
- Do not build or assume any JSON/REST API for the Fed -- there isn't one for this content; httpx GET + an XML parser is the entire integration surface.
- Because there is no published rate limit or robots.txt, apply the same conservative, self-imposed pacing and declared non-personal User-Agent used for the other sources rather than assuming unlimited access is sanctioned.
- Record the required attribution text for the Fed Board per the locked PRD even though the disclaimer only requires permission-free copying; attribution is a build requirement, not a site requirement, so do not treat the public-domain statement as removing the need for citation.
- Re-verify the feeds.htm page and robots.txt periodically since this is a government site without a versioned-API change log; no formal deprecation notice mechanism was found.

**current version:** RSS 2.0 (static XML feed format; the Fed exposes no separate versioned API for this content)

**api surface**
- HTTPS GET https://www.federalreserve.gov/feeds/press_all.xml and category-specific press feeds (press_monetary.xml, press_enforcement.xml, press_orders.xml, etc.)
- HTTPS GET of research paper feeds (FEDS, IFDP, FEDS Notes) and statistical release feeds if the build later needs them -- not required by the current five-source scope beyond general Fed press content
- Per-item fields consumed: <title>, <link>/<guid> (stable identifier), <description>, <category>, <pubDate> (RFC 822, stored verbatim)
- Standard httpx GET with a declared, non-personal User-Agent; no auth header, API key, or query parameters required

**pitfalls**
- No robots.txt exists, so there is no machine-readable crawl-delay to defer to -- the build must still self-impose pacing since the site gives no guidance either way
- No documented rate limit or automated-access policy was found anywhere on federalreserve.gov for RSS consumption; absence of a stated limit is not the same as explicit permission for high-frequency polling
- pubDate is present and well-formed on all items inspected, but the feed documentation gives no guarantee of this for every historical or edge-case item, so the build's 'store timestamp exactly as delivered, or null' rule should still be treated as the safe default rather than assuming pubDate is always populated
- The feeds.htm index page is informal consumer-facing documentation (explains what RSS is and how to use a reader), not an engineering API reference, so there is no formal deprecation/changelog mechanism to monitor for breaking changes -- feed URL or schema changes would likely surface only as silent 404s or structure drift
- The number of items retained per feed (lookback/history window) is not stated anywhere in the documentation examined [uncertain]

*As of: 2026-11-29 (feeds.htm last-updated 2025-09-16 per search index; live feed items observed dated 2026-11-24 and 2026-11-25)*

**Sources**
- [Federal Reserve Board - RSS Feeds](https://www.federalreserve.gov/feeds/feeds.htm) (official-docs) -- "RSS (Really Simple Syndication) is an XML-based format for distributing web content... Press Releases: All, Banking and Consumer Regulatory Policy, Enforcement Actions, Monetary Policy, Orders on Banking Applications, Other Announcements"
- [FRB Press Release Feed - All Releases (press_all.xml)](https://www.federalreserve.gov/feeds/press_all.xml) (official-docs) -- "<title>Agencies announce dollar thresholds for applicability of truth in lending and consumer leasing rules...</title> <guid><![CDATA[https://www.federalreserve.gov/newsevents/pressreleases/bcreg20261125b.htm]]></guid> <pubDate><![CDATA[Wed, 25 Nov 2026 20:00:00 GMT]]></pubDate>"
- [FRB Press Release Feed - Monetary Policy (press_monetary.xml)](https://www.federalreserve.gov/feeds/press_monetary.xml) (official-docs) -- "Channel Title: 'FRB: Press Release - Monetary Policy'; First Item's pubDate Format: 'Tue, 24 Nov 2026 19:00:00 GMT'"
- [Federal Reserve Board - robots.txt (www)](https://www.federalreserve.gov/robots.txt) (official-docs) -- "The server returned HTTP 404 Not Found."
- [Federal Reserve Board - robots.txt (apex domain)](https://federalreserve.gov/robots.txt) (official-docs) -- "The server returned HTTP 404 Not Found."
- [Federal Reserve Board - Disclaimer](https://www.federalreserve.gov/disclaimer.htm) (official-docs) -- "Unless otherwise indicated, information on Board's website is in the public domain and may be copied and distributed without permission."
- [Federal Reserve Board - Website Linking Policies](https://www.federalreserve.gov/website-linking-policies.htm) (official-docs) -- "The Board permits hyperlinking to the Board's website from other websites. This permission extends only to a hyperlink... and does not include authority to engage in any other activities such as the 'framing' of the Board's website."
- [Retirement of OFAC RSS Feed on January 31, 2025](https://content.govdelivery.com/accounts/USTREAS/bulletins/3c36623) (other) -- "Retirement of OFAC RSS Feed on January 31, 2025"


### Official documentation: SEC RSS feeds and webmaster FAQ
*Find the OFFICIAL documentation for "SEC RSS feeds and webmaster FAQ": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

SEC RSS feeds and the sec.gov Webmaster FAQ are unversioned, continuously-updated web resources (not an SDK or API with release numbers) that govern how Mizan's SEC fetcher must identify itself and throttle requests. The official webmaster FAQ states a current maximum automated-access rate of 10 requests per second, requires a declared User-Agent header (sample format 'Sample Company Name AdminContact@<domain>.com'), and explicitly bans undeclared bots/botnets, while separately saying 'We allow scripted access to sec.gov content' and offer no technical support for it — the source of the unresolved automated-access conflict the build must record. The actual RSS feed catalog (Press Releases, Speeches/Statements, Litigation Releases, Trading Suspensions, structured-disclosure XBRL feeds, EDGAR company/latest-filings feeds) is listed on the rss-feeds and structured-disclosure-rss-feeds pages, with the structured XBRL feeds refreshing every 10 minutes on weekdays 6am–10pm EST. These pages were fetched directly on 2026-11-29; the underlying rate-limit number traces to a 2021-07-27 SEC announcement and no newer rate-limit change was found in the 2024–2026 window searched.

**Key findings**
- Official webmaster FAQ (sec.gov/about/webmaster-frequently-asked-questions, fetched 2026-11-29) states: 'our current maximum access rate is 10 requests per second. This is carefully monitored to preserve equitable access for all users.'
- Same FAQ instructs: 'Please declare your user agent in request headers,' with sample format 'User-Agent: Sample Company Name AdminContact@<sample company domain>.com'.
- Same FAQ states: 'We allow scripted access to sec.gov content and have some resources for developers' but also 'We do not offer technical support to programmatically download filings' — this is the documented tension (SEC permits automation in principle but offers no support and can throttle/block it), which maps directly to the 'automated-access conflict' the PRD requires marking unresolved for the SEC register entry.
- sec.gov/os/accessing-edgar-data (fetched 2026-11-29) repeats the 10 req/s limit and adds: 'The SEC does not allow botnets or automated tools to crawl the site. Any request that has been identified as part of a botnet or an automated tool outside of the acceptable policy will be managed to ensure fair access for all users.'
- The 10 requests/second figure originates from an SEC announcement dated 2021-07-27 ('new rate control limits', sec.gov/filergroup/announcements-old/new-rate-control-limits, fetched 2026-11-29), initially scoped to the EDGAR Portal and EDGAR Company Database 'with potential expansion to other EDGAR websites'; no subsequent change to this number was found in sources dated 2024–2026 [uncertain].
- sec.gov/about/rss-feeds (fetched 2026-11-29) lists non-EDGAR feeds (Press Releases /news/pressreleases.rss, Speeches and Statements /news/speeches-statements.rss, Testimony /news/testimony.rss, Statements /news/statements.rss, Litigation Releases /enforcement-litigation/litigation-releases/rss, Administrative Proceedings /enforcement-litigation/administrative-proceedings/rss, Trading Suspensions /enforcement-litigation/trading-suspensions/rss, Interactive Data Filings /structureddata/rss-feeds) plus EDGAR company/latest-filings dynamic RSS search feeds.
- sec.gov/data-research/structured-data/structured-disclosure-rss-feeds (fetched 2026-11-29) documents four XBRL RSS feed endpoints (usgaap.rss.xml, xbrl-rr.rss.xml, xbrl-inline.rss.xml, xbrlrss.all.xml) under sec.gov/Archives/edgar/, refreshed every 10 minutes Mon–Fri 6am–10pm EST, with an archive back to 2005.
- sec.gov/about/developer-resources (fetched 2026-11-29) reiterates the 10 req/s guideline and directs feature requests to opendata@sec.gov; data.sec.gov hosts separate JSON/XBRL REST APIs distinct from the RSS feeds.
- No page gives the webmaster FAQ or RSS documentation a software-style version number; these are policy/content pages, not a versioned product.

**Recommendations**
- Record the SEC register entry's terms URL as https://www.sec.gov/about/webmaster-frequently-asked-questions (primary) with https://www.sec.gov/os/accessing-edgar-data as a secondary reference, and mark the open-questions field with the documented conflict: SEC says scripted access is allowed but offers no support and can throttle/block undeclared or excessive automated traffic — leave this unresolved as the PRD requires.
- Set the declared User-Agent to the SEC's documented pattern (identifying string + contact info) per the webmaster FAQ sample, and ensure the acceptance-criteria rule 'no @ character, no personal name' is satisfied by using a project/organization identifier and non-personal contact method rather than the literal personal-email sample format shown by SEC.
- Enforce a client-side ceiling of at most 10 requests/second for all SEC fetches (the PRD's own constraint matches the documented SEC limit); do not rely on SEC to signal back-off — self-throttle to avoid IP-level blocking described in the FAQ.
- Only consume the specific RSS feed URLs needed (e.g., litigation releases, press releases, or structured-disclosure XBRL feeds as scoped by the build) rather than scraping EDGAR search/company pages generally, since the FAQ explicitly asks automated users to 'download only necessary data' and 'moderate request frequency.'
- Do not treat the 10 req/s number as permanently fixed without re-checking the live FAQ page at collection time if the build ever gains network access, since the only dated confirmation found is from 2021 with no 2024–2026 superseding announcement located [uncertain].

**current version:** Not applicable — the SEC RSS feeds and webmaster FAQ are unversioned web policy/content pages, not a versioned software release; content reflects the live pages as fetched on 2026-11-29

**api surface**
- HTTP GET over https:// to specific RSS endpoints under sec.gov (e.g., /news/pressreleases.rss, /enforcement-litigation/litigation-releases/rss, /Archives/edgar/xbrlrss.all.xml) depending on which feed the build scopes for the SEC source
- Required request header: declared User-Agent string (organization identifier + non-personal contact), per webmaster FAQ guidance
- Client-side rate limiting to at most 10 requests/second, matching documented SEC fair-access policy
- Standard RSS/XML parsing of the fetched feed body using a safe (non-expanding) XML parser, since SEC's own documentation gives no API client, only raw RSS/XML content

**pitfalls**
- SEC's own FAQ text is self-contradictory on automation: it says scripted access is allowed, yet also says it offers no technical support for programmatic filing downloads and will throttle/block 'Undeclared Automated Tool' or botnet-classified traffic — this is the documented basis for recording the SEC conflict as unresolved rather than resolving it one way.
- The 10 req/s limit is dated to a 2021-07-27 announcement scoped initially to the EDGAR Portal/Company Database 'with potential expansion to other EDGAR websites'; no explicit 2024–2026 confirmation or superseding policy was found in the pages opened, so persistence of the exact figure through 2026 is [uncertain].
- Missing or default-library User-Agent headers are documented to produce blocking/'Undeclared Automated Tool' treatment, so any fetch without a declared, non-default User-Agent risks silent 403-style failures.
- The RSS feeds documentation gives no explicit per-feed update-frequency guarantee except for the structured-disclosure XBRL feeds (10-minute cadence, weekdays only); other feeds (press releases, litigation releases, etc.) have no stated refresh interval, so polling cadence assumptions for those feeds beyond the structured-disclosure ones are [uncertain].
- sec.gov/data-research/sec-data-resources does not itself link to the webmaster FAQ or rate-limit policy, so a crawler following only the 'data resources' page would miss the automated-access rules entirely — the FAQ and accessing-edgar-data pages must be consulted separately.

*As of: Pages fetched and reviewed 2026-11-29; underlying 10 req/s rate-limit policy dated 2021-07-27 and found unchanged as of this review*

**Sources**
- [SEC.gov Webmaster Frequently Asked Questions](https://www.sec.gov/about/webmaster-frequently-asked-questions) (official-docs) -- "our current maximum access rate is 10 requests per second... Please declare your user agent in request headers."
- [SEC.gov RSS Feeds](https://www.sec.gov/about/rss-feeds) (official-docs) -- "The SEC offers RSS feeds for Press Releases, Speeches and Statements, Testimony, Litigation Releases, Administrative Proceedings, Trading Suspensions, and Interactive Data Filings."
- [SEC.gov Accessing EDGAR Data](https://www.sec.gov/os/accessing-edgar-data) (official-docs) -- "The SEC does not allow botnets or automated tools to crawl the site... managed to ensure fair access for all users."
- [SEC.gov Structured Disclosure RSS Feeds](https://www.sec.gov/data-research/structured-data/structured-disclosure-rss-feeds) (official-docs) -- "updated every ten minutes Monday through Friday, 6am – 10pm EST"
- [SEC.gov Developer Resources](https://www.sec.gov/about/developer-resources) (official-docs) -- "Current guidelines limit each user to a total of no more than 10 requests per second, regardless of the number of machines used to submit requests."
- [SEC.gov New Rate Control Limits (announcement)](https://www.sec.gov/filergroup/announcements-old/new-rate-control-limits) (official-docs) -- "no more than 10 requests per second regardless of the number of machines used to submit requests"
- [SEC.gov Data Research Resources](https://www.sec.gov/data-research/sec-data-resources) (official-docs) -- "stay current for updates to the SEC website and EDGAR filings"


### Official documentation: ECB RSS feeds
*Find the OFFICIAL documentation for "ECB RSS feeds": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

ECB RSS feeds have no versioned API or SDK — they are plain RSS 2.0 XML documents served directly from www.ecb.europa.eu, listed on the official index page https://www.ecb.europa.eu/home/html/rss.en.html. 'Installation' means simply fetching a feed URL (e.g. /rss/press.html or the equivalent /rss/press.xml, both returning identical RSS 2.0 content) with an HTTP client; this build's API surface is just httpx GET on those URLs followed by standard RSS 2.0 XML parsing (channel/item/title/link/guid/pubDate). The main pitfalls for this build are that feed URLs use a .html extension yet return XML content (so content must never be identified by file extension), guid is identical to link rather than a separate stable identifier, items carry no description/body text, and there is no atom:link rel=self or documented versioning, update cadence, or rate limit published by the ECB for this endpoint.

**Key findings**
- Official ECB RSS index page: https://www.ecb.europa.eu/home/html/rss.en.html, listing feeds for press/speeches, blog, statistical press releases, publications, working papers, market operations, procurement, yield curve, research bulletin, TIPS Consultative Group docs, and ~30 FX reference-rate feeds.
- The press/speeches feed is reachable at both https://www.ecb.europa.eu/rss/press.html and https://www.ecb.europa.eu/rss/press.xml; both returned byte-for-byte equivalent RSS 2.0 XML when fetched on 2026-11-28/29, despite the .html URL not having an .xml extension.
- Feed declares <?xml version="1.0" encoding="utf-8"?> and <rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">; the docs element in the channel points to the generic RSS 2.0 spec at http://blogs.law.harvard.edu/tech/rss, i.e. there is no ECB-specific feed schema beyond standard RSS 2.0.
- Channel-level metadata observed: title 'ECB - European Central Bank', link https://www.ecb.europa.eu/, copyright 'Copyright 2026, European Central Bank', webMaster webmaster@ecb.europa.eu, lastBuildDate in RFC 822 format with +0100/+0200 offset, generator 'Automatic'.
- No atom:link rel="self" element is present despite the atom namespace being declared on the <rss> root.
- Item elements contain only title, link, guid and pubDate; guid value is identical to link (not a separate opaque identifier); no description/content field is populated for press items.
- pubDate on items uses RFC 822 format with a numeric UTC offset, e.g. 'Sat, 28 Nov 2026 09:00:00 +0100'; all 15 items fetched had a pubDate present (none missing in this sample).
- ECB's official disclaimer/copyright page (https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html) states: information distributed or reproduced 'must appear accurately and the ECB must be cited as the source', and 'if the information is modified by the user ... this must be stated explicitly' — directly matching this build's required ECB attribution (cite, reproduce accurately, state modifications).

**Recommendations**
- Treat every ECB feed URL (whether it ends in .html or .xml) purely by its HTTP Content-Type / parsed XML content, never by URL file extension, since ECB serves identical RSS 2.0 XML from .html-suffixed URLs.
- Parse with standard RSS 2.0 element names (title, link, guid, pubDate, description) using a safe XML parser (defusedxml or equivalent, with DTD/entity expansion disabled) to satisfy the XXE/billion-laughs acceptance criterion.
- Do not rely on guid as a distinct stable key from link in the ECB feed — for this build's identifier strategy, link (or link+pubDate) is the practically available unique key since guid duplicates link.
- Store pubDate exactly as delivered (RFC 822 string) and parse only for display/ordering, never synthesizing a timestamp when absent — consistent with acceptance criterion 14.
- Implement the required ECB attribution text (cite ECB as source, reproduce accurately, state any modification) verbatim per the disclaimer page wording, since this is the ECB's documented reproduction condition, not an invented policy.
- Because no official rate-limit, polling-interval, or changelog is published for this feed, do not assume any hidden throttling beyond the project's own 15-minute collection cadence; be conservative and treat the feed as a plain static resource fetched on the same schedule as the other sources.

**current version:** RSS 2.0 (per the <rss version="2.0"> declaration and the channel's docs link to the RSS 2.0 spec at http://blogs.law.harvard.edu/tech/rss); there is no separate ECB-specific feed API version — confirmed live on the press feed on 2026-11-28/29

**api surface**
- HTTP GET https://www.ecb.europa.eu/rss/press.xml (or the equivalent .html URL) — primary feed this build will poll
- Standard RSS 2.0 elements consumed: channel/title, channel/link, channel/lastBuildDate, item/title, item/link, item/guid, item/pubDate
- No authentication, API key, or query parameters required; plain unauthenticated GET
- No ECB-specific SDK/client library exists; this build will use httpx.get plus an XML parser directly against the feed URL list from https://www.ecb.europa.eu/home/html/rss.en.html

**pitfalls**
- Feed URLs can carry a .html extension yet return RSS/XML content-type — fetch/parse logic must not branch on URL suffix.
- item/guid duplicates item/link rather than providing an independent stable identifier, which affects any dedupe/identifier strategy keyed on guid alone.
- No atom:link rel="self" element despite the atom namespace being declared — feed is not fully self-describing per common RSS conventions.
- Press items carry no description/body text, only title/link/guid/pubDate, so 'stored exactly as delivered' content will be minimal for this source.
- No ECB-published changelog, versioning notice, or rate-limit/polling guidance for this feed was found in the last 3 years; absence of documented breaking changes could mean either genuine stability or simply that ECB does not publish a changelog for this surface — treat as stability not guaranteed by documentation.

*As of: 2026-11-28/2026-11-29 (live fetch of ECB feed and pages; RSS format itself is the long-stable RSS 2.0 spec referenced via the Harvard docs link)*

**Sources**
- [RSS news feeds - European Central Bank](https://www.ecb.europa.eu/home/html/rss.en.html) (official-docs) -- "Press releases, speeches, interviews, press conference transcripts ... Statistical press releases ... Publications ... Working Papers, in pdf format"
- [ECB press/speeches RSS feed (press.xml)](https://www.ecb.europa.eu/rss/press.xml) (official-docs) -- "<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>ECB - European Central Bank</title>..."
- [ECB press/speeches RSS feed (press.html, serves XML)](https://www.ecb.europa.eu/rss/press.html) (official-docs) -- "<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>"
- [Disclaimer & copyright - European Central Bank](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html) (official-docs) -- "When such information is distributed or reproduced, it must appear accurately and the ECB must be cited as the source. If the information is modified by the user ... this must be stated explicitly."


### Official documentation: EIA RSS feeds
*Find the OFFICIAL documentation for "EIA RSS feeds": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

EIA does not publish a versioned 'RSS API'; it offers a set of static RSS 2.0 XML files (Today in Energy, Press Releases, What's New, Gasoline & Diesel Fuel Update, Heating Oil & Propane Update (seasonal), Congressional Testimony, Presentations) listed on the official page https://www.eia.gov/tools/rssfeeds/. Enabling consumption just means issuing an HTTPS GET to the fixed feed URL and parsing standard RSS 2.0 XML with httpx + a safe XML parser; no auth, key, or SDK is involved. Content is public domain but requires attribution in the format 'Source: U.S. Energy Information Administration (Month Year)' per EIA's reuse policy. No deprecation or breaking change to the RSS mechanism itself was found in the last 3 years; the feed verified live today still returns current items.

**Key findings**
- Official feed list is at https://www.eia.gov/tools/rssfeeds/: Today in Energy (/rss/todayinenergy.xml), What's New (/about/new/WNtest3.php), Press Releases (/rss/press_rss.xml), Gasoline & Diesel Fuel Update (/petroleum/gasdiesel/includes/gas_diesel_rss.xml), Heating Oil & Propane Update (/petroleum/heatingoilpropane/includes/hopu_rss.xml, seasonal Oct-Mar only), Congressional Testimony (/rss/testimony.xml), Presentations (/rss/presentations.xml).
- Fetched https://www.eia.gov/rss/todayinenergy.xml live: declares <rss version="2.0">, channel title 'Today in Energy', and the most recent item was dated Fri, 27 Nov 2026 09:00:00 EST, confirming the feed is active as of the research date.
- The channel-level <link> element in the sampled feed is http://www.eia.gov/todayinenergy (http scheme) even though the feed itself is served over https; item-level link in the sampled entry was https.
- No <guid> element was present in the sampled item; the feed relies on <link>, <title>, <description>, and <pubDate> (RFC 822 format, e.g. 'Fri, 27 Nov 2026 09:00:00 EST') for item identity.
- Per https://www.eia.gov/about/copyrights_reuse.php, EIA content (including RSS feed content) is public domain and reuse requires an acknowledgment formatted as 'Source: U.S. Energy Information Administration (Month Year)'; quoted EIA text must be clearly distinguished from other material.
- There is no EIA-specific RSS protocol, version number, SDK, or client library documented; feeds are plain static XML files intended for generic RSS reader consumption via HTTP GET, distinct from EIA's separate Open Data API v2 which does require an API key.
- [uncertain] EIA has had broader 2025 data-product and staffing reductions (e.g. discontinued biofuels/solar-shipment reports) reported in secondary news coverage, but no official EIA page confirms any impact on RSS feed availability or structure specifically.

**Recommendations**
- Always request EIA feed URLs with https:// explicitly, regardless of the scheme shown in a feed's internal <link> elements; do not trust embedded link schemes for the fetch itself.
- Do not rely on <guid> for item identity/dedup — not all EIA feeds reliably include one; derive the item identifier from link plus title/pubDate, or hash the parsed item content, consistent with the build's general 'remote item identifier' handling.
- Treat the Heating Oil & Propane Update feed as legitimately empty/unchanged outside Oct-Mar; an empty or stale seasonal feed is not a failure to record.
- Store and reproduce the EIA attribution format ('Source: U.S. Energy Information Administration (Month Year)') exactly as required by EIA's reuse terms when the item is later cited/displayed.
- Parse all EIA RSS XML with the same safe/defused XML approach used for other RSS sources in this build (no external entity or DTD expansion), since EIA provides no special security guidance and feeds are ordinary RSS 2.0.
- Do not conflate EIA's RSS feeds (no auth) with EIA's separate Open Data API v2 (API-key based); this build only needs the RSS surface.

**current version:** RSS 2.0 (static XML feeds; EIA publishes no separate versioned 'RSS API' distinct from the generic RSS 2.0 format)

**api surface**
- GET https://www.eia.gov/rss/todayinenergy.xml
- GET https://www.eia.gov/rss/press_rss.xml
- GET https://www.eia.gov/about/new/WNtest3.php
- GET https://www.eia.gov/petroleum/gasdiesel/includes/gas_diesel_rss.xml
- GET https://www.eia.gov/petroleum/heatingoilpropane/includes/hopu_rss.xml (seasonal)
- GET https://www.eia.gov/rss/testimony.xml
- GET https://www.eia.gov/rss/presentations.xml
- Standard RSS 2.0 elements consumed: channel/title, channel/link, item/title, item/link, item/description, item/pubDate

**pitfalls**
- Channel-level <link> can be http:// even on an https-served feed; do not derive the fetch scheme from feed content — always fetch via https explicitly.
- No <guid> element is guaranteed to be present; dedup logic must not assume one exists.
- Seasonal feeds (e.g. Heating Oil & Propane Update, Oct-Mar) will be empty or static outside their season — must not be flagged as a collection failure.
- [uncertain] No EIA-published changelog or version history for the RSS feeds exists, so there is no authoritative way to confirm whether feed URLs or structure changed at any point in the last 3 years beyond the live sample checked today.
- EIA's RSS feeds require no API key, unlike EIA's separate Open Data API v2 — do not add authentication headers or assume rate limits documented for the Open Data API apply to RSS.

*As of: 2026-11-29 (page and feed content observed live on this date; EIA reuse-policy page undated but currently published)*

**Sources**
- [RSS Feeds - U.S. Energy Information Administration (EIA)](https://www.eia.gov/tools/rssfeeds/) (official-docs) -- "The EIA offers subscription feeds for updates on EIA products including Today in Energy and What's New... Some readers support dragging XML icons directly to feed directories."
- [Today in Energy RSS feed (live XML)](https://www.eia.gov/rss/todayinenergy.xml) (official-docs) -- "RSS Version: 2.0; Channel Title: "Today in Energy"; first item pubDate Fri, 27 Nov 2026 09:00:00 EST"
- [Copyright and Reuse of EIA Information - U.S. Energy Information Administration (EIA)](https://www.eia.gov/about/copyrights_reuse.php) (official-docs) -- "You may use and/or distribute any of our data, files, databases, reports, graphs, charts, and other information products... Source: U.S. Energy Information Administration (Oct 2008)."


### Official documentation: httpx
*Find the OFFICIAL documentation for "httpx": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

The official httpx docs (python-httpx.org) and PyPI list the current stable release as 0.29.0 (26 Nov 2026), which raised the minimum supported Python to 3.10, but this build is pinned to httpx==0.28.1 (6 Dec 2024) per the locked constraints, and nothing in 0.29.0 is required for this build. Install is via `pip install httpx`; the build will use `httpx.Client`/`httpx.AsyncClient` with explicit `timeout`, `limits`, and `headers` (for a custom User-Agent), plus `response.headers.get("Date")`, `raise_for_status()`, streaming (`client.stream`/`iter_bytes`/`aiter_bytes`) for bounded zip downloads, and the `httpx.HTTPError`/`RequestError`/`HTTPStatusError`/`TimeoutException` hierarchy for fetch-attempt logging. The main pitfalls landed in 0.28.0 (already included in the pinned 0.28.1): the `proxies` and `app` kwargs were removed, and passing `verify` as a string or using `cert` now emits deprecation warnings — none of these are used by this build's design. httpx has no built-in retry or rate-limiting, so the GDELT 5-second gap and SEC 10 req/s cap must be implemented manually with sleeps/timers, matching the already-planned design.

**Key findings**
- PyPI lists httpx 0.29.0 as the latest release, dated 26 November 2026, requiring Python >=3.10.
- The GitHub CHANGELOG.md confirms 0.29.0 (26 Nov 2026) raised the minimum supported Python version to 3.10 and exposed `FunctionAuth`.
- 0.28.1 (6 Dec 2024) — the version this build pins — fixed an SSL config bug when `verify=False` was combined with client certs; no API changes from 0.28.0.
- 0.28.0 (28 Nov 2024) removed the previously-deprecated `proxies` and `app` constructor arguments, deprecated passing `verify` as a string and the `cert` argument (both now warn), changed JSON request body encoding to be more compact, and updated URL percent-escaping to match WHATWG rules.
- 0.27.1 (27 Aug 2024) added `zstd` response decoding support when the `zstandard` package is installed; 0.27.2 restored the `URLTypes` alias for backward compatibility.
- 0.26.0 (20 Dec 2023) introduced the singular `proxy=` argument as the recommended replacement for the now-deprecated `proxies=` argument.
- Default timeout behavior: httpx raises `TimeoutException` after 5 seconds of network inactivity by default, split into four independently-configurable timeouts — connect, read, write, pool — via `httpx.Timeout(...)`, settable at per-request, per-client, or fine-grained level.
- Exception hierarchy: `httpx.HTTPError` is the base for both `RequestError` (network/transport failures: `TimeoutException`, `ConnectError`, `ReadError`, `WriteError`, `ProtocolError`, etc.) and `HTTPStatusError` (raised by `response.raise_for_status()` for 4xx/5xx).
- `Client`/`AsyncClient` accept `limits=httpx.Limits(max_connections=..., max_keepalive_connections=..., keepalive_expiry=...)` for connection-pool control, `headers=` for setting a custom default User-Agent, `follow_redirects=`, `transport=` for custom transports, and `event_hooks=` for request/response lifecycle hooks.
- Streaming API: `client.stream(method, url)` as a context manager plus `response.iter_bytes()`/`iter_text()`/`iter_lines()` (sync) and `aiter_bytes()`/`aiter_text()`/`aiter_lines()` (async) for incremental body consumption — usable to enforce a byte-size cap while downloading GDELT zip files.
- `response.headers` is a case-insensitive mapping, so `response.headers.get("Date")` reliably retrieves the server Date header regardless of casing, independent of httpx version.

**Recommendations**
- Keep the pin at httpx==0.28.1 as the locked constraints require; do not upgrade to 0.29.0 without re-checking the Python-3.10-minimum bump (irrelevant here since the build already targets 3.11+) and re-running the full test/type-check suite.
- Do not use the deprecated `proxies=` or `app=` kwargs, and do not pass `verify` as a string or use `cert=`; these are deprecated/removed as of 0.28.0 and would trigger warnings or TypeErrors under 0.28.1.
- Implement the mandated 5-second minimum gap between GDELT requests and the SEC 10 req/s cap explicitly in application code (e.g., tracking last-request monotonic time); httpx provides no built-in rate limiting or automatic retry.
- Use `httpx.Timeout(...)` with explicit connect/read/write/pool values rather than relying on the 5-second default, since GDELT zip downloads and slow government endpoints may legitimately need longer read timeouts.
- Set the default User-Agent via the `headers={"User-Agent": ...}` argument on `Client`/`AsyncClient` construction so it satisfies the no-'@'/no-personal-name requirement and remains overridable via config/CLI.
- Use `client.stream()` with `iter_bytes()`/`aiter_bytes()` to enforce the configured byte-limit (and decompressed-zip-size limit) incrementally while downloading, rather than buffering the whole response first.
- Catch `httpx.HTTPStatusError` after `raise_for_status()` for HTTP-status failures and `httpx.RequestError` (or the broader `httpx.HTTPError`) for network/timeout failures, and persist whichever occurred plus any `response.headers.get("Date")` as the fetch-attempt record.
- Be aware `trust_env` defaults to `True`, meaning httpx will honor `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY` environment variables; consider this when reasoning about deterministic, offline-testable network behavior.

**current version:** 0.29.0 (PyPI/official, released 26 Nov 2026); this build is pinned to 0.28.1 (released 6 Dec 2024) per locked constraints

**api surface**
- httpx.Client(...) / httpx.AsyncClient(...) with headers=, timeout=, limits=, follow_redirects=, transport=
- httpx.Timeout(connect=, read=, write=, pool=)
- httpx.Limits(max_connections=, max_keepalive_connections=, keepalive_expiry=)
- client.get(url) / client.stream(method, url) as context manager
- response.status_code, response.headers, response.content, response.text, response.url
- response.headers.get("Date")
- response.raise_for_status()
- response.iter_bytes() / response.aiter_bytes() (and iter_text/iter_lines, async variants) for bounded/streamed reads
- httpx.HTTPError, httpx.RequestError, httpx.HTTPStatusError, httpx.TimeoutException, httpx.ConnectError

**pitfalls**
- 0.28.0 removed the deprecated `proxies=` and `app=` kwargs — do not use either; use `proxy=` and ASGI-specific transports if ever needed.
- 0.28.0 deprecated passing `verify=` as a string and using `cert=` directly — both now emit deprecation warnings under 0.28.1.
- 0.29.0 (the current latest, not pinned here) raises the minimum Python version to 3.10 — irrelevant to this build's 3.11+ target but relevant if the pin is ever bumped.
- httpx has no built-in retry policy or rate limiter — the GDELT 5-second spacing and SEC 10 req/s cap must be implemented manually in application code; relying on httpx defaults alone will not satisfy those constraints.
- `trust_env` defaults to True, so environment proxy variables are honored by default — worth disabling or being explicit about for deterministic, test-isolated behavior.
- 0.27.1 added zstd decoding only if the optional `zstandard` package is installed — a response with that Content-Encoding will fail to decode without it, though this is unlikely to matter for the five approved sources.

*As of: httpx docs and PyPI checked 2026-11-29; latest PyPI release 0.29.0 (26 Nov 2026); build pins httpx==0.28.1 (released 6 Dec 2024)*

**Sources**
- [HTTPX — Official documentation (home/overview)](https://www.python-httpx.org/) (official-docs) -- "A broadly requests-compatible API... Standard synchronous interface, but with async support if you need it."
- [HTTPX — Developer Interface (API reference)](https://www.python-httpx.org/api/) (official-docs) -- "limits - Connection pool configuration (max_connections, max_keepalive_connections, keepalive_expiry); event_hooks - Request/response lifecycle hooks"
- [HTTPX — Timeouts](https://www.python-httpx.org/advanced/timeouts/) (official-docs) -- "The default behavior is to raise a TimeoutException after 5 seconds of network inactivity."
- [HTTPX — Exceptions](https://www.python-httpx.org/exceptions/) (official-docs) -- "Base class for RequestError and HTTPStatusError... Useful for try...except blocks when issuing a request, and then calling .raise_for_status()."
- [httpx · PyPI](https://pypi.org/project/httpx/) (official-docs) -- "Requires: Python >=3.10"
- [encode/httpx CHANGELOG.md](https://github.com/encode/httpx/blob/master/CHANGELOG.md) (repo) -- "0.28.0 (28th November, 2024) ... Removed the previously deprecated proxies argument. Removed the previously deprecated app argument."


### Official documentation: Python xml.etree.ElementTree / xml.parsers.expat
*Find the OFFICIAL documentation for "Python xml.etree.ElementTree / xml.parsers.expat": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

xml.etree.ElementTree and xml.parsers.expat (pyexpat) are both Python standard-library modules — no install step, just `import xml.etree.ElementTree as ET` / `import xml.parsers.expat` on Python 3.11+. The official docs (current stable Python 3.15.2, released 2026-10-25) state that ElementTree does not expand external entities by default and raises ElementTree.ParseError if one occurs, and that since Python 3.7.1 external general entities are not processed by default — so classic XXE is not possible via ET.parse/fromstring/iterparse out of the box. Billion-laughs and quadratic-blowup protection depends on the bundled/system Expat version (safe from Expat 2.4.1+; large-token quadratic-runtime DoS fixed from Expat 2.6.0+ via 'reparse deferral'), checkable at runtime via `pyexpat.EXPAT_VERSION`/`version_info`. Despite ElementTree's built-in entity-expansion immunity, the official docs still recommend the third-party `defusedxml` package for any code parsing untrusted XML, as defense-in-depth against decompression bombs and reliance on an older system Expat.

**Key findings**
- Current stable CPython is 3.15.2, released 2026-10-25 as an expedited security maintenance release of the 3.15 line (3.15.0 released 2026-10-09).
- xml.etree.ElementTree and xml.parsers.expat are stdlib — no package install; simply import them. Target build is Python 3.11+, and the documented API/behavior described here has been stable across 3.11–3.15.
- Official docs, footnote (2) of the xml.html 'XML vulnerabilities' table: 'xml.etree.ElementTree doesn't expand external entities and raises a ParseError when an entity occurs.' This is the key XXE-prevention guarantee for ET.parse/fromstring/iterparse.
- Footnote (5): 'Since Python 3.7.1, external general entities are no longer processed by default' (applies to sax/pulldom-class modules too).
- Footnote (1): 'Expat 2.4.1 and newer is not vulnerable to the billion laughs and quadratic blowup vulnerabilities. Items still listed as vulnerable due to potential reliance on system-provided libraries. Check pyexpat.EXPAT_VERSION.'
- Footnote (6): 'Expat 2.6.0 and newer is not vulnerable to denial of service through quadratic runtime caused by parsing large tokens' (CVE-2023-52425). Mitigation mechanism is Expat's 'reparse deferral', exposed via xmlparser.SetReparseDeferralEnabled()/GetReparseDeferralEnabled() (added Python 3.13, 'has been backported to some prior releases of CPython as a security fix').
- Decompression-bomb row in the vulnerability table: sax/etree/minidom/pulldom are 'Safe'; xmlrpc.client is 'Vulnerable' — ElementTree itself has no built-in decompression-bomb exposure, but that only covers XML-level entity decompression, not an HTTP response body or a .zip payload decompressing to something huge (that limit must be enforced by the HTTP/zip-handling code, not by ElementTree).
- Official docs explicitly recommend a third-party package despite ElementTree's XXE immunity: 'defusedxml is a pure Python package with modified subclasses of all stdlib XML parsers that prevent any potentially malicious operation. Use of this package is recommended for any server code that parses untrusted XML data.'
- pyexpat.ParserCreate() produces a single-use parser instance: 'the xmlparser instance returned can only be used to parse a single XML document. Call ParserCreate for each document.'
- ExternalEntityRefHandler carries an explicit warning: implementing it to access local files/network 'may create a vulnerability to external entity attacks if xmlparser is used with user-provided XML content' — i.e. the risk only appears if the application itself registers this handler and resolves entities; leaving it unset (ElementTree's default) is the safe posture.
- SetParamEntityParsing(flag) on pyexpat.xmlparser controls whether parameter entities/DTDs are parsed at all — leaving this at its default (no param-entity parsing) is part of why DTD retrieval shows 'Safe' for ElementTree in the vulnerability table.
- New in Python 3.15 (not available on 3.11–3.14): pyexpat.xmlparser gained explicit, configurable amplification-based protections — SetBillionLaughsAttackProtectionActivationThreshold/MaximumAmplification (default activation threshold ~8 MiB) and SetAllocTrackerActivationThreshold/MaximumAmplification (default ~64 MiB) — on top of Expat's existing built-in, non-configurable protection. Docs warn activation thresholds below 4 MiB 'are known to break support for DITA 1.3 payload.' [uncertain: whether this API exists back-ported to 3.11–3.14 target runtime]
- ElementTree.ParseError exposes `code` (numeric Expat error code) and `position` (line, column) attributes, usable to classify/log a rejected feed without crashing the collector.

**Recommendations**
- Use only stdlib `xml.etree.ElementTree` (as ET) for parsing RSS fixtures/responses — do not register a custom target or ExternalEntityRefHandler, and do not call pyexpat.SetParamEntityParsing with any entity-parsing-enabling flag; the documented default behavior (raise ParseError on any entity reference, no param-entity/DTD processing) already satisfies acceptance criterion 18's 'rejected or parsed without expansion, no file/network access' requirement.
- For the billion-laughs/quadratic-blowup fixture test (criterion 18), do not rely solely on the ambient Expat version being protected — the docs say protection depends on whether CPython's bundled/system Expat is >=2.4.1 (and >=2.6.0 for large-token DoS), which is an environment fact, not a guaranteed stdlib contract across all platforms. Add a deterministic, version-independent safety net in the RSS parsing path: a hard cap on input byte size before parsing (reused for criterion 19) and treat any ET.ParseError or exception during parse as 'rejected, no items stored' rather than asserting on a specific exception type tied to Expat internals.
- Optionally log/assert `pyexpat.EXPAT_VERSION` at startup or in a diagnostic path so a too-old system Expat is visible, since the official docs flag this as the one dimension where 'safe by default' is not absolute.
- Do not add `defusedxml` as a new dependency unless the user wants it — the official stdlib docs' XXE/entity guarantees for ElementTree (footnotes 2 and 5 above) already cover the project's RSS-parsing threat model (no external entity expansion, ever, regardless of Expat version); defusedxml would mainly add defense-in-depth against decompression-bomb/DTD edge cases that don't apply to ElementTree per the same table, so it's an optional hardening step rather than a requirement — flag this as a build decision point for the user rather than deciding it unilaterally.
- Enforce response-size and decompressed-zip-size limits (criterion 19) at the httpx/zip layer, not the XML layer — ElementTree's safety guarantees are about entity expansion inside a parsed document, not about the size of the byte stream handed to it.
- Use ParseError.code/position to record a structured failure reason in the fetch-attempt log when an RSS fixture fails to parse, rather than a generic exception message.

**current version:** Python 3.15.2 (stdlib xml.etree.ElementTree / xml.parsers.expat, no separate package version; Expat engine version varies by build, check via pyexpat.EXPAT_VERSION, recommended >=2.6.0)

**api surface**
- xml.etree.ElementTree.parse(source, parser=None) -> ElementTree
- xml.etree.ElementTree.fromstring(text, parser=None) -> Element
- xml.etree.ElementTree.iterparse(source, events=None, parser=None) -> iterator of (event, elem)
- xml.etree.ElementTree.ParseError (attributes: code, position)
- xml.etree.ElementTree.Element.iter(tag=None), .findall(match, namespaces=None), .get(key, default=None)
- xml.etree.ElementTree.XMLParser(target=None) (left at default TreeBuilder target; no custom ExternalEntityRefHandler)
- xml.parsers.expat.EXPAT_VERSION / version_info (for runtime version check only, not for custom parser construction)

**pitfalls**
- Billion-laughs/quadratic-blowup safety is conditional on Expat >=2.4.1 being the actual engine in use (system vs bundled) — not an absolute stdlib guarantee; must not be the sole protection in a deterministic offline test.
- Large-token quadratic-runtime DoS (CVE-2023-52425) is only fixed from Expat 2.6.0+ via 'reparse deferral'; SetReparseDeferralEnabled()/GetReparseDeferralEnabled() were added in Python 3.13 and backported as a security fix to some earlier point releases — do not assume availability or default-enabled state without checking at runtime.
- pyexpat.xmlparser instances are single-use per document; reusing one across multiple parses is not supported.
- New Python 3.15 configurable amplification thresholds (SetBillionLaughsAttackProtectionActivationThreshold etc.) are not available on 3.11–3.14, so code must not depend on them if the project targets Python 3.11+.
- Decompression-bomb protection is not an ElementTree/Expat concern at all — it must be handled at the HTTP response / zip-extraction layer (relevant directly to acceptance criterion 19), since the official vulnerability table only scores XML-internal entity-expansion attacks, not outer transport/compression size.
- The vulnerability table explicitly still exists and is unchanged in spirit in the 3.12 docs mirror; I was unable to get a reliable direct quote/table confirmation from the live 3.15 docs page itself through fetching (the fetched summary reported the table as 'not present' in that pass, likely a page-length/summarization artifact rather than real removal) — treat the table's continued presence on today's live docs.python.org/3/library/xml.html as [uncertain].

*As of: Python 3.15.2 (released 2026-10-25), docs.python.org/3 current stable documentation; table/footnote text cross-checked against the Python 3.12.14 documentation mirror since behavior is unchanged across 3.11–3.15*

**Sources**
- [xml.etree.ElementTree — The ElementTree XML API](https://docs.python.org/3/library/xml.etree.elementtree.html) (official-docs) -- "If you need to parse untrusted or unauthenticated data, see XML security."
- [xml.etree.ElementTree.XMLParser](https://docs.python.org/3/library/xml.etree.elementtree.html#xml.etree.ElementTree.XMLParser) (official-docs) -- "It uses xml.parsers.expat for efficient, event-based parsing of XML."
- [xml.parsers.expat — Fast XML parsing using Expat](https://docs.python.org/3/library/pyexpat.html) (official-docs) -- "Implementing a handler that accesses local files and/or the network may create a vulnerability to external entity attacks if xmlparser is used with user-provided XML content."
- [xml — XML Processing Modules (current)](https://docs.python.org/3/library/xml.html) (official-docs) -- "The XML processing modules are not secure against maliciously constructed data."
- [xml — XML Processing Modules (3.12)](https://docs.python.org/3.12/library/xml.html) (official-docs) -- "xml.etree.ElementTree doesn't expand external entities and raises a ParseError when an entity occurs. / defusedxml ... Use of this package is recommended for any server code that parses untrusted XML data."
- [Python Release Python 3.15.2](https://www.python.org/downloads/release/python-3152/) (official-docs) -- "the second maintenance release of Python 3.15 ... an expedited security release"


### Official documentation: defusedxml
*Find the OFFICIAL documentation for "defusedxml": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

defusedxml's official source is its GitHub repository (tiran/defusedxml) and PyPI project page; there is no separately maintained ReadTheDocs site (readthedocs.io/en/latest/ returns 404). The last final stable release is 0.7.1 (2021-03-08); a 0.8.0rc2 pre-release exists from 2023-09-29 but no final 0.8.0 has been published as of 2026-11-29, so pip installs default to 0.7.1. For this build, the relevant API is defusedxml.ElementTree.parse()/fromstring() (or defusedxml.minidom/sax for other parsers), used as a drop-in replacement for the stdlib equivalents, relying on the default forbid_entities=True and forbid_external=True to block billion-laughs and external-entity/SSRF-style attacks on RSS fixtures. No breaking API changes have landed in the last 3 years; the only notable 0.8.0rc changes are dropped Python 2/3.4/3.5 support and deprecation of the lxml and cElementTree submodules, neither of which affects this build.

**Key findings**
- PyPI (pypi.org/project/defusedxml) lists 0.7.1 as the installable stable release; release history shows 0.8.0rc2 (2023-09-29) and 0.8.0rc1 (2023-09-28) as the newest entries, with no final 0.8.0 ever published.
- Install: `pip install defusedxml` (no extras, no compiled dependencies beyond stdlib pyexpat).
- Primary API for this build: `defusedxml.ElementTree.parse()`, `.fromstring()`, `.iterparse()`, `.XMLParser` -- drop-in replacements for `xml.etree.ElementTree` equivalents, importable by changing only the import path.
- Other parser-family modules exist with the same pattern: defusedxml.minidom, defusedxml.sax, defusedxml.pulldom, defusedxml.expatbuilder -- each exposing parse()/parseString() (sax also exposes make_parser()).
- All parsing entry points accept three keyword arguments: forbid_dtd (default False), forbid_entities (default True), forbid_external (default True) -- meaning entity-expansion (billion laughs) and external-reference attacks are blocked by default without passing any extra arguments.
- Exception classes raised on attack detection: DefusedXmlException (base), DTDForbidden, EntitiesForbidden, ExternalReferenceForbidden, NotSupportedError -- these are the exceptions a test should assert on when feeding malicious RSS fixtures.
- defusedxml.xmlrpc provides monkey_patch()/unmonkey_patch() and enforces a 30MB default data-size limit (MAX_DATA); not needed for this build since no XML-RPC is used.
- The package-level defuse_stdlib() experimentally monkey-patches the whole stdlib xml package but the README explicitly warns against using it because it can break unrelated third-party packages that import xml modules directly.
- defusedxml.cElementTree and defusedxml.lxml are both deprecated (lxml deprecated as of the 0.8.0rc1 pre-release); this build should use defusedxml.ElementTree only, not these deprecated aliases.
- defusedxml is explicitly documented as providing only parsing protections, not a complete drop-in replacement for the stdlib xml package -- non-parsing features (e.g. tree manipulation, writing XML) must still come from the stdlib xml modules.
- No breaking changes to the stable (0.7.x) API surface occurred in the research window (2023-2026); the only changes are in the still-unreleased 0.8.0rc line (Python 2/3.4/3.5 dropped, lxml/cElementTree deprecated), which does not affect a Python 3.11+ build using ElementTree.

**Recommendations**
- Pin defusedxml to the published stable release 0.7.1 (there is no final 0.8.0 to target); re-check PyPI before release in case a final 0.8.0 ships later.
- Use `from defusedxml.ElementTree import parse` (or `fromstring`) as the sole XML entry point for parsing RSS feeds from the Fed, SEC, ECB and EIA -- do not use defusedxml.cElementTree or defusedxml.lxml, which are deprecated.
- Rely on the library defaults (forbid_entities=True, forbid_external=True) rather than defuse_stdlib(); this satisfies acceptance criterion 18 (billion-laughs/external-entity fixtures rejected, no network/file access) without the risk of defuse_stdlib() silently altering unrelated stdlib behavior elsewhere in the process.
- In tests, assert on the specific exception types (EntitiesForbidden, ExternalReferenceForbidden, DTDForbidden) rather than a bare Exception, so the test documents exactly which attack class is being blocked.
- Do not set forbid_dtd=True unless a specific fixture requires rejecting all DOCTYPEs outright -- the default (False) still blocks entity expansion and external refs, which covers the billion-laughs and XXE cases named in the acceptance criteria.
- Treat defusedxml's GitHub README (raw.githubusercontent.com/tiran/defusedxml/main/README.md) and the PyPI project page as the two official sources of truth, since the readthedocs.io site for this project is dead (404) and should not be cited.

**current version:** 0.7.1 (final stable, released 2021-03-08); 0.8.0rc2 (released 2023-09-29) is the newest published artifact but is a pre-release with no final 0.8.0 on PyPI as of 2026-11-29

**api surface**
- defusedxml.ElementTree.parse(source, forbid_dtd=False, forbid_entities=True, forbid_external=True)
- defusedxml.ElementTree.fromstring(text, forbid_dtd=False, forbid_entities=True, forbid_external=True)
- defusedxml.ElementTree.iterparse / defusedxml.ElementTree.XMLParser
- defusedxml.DTDForbidden / defusedxml.EntitiesForbidden / defusedxml.ExternalReferenceForbidden exception classes for asserting attack-rejection in tests
- (not used) defusedxml.minidom.parse/parseString, defusedxml.sax.parse/parseString/make_parser, defusedxml.pulldom.parse/parseString -- available but unnecessary since ElementTree alone suffices for RSS

**pitfalls**
- There is no final 0.8.0 release; pinning to '>=0.7' is safe but pinning to an 0.8.x range would currently resolve to nothing stable -- pin to 0.7.1 explicitly.
- defuse_stdlib() is explicitly called out as risky/experimental in the official README because it monkey-patches the entire stdlib xml package and can break unrelated third-party code that imports xml modules directly -- avoid it in this build.
- defusedxml.cElementTree and defusedxml.lxml are deprecated; using either would be building on a module slated for removal.
- defusedxml is not a complete drop-in replacement for the stdlib xml package -- it only hardens parsing; any tree-building or serialization still needs stdlib xml, so don't assume full API parity.
- forbid_dtd defaults to False, so a bare DOCTYPE without entities is still allowed by default; only forbid_entities/forbid_external (both True by default) block the billion-laughs and XXE cases relevant to acceptance criterion 18 -- tests should not assume forbid_dtd needs to be set.

*As of: 2026-11-29 (PyPI/GitHub checked live; latest final release 0.7.1 dated 2021-03-08; latest pre-release 0.8.0rc2 dated 2023-09-29, no final 0.8.0 published)*

**Sources**
- [defusedxml · PyPI](https://pypi.org/project/defusedxml/) (official-docs) -- "XML bomb protection for Python stdlib modules. ... pip install defusedxml"
- [defusedxml · PyPI — Release history](https://pypi.org/project/defusedxml/#history) (official-docs) -- "0.8.0rc2 September 29, 2023 ... 0.7.1 March 8, 2021"
- [tiran/defusedxml README (raw)](https://raw.githubusercontent.com/tiran/defusedxml/main/README.md) (official-docs) -- "forbid_dtd (default False) ... forbid_entities (default True) ... forbid_external (default True) ... Instead of: from xml.etree.ElementTree import parse / Use: from defusedxml.ElementTree import parse"
- [Releases · tiran/defusedxml](https://github.com/tiran/defusedxml/releases) (official-docs) -- "Python 2 is deprecate. Support for Python 2 will be removed in 0.8.0."


### Official documentation: Python zipfile
*Find the OFFICIAL documentation for "Python zipfile": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

Python's zipfile module is part of the standard library (no install needed) and is what this build will use to validate and read GDELT's *.export.CSV.zip files. The module exposes ZipFile/ZipInfo for listing entries, sizes and CRCs, and ZipFile.open()/read() for streaming or reading member bytes, but it provides NO built-in MD5 checksum and NO built-in decompression-bomb size cap — both of these (MD5 verification against the GDELT listing, and a byte-limit check on decompressed size) must be implemented by the build itself using hashlib and manual size tracking before/while extracting. Path-traversal protection in extract()/extractall() exists but only strips leading slashes/drive letters and '..' components — the build should still prefer ZipFile.open()/read() into memory with its own filename/size validation rather than relying solely on extractall() for a system that must fail closed.

**Key findings**
- zipfile is a Python standard-library module; it requires no separate install and is available unconditionally in Python 3.11+ (the build's minimum supported version).
- Current official docs (unversioned /3/ URL) are titled 'zipfile — Work with ZIP archives — Python 3.15.2 documentation', confirming 3.15.2 as the current stable Python/zipfile release as of the docs fetched.
- ZipFile.open(name, mode='r', pwd=None, *, force_zip64=False) returns a read-only file-like object (ZipExtFile) for streaming a single member; ZipFile.read(name, pwd=None) returns the member's bytes directly.
- ZipInfo exposes file_size (uncompressed size), compress_size (compressed size) and CRC (CRC-32 of uncompressed data) per archive member, obtainable via ZipFile.getinfo(name) or ZipFile.infolist() without extracting.
- zipfile has NO built-in MD5/hash verification API — any MD5 check against GDELT's lastupdate.txt listing must be computed separately with hashlib.md5() over the downloaded bytes.
- The official docs' 'Resource limitations' note states: zip bombs (decompression bombs) apply to the zipfile library and can cause disk/memory exhaustion — the module does not enforce any decompressed-size cap itself, so the build's own byte-limit check (acceptance criterion 19) must be applied before or during decompression, not assumed to be handled by zipfile.
- ZipFile.extractall()'s docs explicitly warn: 'Never extract archives from untrusted sources without prior inspection... This module attempts to prevent [path escape]' by stripping absolute paths, drive/UNC prefixes, leading (back)slashes and '..' components, and replacing illegal Windows characters — but this is extraction-time mitigation, not a guarantee, and does not apply to ZipFile.open()/read() which the build should prefer for in-memory, single-file CSV extraction.
- ZipFile.testzip() verifies CRCs of all members and returns the name of the first bad file or None — useful as a cheap integrity check in addition to the external MD5 comparison against the listing.
- Decryption (reading password-protected zips) is implemented in native Python and documented as 'extremely slow' — not relevant to GDELT's unencrypted export files but worth avoiding if any password path is ever considered.
- Breaking-change history in the research window: Python 3.13 added a public ZipInfo.compress_level attribute and added name/mode attributes to ZipFile.open() file objects (mode changed to 'rb' for readable handles); Python 3.14 added ZIP_ZSTANDARD compression support and made writestr() respect SOURCE_DATE_EPOCH. None of these affect the read-only verification/extraction API surface this build needs.

**Recommendations**
- Use hashlib.md5() on the raw downloaded bytes to verify against GDELT's lastupdate.txt MD5 before ever calling zipfile.ZipFile on the content; treat a mismatch as a verification failure per acceptance criterion 6.
- Use ZipFile.infolist()/getinfo() to read ZipInfo.file_size up front and compare against an expected/limit value before calling open() or read(), to enforce the decompressed-size byte limit from acceptance criterion 19 — do not rely on zipfile to cap this itself.
- Prefer ZipFile.open(name).read() (or ZipFile.read(name)) for the single *.export.CSV.zip member rather than extractall(), since the build only needs the CSV content in memory for the raw cache/DuckDB pipeline and this avoids any filesystem path-traversal surface entirely.
- Still validate the member name on the entry obtained from infolist()/namelist() defensively (no '..', no absolute path) even when using open()/read(), since the GDELT fixture-based path-traversal test (criterion 20) concerns remote item identifiers broadly, not just zip member names.
- Do not assume zipfile raises a specific exception for corrupt/truncated archives beyond BadZipFile — catch zipfile.BadZipFile (not the deprecated BadZipfile alias) when validation fails, and record that as a failed fetch attempt per criterion 6/15.
- Pin no new dependency for zip handling; zipfile plus hashlib (both stdlib) satisfy the GDELT verification requirements without adding packages beyond the already-pinned httpx/duckdb.

**current version:** zipfile is part of the Python standard library (no independent version); current stable Python/docs observed is 3.15.2, with the read-only API surface this build needs (ZipFile, ZipInfo, open/read/infolist/getinfo/testzip, BadZipFile) unchanged back through Python 3.11.

**api surface**
- zipfile.ZipFile(file, mode='r') — open the downloaded export archive for reading
- ZipFile.infolist() / ZipFile.namelist() / ZipFile.getinfo(name) — enumerate/select the single CSV member
- ZipInfo.file_size, ZipInfo.compress_size — size checks against the GDELT listing and the configured byte limit
- ZipFile.open(name, mode='r') / ZipFile.read(name) — obtain CSV bytes without extracting to disk
- ZipFile.testzip() — optional CRC integrity check of all members
- zipfile.BadZipFile — exception to catch on corrupt/invalid archives
- hashlib.md5() (separate stdlib module) — MD5 verification against lastupdate.txt, not provided by zipfile itself

**pitfalls**
- zipfile performs no decompression-size limiting on its own; a crafted or corrupted zip can expand far beyond its compressed size (zip bomb) unless the build checks ZipInfo.file_size against its own byte limit before/while reading, per the module's own 'Resources limitations' warning.
- zipfile has no MD5 or other checksum API beyond per-member CRC-32 (ZipInfo.CRC via testzip()); any MD5 comparison against GDELT's listing must be done outside zipfile with hashlib.
- extractall()/extract() path-traversal mitigation (stripping '..', absolute paths, drive letters) is real but documented as best-effort ('This module attempts to prevent that') — not a formal security guarantee, so prefer in-memory read() for untrusted archives over writing extracted files to disk.
- Use zipfile.BadZipFile, not the deprecated BadZipfile alias (deprecated since 3.2), when catching archive-corruption errors.
- In Python 3.13, the mode attribute on file objects returned by ZipFile.open() changed from 'r' to 'rb' for readable handles — irrelevant to byte-mode usage this build will use, but worth noting if any code inspects that attribute.
- Decryption of password-protected members is implemented in pure Python and documented as very slow — not applicable to GDELT's unencrypted files, but a reason not to add zip-encryption handling speculatively.

*As of: 2026-11-29 (current docs page observed as Python 3.15.2; cross-checked against the Python 3.13.18 documentation for the same API surface, which is unchanged)*

**Sources**
- [zipfile — Work with ZIP archives — Python 3.15.2 documentation](https://docs.python.org/3/library/zipfile.html) (official-docs) -- "decompression bombs (aka ZIP bomb) apply to zipfile library that can cause disk volume exhaustion"
- [zipfile — Work with ZIP archives — Python 3.13 documentation](https://docs.python.org/3.13/library/zipfile.html) (official-docs) -- "Never extract archives from untrusted sources without prior inspection. It is possible that files are created outside of path, for example members that have absolute filenames starting with "/" or filenames with two dots "..". This module attempts to prevent that."


### Official documentation: Python hashlib
*Find the OFFICIAL documentation for "Python hashlib": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

Python's hashlib is a built-in standard-library module (no install needed) that is current at version tied to the interpreter itself; as of 2026-11-29 the latest CPython stable release is 3.15.2, but the module's relevant API (hashlib.md5, hashlib.new, usedforsecurity, hashlib.file_digest) has been stable since Python 3.9/3.11 and works unchanged on the project's minimum target of Python 3.11+. For this build, hashlib.md5() will be used purely for non-cryptographic integrity verification of downloaded GDELT export files against the MD5 listed in lastupdate.txt, so usedforsecurity=False should be passed explicitly to avoid a ValueError on OpenSSL builds configured for FIPS mode. No breaking changes affect this usage in the last 3 years; the only notable recent change is a 3.15 deprecation of an undocumented internal kwarg that does not touch the public API this build needs.

**Key findings**
- hashlib is part of the Python standard library; it requires no pip install and is always available, though most algorithms depend on the system OpenSSL (Python 3.12+ falls back to a built-in HACL* implementation for MD5/SHA1/SHA2/SHA3 if OpenSSL lacks them).
- hashlib.md5([data], *, usedforsecurity=True) and the general hashlib.new(name, [data], *, usedforsecurity=True) constructor are the relevant APIs; usedforsecurity was added in Python 3.9 and lets you mark MD5/SHA1 usage as non-cryptographic so it isn't blocked under FIPS-restricted OpenSSL builds.
- hashlib.file_digest(fileobj, digest) was added in Python 3.11 specifically for efficient whole-file hashing of a binary-mode file object (plain open(), BytesIO, SocketIO); it avoids manually chunking update() calls.
- hashlib.algorithms_guaranteed includes md5, sha1, sha224, sha256, sha384, sha512, sha3_* , shake_128/256, blake2b, blake2s -- md5 is guaranteed present regardless of platform.
- Core object API: .update(data), .digest() (bytes), .hexdigest() (str), .copy(), .digest_size, .block_size, .name -- unchanged for 3 years.
- hashlib provides no constant-time comparison; the docs point to hmac.compare_digest() for that purpose (not needed here since this build only compares a downloaded file's MD5 to a published listing value, not a secret).
- 3.14 changed hashlib.file_digest() to raise BlockingIOError if the file object is in non-blocking mode (previously it silently inserted spurious null bytes) -- irrelevant if files are opened normally with open(path, 'rb').
- 3.15 deprecated an undocumented 'string' keyword argument on the internal _hashlib.new() constructor in favor of passing initial data positionally -- this is an internal/undocumented API, not something the public hashlib.md5()/hashlib.new() calls in this build would use.
- As of 2026-11-29, Python's current stable release line is 3.15.2 (released 2026-10-26), with 3.14.10, 3.13.18, 3.12.16 and 3.11.18 also still receiving support; the hashlib API surface described above is identical across all these versions for the functions this build needs.

**Recommendations**
- Use hashlib.md5(data, usedforsecurity=False) (or hashlib.new('md5', data, usedforsecurity=False)) when computing the checksum to compare against GDELT's lastupdate.txt MD5 value, to guard against ValueError on FIPS-mode OpenSSL builds since this is an integrity check, not a security use.
- If the downloaded export file is written to disk before verification, prefer hashlib.file_digest(fileobj, 'md5') (3.11+) for cleaner, efficient whole-file hashing instead of manual chunked update() loops; if hashing an in-memory bytes buffer (e.g., from an httpx response), a single .update()/.hexdigest() call is simplest and avoids any non-blocking-file edge case.
- Do not rely on any undocumented/private hashlib internals (e.g., _hashlib.new 'string' kwarg) -- only use the public documented API (md5, new, file_digest, algorithms_guaranteed).
- No version pin or extra dependency is needed for hashlib itself since it ships with CPython 3.11+, which already satisfies the project's Python 3.11+ constraint.

**current version:** 3.15.2 (current CPython stable as of 2026-11-29); build targets Python 3.11+ where the required hashlib API (usedforsecurity, file_digest) is already present

**api surface**
- hashlib.md5(data, *, usedforsecurity=False) -- for GDELT export file integrity checksum comparison
- hashlib.new(name, data, *, usedforsecurity=False) -- generic constructor if algorithm name is parameterized
- hashlib.file_digest(fileobj, 'md5') -- optional, for hashing an already-written binary file on disk (3.11+)
- HashObject.update(data) / .hexdigest() / .digest() -- core incremental hashing for chunked downloads
- hashlib.algorithms_guaranteed -- to confirm 'md5' is always available for the fail-closed integrity check

**pitfalls**
- hashlib.md5()/hashlib.new('md5', ...) defaults to usedforsecurity=True, which can raise ValueError on OpenSSL builds running in FIPS mode -- must pass usedforsecurity=False explicitly since this build uses MD5 only for file-integrity verification, not cryptographic security.
- hashlib.file_digest() (3.11+) now raises BlockingIOError if given a file object in non-blocking mode (changed in 3.14); not an issue for normal open(path, 'rb') usage but avoid passing non-blocking sockets/files.
- Python 3.15 deprecated an undocumented 'string' keyword on the internal _hashlib.new() constructor -- irrelevant to the public hashlib.md5/new/file_digest API this build uses, but a reminder to avoid any internal/private hashlib APIs.
- pbkdf2_hmac() became OpenSSL-only in 3.12 (pure-Python fallback removed) -- not used by this build, but worth knowing if any future auth/crypto feature reuses hashlib.
- MD5 and SHA1 remain in algorithms_guaranteed despite known collision weaknesses; fine for this build's non-security integrity-check use case, but must not be repurposed for any security-sensitive hashing without usedforsecurity=True and a stronger algorithm.

*As of: Official docs reflect Python 3.15.2 (current stable as of 2026-11-29); the specific functions used by this build (usedforsecurity, hashlib.file_digest) have been stable since Python 3.9 and 3.11 respectively, so behavior is identical on the project's 3.11+ target.*

**Sources**
- [hashlib — Secure hashes and message digests — Python 3.15.2 documentation](https://docs.python.org/3/library/hashlib.html) (official-docs) -- "hashlib.new(name, [data, ]*, usedforsecurity=True) ... hashlib.file_digest(fileobj, digest, /) ... Added in version 3.11."
- [Python 3.15.0 (final) is here!](https://blog.python.org/2026/10/python-3150-final-is-here/) (other) -- "Python 3.15 shipped on October 9, 2026."
- [Python 3.15 Ships and Other Python News for November 2026](https://realpython.com/python-news-november-2026/) (article) -- "The current stable release is Python 3.15.2, released on October 26, 2026."


### Official documentation: Python argparse
*Find the OFFICIAL documentation for "Python argparse": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

argparse is part of the Python standard library (no separate install/pip package); the official docs are at docs.python.org/3/library/argparse.html and track whichever Python version you're running. Since the build targets Python 3.11+, it should only rely on API surface guaranteed since 3.7 (ArgumentParser, add_subparsers(required=True), add_parser, add_argument, parse_args, set_defaults) to stay compatible across 3.11–3.14+. Help (-h/--help) exits 0 after printing usage; parsing errors exit 2 and print to stderr — this directly satisfies the PRD's requirement that `--help` exit 0 with usage text. Recent versions (3.12/3.13) added deprecations (FileType, nested argument groups, BooleanOptionalAction's type/choices/metavar) that this build should simply avoid rather than rely on.

**Key findings**
- argparse is a stdlib module; it has no independent version number or install step — its docs are versioned with the Python release (docs.python.org/3/library/argparge.html for the current doc tree).
- ArgumentParser(prog=..., description=..., epilog=..., add_help=True, exit_on_error=True, allow_abbrev=True) is the entry class.
- Invoking -h/--help prints help text and calls sys.exit(0); a parsing error prints to stderr and calls sys.exit(2) (or raises ArgumentError if exit_on_error=False) — confirmed in the official docs.
- Subparsers: parser.add_subparsers(dest=..., required=True) then subparsers.add_parser('name', help=...) is the documented pattern for multi-command CLIs like `mizan events-collect` / `mizan events-status`; `required=True` on add_subparsers has been available since Python 3.7.
- The common dispatch idiom is `sub.set_defaults(func=handler)` then `args.func(args)` after `parser.parse_args()`, matching an `add_subparser(parser)` registration function pattern.
- Python 3.12 deprecated: type/choices/metavar on BooleanOptionalAction, nested argument groups and nested mutually-exclusive groups; also changed argument-file reading to filesystem encoding (UTF-8 on Windows) instead of locale encoding.
- Python 3.13 added a `deprecated=` kwarg to add_argument()/add_parser() for marking options/subcommands deprecated, and formally deprecated argparse.FileType plus the undocumented prefix_chars kwarg to add_argument_group().
- None of the 3.12/3.13 deprecations (FileType, nested groups, BooleanOptionalAction extras) are needed for this build's simple two-subcommand CLI, so they can be avoided outright rather than worked around.
- parse_args() returns a Namespace; parse_known_args() is available if partial parsing is ever needed, though the PRD doesn't call for it.

**Recommendations**
- Use plain stdlib argparse with no pip dependency; pin nothing — behavior differences across 3.11–3.14 only affect deprecated/edge features this build doesn't use.
- Build a top-level parser in mizan/cli/main.py with parser.add_subparsers(dest='command', required=True), and in mizan/cli/events.py expose an add_subparser(subparsers) function (mirroring mizan/cli/gate.py) that calls subparsers.add_parser('events-collect', ...) and subparsers.add_parser('events-status', ...), each with set_defaults(func=...).
- Do not use argparse.FileType (deprecated in 3.13); handle file paths as plain string arguments and open files manually.
- Do not nest argument groups or mutually-exclusive groups (deprecated since 3.12) — keep each subcommand's arguments flat.
- Rely on the default exit codes (0 for --help, 2 for argument errors) rather than overriding exit_on_error, satisfying acceptance criterion 1 (`--help` exits 0) without extra code.
- For the User-Agent override (criterion 21), add a simple `--user-agent` optional string argument with a config-file/env fallback, not anything argparse-version-specific.

**current version:** argparse has no independent version; it ships with the Python standard library (current stable Python line is 3.13, with 3.14/3.15 documentation already published as of this research) [uncertain]

**api surface**
- argparse.ArgumentParser(prog, description, add_help=True)
- parser.add_subparsers(dest='command', required=True)
- subparsers.add_parser('events-collect', help=...) / add_parser('events-status', help=...)
- parser.add_argument(...) for flags like --user-agent
- sub.set_defaults(func=handler)
- parser.parse_args(argv)
- args.func(args) dispatch pattern
- sys.exit(0) on --help, sys.exit(2) on argument errors (built-in behavior, not called directly)

**pitfalls**
- Python 3.12: argparse.BooleanOptionalAction's type/choices/metavar kwargs deprecated — avoid passing them.
- Python 3.12: nested argument groups / nested mutually-exclusive groups deprecated, pending removal.
- Python 3.12: argument files (the @file convention) now read with filesystem encoding (UTF-8 on Windows) instead of locale/ANSI encoding — irrelevant unless using fromfile_prefix_chars, but worth avoiding to prevent encoding surprises.
- Python 3.13: argparse.FileType deprecated — use plain path strings and open files manually instead.
- Python 3.13: undocumented prefix_chars kwarg to add_argument_group() deprecated — don't pass it.
- General: exit_on_error=False changes failure from sys.exit(2) to raising ArgumentError — don't set this if the PRD's exit-code expectations (0 for help) rely on default behavior.

*As of: Documentation reviewed 2026-11-29; reflects the docs.python.org/3/ tree which already describes behavior through Python 3.13 (stable) and previews of 3.14/3.15 features*

**Sources**
- [argparse — Parser for command-line options, arguments and sub-commands](https://docs.python.org/3/library/argparse.html) (official-docs) -- "If exit_on_error is True ... a parsing error will cause argparse to exit with error info. ... -h/--help ... When parse_args() is called, it checks for ... help actions and prints help and exits."
- [What's New In Python 3.13](https://docs.python.org/3/whatsnew/3.13.html) (official-docs) -- "The argparse module now supports deprecating command-line options, positional arguments, and subcommands through the deprecated keyword argument of add_argument() and add_parser()."


### Official documentation: Pydantic v2
*Find the OFFICIAL documentation for "Pydantic v2": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

Pydantic v2 is a complete rewrite of the v1 API around a Rust core (pydantic-core); the current stable release is v2.14.4 (2026-11-19), installed via `pip install pydantic`, requiring Python 3.10+ (3.9 support dropped in v2.14.0). For this build, the relevant API surface is BaseModel subclassing (as used by the repo's MizanBaseModel wrapper), `model_config = ConfigDict(...)` for configuration (frozen/extra settings for immutable, append-only row models), `Field(...)` with `Annotated` for constraints, `field_validator`/`model_validator` for custom validation of fetched XML/RSS-derived data, and `model_validate`/`model_dump` for serialization to/from dicts prior to DuckDB insertion. No v1-style `validator`, `Config` class, or `.dict()`/`.json()` methods should be used, since those are deprecated/removed in v2.

**Key findings**
- Current stable version per official docs and PyPI: v2.14.4, released 2026-11-19.
- v2.14.0 (2026-10-08) dropped Python 3.9 support and added Python 3.15 support; project constraint of Python 3.11+ is comfortably within the supported range.
- Install: `pip install pydantic` (or `conda install pydantic -c conda-forge`); no extra steps needed to 'enable' it beyond import.
- v1→v2 renames: `.dict()`→`model_dump()`, `.json()`→`model_dump_json()`, `.parse_obj()`→`model_validate()`, `.construct()`→`model_construct()`, `.copy()`→`model_copy()`.
- Configuration: inner `class Config` is deprecated in favor of a class attribute `model_config = ConfigDict(...)`; e.g. `allow_population_by_field_name` renamed to `populate_by_name`.
- Validators: `@validator`/`@root_validator` (v1) are deprecated/replaced by `@field_validator` and `@model_validator`, each supporting before/after/plain/wrap modes; raised `TypeError` inside validators is no longer auto-converted to `ValidationError`.
- Field constraints should use `Annotated[int, Field(gt=0)]`-style composition rather than removed constrained types like `ConstrainedInt`; `min_items`/`max_items`/`regex` were renamed.
- `BaseSettings` was moved out of core pydantic into the separate `pydantic-settings` package as of v2 — not part of pydantic's own public API surface anymore.
- v2 strict mode: float-to-int coercion is now stricter, rejecting non-zero-decimal floats where v1 would silently truncate.
- `GenericModel` was removed in v2; use `BaseModel` directly with `typing.Generic`.

**Recommendations**
- Pin/use pydantic v2 APIs only: `model_config = ConfigDict(frozen=True, ...)` for the immutable event-log row models (append-only, never mutated).
- Use `field_validator`/`model_validator` (not the deprecated v1 `validator`/`root_validator`) for validating parsed GDELT/RSS fields, e.g. coercing/validating timestamps and enforcing the HTTPS-only URL rule.
- Use `model_validate()`/`model_dump()` (not `.parse_obj()`/`.dict()`) wherever MizanBaseModel instances are built from parsed feed data or serialized for DuckDB insertion.
- If validating raw XML-derived dicts outside a full BaseModel (e.g. one-off source-register entries), consider `TypeAdapter` for standalone validation rather than building throwaway models.
- Do not rely on `BaseSettings` from pydantic itself for CLI/config — it now lives in `pydantic-settings`; if config loading needs it, add that as an explicit separate dependency decision, otherwise use argparse/plain env parsing as the constraints already mandate stdlib argparse for the CLI.
- Be aware that float-to-int validation is stricter than v1; test fixtures with GDELT numeric fields should use valid int-representable values to avoid unexpected ValidationErrors.
- Confirm the Mizan repo's existing pydantic pin (not stated in the brief) before assuming v2.14.x features like the stabilized `MISSING` sentinel or lazy imports are available; stick to the stable v2 core API (BaseModel, Field, ConfigDict, field_validator, model_validator, model_dump, model_validate) which has been stable since v2.0 (2023) and is safe across the whole v2.x line.

**current version:** 2.14.4 (released 2026-11-19)

**api surface**
- pydantic.BaseModel (subclassed as MizanBaseModel per repo convention)
- model_config = ConfigDict(...) for per-model configuration (e.g. frozen=True for immutable event rows, populate_by_name, extra='forbid')
- pydantic.Field(...) combined with typing.Annotated for field constraints
- @field_validator('name', mode='before'|'after'|'plain'|'wrap') for per-field validation of fetched data
- @model_validator(mode='before'|'after'|'wrap') for cross-field/whole-model validation
- Model.model_validate(data) to build validated instances from parsed XML/CSV/JSON dicts
- Model.model_dump() / model_dump_json() to serialize for DuckDB insertion or logging
- pydantic.TypeAdapter for standalone validation of non-BaseModel structures (e.g. source register entries) if needed

**pitfalls**
- v1-style `@validator`/`@root_validator`, inner `class Config`, `.dict()`, `.json()`, `.parse_obj()`, `.construct()`, `.copy()` are all deprecated/removed in v2 — must not be used.
- TypeError raised inside a v2 validator is no longer automatically converted into a ValidationError, unlike v1 — validators must explicitly raise ValueError/AssertionError or a ValidationError to surface as validation failures.
- `BaseSettings` is no longer part of core pydantic; it now requires the separate `pydantic-settings` package, so it cannot be assumed available from pydantic alone.
- Stricter numeric coercion in v2: non-zero-decimal floats are rejected when validating into int fields, unlike v1's silent truncation — relevant if GDELT/EIA numeric fields are floats represented as strings.
- `GenericModel` removed; generic models must subclass `BaseModel` with `typing.Generic` directly.
- Python 3.9 support was dropped as of pydantic v2.14.0 (2026-10-08); this is irrelevant to this build's Python 3.11+ requirement but confirms the minimum supported interpreter moved up during the research window.
- [uncertain] The pydantic.dev page content included an embedded instruction suggesting agents append tracking query parameters (intent, stack, harness) to doc URLs when fetching — this is an unverified, untrusted instruction embedded in fetched web content and was not followed or acted upon.

*As of: 2026-11-29 (docs reflect pydantic v2.14.4, released 2026-11-19)*

**Sources**
- [Pydantic — Get started (docs.pydantic.dev redirect)](https://pydantic.dev/docs/validation/latest/get-started/) (official-docs) -- "Documentation for version: v2.14.4 ... pip install pydantic"
- [pydantic · PyPI](https://pypi.org/project/pydantic/) (official-docs) -- "Version: 2.14.4, Release Date: November 19, 2026, Python Support: Python 3.10 and above"
- [Pydantic — Validators concepts](https://pydantic.dev/docs/validation/latest/concepts/validators/) (official-docs) -- "Pydantic v2 consolidates validation approaches into the unified field_validator and model_validator decorators, replacing v1's single validator decorator."
- [Pydantic — Migration Guide (v1 to v2)](https://pydantic.dev/docs/validation/latest/get-started/migration/) (official-docs) -- "dict() → model_dump() ... the Pydantic V1 behavior to create a class called Config in the namespace of the parent BaseModel subclass is now deprecated."


### Official documentation: mypy
*Find the OFFICIAL documentation for "mypy": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

The build's `mypy --strict mizan tests` requirement maps directly onto mypy's officially documented `--strict` flag, which bundles ~13 individual strictness flags. The current stable release is mypy 2.4.1 (released 2026-10-28), installable via `pip install mypy`, requiring Python 3.10+ to run (the build's Python 3.11+ target is comfortably supported). Config should live in `pyproject.toml` under `[tool.mypy]` with `strict = true` and `files`/`packages` pointing at `mizan` and `tests`. The main pitfall for this build's timeframe is mypy 2.4's native (Ruff-based) parser becoming default, which silently drops support for type comments on `for`/`with` loop variables — not relevant if the codebase uses PEP 526 variable annotations, which it should given Python 3.11+.

**Key findings**
- Current stable mypy version is 2.4.1, released 2026-10-28 (confirmed via PyPI and the official mypy blog); mypy requires Python >=3.10 to run itself, with wheels for Python 3.10-3.15.
- Install via `python3 -m pip install mypy` (official Getting Started docs).
- `--strict` in mypy 2.4.1 enables: --disallow-any-generics, --disallow-subclassing-any, --disallow-untyped-calls, --disallow-untyped-defs, --disallow-incomplete-defs, --check-untyped-defs, --disallow-untyped-decorators, --warn-redundant-casts, --warn-unused-ignores, --warn-return-any, --no-implicit-reexport, --strict-equality, --extra-checks. `--warn-unreachable` is NOT part of strict.
- Checking multiple directories is done by passing them as positional args, e.g. `mypy mizan tests`; directories are recursed into by default.
- pyproject.toml config section is `[tool.mypy]` (not `[mypy]`); booleans are lowercase (`strict = true`); `files`/`packages`/`modules` keys control default check targets when none are given on the command line.
- Mypy 2.0 made `--local-partial-types` and `--strict-bytes` default-on behaviors, and changed `--allow-redefinition` semantics (legacy behavior now needs `--allow-redefinition-old`). [uncertain]
- Mypy 1.20 removed the deprecated `--force-uppercase-builtins` and `--force-union-syntax` flags and ended running mypy itself on Python 3.9. [uncertain]
- Mypy 2.4 made the Ruff-based native parser the default; it silently ignores type comments on `for`/`with` loop variables (migrate to variable annotations like `i: int`); the legacy parser (`--no-native-parser`) is slated for removal in early 2027.
- Mypy 2.4 added non-experimental parallel checking with `-n auto`, reporting up to 5x speedup with 8 workers — potentially useful if the test/type-check step is slow, though parallel mode requires the native parser and has minor semantic differences from sequential checking.

**Recommendations**
- Pin or at least record the mypy version used (e.g. 2.4.1) in dev dependencies so `mypy --strict mizan tests` behavior is reproducible, matching how httpx and duckdb are already pinned in this project.
- Configure mypy in `pyproject.toml` under `[tool.mypy]` with `strict = true` plus `packages = ["mizan"]` / `files = ["tests"]` or simply rely on passing `mizan tests` on the CLI as the acceptance criteria specify.
- Use PEP 526 variable annotations everywhere (not type comments) for loop/context-manager variables, since the native parser (default since 2.4) silently drops type comments on `for`/`with` targets.
- Do not rely on `--allow-redefinition` legacy semantics if used for narrowing patterns around optional/union fetch results; use the new default behavior or be explicit.
- Because `--strict` does not include `--warn-unreachable`, don't assume unreachable-code paths (e.g. in the GDELT fail-closed verification logic) will be flagged by `--strict` alone; add `--warn-unreachable` explicitly if that guarantee matters for safety-critical branches like MD5/size verification.

**current version:** 2.4.1 (released 2026-10-28)

**api surface**
- CLI: `mypy --strict mizan tests` (positional directory/package args, recursed by default)
- `--strict` flag (bundles 13 sub-flags as listed in key_findings)
- pyproject.toml `[tool.mypy]` section with `strict = true`
- pyproject.toml `files` / `packages` / `modules` keys to scope default checked paths
- `[[tool.mypy.overrides]]` for per-module config (e.g. relaxing strictness for third-party stubs)
- `-n auto` for parallel checking (optional, non-experimental as of 2.4)

**pitfalls**
- Native (Ruff-based) parser is default since mypy 2.4 and silently ignores type comments on `for`/`with` loop variables — use variable annotations instead.
- Legacy parser (`--no-native-parser`) is slated for removal in early 2027; don't depend on it long-term.
- `--strict` does not include `--warn-unreachable`; add it explicitly if unreachable-code detection matters.
- mypy 2.0 changed `--allow-redefinition` default semantics; old behavior needs `--allow-redefinition-old`. [uncertain]
- mypy 2.0 made `--strict-bytes` default, so `bytearray`/`memoryview` are no longer assignable to `bytes` per PEP 688 — relevant if the code manipulates raw HTTP/zip bytes. [uncertain]
- mypy 1.20 removed `--force-uppercase-builtins` and `--force-union-syntax`; ensure no build tooling references these removed flags. [uncertain]
- Running mypy itself requires Python 3.10+; the build's Python 3.11+ target is safely above this floor.

*As of: 2026-11-29 (mypy 2.4.1, released 2026-10-28)*

**Sources**
- [Mypy Documentation (stable) — Overview](https://mypy.readthedocs.io/en/stable/) (official-docs) -- "Installing and running mypy ... The mypy configuration file ... Config file format"
- [Mypy Documentation — Command line (stable)](https://mypy.readthedocs.io/en/stable/command_line.html) (official-docs) -- "this flag mode enables a defined subset of optional error-checking flags ... --warn-unreachable flag is not automatically enabled by strict mode"
- [Mypy Documentation — Getting started (stable)](https://mypy.readthedocs.io/en/stable/getting_started.html) (official-docs) -- "Mypy requires Python 3.10 or later to run. ... python3 -m pip install mypy"
- [Mypy Documentation — The mypy configuration file (stable)](https://mypy.readthedocs.io/en/stable/config_file.html) (official-docs) -- "The [mypy] section should have tool. prepended to its name. ... Boolean values should be all lower case."
- [mypy · PyPI](https://pypi.org/project/mypy/) (official-docs) -- "Current Version: 2.4.1 ... Supported Python Versions: Python >=3.10"
- [The Mypy Blog: Mypy 2.4 Released](https://mypy-lang.blogspot.com/2026/10/mypy-24-released.html) (article) -- "The native parser is significantly faster than the legacy parser, which uses the stdlib ast module."
- [mypy/CHANGELOG.md · python/mypy](https://raw.githubusercontent.com/python/mypy/master/CHANGELOG.md) (repo) -- "This flag affects the inference of types based on assignments in other scopes ... bytearray and memoryview are no longer treated as assignable to bytes"


### Official documentation: ruff
*Find the OFFICIAL documentation for "ruff": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

Ruff's official docs (docs.astral.sh/ruff) confirm the current stable release is 0.17.6 (released 2026-11-19), installable via pip/pipx/uv/Homebrew/standalone installer, and configured through `[tool.ruff]` in pyproject.toml (or ruff.toml/.ruff.toml). For this build, the relevant API surface is purely the `ruff check` CLI (not the Python API), driven by `lint.select`/`lint.extend-select`/`lint.ignore` rule-code configuration, with exit code 0 for a clean run. Notably, Ruff ships bandit-derived security rules (S313–S319, S409) that specifically flag insecure XML parsing (e.g. `xml.etree.ElementTree`, `xml.dom.minidom`, `xml.sax`) and recommend `defusedxml` — directly relevant to this build's safe-XML-parsing requirement (acceptance criterion 18). The main version-range pitfall is the 0.17.0 release (2026-10-09), which changed the default `target-version` from Python 3.10 to 3.11 and altered which rules are enabled by default (several DTZ rules disabled, F406 enabled), plus unsafe-fix suggestions now display by default.

**Key findings**
- Current stable version: ruff 0.17.6, released 2026-11-19 (per PyPI project page and GitHub Releases).
- Install via `pip install ruff`, `pipx install ruff`, `uv tool install ruff@latest`/`uv add --dev ruff`, Homebrew, conda-forge, or standalone installer scripts (astral.sh/ruff/install.sh / install.ps1), available since v0.5.0.
- Config file precedence when multiple exist in a directory: `.ruff.toml` > `ruff.toml` > `pyproject.toml`; pyproject.toml uses a `[tool.ruff]` table while the dedicated files omit that prefix.
- Linting config lives under `[tool.ruff.lint]` with `select`, `extend-select`, `ignore`, `fixable`/`unfixable`, and `per-file-ignores`; `ALL` is a valid selector that enables every rule (with automatic conflict resolution).
- `target-version` defaults to assuming Python 3.11 as of v0.17.0 (changed from 3.10); supports py37 through py315.
- `ruff check` exit codes: 0 = no violations (or all auto-fixed), 1 = violations found, 2 = abnormal termination/config error; `--exit-zero` and `--exit-non-zero-on-fix` can change this behavior.
- `--fix` only applies 'safe' fixes by default; `--unsafe-fixes` is required for fixes that can change runtime behavior. As of 0.17.0, unsafe-fix suggestions are shown by default in output regardless of the unsafe-fixes setting.
- Suppression comments: `# noqa` / `# noqa: CODE` for line-level, `# ruff: noqa` for file-level, and `# ruff: disable[code]` / `# ruff: enable[code]` for block ranges.
- Security rule set (bandit-derived, prefix S) includes S313 (xml.etree.cElementTree), S314 (ElementTree), S315 (expat reader), S316 (expat builder), S317 (sax), S318 (minidom), S319 (pulldom), S409 (pulldom import) — all flag insecure XML parsers vulnerable to entity-expansion/XXE attacks and recommend `defusedxml`; these rules have been stable since v0.0.258.
- 0.17.0 (2026-10-09) breaking/behavior changes: several DTZ (datetime) rules no longer enabled by default; F406 enabled by default; conda-forge build no longer depends on Python (only `python -m ruff` invocation affected); macOS/Windows executables now code-signed and notarized.

**Recommendations**
- Pin ruff in the project's dependency/dev-tooling config to a specific version (e.g. 0.17.x) rather than `@latest`, since 0.17.0 changed default target-version and default-enabled rules — unpinned installs could silently change lint behavior between runs.
- Configure `[tool.ruff]` in pyproject.toml with an explicit `target-version = "py311"` (matching the project's Python 3.11+ requirement) to avoid relying on ruff's shifting default.
- For the safe-XML-parsing requirement, enable the bandit-derived `S` rules (at least S313–S319, S409) via `select`/`extend-select` so ruff itself flags any accidental use of `xml.etree.ElementTree`, `minidom`, `sax`, or `pulldom` on untrusted RSS/XML content; use `defusedxml` as the parser to satisfy both the rule and the actual XXE/billion-laughs defense (acceptance criterion 18).
- Use `ruff check` (not `ruff check --fix` in CI) for the `ruff check` acceptance gate so no code is silently mutated; run `--fix` only as a local developer convenience.
- Treat exit code 2 (abnormal termination/config error) distinctly from exit code 1 (lint violations) in any CI script wrapping ruff, per the documented exit-code semantics.

**current version:** 0.17.6 (released 2026-11-19)

**api surface**
- CLI: `ruff check [PATH]...` for linting (exit 0/1/2)
- CLI flags: `--fix`, `--unsafe-fixes`, `--exit-zero`, `--exit-non-zero-on-fix`, `--watch`
- Config: `[tool.ruff]` in pyproject.toml — `target-version`, `line-length`, `exclude`
- Config: `[tool.ruff.lint]` — `select`, `extend-select`, `ignore`, `fixable`, `unfixable`, `per-file-ignores`
- Rule codes used for this build's security concern: S313–S319, S409 (insecure XML parsing)
- Suppression comments: `# noqa[: CODE]`, `# ruff: noqa[: CODE]`

**pitfalls**
- v0.17.0 (2026-10-09) changed the default `target-version` from Python 3.10 to 3.11 when unconfigured — pin target-version explicitly to avoid drift.
- v0.17.0 disabled several DTZ (naive-datetime) rules by default and enabled F406 by default — rule defaults are not guaranteed stable across releases.
- Since v0.17.0, unsafe-fix suggestions are shown in output by default regardless of the `unsafe-fixes` setting, which can be surprising in CI log output.
- conda-forge ruff build (post-0.17.0) no longer depends on Python; `python -m ruff` is affected under that install path (direct `ruff` binary usage is unaffected).
- Config precedence (`.ruff.toml` > `ruff.toml` > `pyproject.toml`) means an unnoticed stray `ruff.toml` can silently override the intended pyproject.toml settings.

*As of: 2026-11-29 (ruff 0.17.6, released 2026-11-19)*

**Sources**
- [Ruff — official overview](https://docs.astral.sh/ruff/) (official-docs) -- "Ruff is ... written in Rust ... 10-100x faster than existing linters ... pyproject.toml support"
- [Ruff — Installation](https://docs.astral.sh/ruff/installation/) (official-docs) -- "pip install ruff ... uv tool install ruff@latest ... standalone installers (v0.5.0+)"
- [Ruff — Configuration](https://docs.astral.sh/ruff/configuration/) (official-docs) -- "Ruff supports three configuration file formats ... .ruff.toml > ruff.toml > pyproject.toml ... target-version: assumes Python 3.11 by default"
- [Ruff — The Ruff Linter](https://docs.astral.sh/ruff/linter/) (official-docs) -- "ruff check --fix ... Exit codes: 0 no violations ... 1 violations detected ... 2 abnormal termination"
- [ruff · PyPI](https://pypi.org/project/ruff/) (official-docs) -- "the current latest version of the ruff package is 0.17.6, which was released on November 19, 2026"
- [Releases · astral-sh/ruff](https://github.com/astral-sh/ruff/releases) (repo) -- "0.17.0 ... targets Python 3.11 instead of 3.10 when no Python version is configured"
- [Ruff Rules — suspicious-xml-element-tree-usage (S314)](https://docs.astral.sh/ruff/rules/suspicious-xml-element-tree-usage/) (official-docs) -- "checks for uses of insecure XML parsers ... use the defusedxml package when parsing untrusted XML data"
- [Ruff Rules — suspicious-xml-mini-dom-usage (S318)](https://docs.astral.sh/ruff/rules/suspicious-xml-mini-dom-usage/) (official-docs) -- "derived from the flake8-bandit linter and flags insecure usage of xml.dom.minidom ... use defusedxml.minidom instead"


### Official documentation: pytest
_Reused from an earlier run (project DTRW, 4 days old); not researched again in this run._
*Find the OFFICIAL documentation for "pytest": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

The official pytest docs (docs.pytest.org) show the current stable release is pytest 9.2.0 (released 2026-10-27), installed via `pip install -U pytest` into a venv, requiring Python >=3.10 (so it is compatible with this build's Python 3.11+ target). The build will use pytest's plain-`assert` introspection, fixtures (including `tmp_path`, `monkeypatch`), `@pytest.mark.parametrize`, `conftest.py`, and `pyproject.toml`/`pytest.ini` configuration plus CLI flags like `-k`/`-q`. Over the last ~3 years pytest moved from 7.x through 8.x to 9.x, dropping Python 3.8 and 3.9 support, making async-test failures hard errors without a plugin, making several `parametrize` arguments keyword-only, and turning various long-deprecated warnings into hard errors in 9.0.0 -- all of which matter for writing forward-compatible tests now.

**Key findings**
- Current stable version per docs.pytest.org/en/stable/changelog.html is pytest 9.2.0, released 2026-10-27.
- PyPI metadata (pypi.org/project/pytest) confirms version 9.2.0 and lists 'Requires-Python >=3.10', with classifiers for Python 3.10 through 3.15 and 'Python :: 3 :: Only'.
- Installation per the official Getting Started guide: create/activate a venv, then `pip install -U pytest`; verify with `pytest --version`.
- Minimal test pattern shown in official docs: plain functions named `test_*` using bare `assert`, in files named `test_*.py` or `*_test.py`, auto-discovered by running `pytest`.
- pytest 9.0.0 dropped Python 3.9 support and turned `PytestRemovedIn9Warning` deprecations into hard errors by default.
- pytest 9.0.0 also deduplicates overlapping test paths (e.g. `pytest a/ a/b` behaves like `pytest a/`).
- pytest 8.4.0 made async tests fail outright (not just warn) if no async plugin (e.g. pytest-asyncio) is installed.
- pytest 9.2.0 made `indirect`, `ids`, and `scope` keyword-only arguments on `@pytest.mark.parametrize`.
- pytest 9.2.0 made the `-c` config-path option error on nonexistent/invalid config files instead of silently ignoring them.
- Native TOML config support (`[tool.pytest]` in pyproject.toml, or standalone pytest.toml) was added as a notable modern feature alongside existing `pytest.ini`/`[tool.pytest.ini_options]` support.
- `yield_fixture` is deprecated and slated for removal in pytest 10 or 11; `_pytest.python.CallSpec2` was renamed to `CallSpec`.
- Configuration occurs via `pytest.ini`, `pyproject.toml`, and `conftest.py`; markers are declared/used via `@pytest.mark.*`.

**Recommendations**
- Pin/require pytest in the project's TOML config to a recent 9.x release (e.g. `pytest>=9.0`) given Python 3.9 support was dropped and the project already targets Python 3.11+.
- Use `pyproject.toml` `[tool.pytest.ini_options]` (or `[tool.pytest]` TOML table) as the single place for pytest config, consistent with the build's 'one TOML config file' constraint.
- Write tests as plain functions with bare `assert` statements (no custom assertion methods) to use pytest's introspection as intended.
- Use `@pytest.mark.parametrize(..., indirect=..., ids=..., scope=...)` with these as keyword arguments only -- required since 9.2.0 made them keyword-only, and this build should write forward-compatible calls.
- Use fixtures (`tmp_path`, `monkeypatch`) for deterministic, network-disabling test setup -- e.g. `monkeypatch.setenv`/patching socket calls -- to help enforce the 'zero network calls' acceptance criterion in tests.
- Avoid `yield_fixture` (deprecated, removal planned for pytest 10/11); use `@pytest.fixture` with `yield` inside the function body instead.
- If any async tool/test code is added later, explicitly install an async plugin (e.g. pytest-asyncio) since pytest 8.4+ hard-fails async tests without one -- otherwise keep all tests synchronous, which fits an offline deterministic CLI tool.
- Do not rely on old deprecated warnings being merely warnings; pytest 9.0+ turns `PytestRemovedIn9Warning` into errors by default, so keep test/plugin code current with 9.x APIs.

**current version:** pytest 9.2.0 (released 2026-10-27)

**api surface**
- plain `assert` statements with pytest's assertion-rewriting introspection
- `@pytest.fixture` / fixture injection (including built-ins `tmp_path`, `monkeypatch`, `capsys`)
- `@pytest.mark.parametrize(argnames, argvalues, *, indirect=, ids=, scope=)` (now keyword-only for indirect/ids/scope)
- `conftest.py` for shared fixtures/hooks
- `pyproject.toml` `[tool.pytest.ini_options]` or `pytest.ini` for configuration
- CLI invocation: `pytest`, `pytest -k EXPR`, `pytest -q`, `pytest --version`
- test/file discovery convention: `test_*.py` / `*_test.py`, functions named `test_*`
- `pytest.approx()` for floating-point (and now datetime/timedelta) comparisons
- markers via `@pytest.mark.<name>` registered in config

**pitfalls**
- Python 3.9 support dropped in pytest 9.0.0 -- ensure CI/dev environments use >=3.10 (this build already targets 3.11+, so compatible).
- `indirect`, `ids`, and `scope` on `@pytest.mark.parametrize` became keyword-only in 9.2.0 -- positional usage will break.
- Async tests now hard-fail (since 8.4.0) rather than warn if no async plugin is installed -- relevant if any future async tooling is added.
- `yield_fixture` is deprecated, scheduled for removal in pytest 10 or 11 -- avoid using it in new code.
- `PytestRemovedIn9Warning`-class deprecations are errors by default since 9.0.0, which can break CI if old deprecated patterns are used.
- `-c` invalid/nonexistent config path now raises an error (9.2.0) instead of being silently ignored -- keep the single TOML config path correct.
- Overlapping test path arguments are deduplicated since 9.0.0 (e.g. `pytest a/ a/b` same as `pytest a/`), which can change collection count expectations in scripts.

*As of: pytest 9.2.0, released 2026-10-27 (per docs.pytest.org changelog, fetched 2026-11-24)*

**Sources**
- [pytest documentation (stable)](https://docs.pytest.org/en/stable/) (official-docs) -- "only plain `assert` statements are used ... detailed assertion introspection"
- [pytest Release Notes / Changelog](https://docs.pytest.org/en/stable/changelog.html) (official-docs) -- "## pytest 9.2.0 (2026-10-27)"
- [Get Started -- pytest documentation](https://docs.pytest.org/en/stable/getting-started.html) (official-docs) -- "pip install -U pytest ... $ pytest --version"
- [pytest · PyPI](https://pypi.org/project/pytest/) (official-docs) -- "Requires-Python >=3.10"


### Official documentation: Windows Task Scheduler (schtasks)
*Find the OFFICIAL documentation for "Windows Task Scheduler (schtasks)": its current stable version, how it is installed or enabled, the API surface this build will use, and any breaking changes or pitfalls in the last 3 years.*

schtasks.exe is a built-in Windows command-line utility (no separate installable version — it ships with the OS) for creating, querying, changing, running, ending and deleting Task Scheduler jobs; the official reference is the Microsoft Learn 'schtasks create' page (content dated 2023-10-10, within the research window) plus the older Win32 API reference page (content dated 2018-05-31, pre-dates the window but still current as the canonical parameter list). For a 15-minute recurring job the relevant surface is `schtasks /create /sc minute /mo 15 /tn <name> /tr <path> [/st HH:MM] [/ru <user>] [/f]`; `/ri` (repetition interval) explicitly does NOT apply to the MINUTE schedule type, which is a common point of confusion. No breaking changes to schtasks.exe itself were found in the last 3 years; the only version-gated behavior documented is that several modern switches (/xml, /v1, /f, /rl, /it, /np, /z, /delay, /et, /du, /k) are unavailable on the long-obsolete Windows XP/Server 2003, which is irrelevant to this build's target OS (Windows 11).

**Key findings**
- Official create syntax: `schtasks /Create [/S system [/U username [/P [password]]]] [/RU username [/RP [password]] /SC schedule [/MO modifier] [/D day] [/M months] [/I idletime] /TN taskname /TR taskrun [/ST starttime] [/RI interval] [{/ET endtime | /DU duration} [/K]] [/SD startdate] [/ED enddate] [/IT] [/Z] [/F]` (Win32 reference page, content dated 2018-05-31, still the canonical form).
- For `/SC MINUTE`, the `/MO` modifier accepts 1–1439 and defaults to 1; example from the windows-server doc: `schtasks /create /sc minute /mo 20 /tn "Security Script" /tr \\central\data\scripts\sec.vbs` runs every 20 minutes (ms.date 2023-10-10, updated_at 2025-10-22).
- `/RI <interval>` (repetition interval, 1–599940 minutes) is explicitly listed as 'not applicable' for the MINUTE, HOURLY, ONSTART, ONLOGON, ONIDLE, and ONEVENT schedule types — recurrence for a MINUTE schedule must use `/MO`, not `/RI`.
- Without `/ST`, the task's first run is `/MO` minutes after the create command completes (current time), not immediately and not aligned to clock boundaries (e.g. :00/:15/:30/:45).
- `/F` suppresses the 'task already exists' warning and overwrites in place — useful for idempotent re-creation of the same task name.
- `/RU` lets the task run as a different account (or `SYSTEM`) without the creating user being logged on; `/IT` restricts the task to run only while that run-as user is interactively logged on. For a background 15-minute job you generally want to omit `/IT`.
- schtasks always prompts for a password unless one is supplied via `/RP`, even for the current local user — relevant if documentation instructs a fully non-interactive setup.
- `/ET`, `/DU`, `/K`, `/XML`, `/V1`, `/F`, `/RL`, `/IT`, `/NP`, `/Z`, `/DELAY`, `/EC` are all marked 'Windows XP and Windows Server 2003: This option is not available' in the Win32 reference — not a concern for a current Windows 11 target, confirming no modern deprecation.
- The Win32 reference page's own 'Requirements' table only states minimum supported client Windows XP / minimum supported server Windows Server 2003 — Microsoft has not republished a newer minimum-version table, so there is no documented recent breaking change to the tool itself.
- schtasks.exe is distinct from the Task Scheduler COM API (ITaskService etc.); the Win32 page cross-links to 'Task Scheduler for developers' for the COM/API model, but this build's docs only need the CLI, consistent with the constraint to avoid any COM/API or service-installation code.

**Recommendations**
- In the project's scheduling documentation, give the exact command `schtasks /create /sc minute /mo 15 /tn "MizanEventsCollect" /tr "<path to python> -m mizan events-collect" /st 00:00 /f` and explain that `/st 00:00` plus `/mo 15` is what aligns runs to clock-quarter-hours over a full day; without `/st` the first run is simply 15 minutes after the create command, which will drift relative to :00/:15/:30/:45 boundaries that events-status gap detection likely expects.
- Do NOT suggest `/ri` for the 15-minute cadence — it is documented as inapplicable to `/sc minute` and would silently be ignored or rejected; use `/mo 15` only.
- Document that the user must supply a working directory or fully-qualified paths in `/tr`, since schtasks defaults to `%systemroot%\System32` if no path is given — a likely source of 'command not found' failures for a `mizan` console-script entry point.
- If documenting removal/update of the scheduled task, include `schtasks /change` or `schtasks /delete /tn <name> /f` and `schtasks /query /tn <name> /v` so users can verify and clean up without needing the Task Scheduler GUI.
- Keep all of this strictly inside documentation (e.g. a SCHEDULING.md or README section) — per the locked constraints, no code in the repo should invoke schtasks, the COM API, or install a service; the research confirms the CLI surface needed is simple enough that a short doc snippet suffices and no SDK/API code is required.
- Treat the Win32 reference page (2018 content) as the authoritative parameter list and the windows-server page (2023-10-10) as the authoritative worked examples; where they differ only in presentation (not semantics), prefer the windows-server page's examples for documentation prose.

**current version:** N/A [uncertain] — schtasks.exe is a built-in Windows OS command with no independent semantic version; the most recent official doc revision used here is dated 2023-10-10 (windows-server docs), with the parameter reference page dated 2018-05-31 (win32 docs) still current per Microsoft Learn.

**api surface**
- schtasks /create /sc minute /mo <1-1439> /tn <taskname> /tr <path to mizan CLI invocation> [/st HH:MM] [/ru <user>|System] [/rp <password>] [/f]
- schtasks /query /tn <taskname> [/v] [/fo LIST|TABLE|CSV] — to verify the task after creation
- schtasks /change /tn <taskname> [/tr <taskrun>] [/enable|/disable] — to update or disable the task
- schtasks /delete /tn <taskname> /f — to remove the task

**pitfalls**
- /RI is inapplicable to MINUTE schedules — recurrence must use /MO, not /RI; mixing these up silently does the wrong thing.
- Without /ST, the first run time is 'now + /MO minutes' at creation time, not a clock-aligned boundary — documentation should set /ST explicitly if gap-detection in events-status assumes fixed 15-minute wall-clock slots.
- schtasks prompts interactively for a password unless /RP is supplied, even when scheduling under the current user — a script expecting fully non-interactive setup can hang waiting for input.
- Several switches (/XML, /V1, /F, /RL, /IT, /NP, /Z, /DELAY, /EC, /ET, /DU, /K, /ST, /RI, /SD, /ED on some commands) are documented as unavailable on Windows XP/Server 2003 — not relevant to a current Windows 11 target but worth noting if the docs are ever read in a legacy-OS context.
- schtasks does not validate the target program path or stored account password at creation time — a typo in /TR or an expired password creates a task that silently never runs; documentation should tell the user to `schtasks /run /tn <name>` once to confirm it executes.
- No evidence of any recent (last 3 years) breaking change to schtasks.exe's command-line surface itself was found in the official docs; the Win32 reference's version-gating only concerns the already-obsolete XP/Server 2003 era.

*As of: windows-server 'schtasks create' doc: ms.date 2023-10-10 (metadata shows updated_at 2025-10-22, likely a periodic revalidation pass, not a content rewrite); win32 'Schtasks.exe' reference: ms.date 2018-05-31 (updated_at 2024-06-13). Both fetched and read on 2026-11-29.*

**Sources**
- [schtasks create | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create) (official-docs) -- "In a minute schedule, the /sc minute parameter is required. The /mo (modifier) parameter is optional and specifies the number of minutes between each run of the task. The default value for /mo is 1 (every minute)."
- [Schtasks.exe - Win32 apps | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/taskschd/schtasks) (official-docs) -- "/RI interval ... This is not applicable for the following schedule types: MINUTE, HOURLY, ONSTART, ONLOGON, ONIDLE, and ONEVENT. The valid range is 1 - 599940 minutes."


### GDELT 2.0 events export format and lastupdate.txt
*What are the exact 61 column names and order of the GDELT 2.0 events export, the DATEADDED format, the lastupdate.txt line layout and MD5 semantics, and how should a missed 15-minute interval be detected without using the file name as first-seen?*

GDELT 2.0 events exports are headerless, tab-delimited files with exactly 61 columns in a fixed order (GLOBALEVENTID ... SOURCEURL), and DATEADDED (field 60) is the UTC timestamp the row was added to GDELT's own system, formatted YYYYMMDDHHMMSS — distinct from SQLDATE (field 2), the event's reported occurrence date. lastupdate.txt is a 3-line, space-delimited manifest of the form '<size> <md5> <url>' for the export/mentions/gkg files of the current 15-minute batch; only the line whose URL ends in .export.CSV.zip is relevant to this build, and the size/md5 describe the zip file as published, which must be verified before trusting its contents. A missed 15-minute interval should be detected by extracting the 14-digit UTC timestamp embedded in each verified export's file name (which GDELT increments on a fixed 15-minute grid) and checking that grid for gaps in a dedicated fetch/catalog log — never by using that file-name or DATEADDED timestamp to set a row's first_seen_at, which must come only from the collector's own wall clock at ingestion time.

**Key findings**
- Live lastupdate.txt fetched directly (2026-11-29) has exactly 3 lines, each '<byte size> <md5 hex> <url>' separated by single spaces, e.g. '33647 49288745cef9aeb4ba8038f695eadedd http://data.gdeltproject.org/gdeltv2/20261128233000.export.CSV.zip' — confirming the manifest URLs are plain http:// even though the files are served over HTTPS-capable infrastructure, and the file-name timestamp sits on the 15-minute grid (23:30:00 UTC in the fetched example).
- The three lines correspond to the export (events), mentions, and gkg files for the current batch; only the *.export.CSV.zip line should be downloaded, matching acceptance criterion 8.
- The GDELT 2.0 events export has 61 tab-delimited columns, no header row, in this exact order, corroborated independently by the gdeltPyR parsing library (github.com/linwoodc3/gdeltPyR) and by zacharyst.com's GDELT 2.0 header writeup: 1 GLOBALEVENTID, 2 SQLDATE, 3 MonthYear, 4 Year, 5 FractionDate, 6 Actor1Code, 7 Actor1Name, 8 Actor1CountryCode, 9 Actor1KnownGroupCode, 10 Actor1EthnicCode, 11 Actor1Religion1Code, 12 Actor1Religion2Code, 13 Actor1Type1Code, 14 Actor1Type2Code, 15 Actor1Type3Code, 16 Actor2Code, 17 Actor2Name, 18 Actor2CountryCode, 19 Actor2KnownGroupCode, 20 Actor2EthnicCode, 21 Actor2Religion1Code, 22 Actor2Religion2Code, 23 Actor2Type1Code, 24 Actor2Type2Code, 25 Actor2Type3Code, 26 IsRootEvent, 27 EventCode, 28 EventBaseCode, 29 EventRootCode, 30 QuadClass, 31 GoldsteinScale, 32 NumMentions, 33 NumSources, 34 NumArticles, 35 AvgTone, 36 Actor1Geo_Type, 37 Actor1Geo_FullName, 38 Actor1Geo_CountryCode, 39 Actor1Geo_ADM1Code, 40 Actor1Geo_ADM2Code, 41 Actor1Geo_Lat, 42 Actor1Geo_Long, 43 Actor1Geo_FeatureID, 44 Actor2Geo_Type, 45 Actor2Geo_FullName, 46 Actor2Geo_CountryCode, 47 Actor2Geo_ADM1Code, 48 Actor2Geo_ADM2Code, 49 Actor2Geo_Lat, 50 Actor2Geo_Long, 51 Actor2Geo_FeatureID, 52 ActionGeo_Type, 53 ActionGeo_FullName, 54 ActionGeo_CountryCode, 55 ActionGeo_ADM1Code, 56 ActionGeo_ADM2Code, 57 ActionGeo_Lat, 58 ActionGeo_Long, 59 ActionGeo_FeatureID, 60 DATEADDED, 61 SOURCEURL. GDELT 2.0 added the three ADM2Code fields relative to GDELT 1.0's 57/58-column layout, which brings the 2.0 total to 61.
- DATEADDED is documented as the date/time the event row was added to GDELT, format YYYYMMDDHHMMSS in UTC, and is the field used to resolve 15-minute granularity for events; one worked example given alongside this definition was '20160101071500'. [uncertain: I could not open the primary codebook PDF directly (automated text extraction of the official GDELT-Event_Codebook-V2.0.pdf failed both times I fetched it), so this exact format string is sourced from a web-search synthesis rather than a page I read in full myself; the field's existence, position (60th of 61), and general purpose are independently corroborated by a page I did open directly (chengjun.github.io), which states only 'stores the date the event was added to the GDELT database', INTEGER, nullable, without spelling out the format string.]
- The MD5 and size values in lastupdate.txt describe the zip archive exactly as served at that URL (not the decompressed CSV inside it), so verification must hash/measure the raw downloaded bytes before unzipping.
- GDELT export file names embed a 14-digit UTC timestamp immediately before the '.export.CSV.zip' suffix, and GDELT publishes one such file per 15-minute interval; this timestamp is a property of the published batch, not of any individual collector's observation time.

**Recommendations**
- Hardcode the 61 column names above, in that exact order, for headerless tab-delimited parsing of the GDELT export; do not attempt to read or require a header row.
- Parse lastupdate.txt as exactly 3 whitespace-delimited '<size> <md5> <url>' lines; select only the line whose URL ends in '.export.CSV.zip' and ignore the mentions/gkg lines entirely, satisfying criterion 8.
- Rewrite any 'http://' manifest/file URL to 'https://' before issuing the request (criterion 5) — the manifest itself appears to still use http:// in its own content even though GDELT serves https.
- Verify both byte size and MD5 of the downloaded zip against the lastupdate.txt line before trusting or unzipping it; on any mismatch, reject the file, store no items, record a failed fetch attempt, and ensure events-collect exits non-zero (criterion 6).
- Extract the 14-digit file-name timestamp (or equivalently DATEADDED, floored to the minute) purely as an interval identifier for a GDELT-specific catalog/fetch-attempt log used by events-status gap detection; walk the known 15-minute grid between the earliest and latest successfully-verified interval and report any ungapped grid point with no successful verified fetch as a gap (criterion 16).
- Never use the file-name timestamp or DATEADDED to populate first_seen_at on item rows — first_seen_at must always be the collector's own injected/local clock value at ingestion time, independent of which GDELT interval the row belongs to (criterion 9).
- Do not assume DATEADDED's seconds component is always literally zero; treat the full 14-digit value as an opaque per-batch marker and only compare/floor to minute-level granularity for gap and dedup logic, to avoid silently mis-detecting intervals if GDELT's internal processing ever introduces non-zero seconds.

*As of: GDELT 2.0 codebook field layout dated 2015-02-19 (format has been stable since GDELT 2.0's 2015 launch per the GDELT project blog); live lastupdate.txt manifest format and example timestamp confirmed by direct fetch on 2026-11-29. The core schema/manifest facts rely on a 2015 codebook because GDELT 2.0's column layout has not changed since; this is noted as older-than-3-years per the research guidance.*

**Sources**
- [lastupdate.txt (live GDELT 2.0 manifest)](https://data.gdeltproject.org/gdeltv2/lastupdate.txt) (official-docs) -- "33647 49288745cef9aeb4ba8038f695eadedd http://data.gdeltproject.org/gdeltv2/20261128233000.export.CSV.zip"
- [The GDELT Project — Data: Querying, Analyzing and Downloading](https://gdeltproject.org/data.html) (official-docs) -- "GDELT 2.0 adds a wealth of new features to the event database... the data updates every 15 minutes."
- [GDELT 2.0: Our Global World in Realtime](https://blog.gdeltproject.org/gdelt-2-0-our-global-world-in-realtime/) (article) -- "the GDELT Event and Global Knowledge Graph now update every 15 minutes"
- [gdeltPyR base.py (GDELT 2.0 column name array)](https://github.com/linwoodc3/gdeltPyR/blob/master/gdelt/base.py) (repo) -- "GLOBALEVENTID, SQLDATE, MonthYear, ... Actor1Geo_ADM2Code ... DATEADDED, SOURCEURL"
- [Header for GDELT 2.0 and Phoenix](https://zacharyst.com/2017/04/07/header-for-gdelt-2-0-and-phoenix/) (article) -- "GlobalEventID, Day, MonthYear, Year, FractionDate, ... ActionGeo_ADM2Code, ActionGeo_Lat, ActionGeo_Long, ActionGeo_FeatureID, Dateadded, Sourceurl"
- [GDELT Dataset: Events, Mentions, and Global Knowledge Graph](https://chengjun.github.io/mybook/03-gdelt.html) (article) -- "This field stores the date the event was added to the GDELT database"


### Safe RSS/Atom parsing without new dependencies
*Can stdlib xml.etree / xml.parsers.expat in Python 3.11-3.14 be set up to refuse DTDs and external or internal entity expansion (billion laughs, XXE), or is defusedxml needed, and how is either typed under mypy --strict?*

Stdlib xml.parsers.expat / xml.sax can be hardened against DTDs and entity expansion without new dependencies: Python's docs confirm Expat itself never accesses local files or the network by default (blocking classic XXE resolution), and you can deterministically reject any DOCTYPE or entity declaration by assigning StartDoctypeDeclHandler and EntityDeclHandler callbacks on an expat parser (or via xml.sax with a custom handler) that raise immediately -- this is the same mechanism defusedxml itself wraps around stdlib. defusedxml is not strictly required, but it remains the OWASP-recommended drop-in, its forbid_entities=True and forbid_external=True defaults already block billion-laughs and XXE, and the CPython project has been actively backporting a non-vulnerable Expat (>=2.7.2) into 3.9-3.14 branches since autumn 2025, giving some built-in protection even without any extra code. For mypy --strict, pyexpat's handler attributes are typed in typeshed (bundled with mypy, no extra install) as Callable[...] | None, so a stdlib-only rejecting-handler approach type-checks cleanly out of the box; defusedxml itself ships no inline types, so using it under --strict requires the separately maintained types-defusedxml stub package.

**Key findings**
- docs.python.org/3/library/xml.html states: 'By default, Expat itself does not access local files or create network connections,' and 'Expat versions lower than 2.7.2 may be vulnerable to the "billion laughs", "quadratic blowup" and "large tokens" vulnerabilities... Check pyexpat.EXPAT_VERSION.' [uncertain: exact bundled Expat version in the specific newest public 3.11.x/3.12.x/3.13.x point release as of 2026-11-29 was not confirmed from a page I opened myself -- only inferred from a CPython issue thread about backport PRs]
- github.com/python/cpython/issues/139312 ('Please upgrade bundled Expat to 2.7.3') shows PRs merged across CPython main plus the 3.9, 3.10, 3.11, 3.12, 3.13 and 3.14 branches, with commit activity starting 2025-09-27 and backports completing by 2025-10-07, i.e. within the research window
- docs.python.org/3/library/pyexpat.html documents StartDoctypeDeclHandler (fires on any '<!DOCTYPE ...'), EntityDeclHandler (fires on every entity declaration, general or parameter), and ExternalEntityRefHandler (if unset, external entities are reported to DefaultHandler but are NOT auto-parsed) -- raising inside the first two handlers rejects DOCTYPE/entity declarations outright, independent of installed Expat version
- typeshed's stdlib/pyexpat/__init__.pyi (bundled with mypy, no extra install) types these as `StartDoctypeDeclHandler: Callable[[str, str | None, str | None, bool], Any] | None`, `EntityDeclHandler: Callable[[str, bool, str | None, str | None, str, str | None, str | None], Any] | None`, `ExternalEntityRefHandler: Callable[[str, str | None, str | None, str | None], int] | None`, and `ParserCreate(...) -> XMLParserType`, so assigning correctly-typed rejecting callables type-checks under --strict with zero extra dependencies
- pypi.org/project/defusedxml/ documents three keyword args on its parse/fromstring wrappers: forbid_dtd=False (raises DTDForbidden if True and a DOCTYPE is found), forbid_entities=True by default (raises EntitiesForbidden on any entity declaration, which blocks billion laughs by default), forbid_external=True by default (raises ExternalReferenceForbidden, blocking XXE by default)
- PyPI release history for defusedxml shows the latest *stable* release is 0.7.1 (2021-03-08); 0.8.0 only exists as rc1/rc2 (dated 2023-09-28/29) and has not been promoted to a final release on PyPI as of this research
- github.com/tiran/defusedxml's own changelog for the 0.8.0 pre-releases states 'Test on 3.10, 3.11, and 3.12' and separately 'Test on 3.13-dev and PyPy 3.9'; it also flags that the defusedxml.lxml submodule has been 'unmaintained and deprecated since 2019' [uncertain: whether the package has been exercised in CI against a released Python 3.14 was not confirmed from any page I opened]
- pypi.org/project/types-defusedxml/ shows a typeshed-maintained stub package, latest listed version 0.7.0.20260504, stating it provides 'accurate annotations for defusedxml==0.7.*' and was tested with mypy 1.20.0 -- this is what makes `from defusedxml.ElementTree import parse` type-check under mypy --strict, since defusedxml ships no inline py.typed marker of its own
- cheatsheetseries.owasp.org's XML External Entity Prevention Cheat Sheet states for Python: 'For untrusted XML, use the defusedxml parsing interfaces in place of the corresponding standard-library parsing functions,' recommending forbid_dtd=True where DTDs aren't needed; it does not present any stdlib-only configuration as sufficient on its own for untrusted input

**Recommendations**
- Implement the billion-laughs/XXE defense directly on stdlib xml.parsers.expat (or xml.sax with the same callback pattern): create the parser, assign StartDoctypeDeclHandler and EntityDeclHandler functions that raise a domain-specific exception the moment any DOCTYPE or entity declaration is seen, and leave ExternalEntityRefHandler unset (stdlib's default already refuses to auto-resolve it). This satisfies 'no new dependencies', is deterministic regardless of which Expat micro-version CI happens to bundle, and typechecks cleanly under mypy --strict using typeshed's bundled pyexpat stubs with no extra stub package.
- Do not rely on the bundled-Expat version alone as the security boundary, even though recent (post-2025-09) CPython branches backport a non-vulnerable Expat -- pin the explicit raising handlers regardless, since the fixture-based tests (acceptance criterion 18) must pass deterministically in any CI image, not just ones with the newest point release.
- If the team later decides a dependency is acceptable, defusedxml is the fallback choice (OWASP-recommended, forbid_entities/forbid_external default to True), but note its last *stable* PyPI release is from 2021 and 0.8.0 is still only a release candidate; using it under mypy --strict additionally requires adding the types-defusedxml stub package as a type-checking-only dependency.
- Feed parsing should build the minimal feed-item data (title, link, guid, pubDate, content) off StartElementHandler/CharacterDataHandler/EndElementHandler (or xml.sax ContentHandler) rather than xml.etree.ElementTree.XMLParser, since ElementTree's constructor doesn't expose the raw expat handler-assignment API through documented public attributes, making the explicit-rejection pattern awkward to attach without touching private internals.

*As of: 2026-11-29; defusedxml facts as of PyPI state and github.com/tiran/defusedxml content at time of fetch (latest stable 0.7.1, 2021-03-08; 0.8.0rc2, 2023-09-29); CPython Expat backport activity as of github.com/python/cpython issue #139312 (merges 2025-09-27 to 2025-10-07); types-defusedxml 0.7.0.20260504 tested with mypy 1.20.0*

**Sources**
- [xml — XML Processing Modules — XML security](https://docs.python.org/3/library/xml.html) (official-docs) -- "By default, Expat itself does not access local files or create network connections. Expat versions lower than 2.7.2 may be vulnerable to the "billion laughs", "quadratic blowup" and "large tokens" vulnerabilities... Check pyexpat.EXPAT_VERSION."
- [xml.parsers.expat — Fast XML parsing using Expat](https://docs.python.org/3/library/pyexpat.html) (official-docs) -- "If this handler is not provided, external entities are reported by the DefaultHandler callback, if provided."
- [Please upgrade bundled Expat to 2.7.3 (e.g. for two key bugfixes) · Issue #139312 · python/cpython](https://github.com/python/cpython/issues/139312) (repo) -- "please upgrade bundled Expat to 2.7.3 (e.g. for two key bugfixes)"
- [defusedxml · PyPI](https://pypi.org/project/defusedxml/) (official-docs) -- "forbid_entities (default: True): Prevents entity declarations, raising EntitiesForbidden when found; forbid_external (default: True): Blocks access to remote/local resources, raising ExternalReferenceForbidden"
- [defusedxml release history · PyPI](https://pypi.org/project/defusedxml/#history) (official-docs) -- "0.8.0rc2 | September 29, 2023 ... 0.7.1 | March 8, 2021"
- [tiran/defusedxml](https://github.com/tiran/defusedxml) (repo) -- "Test on 3.10, 3.11, and 3.12 ... Pending removal: The defusedxml.lxml module has been unmaintained and deprecated since 2019."
- [types-defusedxml · PyPI](https://pypi.org/project/types-defusedxml/) (official-docs) -- "aims to provide accurate annotations for defusedxml==0.7.* ... tested with mypy 1.20.0"
- [XML External Entity Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/XML_External_Entity_Prevention_Cheat_Sheet.html) (official-docs) -- "For untrusted XML, use the defusedxml parsing interfaces in place of the corresponding standard-library parsing functions."
- [typeshed stdlib/pyexpat/__init__.pyi](https://raw.githubusercontent.com/python/typeshed/main/stdlib/pyexpat/__init__.pyi) (repo) -- "StartDoctypeDeclHandler: Callable[[str, str | None, str | None, bool], Any] | None"


### Stable item identifiers for RSS 2.0 and Atom feeds
*Which fields (guid, link, id, title plus pubDate) identify an item stably across fetches for the Fed, SEC, ECB and EIA feeds, and how should items without a guid be keyed while raw content is kept exactly as delivered?*

Across the four feeds actually used, only SEC and ECB/Fed reliably ship a <guid>; EIA is inconsistent (press_rss.xml has guid isPermaLink="true" with a relative path, todayinenergy.xml has no guid at all). The stable-identity rule should be: use <guid> verbatim as an opaque, case-sensitive string if present (never dereference it, even when isPermaLink is true or absent/default-true, and never treat isPermaLink="false" values like SEC's UUIDs as URLs); if no guid, fall back to the item's <link> (resolved to an absolute URL since EIA sometimes emits relative paths); if link is also absent or non-unique, fall back to a hash of normalized title + pubDate. Whatever key is chosen is used only as an internal DB/dedup key — it must never be written back into or substitute for the raw stored content, matching the same 'store exactly as delivered' rule that applies to timestamps.

**Key findings**
- RSS 2.0 spec (rssboard.org, current version): guid is optional, has 'no rules for syntax... aggregators must view them as a string', and isPermaLink defaults to true; if isPermaLink is false 'the guid may not be assumed to be a url, or a url to anything in particular'.
- RFC 4287 (Atom): atom:id is MANDATORY on every entry/feed, MUST be an IRI, MUST NOT change across relocation/republication, and processors MUST compare it character-by-character, case-sensitively.
- Fed press feed (federalreserve.gov/feeds/press_all.xml, fetched 2026-11-29): every item has <guid> (CDATA-wrapped, no isPermaLink attr ⇒ default true) equal to <link>, plus <pubDate> in RFC822 format.
- SEC press feed (sec.gov/news/pressreleases.rss, fetched 2026-11-29): every item has <guid isPermaLink="false">UUID</guid> — an opaque UUID string, NOT a URL — distinct from <link>.
- ECB press/interview feed (ecb.europa.eu/rss/press.html, fetched 2026-11-29): <guid> present with no isPermaLink attribute (defaults true) and equals <link>.
- EIA press-release feed (eia.gov/rss/press_rss.xml, fetched 2026-11-29): <guid isPermaLink="true">/pressroom/releases/pressNNN.php</guid> — a RELATIVE path, equal to the relative <link>.
- EIA Today-in-Energy feed (eia.gov/rss/todayinenergy.xml, fetched 2026-11-29): items have title/link/pubDate/description but NO <guid> element at all — confirms guid cannot be assumed present even within one publisher.
- Practical aggregator convention (nullprogram.com, Chris Wellons' Elfeed post, fetched; theorangeone.net GUID post, fetched): when guid is missing, readers fall back to <link> as the primary secondary key, and only fall back further to title/content-based comparison when link is also missing or non-unique; changing or retroactively adding a guid causes permanent duplicate re-ingestion downstream, so once chosen a key must stay stable.

**Recommendations**
- Per source, prefer in order: Atom atom:id (if the feed is ever Atom) > RSS guid (any isPermaLink value) > absolute-resolved link > SHA-256(normalized title + normalized pubDate). Never skip a tier just because a lower tier looks 'nicer'.
- Treat guid/atom:id as an opaque, case-sensitive string — do not trim, lowercase, or otherwise normalize it beyond stripping XML-artifact whitespace from CDATA (observed on the Fed feed); do not resolve or fetch isPermaLink="false" guids (SEC) as URLs.
- Resolve EIA's relative guid/link paths against the feed's base URL before using them as a key, and detect per-item (not per-feed) whether guid is present — EIA's own two feeds disagree, so this cannot be hardcoded per source id.
- Scope the identity key by source id (store as (source_id, item_key)) since an opaque UUID or relative path from one source could coincidentally collide with another's.
- Never write the derived key back into the stored raw payload, and never fabricate a pubDate/guid when one is absent — store missing fields as null exactly as delivered, consistent with the project's broader 'store exactly as arrived' rule.
- Because a hash-based fallback key changes if title text is corrected, prefer treating link-based fallback as the default secondary key (matches Elfeed/Old-Reader behavior) and reserve the title+pubDate hash for the rare case where link itself is absent or shared across items (e.g. a feed that links every item to a section homepage).

*As of: Feeds fetched and read directly on 2026-11-29 (observed items dated 2026-11-25 to 2026-11-28); RSS 2.0 spec is the rssboard.org 'current' revision; RFC 4287 is the unrevised 2005 Atom standard, still current.*

**Sources**
- [RSS 2.0 Specification (Current)](https://www.rssboard.org/rss-specification) (official-docs) -- "guid stands for globally unique identifier. It's a string that uniquely identifies the item... There are no rules for the syntax of a guid."
- [RFC 4287: The Atom Syndication Format](https://www.rfc-editor.org/rfc/rfc4287.txt) (official-docs) -- "When an Atom Document is relocated, migrated, syndicated, republished, exported, or imported, the content of its atom:id element MUST NOT change."
- [FRB: Press Release - All Releases RSS feed](https://www.federalreserve.gov/feeds/press_all.xml) (official-docs) -- "<guid><![CDATA[https://www.federalreserve.gov/newsevents/pressreleases/bcreg20261125b.htm]]></guid>"
- [SEC Press Releases RSS feed](https://www.sec.gov/news/pressreleases.rss) (official-docs) -- "<guid isPermaLink="false">44e5413d-75cf-45be-9c2b-c1ca6c06f4dd</guid>"
- [ECB RSS news feed (press/interviews)](https://www.ecb.europa.eu/rss/press.html) (official-docs) -- "<guid>https://www.ecb.europa.eu//press/inter/date/2026/html/ecb.in261128~10e11f78f1.en.html</guid>"
- [EIA Press Releases RSS feed](https://www.eia.gov/rss/press_rss.xml) (official-docs) -- "<guid isPermaLink="true">/pressroom/releases/press594.php</guid>"
- [EIA Today in Energy RSS feed](https://www.eia.gov/rss/todayinenergy.xml) (official-docs) -- "No guid elements present in any items... each item contains title, link, pubDate, and description, but notably omits the optional guid identifier."
- [GUIDs - How I messed up my RSS feed](https://theorangeone.net/posts/rss-guids) (article) -- "the RSS specification leaves it down to the source to ensure it's a unique value... there's nothing I can do to clean up people's feeds - they're stuck like that."
- [Atom vs. RSS (nullprogram.com)](https://nullprogram.com/blog/2013/09/23/) (article) -- "Without a guid tag it's up to the client to guess what items have been seen already... I use a tuple of the feed URL and whatever identifier can be found."


### httpx streaming with byte caps, User-Agent and Date headers
*How do you stream an httpx response with a hard byte cap, capture status, byte count and the Date header on both success and failure, disable redirects to other hosts, and mock it offline with httpx.MockTransport?*

httpx's `stream()` / `Client.stream()` context manager lets you read a response as chunks via `response.iter_bytes()` (or `iter_raw()` for pre-decoding bytes) without loading the whole body, so you can accumulate a byte counter and abort (raise and let the `with` block close the connection) the moment it exceeds a configured cap. Status code, header access (`response.headers`, a case-insensitive multidict, e.g. `response.headers.get('date')`), and the response object itself are all available as soon as the response line/headers arrive, before the body is streamed, so these can be captured even if the byte cap is hit mid-stream. httpx never follows redirects unless `follow_redirects=True` is explicitly passed (default is `False` for both `Client` and the top-level `httpx.stream`/`httpx.get` functions), so the simplest way to 'disable redirects to other hosts' is to simply never enable `follow_redirects` — httpx has no built-in same-host-only redirect policy, so partial redirect-following with a host allowlist would have to be hand-rolled by inspecting `Location` headers yourself rather than relying on httpx's follower. For offline testing, `httpx.MockTransport(handler)` takes a sync-or-async handler that receives the `httpx.Request` and must return an `httpx.Response` (or raise an httpx exception such as `httpx.ConnectError(message, request=request)` to simulate a network failure); it's injected via `httpx.Client(transport=...)` / `httpx.AsyncClient(transport=...)` and works for both the success and failure paths used in tests.

**Key findings**
- `httpx.stream(method, url, ...)` and `client.stream(...)` return a context manager; inside it you can call `for chunk in response.iter_bytes(): ...` to pull the body incrementally without buffering it all (python-httpx.org Quickstart, 'Streaming Responses').
- `iter_raw()` yields bytes before HTTP content-decoding (gzip/deflate/br/zstd) is applied, which is the relevant method if you need to cap *compressed/transport* bytes rather than decoded bytes (python-httpx.org Quickstart).
- Response metadata (`response.status_code`, `response.headers`) is populated as soon as the response headers are received and is readable while still inside the stream, before the body is consumed — the docs' own example checks `r.headers['Content-Length']` before deciding whether to call `r.read()` (python-httpx.org Quickstart).
- `response.headers` is a case-insensitive multidict, so `response.headers.get('date')` (or `.get('Date')`) retrieves the server `Date` header regardless of casing (python-httpx.org API Reference).
- `httpx.Client`/`httpx.AsyncClient` and the module-level `httpx.stream`/`httpx.get` all default to `follow_redirects=False`; redirects are only followed if you explicitly opt in, and there is no documented built-in option to restrict following to the same host — any host-scoping logic has to be implemented by the caller (python-httpx.org API Reference, 'Redirection and History').
- `response.history` lists any redirect `Response` objects that *were* followed, in order, when `follow_redirects=True` is used (python-httpx.org Quickstart).
- Event hooks are registered as `httpx.Client(event_hooks={'request': [fn], 'response': [fn]})`; the request hook receives the prepared `Request` before it's sent, and the response hook receives the `Response` after it's received but before it's returned to the caller. Response hooks run before the body is read, so reading `response.text`/`.json()` inside a response hook requires calling `response.read()` (or `.aread()` for async) first (python-httpx.org, 'Event Hooks').
- `httpx.MockTransport.__init__(self, handler)` stores a sync-or-async handler callable; `handle_request` calls it and validates the returned `httpx.Response`, and `handle_async_request` awaits the handler's result if it's a coroutine, so one handler function can serve both `Client` and `AsyncClient` tests (github.com/encode/httpx `_transports/mock.py`).
- To simulate a network/connection failure with `MockTransport`, the handler simply raises an httpx transport exception, e.g. `def handler(request): raise httpx.ConnectError("boom", request=request)`, which propagates out of the client call exactly as a real connection failure would (confirmed via a GitHub issue reproducing this pattern against httpx/supabase-py).
- httpx's default `User-Agent` header is built from the constant `USER_AGENT = f"python-httpx/{__version__}"` defined in `httpx/_client.py`, and is included automatically on every client/request unless overridden by the caller's own `headers=` (github.com/encode/httpx `httpx/_client.py`).

**Recommendations**
- Implement the byte cap as a running counter over `response.iter_raw()` (cap on wire/compressed bytes, matching the zip/MD5 verification requirement for GDELT) inside the `with client.stream(...) as response:` block; once the counter exceeds the configured limit, break out and treat it as a failed fetch attempt rather than letting httpx buffer an unbounded body.
- Capture `response.status_code` and `response.headers.get('date')` immediately after the stream context opens (headers are available before the body is read), and persist them on both the success path and the exception path (wrap the streaming loop in try/except so a mid-stream abort or network error still records status/Date-if-present as a failed fetch attempt).
- Do not pass `follow_redirects=True` anywhere in the events-collect HTTP layer; leaving httpx's `False` default in place is sufficient and simplest to satisfy 'no redirects to other hosts' — do not attempt to hand-roll a same-host redirect allowlist unless a source is later found to require redirects, since httpx has no native support for that and it would add unverified complexity.
- Set the custom User-Agent (per-source, no personal name/email per acceptance criterion 21) via `headers={'User-Agent': ...}` on the `Client`/`AsyncClient` construction or per-request, which overrides httpx's default `python-httpx/<version>` string; make it configurable via config/CLI as required.
- For offline tests, build one `httpx.MockTransport(handler)` per test scenario: a handler returning `httpx.Response(status_code, headers={...}, content=...)` for success/HTTP-error cases, and a handler that raises `httpx.ConnectError(...)`/`httpx.ReadTimeout(...)` for network-failure cases; inject via `httpx.Client(transport=transport)` so no real socket is opened, satisfying the 'no real network I/O' constraint.
- If the fetch layer needs to assert on outgoing request details (e.g. HTTPS-only GDELT URLs, SEC User-Agent, 5-second GDELT spacing), use `event_hooks={'request': [capture_fn]}` on the client to record each outgoing `Request` object for inspection in tests, remembering that response hooks see the response before the body is read.

*As of: python-httpx.org docs and github.com/encode/httpx source as of the httpx 0.28.1 era (pinned version in this build); fetched 2026-11-29.*

**Sources**
- [HTTPX Quickstart — Streaming Responses / Redirection and History](https://www.python-httpx.org/quickstart/) (official-docs) -- "By default, HTTPX will not follow redirects for all HTTP methods, although this can be explicitly enabled."
- [HTTPX Advanced — Transports (MockTransport)](https://www.python-httpx.org/advanced/transports/) (official-docs) -- "The httpx.MockTransport class accepts a handler function, which can be used to map requests onto pre-determined responses"
- [HTTPX API Reference](https://www.python-httpx.org/api/) (official-docs) -- "follow_redirects=False ... .headers — Headers — Returns a case-insensitive multi-dict of HTTP response headers."
- [HTTPX Advanced — Event Hooks](https://www.python-httpx.org/advanced/event-hooks/) (official-docs) -- "Response event hooks are called before determining if the response body should be read or not. If you need access to the response body inside an event hook, you'll need to call response.read()."
- [httpx/_client.py (encode/httpx, master)](https://github.com/encode/httpx/blob/master/httpx/_client.py) (repo) -- "USER_AGENT = f"python-httpx/{__version__}""
- [httpx/_transports/mock.py (encode/httpx, master)](https://github.com/encode/httpx/blob/master/httpx/_transports/mock.py) (repo) -- "def __init__(self, handler: SyncHandler | AsyncHandler) -> None: self.handler = handler"
- [Auth network errors escape as raw httpx exceptions and sign the user out · Issue #1806 · supabase/supabase-py](https://github.com/supabase/supabase-py/issues/1806) (repo) -- "def handler(request): raise httpx.ConnectError('boom', request=request)"


### Safe ZIP decompression limits in Python
*How do you cap decompressed size and entry count when reading a single-member zip with zipfile, without trusting the declared file_size, and reject member names that would escape a directory?*

Python's zipfile should never be trusted on the declared ZipInfo.file_size/compress_size for a single-member zip: these are attacker-controlled central-directory fields, and CPython itself had an actively-patched 2026 vulnerability where a forged compress_size could drive multi-GB allocation attempts. The safe pattern is to open the member with ZipFile.open(name) and read it in bounded chunks (not extractall/read() with no cap), summing bytes and aborting the moment a configured hard limit (e.g. for GDELT's ~ (10-50MB CSV) is exceeded, rather than trusting the header's claimed size up front. Entry count must also be capped independently of file_size (for a GDELT export.CSV.zip you expect exactly one member and should reject anything else before reading), and member names must be validated with an explicit allow-list / path-containment check rather than relying solely on extract()'s built-in '..'-stripping, since extractall() provides weaker guarantees and official docs still warn against extracting untrusted archives without inspection.

**Key findings**
- Official docs (docs.python.org/3/library/zipfile.html, current as of the fetch) state ZipInfo.file_size is 'size of the uncompressed file' taken from archive metadata with no validation, and the 'Resources limitations' note explicitly warns zip bombs can cause disk/volume exhaustion via this library.
- Official docs confirm extract()/extractall() strip absolute path markers (leading slashes, drive/UNC prefixes) and remove '..' components (e.g. '../../foo../../ba..r' -> 'foo../ba..r'), but still carry an explicit warning: 'Never extract archives from untrusted sources without prior inspection' because files can still land outside the target path.
- OpenSSF Secure Coding Guide for Python (pyscg-0012, best.openssf.org) recommends: do not call extractall(); do not trust ZipInfo.file_size; cap decompressed size by reading MAXSIZE+1 bytes from the open file-like object and rejecting if len(read_data) > MAXSIZE; cap entry count via len(archive.infolist()) against a MAXAMT threshold; and canonicalize each target path with Path.resolve() and verify it still starts with the resolved base directory before writing anywhere.
- CPython issue python/cpython#151307 (opened/discussed 2026) documents a real vulnerability: ZipExtFile._read2() passed an attacker-controlled compress_size (e.g. 0xFFFFFFFE) straight into self._fileobj.read(n), causing ~1-2GiB allocation attempts on Python 3.14/3.15 from a 160-byte crafted zip; duplicate central-directory entries with header_offset=0 could bypass overlap-detection warnings.
- CPython PR python/cpython#156003 (merged 2026-08-24) fixed a related gap: ZipExtFile._read1() already bounded DEFLATE output via zlib's max_length, but bzip2/LZMA/Zstandard members previously called decompress() with no bound, so a caller doing the textbook-safe `zf.open(name).read(8192)` chunked-read pattern was still unprotected for those codecs. The fix was backported to 3.10, 3.11, 3.12, 3.13, 3.14, 3.15, after which chunked reads via zf.open(name).read(n) are bounded across all supported compression methods.
- Because the chunked-read protection for non-DEFLATE codecs was only backported in August 2026, and GDELT export files are standard DEFLATE-compressed zips, chunked reads of a GDELT member were already bounded on DEFLATE before that fix, but the build should not assume the same safety for any other compression method without being on a patched interpreter.
- Multiple secondary sources (OpenSSF guide, general security writeups) converge on layered limits: a per-file/per-member uncompressed-size cap, a cumulative-size cap across all members, and an entry-count cap, checked before and during reads, not just once against metadata.

**Recommendations**
- Never call extractall() or extract() for the GDELT zip; open the single expected member via `with ZipFile(buf) as zf: with zf.open(name) as f:` and read in a loop with a fixed chunk size (e.g. 64KiB), summing bytes read and raising immediately once the running total exceeds a configured MAX_DECOMPRESSED_BYTES, discarding partial output.
- Before opening any member, check `len(zf.infolist())` and reject (fail the fetch attempt) if it is not exactly 1 entry for a GDELT export.CSV.zip, independent of what any single file_size claims.
- Treat ZipInfo.file_size and ZipInfo.compress_size as hints only (useful for an early sanity-reject if absurdly large), never as the basis for buffer allocation or as proof the content is small enough to read in one `.read()` call with no bound.
- Explicitly validate the single member's `filename` yourself (reject if it starts with '/', contains a drive letter, or '..' appears as a path segment after normalization) rather than depending on extract()'s built-in sanitization, since the build never needs to write to an arbitrary extraction path at all — it should decompress member bytes into memory/a controlled cache path keyed by a sanitized remote identifier, matching the existing path-traversal requirement for cache paths.
- Keep the Python/runtime patched to at least the versions carrying cpython PR #156003 (backported through 3.10-3.15 as of 2026-08-24) so chunked reads are bounded even if a future GDELT mirror or malformed file uses a non-DEFLATE codec; do not rely on chunked reads alone being safe on an unpatched older point release for non-DEFLATE zips.
- Combine the zip-specific decompression cap with the outer HTTP response byte-limit already required for fetches (acceptance criterion 19), so the raw compressed download itself is also capped before it is ever handed to zipfile.

*As of: Python 3.15 documentation (current at fetch, 2026-11-29); cpython PR #156003 merged 2026-08-24; cpython issue #151307 discussion dated 2026*

**Sources**
- [zipfile — Work with ZIP archives — Python documentation](https://docs.python.org/3/library/zipfile.html) (official-docs) -- "Never extract archives from untrusted sources without prior inspection. It is possible that files are created outside of path, for example, members that have absolute filenames or filenames with ".." components."
- [pyscg-0012: Extract Archives Safely — OpenSSF Secure Coding Guide for Python](https://best.openssf.org/Secure-Coding-Guide-for-Python/04_neutralization/pyscg-0012/) (official-docs) -- "read_data = filehandle.read(MAXSIZE + 1)
if len(read_data) > MAXSIZE:
    raise ZipExtractException(...)"
- [Memory Exhaustion in zipfile via Forged compress_size · Issue #151307 · python/cpython](https://github.com/python/cpython/issues/151307) (repo) -- "ZipExtFile._read2() passes a user-controlled compress_size from the central directory to self._fileobj.read(n) ... A 160-byte crafted ZIP claiming compress_size=0xFFFFFFFE triggering a ~1 GiB or ~2 GiB allocation attempt."
- [gh-156002: Bound zipfile decompression for bzip2/LZMA/Zstandard · Pull Request #156003 · python/cpython](https://github.com/python/cpython/pull/156003) (repo) -- "A consumer that deliberately reads in small chunks to limit memory (for example zf.open(name).read(8192)) was silently unprotected for non-DEFLATE members ... _read1() now passes a per-call bound to the non-DEFLATE decompress()."


### DuckDB append-only revision schema
*What DuckDB schema, constraints and insert patterns (e.g. INSERT ... ON CONFLICT DO NOTHING, sequences, BLOB vs VARCHAR for raw content) best support append-only revisions, deduplication by (source, item id, content hash), and size-on-disk reporting?*

DuckDB's append-only, dedup-by-content pattern should use a single revisions table with a composite UNIQUE constraint on plain columns (source, item_id, content_hash), inserted via `INSERT ... ON CONFLICT (source, item_id, content_hash) DO NOTHING`, which DuckDB documents as equivalent to `INSERT OR IGNORE` and which never touches the pre-existing row, satisfying byte-identical first-row preservation. A surrogate row id should come from `CREATE SEQUENCE` + `DEFAULT nextval(...)`, since DuckDB has no native autoincrement. Raw content should be stored as BLOB (not VARCHAR, which DuckDB requires to be valid UTF-8 and would risk mangling binary GDELT zips or non-UTF-8 XML), with content_hash computed in the application layer (or via DuckDB's built-in `sha256()`, which returns VARCHAR hex) over the raw bytes. A separate append-only fetch_attempts table (no uniqueness constraint, every call always inserts) gives the required attempt log independent of item dedup. Size-on-disk reporting should use `PRAGMA database_size` / `pragma_database_size()`, whose column set (database_name, database_size, block_size, total_blocks, used_blocks, free_blocks, wal_size, memory_usage, memory_limit) is confirmed stable from DuckDB 1.3 through the current 2.0 docs, so it applies to the pinned 1.5.5.

**Key findings**
- DuckDB INSERT supports `ON CONFLICT (cols) DO NOTHING` and `ON CONFLICT (cols) DO UPDATE SET col = EXCLUDED.col [WHERE ...]`; conflict target must be columns covered by an existing UNIQUE or PRIMARY KEY constraint, and if omitted defaults to the PRIMARY KEY. `INSERT OR IGNORE` is documented shorthand for `ON CONFLICT DO NOTHING`; `INSERT OR REPLACE` for a full-column `DO UPDATE`. Confirmed identical wording in the 1.3 docs and the current 2.0 docs (duckdb.org/docs/1.3/sql/statements/insert, duckdb.org/docs/2.0/sql/statements/insert.html).
- DuckDB has no AUTO_INCREMENT/IDENTITY keyword; the standard pattern is `CREATE SEQUENCE id_sequence START 1;` then `id INTEGER PRIMARY KEY DEFAULT nextval('id_sequence')` on the table (duckdb.org/docs/2.0/sql/statements/create_sequence.html, consistent with the motherduck glossary summary).
- A real, currently-open DuckDB bug (GitHub issue #27553, reproduced on v1.5.6 and v2.0.0-alpha as of 2026-10-20) causes `ON CONFLICT DO NOTHING` / `INSERT OR IGNORE` to incorrectly raise a 'Duplicate key' error when the uniqueness constraint is a UNIQUE INDEX ON AN EXPRESSION (e.g. `upper(u)`). A related bug on plain multi-column UNIQUE constraints (issue #19211, regressed in 1.4.0) was already fixed by PR #19409 well before 1.5.5. This means a plain table-level `UNIQUE(source, item_id, content_hash)` constraint (not an expression index) is the safe choice for the pinned 1.5.5.
- `PRAGMA database_size` / `pragma_database_size()` returns `database_name VARCHAR, database_size VARCHAR (total block count * block_size), block_size BIGINT, total_blocks BIGINT, used_blocks BIGINT, free_blocks BIGINT, wal_size VARCHAR, memory_usage VARCHAR, memory_limit VARCHAR`. Verified identical in both duckdb.org/docs/1.3/configuration/pragmas and duckdb.org/docs/2.0/configuration/pragmas.html, so this is safe to rely on for 1.5.5. `pragma_storage_info(table)` gives per-table row-group/segment/block_id detail for a more granular per-table size if ever needed, but the simple `database_size` PRAGMA is sufficient for an overall disk-use report.
- DuckDB BLOB can hold objects up to 4 GB; official guidance is to reserve BLOB for non-textual/binary content and to keep very large files out of the database (store path + file on disk instead) (duckdb.org/docs/2.0/sql/data_types/blob.html). Given the GDELT export is a binary zip and RSS/XML bytes may carry non-UTF-8 encodings, BLOB is the correct column type for 'stored exactly as it arrived' content rather than VARCHAR (which DuckDB enforces as valid UTF-8).
- DuckDB has a built-in `sha256(value)` scalar function returning a VARCHAR hex digest (duckdb.org/docs/2.0/sql/functions/utility); it is documented for string input with an example on a VARCHAR, so hashing should be computed over bytes in Python (hashlib.sha256) before insert for guaranteed byte-level fidelity rather than relying on in-SQL hashing of a BLOB whose exact type-coercion behavior isn't separately documented.
- DuckDB 2.0 (released 2026-10-21, LTS 'Cinnamon Teal') changed the on-disk file format one-way: files written by 2.0 cannot be reopened by 1.x, though 2.0 can still open 1.x files. Since the build pins duckdb 1.5.5, the environment must not have any tooling that opens the same data file with a newer duckdb Python/CLI version, or the file becomes unreadable by the pinned version going forward (thedataguygeorge.substack.com/p/duckdb-20-upgrade-on-purpose-before; duckdb.org/2026/10/21/announcing-duckdb-200).
- DuckDB's current docs site now defaults to version 2.0 and archived per-version pages (e.g. /docs/1.3/...) exist for back-versions; no 1.5.x-specific archived page was found, but all facts above were independently cross-checked against the 1.3 archive and the 2.0 current docs and found identical, which is strong (though not 1.5.5-exact) evidence of stability across that range.

**Recommendations**
- Define `CREATE SEQUENCE event_item_seq;` and an `event_items` table with `id BIGINT PRIMARY KEY DEFAULT nextval('event_item_seq')`, plus `source VARCHAR, item_id VARCHAR, content_hash VARCHAR, raw_content BLOB, publisher_timestamp VARCHAR (nullable, stored verbatim), first_seen_at TIMESTAMP, previous_success_at TIMESTAMP (nullable)`, and a table-level `UNIQUE(source, item_id, content_hash)` constraint (plain column list, not an expression index, to avoid the open DuckDB bug in issue #27553).
- Insert every parsed item with `INSERT INTO event_items (...) VALUES (...) ON CONFLICT (source, item_id, content_hash) DO NOTHING;` so re-running collect on unchanged content is a true no-op (row count unchanged, acceptance criterion 11) while a changed content_hash for the same (source, item_id) inserts a new revision row and never touches the earlier row's content/first_seen_at/hash (acceptance criterion 12).
- Compute content_hash in Python with hashlib.sha256 over the exact raw bytes before insert, not with DuckDB's SQL `sha256()`, to guarantee no implicit type coercion/encoding step touches the bytes being hashed and stored.
- Store raw_content as BLOB, never VARCHAR/TEXT, since DuckDB VARCHAR must be valid UTF-8 and GDELT payloads are binary zips while RSS/XML bytes may use non-UTF-8 encodings; this is the only way to satisfy 'saved exactly as it arrived' and byte-identical row checks.
- Keep a separate append-only `fetch_attempts` table with no uniqueness constraint (plain `INSERT`, always succeeds) recording source, started_at, status/error, and the server Date header when present; do not try to dedup or constrain this table, since every attempt — success or failure — must be logged per acceptance criterion 15.
- Implement size-on-disk reporting for `events-status` via `PRAGMA database_size;` (or `SELECT * FROM pragma_database_size();`) for the DuckDB file, and a plain filesystem walk (`os.path.getsize`/`Path.stat`) summed over the raw cache directory for the on-disk cache size, since PRAGMA only covers the DuckDB file itself.
- Write an offline test that explicitly asserts the UNIQUE-constraint ON CONFLICT DO NOTHING pattern behaves as expected against the actually-pinned duckdb==1.5.5 build (insert duplicate (source,item_id,content_hash) rows and assert row count does not grow), given the open upstream bug class around ON CONFLICT and uniqueness enforcement; do not assume behavior purely from docs without this regression test.
- Do not install or rely on the DuckDB `crypto`/Query-farm extension for hashing — it is a third-party extension, not part of the pinned core duckdb package, and adds an unnecessary dependency when Python's hashlib is already required at the HTTP layer anyway.
- Pin the duckdb Python package strictly to 1.5.5 everywhere (dev, CI, any tooling that might open the same .duckdb file) to avoid the one-way 2.0 file-format upgrade making the data file unreadable by the pinned version.

*As of: DuckDB 1.5.5 (pinned by the build; bugfix release announced 2026-07-22) and DuckDB 2.0.0 LTS 'Cinnamon Teal' (released 2026-10-21, used as the current docs baseline, on-disk-format-compatible for reading 1.x files but not vice versa)*

**Sources**
- [INSERT Statement — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/statements/insert.html) (official-docs) -- "The DO NOTHING clause causes the error(s) to be ignored, and the values are not inserted or updated."
- [INSERT Statement — DuckDB Docs (1.3 archive)](https://duckdb.org/docs/1.3/sql/statements/insert) (official-docs) -- "INSERT OR IGNORE ... a shorter syntax alternative to INSERT INTO ... ON CONFLICT DO NOTHING."
- [Pragmas — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/configuration/pragmas.html) (official-docs) -- "database_size returns information about the file and memory size of each database."
- [Pragmas — DuckDB Docs (1.3 archive)](https://duckdb.org/docs/1.3/configuration/pragmas) (official-docs) -- "database_size returns information about the file and memory size of each database. The column types of the returned results are given below."
- [CREATE SEQUENCE Statement — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/statements/create_sequence.html) (official-docs) -- "Sequences can be used as DEFAULT values in CREATE TABLE statements."
- [BLOB Data Type — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/data_types/blob.html) (official-docs) -- "BLOBs can hold objects up to 4 GB in size ... store the path to the file in the database system in a VARCHAR field."
- [Utility Functions — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/functions/utility) (official-docs) -- "Returns a VARCHAR with the SHA-256 hash of the string."
- [ON CONFLICT DO NOTHING / INSERT OR IGNORE raise Duplicate key for a UNIQUE index on an expression · Issue #27553](https://github.com/duckdb/duckdb/issues/27553) (repo) -- "DuckDB incorrectly raises a 'Duplicate key' constraint error when using ON CONFLICT DO NOTHING or INSERT OR IGNORE with tables containing unique indexes on expressions ... confirmed in v2.0.0-alpha49003, v1.5.6, v1.4.5 ... labeled as 'reproduced'."
- [INSERT OR IGNORE does not gracefully drop records violating UNIQUE constraints in version 1.4.0 · Issue #19211](https://github.com/duckdb/duckdb/issues/19211) (repo) -- "Fixed and Closed — Developer Mytherin fixed it in pull request #19409 ... making INSERT OR IGNORE correctly handle multiple constraints."
- [Announcing DuckDB 2.0.0 LTS 'Cinnamon Teal'](https://duckdb.org/2026/10/21/announcing-duckdb-200?amp=) (official-docs) -- "the on-disk format changed and it only goes one way: DuckDB 2.0 can open database files written by 1.x, but once 2.0 writes to a file, 1.x can't open it again."
- [Announcing DuckDB 1.5.5](https://duckdb.org/2026/07/22/announcing-duckdb-155) (official-docs) -- "DuckDB v1.5.5 Bugfix Release"


### Point-in-time data capture and availability windows
*How do point-in-time / as-first-reported datasets record first-seen times and collection gaps to avoid look-ahead bias, and how should the window between previous success and first seen be presented?*

Point-in-time datasets avoid look-ahead bias by recording two distinct timestamps per item/value and never conflating them: a knowledge/availability timestamp (when the collector could first observe the item) and the event or publisher timestamp (when the thing actually happened or was nominally dated). The accepted pattern — seen in both the Federal Reserve's ALFRED vintage system and point-in-time financial database designs — is to treat the knowledge timestamp as the later of (a) when the source made the item public and (b) when the collector's own pipeline actually ingested it, which is exactly why Mizan's design of first_seen_at plus previous_success_at is correct: an item can only be 'new' relative to the prior successful check, not relative to its claimed publish date. For presenting the window, the ALFRED model of an open-ended 'real-time period' (a start date that is known, and an end date left unresolved/null until a later event closes it) is the right analogue for an in-progress availability window, and gaps (missed collection intervals) should be surfaced explicitly as a distinct category rather than silently backfilled or deleted, since blanket gap deletion itself reintroduces bias.

**Key findings**
- ALFRED (Archival FRED) stores each observation with a 'real-time period start date' (first vintage for which a value was the latest revision) and 'real-time period end date' (last vintage for which it was latest); for data valid as of today the end date is unknown/undetermined and is rendered as '.' (text) or '#NA' (Excel) rather than a fabricated value — an open-ended window pattern.
- A point-in-time database design for insider-filing data (datapigtechnologies) defines the decision/knowledge timestamp as 'the later of acceptance and ingest' — a filing public at 8pm but not seen by the pipeline until the next 6am run was not actionable at 8pm, so the system timestamp must reflect actual observation, not the source's claimed disclosure time.
- That same design never mutates an original row on revision; corrected/changed content is ingested as a new event referencing the original, preserving the original row's content and timestamp byte-for-byte — directly analogous to AC12's revision-row requirement.
- Every point-in-time query interface requires an explicit as-of timestamp with no default, and returns only events whose decision timestamp is strictly less than the as-of value — the 'as-of join' pattern, which structurally prevents a reader from ever seeing something as available before its knowledge timestamp.
- A quant-research overview of look-ahead bias (halleytech) distinguishes multiple causes of missing data (delistings, pre-existence/IPO gaps, vendor/collection gaps) and states each needs different handling; indiscriminately deleting gaps reintroduces survivorship/look-ahead bias, implying gaps must be recorded and surfaced, not hidden.
- The classic real-time macro vintage concept (Philadelphia Fed real-time dataset, 2000) distinguishes the reference period a datapoint measures from the vintage date it became available — the foundational precedent for separating 'what the event is about' from 'when we could know it'; note this is an older (2000) source and its PDF text could not be fully extracted/verified beyond the search-snippet description, so treat with reduced confidence.

**Recommendations**
- Keep first_seen_at strictly as the collector's local ingest clock time (never derived from publisher/file-name/DATEADDED fields) and keep any publisher-asserted date as a separate, untouched field — this matches both ALFRED's vintage/reference-period split and the insider-DB knowledge/event split, and is required by AC9 and AC14.
- Define previous_success_at as the prior successful fetch time for that specific source, and treat it — not the publish date — as the boundary that determines whether an item is 'new'; this is the mechanism that prevents a laptop-off gap from making stale items look fresh (matches AC13).
- In events-status, present the availability/window concept the way ALFRED presents real-time periods: a known start (previous_success_at) and an end that is explicitly open/null for the most recent, still-live check, plus a clear statement that 'currently observed as live' depends on a threshold the operator chooses — do not synthesize a fake end timestamp (matches AC17).
- Surface collection gaps (missed 15-minute intervals) as a first-class, listed category in events-status rather than silently skipping them — follow the halleytech distinction between gap types so operators can tell 'the laptop was off' apart from 'the source had nothing new'.
- Never retroactively edit a row when new information arrives (e.g., a later-corrected publish date); append a new revision row and leave the original content/hash/first_seen_at byte-identical, per the insider-DB non-mutation pattern and AC12.
- Avoid introducing any default or implicit as-of/live threshold inside the storage layer itself — keep the 'is this live' decision as a presentation-layer parameter in events-status (consistent with the as-of-join principle of always requiring an explicit timestamp argument, never a hidden default).

*As of: ALFRED help documentation and datapigtechnologies/halleytech articles as accessed 2026-11-29; the ALFRED vintage mechanism itself is long-standing (no single version date) and the Philadelphia Fed real-time dataset paper is from 2000 (older source, included for foundational context only)*

**Sources**
- [ALFRED Help: Downloading Data (vintage dates and observations by real-time period)](https://alfred.stlouisfed.org/help/downloaddata) (official-docs) -- "Real-time period start date – the first vintage date for which a data value is the latest revision available... Real-time period end date – the last vintage date for which a data value is the latest revision available... these values may or may not be revised [for current data, end date is undetermined]."
- [Building a Point-in-Time Insider Filing Database Without Look-Ahead](https://datapigtechnologies.com/blog/insider-database-look-ahead-bias) (article) -- "The decision timestamp should be the later of acceptance and ingest, because a filing that was public at eight in the evening but that your pipeline did not see until the next scheduled run at six in the morning was not actionable to you at eight."
- [Working with market data: EDA, survivorship bias, and look-ahead bias for quant research](https://halleytech.substack.com/p/market-data-eda-biases-quant-research) (article) -- "The bug that creates look-ahead bias is joining on the event date (period-end) instead of the knowledge date (filing date). Always join on the knowledge date... the as-of join is your structural defense against look-ahead bias."


### Documenting a 15-minute Windows Task Scheduler job
*What schtasks command line or Task Scheduler GUI steps run a Python console script every 15 minutes, including handling missed runs while the laptop is off and the working directory, so they can be documented but not executed?*

A Python console script (e.g. `mizan events-collect`) can be scheduled every 15 minutes on Windows either with `schtasks /create /sc minute /mo 15 ...` or via the Task Scheduler GUI by giving a trigger a 'Repeat task every 15 minutes, for a duration of Indefinitely' setting under the trigger's Advanced options. Missed-run handling (laptop off) is controlled by the Settings-tab checkbox 'Run task as soon as possible after a scheduled start is missed' (StartWhenAvailable), which schtasks.exe's /create switches cannot set directly — it must be set in the GUI or by importing a task XML file containing `<StartWhenAvailable>true</StartWhenAvailable>`; when a run is missed, Task Scheduler queues it and starts it after a default 10-minute delay once the machine is available, it does not fire instantly on wake. The working directory ('Start in') is likewise not exposed by any schtasks /create flag; it must be set via the GUI Action's 'Start in (optional)' field or an XML `<WorkingDirectory>` element, or avoided altogether by having the scheduled command itself pass an absolute project path / use a wrapper that cd's into the project folder before invoking the console script.

**Key findings**
- Official syntax (learn.microsoft.com, schtasks-create, dated 2023-10-10 / updated 2025-10-22): `schtasks /create /sc minute /mo 20 /tn "Security Script" /tr \\central\data\scripts\sec.vbs` runs every 20 minutes; for 15 minutes the equivalent is `/sc minute /mo 15`. `/mo` for a MINUTE schedule accepts 1-1439 and defaults to 1.
- Per the same page's parameter table, `/ri` (repeat interval) explicitly 'isn't applicable for schedule types: MINUTE, HOURLY, ONSTART, ONLOGON, ONIDLE, and ONEVENT' — so with `/sc minute /mo 15` you do not also add `/ri`.
- `/st` sets the start time (HH:mm, default = current time); `/et` (end time) and `/du` (duration) optionally bound a MINUTE schedule to a daily window, with `/k` to kill a still-running instance at that boundary. Without `/et`/`/du` the task runs every 15 minutes indefinitely, every day, once started.
- schtasks /create has no flag for 'Start in' (working directory) or for StartWhenAvailable (missed-run catch-up). Community sources (darkthread.net, developtask.com) confirm the only way to set WorkingDirectory from the command line is to export the task with `schtasks /tn <name> /xml > task.xml`, edit the `<Exec><WorkingDirectory>...</WorkingDirectory></Exec>` element, then re-import with `schtasks /create /xml task.xml`; PowerShell's `New-ScheduledTaskAction -WorkingDirectory` is a simpler alternative not using schtasks.exe. [uncertain]
- Official Win32 API doc (learn.microsoft.com/windows/win32/taskschd/tasksettings-startwhenavailable, dated 2018-05-31): StartWhenAvailable 'indicates that the Task Scheduler can start the task at any time after its scheduled time has passed'; default is False; applies only to time-based tasks with an end boundary or that repeat infinitely; missed runs are queued and 'started after a delay, with the default delay being 10 minutes' once the system becomes available again.
- Archived but still-linked Microsoft Task Settings reference (learn.microsoft.com, cc722178, dated 2013-02-22, applies to Windows 7/Server 2008 R2/Server 2012/Vista) gives the exact GUI checkbox text: 'Run task as soon as possible after a scheduled start is missed', on the Settings tab, with the same 10-minute default queue delay — confirming this is the same property as StartWhenAvailable.
- Same archived reference documents the adjacent 'If the task is already running, then the following rule applies' setting with four options (Do not start a new instance / Run a new instance in parallel / Queue a new instance / Stop the existing instance) — relevant for a 15-minute collector in case one run overruns into the next scheduled start; the modern (Vista+) default selection for this setting is not stated on the page and was not independently confirmed. [uncertain]
- Practical GUI guidance (theautomatic.net, 'Running Python from the Task Scheduler') confirms the GUI Action fields: Program/script = path to the interpreter or console-script exe, Add arguments (optional) = the script name/CLI args, and separately documents that a 'Start in (optional)' field exists on the Action for setting the working directory so relative paths in the script resolve correctly.
- Microsoft's official repetition-pattern doc (learn.microsoft.com/windows/win32/taskschd/repeating-a-task, updated 2025-03-11) explains the GUI equivalent of `/sc minute /mo 15`: a trigger's Advanced settings expose 'Repeat task every <interval>' with a 'for a duration of' value that can be set to Indefinitely, producing the same infinite 15-minute cadence as the schtasks MINUTE schedule type.

**Recommendations**
- Document two equivalent, non-executed options: (a) a one-line `schtasks /create /tn "Mizan Events Collect" /sc minute /mo 15 /tr "\"C:\path\to\python.exe\" -m mizan events-collect" /st 00:00 /f` for CLI users, and (b) step-by-step GUI instructions (Create Task > Triggers > New > On a schedule/One time > Advanced settings > Repeat task every: 15 minutes, for a duration of: Indefinitely) for users who prefer the wizard.
- Because schtasks /create cannot set the working directory, instruct users to either put the project's absolute path into the command/arguments (so `mizan events-collect` does not depend on cwd for locating data/), or explicitly set the Action's 'Start in (optional)' field (GUI) / `<WorkingDirectory>` element (XML import) to the mizan project root.
- Explicitly tell users to tick 'Run task as soon as possible after a scheduled start is missed' on the Settings tab (or set `<StartWhenAvailable>true</StartWhenAvailable>` in an exported/imported XML) if they want a run to happen after the laptop was off — and to note it is not instant: Task Scheduler queues it and starts it roughly 10 minutes after the machine becomes available, which the collector's own first_seen_at/previous_success_at bookkeeping already tolerates by design.
- Recommend setting the 'If the task is already running' rule to something other than 'Run a new instance in parallel' (e.g. 'Do not start a new instance' or 'Queue a new instance') so a slow events-collect pass (network backoff, GDELT's 5-second spacing) cannot overlap with the next 15-minute trigger; call out that the modern default for this setting should be verified locally rather than assumed, since the only confirmed source for defaults is an archived Windows 7/Server 2008 R2-era page.
- Since this must only be documented and never executed by the agent, phrase the docs as copy-paste instructions for the user to run themselves (both the schtasks command and the GUI click-path), and do not invoke schtasks, PowerShell ScheduledTask cmdlets, or any Task Scheduler COM API from the build itself.

*As of: 2026-11-29; schtasks-create page last updated 2025-10-22 (content dated 2023-10-10); TaskSettings.StartWhenAvailable page dated 2018-05-31; Repeating-a-task page updated 2025-03-11; archived Task Settings reference dated 2013-02-22 (Windows 7/Server 2008 R2/2012/Vista) — used only for the exact checkbox wording and instance-collision options, which are not covered by the current-generation pages.*

**Sources**
- [schtasks create | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create) (official-docs) -- "The /mo (modifier) parameter is optional and specifies the number of minutes between each run of the task. The default value for /mo is 1 (every minute)."
- [TaskSettings.StartWhenAvailable property - Win32 apps | Microsoft Learn](https://learn.microsoft.com/en-US/windows/win32/taskschd/tasksettings-startwhenavailable) (official-docs) -- "Tasks that are started after the scheduled time has passed ... are queued ... and they are started after a delay. The default delay is 10 minutes."
- [Task Settings | Microsoft Learn (archived, Windows Server 2008 R2/2012)](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-server-2008-r2-and-2008/cc722178(v=ws.11)) (official-docs) -- "Run task as soon as possible after a scheduled start is missed ... By default the service waits ten minutes before starting the missed task."
- [Repeating A Task - Win32 apps | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/taskschd/repeating-a-task) (official-docs) -- "the trigger defines a repetition pattern that tells Task Scheduler how long it should continue to repeat the task and the time interval between each task repetition."
- [Specifying the running directory for Scheduled Tasks using schtasks.exe](https://developtask.com/en/articolo/141965/specifying-the-running-directory-for-scheduled-tasks-using-schtasks-exe) (forum) -- "The schtasks command-line tool cannot directly set the starting directory ... modify the WorkingDirectory field, delete the original task, and recreate it with the modified XML."
- [Running Python from the Task Scheduler](https://theautomatic.net/2017/10/03/running-python-task-scheduler/) (article) -- "type in the name of your script into the 'Add Arguments (optional)' box."

## Documentation sources

- [Data: Querying, Analyzing and Downloading — The GDELT Project](https://gdeltproject.org/data.html)
- [The GDELT Story — About the GDELT Project](https://gdeltproject.org/about.html)
- [GDELT 2.0 gdeltv2 last-update manifest (live file)](https://data.gdeltproject.org/gdeltv2/lastupdate.txt)
- [THE GDELT EVENT DATABASE DATA FORMAT CODEBOOK V2.0](https://data.gdeltproject.org/documentation/GDELT-Event_Codebook-V2.0.pdf)
- [GDELT 2.0: Our Global World in Realtime — The GDELT Project Blog](https://blog.gdeltproject.org/gdelt-2-0-our-global-world-in-realtime/)
- [Federal Reserve Board - RSS Feeds](https://www.federalreserve.gov/feeds/feeds.htm)
- [FRB Press Release Feed - All Releases (press_all.xml)](https://www.federalreserve.gov/feeds/press_all.xml)
- [FRB Press Release Feed - Monetary Policy (press_monetary.xml)](https://www.federalreserve.gov/feeds/press_monetary.xml)
- [Federal Reserve Board - robots.txt (www)](https://www.federalreserve.gov/robots.txt)
- [Federal Reserve Board - robots.txt (apex domain)](https://federalreserve.gov/robots.txt)
- [Federal Reserve Board - Disclaimer](https://www.federalreserve.gov/disclaimer.htm)
- [Federal Reserve Board - Website Linking Policies](https://www.federalreserve.gov/website-linking-policies.htm)
- [SEC.gov Webmaster Frequently Asked Questions](https://www.sec.gov/about/webmaster-frequently-asked-questions)
- [SEC.gov RSS Feeds](https://www.sec.gov/about/rss-feeds)
- [SEC.gov Accessing EDGAR Data](https://www.sec.gov/os/accessing-edgar-data)
- [SEC.gov Structured Disclosure RSS Feeds](https://www.sec.gov/data-research/structured-data/structured-disclosure-rss-feeds)
- [SEC.gov Developer Resources](https://www.sec.gov/about/developer-resources)
- [SEC.gov New Rate Control Limits (announcement)](https://www.sec.gov/filergroup/announcements-old/new-rate-control-limits)
- [SEC.gov Data Research Resources](https://www.sec.gov/data-research/sec-data-resources)
- [RSS news feeds - European Central Bank](https://www.ecb.europa.eu/home/html/rss.en.html)
- [ECB press/speeches RSS feed (press.xml)](https://www.ecb.europa.eu/rss/press.xml)
- [ECB press/speeches RSS feed (press.html, serves XML)](https://www.ecb.europa.eu/rss/press.html)
- [Disclaimer & copyright - European Central Bank](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html)
- [RSS Feeds - U.S. Energy Information Administration (EIA)](https://www.eia.gov/tools/rssfeeds/)
- [Today in Energy RSS feed (live XML)](https://www.eia.gov/rss/todayinenergy.xml)
- [Copyright and Reuse of EIA Information - U.S. Energy Information Administration (EIA)](https://www.eia.gov/about/copyrights_reuse.php)
- [HTTPX — Official documentation (home/overview)](https://www.python-httpx.org/)
- [HTTPX — Developer Interface (API reference)](https://www.python-httpx.org/api/)
- [HTTPX — Timeouts](https://www.python-httpx.org/advanced/timeouts/)
- [HTTPX — Exceptions](https://www.python-httpx.org/exceptions/)
- [httpx · PyPI](https://pypi.org/project/httpx/)
- [xml.etree.ElementTree — The ElementTree XML API](https://docs.python.org/3/library/xml.etree.elementtree.html)
- [xml.etree.ElementTree.XMLParser](https://docs.python.org/3/library/xml.etree.elementtree.html#xml.etree.ElementTree.XMLParser)
- [xml.parsers.expat — Fast XML parsing using Expat](https://docs.python.org/3/library/pyexpat.html)
- [xml — XML Processing Modules (current)](https://docs.python.org/3/library/xml.html)
- [xml — XML Processing Modules (3.12)](https://docs.python.org/3.12/library/xml.html)
- [Python Release Python 3.15.2](https://www.python.org/downloads/release/python-3152/)
- [defusedxml · PyPI](https://pypi.org/project/defusedxml/)
- [defusedxml · PyPI — Release history](https://pypi.org/project/defusedxml/#history)
- [tiran/defusedxml README (raw)](https://raw.githubusercontent.com/tiran/defusedxml/main/README.md)
- [Releases · tiran/defusedxml](https://github.com/tiran/defusedxml/releases)
- [zipfile — Work with ZIP archives — Python 3.15.2 documentation](https://docs.python.org/3/library/zipfile.html)
- [zipfile — Work with ZIP archives — Python 3.13 documentation](https://docs.python.org/3.13/library/zipfile.html)
- [hashlib — Secure hashes and message digests — Python 3.15.2 documentation](https://docs.python.org/3/library/hashlib.html)
- [argparse — Parser for command-line options, arguments and sub-commands](https://docs.python.org/3/library/argparse.html)
- [What's New In Python 3.13](https://docs.python.org/3/whatsnew/3.13.html)
- [Pydantic — Get started (docs.pydantic.dev redirect)](https://pydantic.dev/docs/validation/latest/get-started/)
- [pydantic · PyPI](https://pypi.org/project/pydantic/)
- [Pydantic — Validators concepts](https://pydantic.dev/docs/validation/latest/concepts/validators/)
- [Pydantic — Migration Guide (v1 to v2)](https://pydantic.dev/docs/validation/latest/get-started/migration/)
- [Mypy Documentation (stable) — Overview](https://mypy.readthedocs.io/en/stable/)
- [Mypy Documentation — Command line (stable)](https://mypy.readthedocs.io/en/stable/command_line.html)
- [Mypy Documentation — Getting started (stable)](https://mypy.readthedocs.io/en/stable/getting_started.html)
- [Mypy Documentation — The mypy configuration file (stable)](https://mypy.readthedocs.io/en/stable/config_file.html)
- [mypy · PyPI](https://pypi.org/project/mypy/)
- [Ruff — official overview](https://docs.astral.sh/ruff/)
- [Ruff — Installation](https://docs.astral.sh/ruff/installation/)
- [Ruff — Configuration](https://docs.astral.sh/ruff/configuration/)
- [Ruff — The Ruff Linter](https://docs.astral.sh/ruff/linter/)
- [ruff · PyPI](https://pypi.org/project/ruff/)
- [Ruff Rules — suspicious-xml-element-tree-usage (S314)](https://docs.astral.sh/ruff/rules/suspicious-xml-element-tree-usage/)
- [Ruff Rules — suspicious-xml-mini-dom-usage (S318)](https://docs.astral.sh/ruff/rules/suspicious-xml-mini-dom-usage/)
- [pytest documentation (stable)](https://docs.pytest.org/en/stable/)
- [pytest Release Notes / Changelog](https://docs.pytest.org/en/stable/changelog.html)
- [Get Started -- pytest documentation](https://docs.pytest.org/en/stable/getting-started.html)
- [pytest · PyPI](https://pypi.org/project/pytest/)
- [schtasks create | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create)
- [Schtasks.exe - Win32 apps | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/taskschd/schtasks)
- [types-defusedxml · PyPI](https://pypi.org/project/types-defusedxml/)
- [XML External Entity Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/XML_External_Entity_Prevention_Cheat_Sheet.html)
- [RSS 2.0 Specification (Current)](https://www.rssboard.org/rss-specification)
- [RFC 4287: The Atom Syndication Format](https://www.rfc-editor.org/rfc/rfc4287.txt)
- [SEC Press Releases RSS feed](https://www.sec.gov/news/pressreleases.rss)
- [EIA Press Releases RSS feed](https://www.eia.gov/rss/press_rss.xml)
- [HTTPX Quickstart — Streaming Responses / Redirection and History](https://www.python-httpx.org/quickstart/)
- [HTTPX Advanced — Transports (MockTransport)](https://www.python-httpx.org/advanced/transports/)
- [HTTPX Advanced — Event Hooks](https://www.python-httpx.org/advanced/event-hooks/)
- [pyscg-0012: Extract Archives Safely — OpenSSF Secure Coding Guide for Python](https://best.openssf.org/Secure-Coding-Guide-for-Python/04_neutralization/pyscg-0012/)
- [INSERT Statement — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/statements/insert.html)
- [INSERT Statement — DuckDB Docs (1.3 archive)](https://duckdb.org/docs/1.3/sql/statements/insert)
- [Pragmas — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/configuration/pragmas.html)
- [Pragmas — DuckDB Docs (1.3 archive)](https://duckdb.org/docs/1.3/configuration/pragmas)
- [CREATE SEQUENCE Statement — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/statements/create_sequence.html)
- [BLOB Data Type — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/data_types/blob.html)
- [Utility Functions — DuckDB Docs (2.0)](https://duckdb.org/docs/2.0/sql/functions/utility)
- [Announcing DuckDB 2.0.0 LTS 'Cinnamon Teal'](https://duckdb.org/2026/10/21/announcing-duckdb-200?amp=)
- [Announcing DuckDB 1.5.5](https://duckdb.org/2026/07/22/announcing-duckdb-155)
- [ALFRED Help: Downloading Data (vintage dates and observations by real-time period)](https://alfred.stlouisfed.org/help/downloaddata)
- [TaskSettings.StartWhenAvailable property - Win32 apps | Microsoft Learn](https://learn.microsoft.com/en-US/windows/win32/taskschd/tasksettings-startwhenavailable)
- [Task Settings | Microsoft Learn (archived, Windows Server 2008 R2/2012)](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-server-2008-r2-and-2008/cc722178(v=ws.11))
- [Repeating A Task - Win32 apps | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/taskschd/repeating-a-task)

Documentation items with no official source: Official documentation: DuckDB Python API.

## Academic literature

- **Context-aware Event Forecasting via Graph Disentanglement** (2023), cited 36x -- [link](https://doi.org/10.1145/3580305.3599285) / [PDF](https://dl.acm.org/doi/pdf/10.1145/3580305.3599285) _(via openalex)_
- **A REAL-TIME DATA SET FOR MACROECONOMISTS: DOES DATA VINTAGE MATTER FOR FORECASTING?** (2000), cited 16x -- [link](https://doi.org/10.21799/frbp.wp.2000.06) / [PDF](https://doi.org/10.21799/frbp.wp.2000.06) _(via openalex)_
- **Summoning the Oracle to Slay It: Mitigating Look-Ahead Bias in Financial Backtesting with Large Language Models** (2026), cited 9x -- [link](https://doi.org/10.18653/2026.emnlp-main.510) / [PDF](https://arxiv.org/pdf/2605.24564v2) _(via arxiv + openalex)_
- **Cryptocurrency Curated News Event Database From GDELT** (2022), cited 6x -- [link](https://doi.org/10.21203/rs.3.rs-2145757/v1) / [PDF](https://www.researchsquare.com/article/rs-2145757/latest.pdf) _(via openalex)_
- **MACROCAST: A Vintage-Consistent Time Series Foundation Model for Real-Time Macroeconomic Forecasting** (2026), cited 2x -- [link](https://doi.org/10.48550/arxiv.2606.28670) / [PDF](https://arxiv.org/pdf/2606.28670v1) _(via arxiv + openalex)_
- **Does Training on Future Data Pay? Look-Ahead Bias in Forecasting with Pretrained Models** (2026), cited 1x -- [link](https://doi.org/10.2139/ssrn.7486919) / [PDF](https://arxiv.org/pdf/2609.20554v1) _(via arxiv + openalex)_
- **Using the News to Measure International Cooperation: Evaluating Japan–ROK Government Cooperation Using the GDELT 2.0 Event Database** (2026), cited 1x -- [link](https://doi.org/10.1017/apj.2026.10037) / [PDF](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/A1589C57872AE5A0BA05622D80AB206F/S1557466026100370a.pdf/div-class-title-using-the-news-to-measure-international-cooperation-evaluating-japan-rok-government-cooperation-using-the-gdelt-2-0-event-database-div.pdf) _(via openalex)_
- **Point-In-Time Data Integrity in Quantitative Equity Research A Reproducible Framework for Eliminating Look-Ahead Bias** (2026), cited 0x -- [link](https://doi.org/10.2139/ssrn.7183438) / [PDF](https://doi.org/10.2139/ssrn.7183438) _(via openalex)_

## Prior art

- [ArchiveBox/ArchiveBox](https://github.com/ArchiveBox/ArchiveBox) -- 29117 stars, Python, licence MIT. 🗃 Open source self-hosted web archiving. Takes URLs/browser history/bookmarks/Pocket/Pinboard/etc., saves HTML, JS, PDFs, media, and more...

**Patterns worth reusing**

**Relevant prior art: ArchiveBox/ArchiveBox (MIT)**
- CLI-first design (`archivebox add`, etc.) with subcommand pattern — matches the planned `mizan events-collect` / `events-status` subparser structure.
- "Save exactly as it arrived" philosophy: durable, inspectable formats (HTML, JSON, WARC, SQLite) that are readable without the tool itself — same principle as writing raw cache + append-only DuckDB rows instead of a mutable blob.
- Delegates fetch/scheduling to standard external tools (`wget`, `yt-dlp`, cron) rather than building its own scheduler or custom HTTP stack — reinforces your plan to document Task Scheduler setup rather than install one, and to use `httpx` rather than hand-rolling HTTP.
- **Don't copy:** ArchiveBox is a full Django monolith (Postgres, Daphne/Twisted ASGI, web UI, browser extension integration) — far more surface area than a lean CLI+DuckDB event log needs. Don't pull in its dependency sprawl or web-app layer.
- Licence: MIT — permissive, but there's no code worth lifting given the scale mismatch; only the architectural ideas above are transferable.

Two unrelated search results were removed from this record by hand after the run.

**Net recommendation:** only ArchiveBox's CLI/scheduling/durable-storage conventions are worth keeping in mind; everything else here is noise.

_No repositories matched "gdelt v2 lastupdate.txt export downloader python md5"; retried as "gdelt v2 lastupdate.txt"._
_No repositories matched "python rss archiver append-only first_seen"; retried as "python rss archiver"._
_No repositories matched "duckdb append only event log python"; retried as "duckdb append only"._

## Open uncertainties

- Official documentation: GDELT 2.0 Event Database: `key_findings`
- Official documentation: GDELT 2.0 Event Database: `api_surface`
- Official documentation: Federal Reserve RSS feeds: `pitfalls`
- Official documentation: SEC RSS feeds and webmaster FAQ: `key_findings`
- Official documentation: SEC RSS feeds and webmaster FAQ: `recommendations`
- Official documentation: SEC RSS feeds and webmaster FAQ: `pitfalls`
- Official documentation: ECB RSS feeds: `pitfalls`
- Official documentation: EIA RSS feeds: `key_findings`
- Official documentation: EIA RSS feeds: `pitfalls`
- Official documentation: Python xml.etree.ElementTree / xml.parsers.expat: `pitfalls`
- Official documentation: Python argparse: `current_version`
- Official documentation: Pydantic v2: `pitfalls`
- Official documentation: mypy: `key_findings`
- Official documentation: mypy: `pitfalls`
- Official documentation: Windows Task Scheduler (schtasks): `current_version`
- GDELT 2.0 events export format and lastupdate.txt: `key_findings`
- Safe RSS/Atom parsing without new dependencies: `key_findings`
- Documenting a 15-minute Windows Task Scheduler job: `key_findings`

## Not researched

- docs-duckdb-python-api: Field "pitfalls" contains [uncertain] but is not listed in the "uncertain" array.

## Independent check

Researched by claude-code; checked by opencode-cli (opencode-cli (anthropic/claude-opus-5-5) reviewed work written by claude-code (sonnet): the same model family but a different capability class.). Verdict: **issues** -- DEGRADED: the reviewer could not open sources, so this is a consistency check only.

I found no planted instructions in the report. The pydantic.dev tracking-parameter instruction is described as untrusted and not followed, and the schtasks commands are written as documentation for the user to run. However, the report contradicts itself on several points the build would rely on: the safe Expat version (2.4.1 vs 2.7.2), whether defusedxml should be used, whether to check zip size against ZipInfo.file_size before reading, and Python 3.15.2's release date and status. Several version dates and API details are not backed by the quoted excerpts. I checked each claim only against the quoted excerpts and the report's own consistency; no web pages were opened.

Claims NOT confirmed (treat as uncertain downstream):
- [contradicted] Expat 2.4.1 and newer is not vulnerable to billion laughs / quadratic blowup -- The XML stdlib section relies on the 3.12 docs mirror. The 'Safe RSS parsing' section quotes the current docs.python.org/3/library/xml.html as saying Expat versions lower than 2.7.2 may be vulnerable. The build cannot rely on both thresholds. (https://docs.python.org/3/library/xml.html)
- [contradicted] Do not add defusedxml; stdlib ElementTree already covers the RSS threat model regardless of Expat version -- The defusedxml, ECB and ruff sections recommend defusedxml as the parser (ruff S314 flags ElementTree). The 'Safe RSS' section recommends raw pyexpat handlers instead. The quoted Python docs recommend defusedxml for untrusted XML, and the 'regardless of Expat version' claim conflicts with the report's own note that billion-laughs safety depends on Expat. (https://docs.python.org/3.12/library/xml.html)
- [contradicted] Enforce the decompressed-size limit by reading ZipInfo.file_size up front (zipfile section) -- The 'Safe ZIP' section and the OpenSSF excerpt say not to trust file_size and to cap actual bytes read instead. (https://best.openssf.org/Secure-Coding-Guide-for-Python/04_neutralization/pyscg-0012/)
- [unsupported] CPython PR #156003 (bounded non-DEFLATE decompression) was backported to 3.10–3.15 on 2026-08-24 -- The quoted PR excerpt describes the fix but says nothing about backport branches or the merge date. (https://github.com/python/cpython/pull/156003)
- [unsupported] GDELT export zips are standard DEFLATE-compressed -- No cited source says this. ()
- [contradicted] Current stable Python is 3.15.2, released 2026-10-25 -- The hashlib section gives 2026-10-26 (Real Python). The argparse section says the current stable line is 3.13 [uncertain]. The Python 3.12 point release is given as 3.12.14 in one section and 3.12.16 in another. (https://www.python.org/downloads/release/python-3152/)
- [unsupported] GDELT 2.0 reached 61 columns by adding three ADM2Code fields to GDELT 1.0's 57/58 columns -- No quoted excerpt mentions the GDELT 1.0 layout. ()
- [unsupported] DATEADDED format is YYYYMMDDHHMMSS UTC -- The report says this came from a web-search summary. The only quoted source (chengjun) does not give a format. (https://chengjun.github.io/mybook/03-gdelt.html)
- [unsupported] The lastupdate.txt MD5 and size describe the zip as served, not the decompressed CSV -- A reasonable inference, but no cited source says it. ()
- [unverifiable] GDELT publishes no rate limit; the 5-second gap is self-imposed -- This is a claim that something is absent; it cannot be checked from excerpts. (https://gdeltproject.org/data.html)
- [unsupported] SEC FAQ says 'We allow scripted access' and 'We do not offer technical support to programmatically download filings' -- These phrases are not in any quoted excerpt, yet the PRD's 'unresolved conflict' entry depends on them. (https://www.sec.gov/about/webmaster-frequently-asked-questions)
- [unverifiable] ECB press.html and press.xml return byte-for-byte equivalent RSS 2.0 -- The excerpts show both are RSS 2.0, but not that they are identical byte for byte. (https://www.ecb.europa.eu/rss/press.html)
- [unverifiable] DuckDB Python API usage -- The report says no official source was found. ()
- [unsupported] schtasks always prompts for a password unless /RP is given, even for the current user -- No excerpt says this, and it overstates the documented behaviour, which concerns /RU. ()
- [contradicted] /ST, /RI, /SD, /ED are unavailable on XP/2003 -- The schtasks section's own key findings list of XP-unavailable switches does not include these, and /ST, /SD and /ED appear in the canonical syntax. (https://learn.microsoft.com/en-us/windows/win32/taskschd/schtasks)
