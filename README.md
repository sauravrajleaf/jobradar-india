# JobRadar India
Remote-first software engineering job tracker for candidates with 3–4 years of experience in India.

## Quick preview
Open `site/index.html` in a browser with `site/jobs.js` in the same folder. Starter listings were collected from indexed employer pages on December 7, 2026; they are not live-verified. Missing employer posting dates are deliberately left blank. Skills in the seed are partial.

## Free deployment via GitHub Pages
1. Create a **public** GitHub repository named `jobradar-india` (no initial README needed).
2. Upload the contents of this project, including the hidden `.github/workflows/refresh.yml` directory. Using Git is the most reliable option:
   ```sh
   git init -b main
   git add .
   git commit -m "Initial JobRadar website"
   git remote add origin https://github.com/YOUR_USERNAME/jobradar-india.git
   git push -u origin main
   ```
3. Repository Settings → Pages → Build and deployment → Source → GitHub Actions. Confirm Actions are enabled. In Settings → Actions → General, allow the workflow its required permissions if restricted. The workflow uses contents:write, pages:write and id-token:write.
4. Actions → Refresh and publish JobRadar → Run workflow. After successful deployment, the Pages URL is shown under Settings → Pages and in the deployment job. Expected URL: `https://YOUR_USERNAME.github.io/jobradar-india/` (not a live link until deployed).

The schedule runs every 30 minutes at :17 and :47 UTC (:17 and :47 IST, offset by 30 minutes). GitHub may delay scheduled workflows or disable them after prolonged inactivity. No paid API key is needed; public repositories can use GitHub-hosted standard runners and Pages subject to GitHub terms and quotas. Use a private deployment if you need private job data; the public website itself does not upload application status.

## Local crawler
`python -m unittest -v` and `python crawl.py` (Python 3.12+; standard library only). Internet access is needed to fetch the job feeds. The candidate boards in sources.json are a configurable starting set, not an exhaustive index or a guarantee that all feeds are active. Add employer board tokens under greenhouse, lever or ashby. Workday and custom career pages require additional adapters. Failed sources are flagged, previous listings retained as stale and hidden by default; a complete failure prevents overwriting the previous dataset. The crawler is read-only, uses public posting APIs, and does not apply to jobs.

## Filtering and limitations
- India location or explicit India hiring language qualifies a remote role; explicitly restricted locations are excluded. Worldwide listings are included only with explicit worldwide location, but local contracting restrictions may still apply. Generic APAC or remote is unverified and hidden by default. Office mode can be unspecified rather than assumed.
- Experience parsing is heuristic. A stated range overlapping 3–4 years or a minimum up to 4 years qualifies. Unknown experience is hidden by default. Review the employer description for mandatory skills, seniority and eligibility. A 4+ years listing may be a stretch for a 3-year candidate. Keyword fit is not a probability of selection.
- Posting dates are shown only if supplied by the source; Ashby last-published is labeled. First-seen dates are tracked separately. Missing dates remain unknown. Closed listings disappear after successful refresh, and failed feeds are not presented as fresh.
- Applied checkboxes persist in browser localStorage; export/import backs them up. No account or cross-device synchronization is configured. No personal data is committed to GitHub by the site.
- The first live crawl and deployment succeeded, with 48 of 68 boards fetched. Individual source failures are visible in the dashboard.

## Phase 2 — automated board discovery

`discover.py` imports the [LastRound AI ATS Company Directory](https://github.com/fyrosofttech/lastroundai-hiring-data/tree/main/ats-directory), August 2026, by LastRound AI ([study](https://lastroundai.com/blog/salary-transparency-study-2026)), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), DOI 10.6084/m9.figshare.33154145. The directory is a candidate list; employer feeds remain the source of job postings. JobRadar validates and ranks the directory rather than republishing it as verified. `sources.json` remains the curated seed list; `active_sources.json` is generated (up to 1,000 active boards), `source_health.json` stores check results, and `directory.csv` caches the attributed directory, refreshed daily. Each 30-minute workflow probes up to 180 new candidates plus up to 220 due active boards with six workers; remote India/worldwide boards target 30 minutes, other India boards 1 hour, generic boards 6 hours, failed active boards 24 hours. Inactive candidates are retried after 7 days once new candidates are exhausted. These are target intervals, not guarantees when limits or GitHub scheduling delays apply. Discovery and refresh run in a single workflow to avoid conflicting state writes. `python -m unittest -v` and `python discover.py` run locally. Application status remains in browser local storage. No claim that all 9,935 boards or 1,000 relevant boards have been validated until the dashboard reports it.

## Phases 3–6 — additional platforms and discovery

- `extensions.py` adds Workday public career-site JSON (undocumented, robots-gated), SmartRecruiters public Posting API (robots-gated), Workable published jobs API, Recruitee public offers, Jobicy public jobs API and bounded structured JobPosting extraction from configured official career pages. These are new adapters, not a claim that every employer uses a reachable endpoint. Failures remain visible. Workday queries India and Remote rather than scanning all global jobs. Custom HTML is limited to 20 same-host detail links; no JS rendering or login/anti-bot bypass. Custom coverage is partial; missing previously known rows are marked stale rather than asserted closed.
- Remote board: Jobicy (https://jobicy.com/jobs-rss-feed), credited in every row, original Jobicy link retained. Free API does not supply direct employer links; these are explicitly identified. Its Anywhere label does not establish India eligibility. Remotive is not enabled because of its restrictions on third-party redistribution. Other boards are not claimed supported.
- Additional candidate registry: [ConorsCode/open-jobs-data](https://github.com/ConorsCode/open-jobs-data), MIT license included in THIRD_PARTY_LICENSE.txt. The registry is refreshed daily, with a vendored fallback snapshot; only supported platforms are imported. Official career-page seed links are inspected daily for recognized ATS hosts, then passed to normal validation. This is bounded discovery, not a whole-web crawler. The original LastRound AI directory remains attributed.
- Extra ATS boards refresh at least hourly subject to scheduling/budget; Jobicy and custom pages target six hours to respect source access and avoid excess requests. Existing 30-minute primary remote ATS cadence remains. Public feeds and structured data can change; follow source health and confirm eligibility and posting status.

## Personal workspace

Posting-date header toggles descending/ascending; missing dates always last. Search role/company independently, choose role families, stack fit, direct employers, and favourites. Browse, saved, applications, and hidden views are separate; bookmarks and tracked records retain local snapshots if absent from the latest feed (not proof a vacancy is closed). Application stages, dates, notes and follow-up due indicators are browser-local, not notifications. Filter preferences persist; reset returns to defaults, presets select India remote/latest or Java backend. Export CSV of all filtered rows, or version-2 personal JSON backup (imports legacy version-1 applied backup). No private data sent to GitHub. GitHub Actions checks inline JavaScript syntax before crawling.

## Published compensation and stack sorting

`compensation.py` extracts explicit salary bands from Lever salaryRange, Ashby includeCompensation=true salary components, Jobicy salary fields, custom JobPosting baseSalary, or salary-context text (including INR lakh/LPA). It keeps source currency, pay period, original evidence, and salary type. Missing or ambiguous values are not estimated. A bare dollar sign is not assumed USD. Multiple bands are retained; check location-specific applicability on the original employer posting. Dashboard currency and period filters, published-only and minimum published floor filters, highest upper/lowest lower salary sorts (same explicit currency/period, CTC excluded from salary sorting), and clickable stack-fit ascending/descending header are supported. Salary values populate on subsequent normal refreshes; existing records without the compensation field display Awaiting salary scan. CSV includes published compensation. No exchange-rate estimates or take-home calculations.

### Salary/skill scan correction
Schema version 2 prioritizes backfilling boards with retained legacy rows without exceeding the existing refresh budget or bypassing failure cooldowns. Equipment stipends and reimbursements are not salary. Foreign-only published bands remain visible with a warning but are excluded from comparison and compensation filters. Stack fit is shown next to the role and in a sortable column; missing evidence is N/A, while a known zero match is 0%. Scores remain keyword-based.

## Personal intelligence upgrade

Crawler collects experience ranges overlapping 2–5 years; the dashboard defaults to 3–4. `job_profile.py` extracts requirement-context skill evidence and employment type without assuming full-time means permanent. Possible cross-source duplicates are labelled, not automatically deleted. INR estimates use dated Frankfurter INR-base reference rates, never a guessed rate. `alerts.py` is disabled until you configure repository Actions secrets: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, or `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL` (SMTP SSL port 465). Optional repository variables `ALERT_SKILLS` (comma-separated public skill labels), `ALERT_MIN_MATCHES` (default 3), `ALERT_YOE` (default 3). The first digest considers discoveries in the previous 48 hours and at most eight per channel; subsequent runs avoid already sent job IDs. Alert settings are separate from the local resume profile. Secrets never appear in public files; only deduplication IDs are committed. Never put secrets in the repo or chat.
