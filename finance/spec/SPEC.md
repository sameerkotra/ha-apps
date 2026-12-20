# Finance Dashboard — rebuild spec (v1.0.0)

This spec is enough to rebuild the app. Where it disagrees with the code, the code wins.
It describes **current behaviour only**. The user guide is `finance/DOCS.md` (the app's Documentation tab).
Conventions shared with the sibling apps live in `HA_ADDON_PATTERNS.md`, `WHOAMI_PAGE_SPEC.md`
and `SHARING_AN_ADDON.md`; code comments cite this file's section numbers ("SPEC.md section 6"),
so keep them stable. The database schema, as the migrations leave it, is in
`finance_schema.sql` next to this file.

A self-hosted Home Assistant app for one household. It reads bank and
credit-card statements (PDF, QFX/OFX or CSV) — PDFs with the AI model the admin chooses
(section 22) — and, optionally, utility bills and toll statements (section
23), and turns them into searchable transactions, dashboards, reports and
comparisons. Each Home Assistant user sees only their own data unless the admin
shares it (section 20).

---

## 1. Deployment and request security

- **Ingress only.** `config.yaml` has `ingress: true` and never a `ports:`
  mapping. `panel_admin: false` (Home Assistant's default is true, which shows
  the sidebar entry to admins only): every HA user may open the panel; what they
  see inside it is scoped (sections 2–3, 20). A change to it takes effect after
  the app restarts and the Home Assistant page is refreshed.
- **Only Supervisor's ingress proxy may connect.** A request whose client
  address isn't `172.30.32.2` (`auth_core.INGRESS_PROXY`, from the shared
  `app/common/auth_core.py`; no loopback here) gets 403 (`app/security.py`,
  `trusted_client_ips()` + `auth_core.from_ingress`) — otherwise any
  container on HA's internal network could send the identity headers itself.
  uvicorn runs with `--no-proxy-headers`, so that address is the real TCP peer.
  The app option `trusted_client_ips` adds addresses (the 403 text names the
  address it saw); `ALLOW_ANY_CLIENT=1` turns the check off for local
  development only.
- **Cross-site requests.** A state-changing request that the browser labels
  `Sec-Fetch-Site: cross-site` or `same-site` is refused. Requests without the
  header are allowed; the random per-session ingress URL is a second barrier.
- **Relative URLs, flat routes.** Every link, fetch and redirect is relative with
  no leading slash (a leading slash escapes the ingress prefix and lands on HA's
  own frontend). Routes are flat with query strings (`account?id=5`, not
  `accounts/5`) so relative links resolve the same from every page.
- **Time zone.** `bootstrap.py` reads Home Assistant's configured zone through
  Supervisor's Core API (`homeassistant_api: true`) and sets `TZ` before
  starting uvicorn; fallback `UTC` (was America/Denver before 1.0.1; not fixed
  MST). The image installs `tzdata`. SQLite `datetime('now')` audit timestamps
  stay UTC.
- **App options** (the app's Configuration tab): `admin_users` (list) and `trusted_client_ips` (list) only.
  The AI address and model are set in the app on Admin → App settings (section 21). An HTTP `watchdog`
  (`GET /api/health`) lets Supervisor restart a hung app. `backup: hot` with `backup_pre:
  python3 /app/backup_hook.py`, which checkpoints the WAL into `finance.db` just before a backup.
- **Caching.** Every page, fragment and API answer is `Cache-Control: no-store`
  (the HA companion app's WebView was seen serving stale pages). Every static URL
  carries `?v=<version>`, and such a versioned static file is `public,
  max-age=31536000, immutable` (the shared rule; a new release changes the
  address). The PDF viewer's page images are `private, max-age=86400`, their
  address carrying the file's stamp.
- **Request bodies** are counted as they arrive (shared `web_security.BodyLimit`): 2 MB
  by default, `MAX_FILES_PER_REQUEST` (20) × the file limit for the upload routes, 2 GB
  for a backup import (which also needs a Content-Length). Upload routes save each file
  to disk in chunks while hashing it, in a worker thread.
- **Security headers** (`web_security.SecurityHeaders(CSP, static_immutable=True, other_no_store=True).install(app)`,
  shared `app/common/web_security.py`, policy `CSP` in `app/main.py`): every
  response gets `Content-Security-Policy: default-src 'self'; script-src 'self';
  style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self';
  font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self';
  frame-ancestors 'self'`, `X-Content-Type-Options: nosniff` and the `no-store`
  above. So the templates carry no inline `<script>` blocks and no `on…=`
  handlers, and no htmx attribute needs `eval` (no `hx-on`, no `js:` values, no
  trigger filters) — see section 13.

## 2. Authentication — Home Assistant identity

No local accounts. Identity comes from `X-Remote-User-Id` (the scoping key) and
`X-Remote-User-Name` (display only), trusted only together with `X-Ingress-Path`
and only because section 1 refuses every other client. Dependency chain:
`get_current_user` → `get_acting_user` → `require_admin`. Every query filters by
the acting user's id, and every write by id first checks ownership.

## 3. Admins, acting as someone else, Storage and backups

- **Admins** are the entries of `admin_users`, matched case-insensitively (stray
  quotes/spaces ignored) against the user id or the name Home Assistant sends
  (`X-Remote-User-Name`); `app/auth.py` is a thin layer over the shared
  `app/common/auth_core.py` (`admin_entries`, `is_admin` with `casefold`,
  `no_admin`, `require_admin_flag`). Being an HA
  administrator is not enough; a changed list needs an app restart.
- **`whoami`** (the name in the sidenav, "how the app sees you") is drawn by
  Finance's own template from the shared data (`app/common/whoami.py`,
  `WHOAMI_PAGE_SPEC.md`): the exact user name and id received, the display name
  (not used for matching), whether the person is an admin and how many admin
  entries exist (never the list), and the advice in the shared wording (admin /
  display name only / empty list with the restart path / no match).
- **No admin yet.** While `admin_users` is empty, `request.state.no_admin` (was
  `no_admin_configured`) is true and `base.html` shows on every page: "No admin
  yet — add your Home Assistant user name (<name>) to admin_users on the app's
  Configuration tab, save, and restart the app. The admin then sets up the AI on
  Admin → App settings." with a link to How the app sees you — the same text as
  every other app plus the AI step.
- **Acting as.** An admin adds `?as_user=<id>` to view and act on one other
  user's data (a non-admin's `as_user` is ignored, except between the users the
  admin shared with them — section 20). Never a blended multi-user
  view — except admin Storage and the full database download below.
- **Switch-user dropdown** (top right, admin only, every page and screen size)
  lists `known_users`: every identity the app has seen in the headers (written
  at most every 10 minutes per user, or at once when a name changes).
- **Storage** (admin, cross-user): every stored statement, utility and toll PDF
  and any leftover CSV file, with size and status; delete one file, or all of
  completed documents' PDFs.
- **Download database:** a consistent copy via SQLite's backup API (WAL-safe;
  `db_core.snapshot(after=_blank_secrets)`), sent by `backup_core.send_file` and
  deleted from the server once sent.
- **Import database** (restore after a reinstall): explicit confirmation; the
  upload is streamed to a temp file next to the database
  (`backup_core.receive_sync`); the file must open as SQLite, pass
  `integrity_check` and contain the core tables (`db_core.validate_file`, the same
  three messages as before); the current WAL is checkpointed and its sidecar files removed, then the file is
  swapped in atomically inside `/data`, and the migrations run on it at once, so a
  backup from an older version gets the newer tables (such as `ai_usage_log`, section
  21.3) before any page or AI request uses them. The swap runs with the background
  writers (PDF jobs, purge) paused (`db.GATE`, the shared `MaintenanceGate`); if a
  job is still running after a minute the import is refused ("try again"). Restart
  the app afterwards. Temporary download/import copies left by a crash are swept
  daily (`backup_core.remove_stale`).
- HA's own backups also cover `/data`.

## 4. Bank statements — upload and processing

1. **Upload** (Upload → Statements, `POST upload`): one account, several PDFs per
   request, and `skip_confirmation` (section 7): `1` skips the confirmation step,
   `0` keeps it, and left out or blank means the account's own saved choice
   (`accounts.skip_confirmation`, migration 0030; never chosen = confirm). The page's
   drop zone (section 13) lists PDF, QFX and CSV files together and sends the
   statement files here grouped by the account chosen for each; CSVs go to the CSV
   import (section 10). A plain browser form post (the page without its script,
   `notices.wants_page`) is answered with a redirect to `uploads?notice=upload_sent`
   (or `upload_some_failed`) instead of JSON. Each file
   must be a PDF of at most 50 MB (`MAX_PDF_MB`), at most 20 files per request.
   Password-protected PDFs are not supported. The same form takes QFX/OFX files
   (section 4a): each file goes its own way by its content (`%PDF-` in its first
   1 KB, or OFX's markers), so one upload can mix them; anything else is refused
   ("isn't a PDF or a QFX/OFX file"). The account menu's first option, **Match by
   account number**, is for QFX only: a PDF sent with it is refused ("Pick an
   account for PDF files").
2. **One job at a time.** Statements, utility bills and toll statements share one
   in-memory FIFO queue with a single worker (`app/jobs.py`); every vision call —
   admin debug re-sends included — holds one lock, so the local model never does
   two at once. A queued row says how many jobs are ahead; `current_step` shows
   the live step; the row polls every 3 s. The drop zone's file rows poll
   `statement-progress?ids=…` (JSON: each of the person's statements' state —
   processing, awaiting, review, error, complete — step, error, transaction,
   flagged and skipped counts; at most 50 ids) every 3 s while one is being read.
3. **Text pass** (`pdftotext -layout`): rejects a PDF with no text layer (no
   OCR), collects every printed money amount and reads the printed previous and
   new balance. It does not build transactions.
4. **Vision pass** — the only source of transactions. Pages are rendered to PNG
   (`pdftoppm`) and sent to the AI model (section 22) as images, deliberately not
   the text above, so a text-extraction mistake can't agree with itself. A PDF
   with more pages than **Most pages per PDF** (App settings, default 30) is
   refused before anything is rendered (`pdfinfo`). A row whose date or amount
   can't be read (or is NaN/infinite) is left out and listed on the debug page;
   dates are stored ISO and text is cut to its column's length. With
   Ollama a warm-up call loads the model unless it answered in the last 2
   minutes. Failures (the AI unreachable or refusing the key, bad
   JSON after retries, a non-vision model) end as `error` with a message, never a
   silent fallback.
5. **Save** in one short database transaction (`BEGIN IMMEDIATE`): rows (after
   sections 5 and 6, amounts rounded to cents), their categories and transfer
   auto-linking (section 8). Categorization is decided before it, in memory — its
   LLM call never runs with the database held. A statement deleted while it was
   being read saves nothing (checked inside that transaction). A card read the
   wrong way round is put right before rows are compared with those on file.
   Then `finalize_if_ready` decides `complete` (PDF deleted) or `pending_review`.
6. **Statuses:** `processing`, `pending_review`, `complete`, `error`.
   - **Restart** (failed statements only) re-runs the job on the stored PDF.
   - **Re-extract** (any `pending_review` statement) permanently removes its
     unconfirmed transactions and re-runs the job on the same PDF — the model
     isn't deterministic, and a second reading is often right.
     `needs_confirmation` is kept. Re-extract opens a box, **What was wrong?**,
     prefilled with the notes from the last re-extract: whatever is written there
     (up to 2,000 characters) is saved on the statement (`extraction_notes`,
     shown on the debug page and used by its re-send) and sent to the model with
     the PDF, told to follow it over the default rules. Leaving it empty clears
     the notes.
   - **Interrupted jobs:** the queue doesn't survive a restart, so at startup a
     row that had started (its step isn't "Queued …") becomes `error` ("Processing
     was interrupted … Click Restart"); one that was only waiting is queued again.
     Same for utility bills and toll statements. A job reads App settings once, at
     its start (`settings.pinned`).
   - A statement, utility bill or toll statement can't be deleted while it is
     `processing`, nor can its account or the user's data be wiped.
7. **Admin Debug** (`statement-debug`): steps, skipped lines, raw model response,
   categorization breakdown, and a re-send that waits up to 30 minutes.

## 4a. QFX / OFX statements

A bank's "Download transactions → Quicken (QFX)" or "Money (OFX)" file becomes a
**statement** like a PDF (Upload history, a period, balances, delete as a unit,
duplicates checked, rows categorized), but it is read in the request, with no queue and
no AI, and there is no confirmation step (nothing to compare against a picture).
No App setting: a household that never uses QFX sees no difference.

1. **Recognising it** (`app/ofx.py`): a file is OFX when its first 1 KB has `OFXHEADER`
   or `<OFX>` (any case); `.qfx`, `.ofx` and `.qbo` are offered by the picker, and the
   drop zone lists them as QFX (by name; the server still checks the content), with
   "Match by account number" as their account unless one is picked above the zone.
   A file whose account can't be settled (`needs_account`) gets its question in its
   own row of the drop zone; the answers are sent again with that one file. A web
   page saved as `.qfx` is refused ("That isn't a QFX/OFX file — it looks like a web
   page. Download it again from your bank."), as are an empty file, one with no
   transactions, and one over 20 MB (`MAX_CSV_MB`); at most 20 files per request. The
   file sits in `PENDING_DIR/<user>/` only while it is read.
2. **The reader.** No dependency and no XML parser: a small tolerant tag reader for
   OFX 1.x SGML (leaf tags often not closed, closed at the next `<`) and OFX 2.x XML,
   any tag case. Comments, `<!DOCTYPE>` / `<!ENTITY>` declarations and `<?…?>` are
   skipped; only `&amp; &lt; &gt; &quot; &apos;` and numeric `&#NN;` are resolved, so an
   entity can never pull in a file or expand itself (`&xxe;` stays as written). Text is
   Windows-1252 for `CHARSET:1252` / `ENCODING:USASCII`, UTF-8 when the header says so,
   else UTF-8 then Windows-1252.
3. **What is read** (everything else, Quicken's `<INTU.BID>` and `AVAILBAL` included,
   is ignored): each `STMTRS` (bank) and `CCSTMTRS` (card) block is one statement — its
   account type (`CHECKING` → checking; `SAVINGS`, `MONEYMRKT`, `CD` → savings; a card
   block → credit card), the **last 4 digits** of `ACCTID` (the full number is never
   stored, shown or logged), `CURDEF` (a currency other than USD is a warning, not a
   refusal), `DTSTART` / `DTEND`, `LEDGERBAL/BALAMT` and every `STMTTRN`. `INVSTMTRS` and
   loan statements are refused ("Only bank and credit card QFX files are supported."); a
   file with both kinds imports the bank and card blocks and says what it skipped.
4. **Rows.** Date: `DTUSER` when present, else `DTPOSTED` (as the CSV import prefers
   "Trans. Date"); `YYYYMMDD[HHMMSS[.XXX]][±H:TZ]` → the date part, the time zone ignored
   on purpose; when `DTUSER` was used, `DTPOSTED` goes in `post_date`. Amount: `TRNAMT`
   to cents, comma decimals (`-4,50`, `1.234,56`) read too. Description: `NAME`, with
   `MEMO` after " · " when it isn't already part of NAME (OFX 1.x cuts NAME at 32
   characters; a MEMO that repeats the cut NAME in full replaces it); a check with no
   name is "Check 1234"; cut to 500 characters. A row with no date, no amount, an amount
   that isn't a number or 0.00 is left out and listed on the debug page; with no usable
   row at all the statement ends as `error` (no Restart: the file isn't kept).
5. **Signs** (section 8). Checking/savings: as written. Credit card: every sign is
   flipped (OFX writes a purchase as negative) — unless most `TRNTYPE=DEBIT` rows are
   already positive, a bank that uses Finance's convention: then as written, and the
   debug page says which rule was used. The closing balance follows the same rule. A
   card's negative rows are categorized "Payments", as for a PDF.
6. **Which account** (`app/qfx_import.py`). One block with an account picked on the
   form: that account — but if both last 4 are known and differ, nothing is saved and the
   page asks first ("This file is for an account ending 1234, but Visa ends 9876. Use
   Visa anyway, or pick another account?"). With **Match by account number** (or for a
   file with several blocks), each block goes to the account with the same last 4 and
   type (a bank block takes the other bank type if no account has the exact one). Several
   matches, no number, or no match → the answer is `needs_account` with a question per
   block (`reason`: `last4_mismatch`, `several`, `no_number`, `no_match`), the person's
   accounts and a suggested new name (`<ORG>` or the type, plus the last 4, made unique).
   The page shows a menu per block (its accounts and "+ Create it" with the name) and
   sends the same file again with `block_accounts` (`{"0": 12, "1": {"new": "Chase
   1234"}}`) and `confirm_last4=1`, like the CSV date-column picker. A created account has
   the block's type, `bank_name` = `<ORG>`, the last 4 and preferred upload method `qfx`.
   An account's empty last 4 is filled in from the file.
7. **Saving**, in one `BEGIN IMMEDIATE` transaction per file (in a worker thread, like
   the CSV import): created accounts, filled-in last 4, one `statements` row per block
   (`source = 'qfx'`, `status = 'complete'` — `pending_review` on a balance mismatch,
   `needs_confirmation = 0`, `statement_period` = DTEND's month, `period_start` /
   `period_end` = DTSTART / DTEND, `original_filename`, `file_hash`, no `pdf_path`,
   `import_details` = the debug record), their rows (`transactions.fitid`), the skipped
   duplicates and transfer linking (section 8). Then categories (section 9: rules, then
   one AI batch for the file) after the commit, as for a CSV. Recurring charges are
   unchanged.
8. **Duplicates** (section 6): the same `file_hash` as a live statement is refused
   ("Already uploaded on Mar 3, 2026."). Rows: (1) the same account and `FITID` as a live
   transaction → skipped (index `(account_id, fitid)`); (2) otherwise the usual
   same-date / amount / description check — a row with a new FITID only against rows
   with no FITID (from PDFs and CSVs: two coffees with their own FITIDs are two rows), a
   row without one against every row; (3) the same FITID twice in one file counts once.
   Every skipped row goes to `skipped_duplicates` (`on_file`, or `repeated` inside the
   file), so **Insert anyway** works. Between two QFX files FITID decides; a later PDF of
   the same month meets the QFX rows through the date / amount / description check.
9. **Balances.** `new_balance` = LEDGERBAL. OFX has no opening balance, so
   `previous_balance` = closing balance − the sum of the period's rows (the ones skipped
   as already on file included: they belong to the period; a row repeated in the file
   counted once). When the account has a live statement whose `period_end` is the day
   before DTSTART, its `new_balance` must equal this `previous_balance` within a cent, or
   `balance_mismatch` is set ("… a download in between may be missing") and the statement
   waits in Review (**Acknowledge** completes it). Removing a row from a QFX statement on
   Review doesn't recompute it (section 7's recompute is for a PDF's printed balances).
10. **Upload history:** a "QFX" badge on the file, the period as "Mar 3 – Jun 1, 2026"
    (`ofx.period_label`; both years when they differ) and the transaction count; no Open
    PDF, Re-extract or Restart. Delete as a unit, Restore and purge work as for any
    statement (there's no PDF to purge). The account page shows the same period.
11. **Admin debug** (`statement-debug`): the file's version, encoding and `<ORG>`, every
    block (type, last 4, currency, dates, rows, the account it went to and its statement),
    the sign rule, the balance check, and every row with the date used (DTUSER or
    DTPOSTED), the amount as written and as stored, its FITID and what happened to it
    (inserted, duplicate of which transaction, left out and why). Account numbers show as
    the last 4 only. No PDF, re-send or AI sections.

## 5. Parsing robustness

- The model's JSON is cut from the first `{` to the last `}`, up to 3 attempts;
  its "thinking" field is used when "response" is empty.
- An amount is any number with exactly two decimals (`.50`, `$.99`, `1,234.50`).
- **Every amount must be printed** in the statement text, or the row is flagged
  "amount not found" (catches a misread like $287.00 → $2187).
- **Reconciliation:** the transactions must add up to the printed balance
  movement within $0.01, or the statement gets a `balance_mismatch` note.
- **$0.00 lines** (e.g. "INTEREST CHARGED ON …" with nothing charged) are
  dropped and noted — never inserted (`amount != 0` is a table constraint).
- On a credit card, a nonzero negative "interest charged" line is flipped to
  positive (interest increases what is owed).
- **Credit-card prompt.** A credit-card statement is sent with its own prompt:
  purchases, fees and interest positive, payments, credits and refunds negative
  (section 8), so a card's charges come out as money out.
- **Card signs.** A card's payment lines (worded "payment", "autopay", "thank
  you") decide whenever there are any: all of them positive with most other
  lines negative means the model signed the card like a bank account, and every
  sign is flipped ("Signs flipped" note); all of them negative means the signs
  are right and they are never flipped. Either way, a printed balance movement
  pointing exactly the other way was misread (a credit balance read as an
  amount owed): it is taken the other way round, with a note, and the statement
  reconciles. Only with no payment lines do the balances decide: the extracted
  total exactly the negative of the printed movement flips every sign. A printed
  balance keeps its sign: "-$14.01", "$-14.01", "($14.01)", "$14.01-" and
  "$14.01 CR" are all a credit of 14.01.
- Sign convention: section 8.

## 6. PDF storage and duplicate detection

- Files live in `PENDING_DIR/<user>/...` (`/data/pending`, `app/storage.py`)
  only until the document is finished; a stored path is only ever served or
  deleted if it is inside `PENDING_DIR`.
- Every duplicate check looks at **live rows only** (a soft-deleted statement
  never blocks a re-upload; `file_hash` is a plain index, not UNIQUE). A QFX
  file's own rules (FITID first) are in section 4a.
  1. **Same file** (SHA-256): refused, or — when the earlier upload failed —
     pointed at Restart.
  2. **Already on file:** a transaction with the same account, date, *signed*
     amount and description (from a PDF or a CSV) is skipped; it still counts
     toward reconciliation, because the balance really moved.
  3. **Repeated inside one extraction** (a totals line read as a transaction):
     skipped and not counted toward reconciliation.
  4. **Nothing left to insert:** the statement fails as "Duplicate — …" and
     keeps its PDF so Restart remains possible.
- Everything skipped (and every dropped $0.00 line) is listed on the Debug page.
- **Insert anyway.** Every line skipped by rule 2 or 3 — from a statement or a
  CSV import, where a row repeated inside the same file is also skipped — is
  kept in `skipped_duplicates` and listed on **Upload → Review** under
  "Skipped as possible duplicates" (date, description, amount, account, source,
  why, and a link to the matching stored transaction). **Insert anyway** adds it
  as a clean transaction of that statement or import (category: the CSV's own,
  "Payments" for a card payment, else the rules — no model call), then runs
  transfer auto-linking; **Keep skipped** takes it off the list. Both work on many
  rows at once: tick rows (or **Select all**) and **Insert selected** / **Keep
  selected skipped** (`POST skipped-duplicates-bulk`, `action` = `insert` |
  `dismiss`, `ids`; one transaction, at most 2,000 rows; a row no longer on the
  list — someone else's, already resolved, its source deleted — is passed over).
  The list is one form: each row's own buttons post to the one-row routes, so it
  works without JavaScript; only Select all needs it. The statement's
  Upload row shows "N skipped as duplicates", linking there. Re-extract and
  Restart replace a statement's skipped lines; deleting the statement or import
  hides them.
## 7. Confirmation and review

- **Confirmation step** (unless skipped at upload): a parsed statement waits as
  "Awaiting confirmation" and keeps its PDF. `statement-confirm` shows period,
  count, money in, money out (credit-card totals swapped), printed balances, the
  PDF and every transaction with **Remove** — a permanent delete, allowed only
  on an unconfirmed statement, after which the balance check is recomputed.
  **Confirm** sets `confirmed_at`; the statement completes once nothing else is
  pending. Confirm is also offered in the PDF viewer (section 16a); the Uploads row and Waiting for you offer
  **Open PDF** and **Check & confirm** (never a confirm without the PDF).
- **The same for every upload with a PDF** (statements, utility bills, toll statements): badge **Awaiting
  confirmation** (checks passed) or **Needs review** (a check failed); actions, in this order, **Open PDF**,
  **Check & confirm** / **Review**, **Re-extract** where supported (a toll statement: Delete). Each check page
  (`statement-confirm`, `utility-review`, `toll-review`) ends in the same sticky bar — its figures, **Open PDF**,
  **Confirm — matches the PDF** — and its form carries `data-review-form="<kind>:<id>"`.
- **Needs review** (flagged rows and/or a balance mismatch): the Uploads row
  links to `review?statement_id=<id>` — the Review page narrowed to that
  statement (without the parameter it shows everything).
- **Review page:** balance-mismatch statements (Acknowledge, or the confirm page
  when confirmation is needed) and flagged transactions, each confirmed or
  corrected against the PDF (`transaction-resolve`); bulk approve, categorize,
  delete. Review is confirm-or-correct, since only the vision pass produces
  values.
- Upload history is newest first; statements awaiting confirmation, needing review or failed are pinned above
  it in **Waiting for you** (section 13) instead of being sorted to the top.

## 8. Accounts, sign convention, transfers, exclusions

- Account types: `checking`, `savings` (assets) and `credit_card` (liability).
- **Sign convention.** Checking/savings: negative = money out, positive = money
  in. Credit card is the mirror: a purchase is positive (it increases what is
  owed), a payment or refund negative. Matching, categorization, the dashboard,
  recurring detection and CSV Debit/Credit import all follow it. The type is not
  editable after creation for this reason.
- **Transfers:** an outflow on one account matched to an inflow on another,
  same amount (within one cent, compared in whole cents) within 5 days
  (`app/matching.py`). On a credit card the receiving side is the negative
  payment line; a card purchase is never part of a transfer. Unambiguous
  matches link automatically in the same transaction as every change that can
  make a row a candidate (`matching.relink`: imports, manual rows, review,
  exclude/include, deletes, restores, unlinking); opening a page never writes.
  The sweep is one pass over inflows grouped by cents. Ambiguous ones wait on
  the Transfers page. Both rows are linked in one database
  transaction. Linked pairs count as neither spend nor income.
- **Unlinking, or deleting one side,** reverts the survivor: a checking side
  becomes an expense; a card side becomes income with `is_excluded` set, so it
  neither inflates income nor gets re-linked by the next sweep.
- Transfers page: date and from/to filters, defaulting to this month; "check this
  transaction" and a whole-user sweep. **Link this** on a waiting candidate links
  the pair and returns to the same filtered view with "Linked: …"; if the pair
  can't be linked (a side already linked, deleted, pending review, the wrong
  sign or account type, or both on one account) it returns with a message
  saying which side and why — never a bare error page. New credit-card payment rows are
  categorized "Payments" on import.
- **`is_excluded`** keeps a real transaction visible everywhere but out of
  dashboard and trend totals (reimbursements, one-off gifts, transfer legs).
  Totals say "Excludes $X across Y transactions" when it applies.
- **Notes** on a transaction are searchable and only allowed once the row is
  clean (a table constraint), since a flagged row may still be corrected.
- Ledger dates are the transaction date (post date only when that's all there
  is), stored as ISO text.

## 9. Categorization

**Kinds.** Every category is **spending** or **income** (`categorize.py`). Built-in spending: Groceries, Dining,
Transportation, Shopping, Subscriptions, Utilities, Gas, Health, Entertainment, Travel, Housing, Other. Built-in
income (`INCOME_CATEGORIES`): Salary, Interest, Dividends, Refunds, Reimbursements, Gifts received, Other income
(the old built-in "Income", renamed by migration 0032 with every row and rule that used it). Payments (a card
payment) and Uncategorized ("not decided") are neither. The built-ins' kinds live in code (`BUILTIN_KIND`); a
person's own category has `custom_categories.kind` (default spending). One category per transaction, no tags. The
kind only decides which **list** a category is offered from and how income is broken down: whether a row is income
or spending is still its direction and account (section 8), so a spending category on a deposit is income and the
other way round is allowed.

**Names.** `list_all_categories(conn, user)` (names only: built-ins and the person's own, deduplicated in any case,
sorted, Uncategorized last, hidden built-ins left out) for the Query tab's choices and Write SQL;
`categories_by_kind(conn, user)` → `{"spending": [...], "income": [...]}` and `menu_groups` for the grouped menus;
`all_categories` with each one's kind, built-in flag, hidden flag and colour. A name is checked once across both
kinds, case-insensitively (`check_category_name`: "Salary" can't be added again as spending); at most 60
characters.

**Menus** (`templates/_category_options.html`): every category `<select>` — a transaction's category (Transactions,
Review), Select multiple's bulk categorize, Add by hand on Upload, the rule forms, the Transactions filter — lists
two `<optgroup>`s, Spending and Income, then Payments and Uncategorized. **Income first** for money in on a
checking or savings account (`income_first`), Spending first for everything else (money out, every card row — a
card's money back is spending going down). Bulk categorize lists Income first only when every row on the page is
money in on checking/savings (a mixed selection: Spending first); Add by hand doesn't know the direction yet:
Spending first. A row whose category isn't in the menus (hidden, or any other name) still shows it, selected.

**The cascade**, per row with its direction (`flow_of(account type, amount)`: `in` money in on checking/savings,
`out` money out there, `card` a card purchase, `card_in` money back on a card):
1. the person's own rules (`category_rules`), by specificity (exact > prefix > substring, then longer pattern, then
   newest); they work for income exactly as for spending;
2. the built-in rules for the row's direction (`_BUILTIN_RULES`: the spending ones on `out`/`card`, the income ones
   on `in` — PAYROLL, DIRECT DEP, DIR DEP, SALARY → Salary; INTEREST PAID, INTEREST EARNED, INT PAID → Interest;
   DIVIDEND → Dividends; REFUND → Refunds). Money in containing ZELLE FROM / VENMO FROM skips them (a gift, a
   reimbursement or rent: the AI's to judge);
3. the AI for what no rule matched — one batched call per list, offered **only the list for the direction**: the
   person's income categories for `in`, their spending categories for `out`, spending plus Refunds for `card`
   (hidden built-ins left out). An unreachable or failing AI only leaves rows Uncategorized — it never fails an
   import;
4. "Uncategorized" — never a silent guess.
Money back on a card (`card_in`) never goes to the AI: a rule (theirs or built-in) giving **Refunds**, else
**Payments** (`category_source = 'card_payment'`, as always). Every row records how its category was decided
(`category_source`, the matched pattern); the categorization debug view shows it, with every prompt sent. A rule of
the person's that categorizes a row gets `category_rules.last_matched_at`.

**Stored rows are never re-categorized on their own**: saving a rule can "also re-categorize existing
transactions" (`rule_changes` says which — the Rules tab's Test shows the same number — and
`recategorize_for_rule` writes them), and **Sort my income** (section 9a) offers it for income, asking first.

**Counting** (`categorize.SPEND_SQL`, `SPEND_AMOUNT_SQL`, `INCOME_SQL`, shared by Home, Compare, Transactions' Money
out and the Household Assistant): income is money in on checking/savings; spend is money out there and card
purchases, and a card's money back categorized **Refunds** counts as a negative spend; any other money in on a
card is a card payment, neither.

**Colours** (F): a fixed palette (`PALETTE`; spending and income have separate ranges, `SPENDING_PALETTE` /
`INCOME_PALETTE`), each colour at least 3:1 against every theme's `--card` and `--panel` (a test reads
`static/common/themes.css`); Payments and Uncategorized are grey (`NEUTRAL_COLOUR`). Built-ins start with
`DEFAULT_COLOURS`; a person's own category without one gets a steady pick from its kind's range. Home's and
Compare's category dots and Home's share bars use them (`colours(conn, user)`).

## 9a. The Categories page (`categories`, `app/category_admin.py`, `static/pages/categories.js`)

Setup → Categories, the acting person's categories and rules (an admin acting as someone edits theirs; a person
with shared access works on the owner's, as on every page). `categories?tab=spending|income|rules` (default
spending); the other tabs' panels are in the page, `hidden`. One line of help with **How this works**
(`#how-categories`).

- **A. Tabs**: Spending · Income · Rules (`#cat-tabs`, each `a.cat-tab[data-tab]` a plain link). Without the script
  every action is a plain form posting with its `tab`, redirected (303) back to `categories?tab=…` with a notice code
  (`notices.MESSAGES`, `cat_*`, `rule_*`, `suggestion_*`, `income_sorted`) or a count (`recategorized=N`,
  `sorted=N`). The script (no inline script: CSP) switches tabs without a reload (`history.replaceState`), sends the
  forms with `fetch` and swaps `#cat-root` from the page the redirect answers with (a refused one shows its
  `{"error"}`), tests rules as they're typed and opens forms as sheets on a phone. Every request carries `as_user`
  (its `api()`, and a hidden `as_user` in the GET forms).
- **B. The lists** (`#panel-spending`, `#panel-income`; `table.cat-table`, `tr.cat-row[data-category]`): each
  category of that kind, built-in and the person's own, with a colour dot, **this month's total** (spending: what
  the Overview counts as spend in it this calendar month; income: what it counts as income), **transactions in the
  last 12 months** (any direction) and **rules pointing to it** (theirs and the built-ins), and a ⋯ menu. A
  built-in says **Built in**. Sorts (`sort=name|total|use`) as links. Tapping a row (or its name) opens
  `transactions?category=…`. **Add a category** (`#add-spending`, `#add-income`: a `<details>` sheet) posts
  `custom-categories` with the tab's kind checked and a way to switch.
- **C. The ⋯ menu** (`details.row-menu`): **Colour** (`category-colour`: `name`, `colour` a key of the kind's range,
  empty = default; a built-in's in `category_prefs`, the person's own in `custom_categories.colour`); **Rename** (the
  person's own, `category-rename`: `id`, `name`); **Merge into…** (`category-merge`: `name`, `into`, a category of
  the same kind; the person's own is then deleted, a built-in hidden); **Move to Income / Spending** (the person's own,
  `category-kind`: `id`, `kind`; its rows keep the name); **Hide from menus** (built-ins only, `category-hide` /
  `category-show`: hidden ones stay valid on old rows and their rules still work, the menus and the AI just stop
  offering them; **Show hidden (n)** lists them); **Delete** (the person's own, `custom-category-delete`: `id`,
  `move_to` — Uncategorized by default; its rules go with its rows, or are deleted when the rows go to
  Uncategorized). Rename, merge and delete update every column that stores a category name —
  `transactions.category`, `category_rules.category`, `skipped_duplicates.category`,
  `category_suggestion_dismissals.category` — in one transaction (`recurring_overrides` stores a merchant, never a
  category; the recurring list's category comes from the rows, so it follows).
- **D. Rules** (`#panel-rules`, `table.rules-table`, `tr.rule-row[data-pattern]`): every rule, the person's first
  (`id="rule-N"`), then the built-ins (**Built in**; "(yours is used)" when one of theirs has the same text and
  type), each by category in the cascade's order: match text, match type (exact / starts with / contains), category,
  kind, **how many live transactions it matches** and **when it last matched** (theirs: `last_matched_at`; a
  built-in: the newest row it categorized). Search (`q`: text or category) and chips (`who=mine|builtin`,
  `kind=spending|income`, `rule_category=…`) are links / GET forms. **Add a rule** (`#add-rule`, `category-rules`,
  as before) and **Edit** (`details.rule-edit`, `category-rule-edit`: `id`, `pattern`, `match_type`, `category`,
  `recategorize`; only that rule changes; another of theirs with the same text and type is refused). **Test**
  (`category-rule-test`, GET: `pattern`, `match_type`, `category`, `rule_id?`) never writes: the first 10
  transactions the rule matches (newest first, each with its category now and the one the rules would give it),
  how many it matches and how many saving with **Also re-categorize existing transactions** would change ("will
  change N", worked out by `rule_changes` with the unsaved rule in place — the same rows saving changes). JSON for
  the script, else the Rules tab with the results under the form. **Use my own instead** (`category-rule-copy`:
  `pattern`, `match_type` of a built-in) copies it into the person's rules and opens it (`edit=N`); theirs wins.
- **E. Suggestions**: worked out each time from `category_source = 'manual'` rows, never stored: a merchant (the
  description's first two words that aren't reference numbers, `merchant_of`) set by hand to the same category
  **3 times** or more, that their rules don't already give and that they haven't dismissed — "You set AMAZON MKTPL to
  Shopping 3 times — make it a rule?" (a "starts with" rule on the descriptions' common beginning).
  **Make rule** (`category-suggestion-make`: `merchant`, `category`) / **Dismiss** (`category-suggestion-dismiss`:
  stored per person in `category_suggestion_dismissals`, by merchant and category, for good). The count still
  **Uncategorized** at the top: on Spending, the rows the Overview counts as spending, linking to
  `transactions?category=Uncategorized&flow=expense`; on Income, those it counts as income, a button to Sort my income.
- **Sort my income** (Income tab, `category-sort-income`, POST): writes nothing — runs the person's rules, the income
  built-ins, then the AI (the income list) over money in on checking/savings (not transfers) that is still Other
  income, Income or Uncategorized, and lists what would change (`#sort-income-plan`, each ticked). The AI is asked
  with no write transaction open. `category-sort-income-apply` changes only the ticked rows (`pick`), each to the
  category listed with it (`to_N`, with its source and rule), and only rows that are still the person's sortable
  income.
- **F. Colours**: section 9.
- **G. Phone** (≤ 760 px): the tabs stay at the top; category and rule rows are cards (the app's phone table
  pattern); Add, Edit and the ⋯ menu open as full-width sheets from the bottom (`position: fixed`) with 44 px touch
  targets, a dimmed backdrop, Close and Esc; nothing scrolls sideways at 390 px (the chips wrap). At 1280 px the ⋯
  menu and Edit open as small panels under their buttons; no sideways scroll either.
- Today's routes keep working: `custom-categories` (now with `kind`, default spending), `custom-category-delete`
  (now with `move_to`), `category-rules`, `category-rule-delete`.

## 10. Manual entry, CSV import, CSV export

- **Manual entry** (Upload → Statements, the **Add by hand** tab): one transaction; blank category →
  "Uncategorized" (no LLM call on an interactive form).
- **CSV import** (CSV files in the Upload → Statements drop zone, one request per
  account chosen in their rows; `POST transactions-import-csv`): several files per request, each at most
  20 MB (`MAX_CSV_MB`), each recorded as one `csv_imports` row whatever happens.
  The file sits in `PENDING_DIR/<user>/csv-imports/` only while importing (a
  leftover shows in Storage).
  - Required columns: Date, Description, Amount (or both **Debit** and
    **Credit**), plus Account unless an account is picked on the form. A missing
    column rejects the whole file. Unknown columns are ignored; Description is
    used, never Merchant.
  - **Header row:** the first row, unless it lacks the required columns: then
    the first of the top 30 rows that has them (`HEADER_SEARCH_ROWS`), which skips
    a bank's own lines above the header ("Name:", "Card:", "Time period of
    report:"). The form's optional **Header row** and **Data starts on row**
    (`header_row`, `data_row`; 1 = the file's first row, blank = worked out) set
    them; rows between the two are ignored, and blank rows anywhere are skipped.
    "Show the file's first rows" parses the top of the chosen file in the
    browser (quoted cells kept whole, so the numbers match) and a tap on a row
    makes it the header. When no header is found, or the chosen row lacks the
    columns, nothing is imported and the result carries `needs_rows` and
    `preview` (the first 15 rows, numbered, cells cut to 60 characters): the page
    shows them to choose from and resubmits that file with the rows. Row numbers
    in errors are the file's own.
  - **Date column:** "Date" wins; else a single column containing "date"; else
    the one containing "trans"; else the page asks which to use and resubmits
    that file (the header is searched for again when a picked column isn't on
    the first row). Dates are normalised to ISO; an unreadable date fails that row.
  - **Saved layout** (`accounts.csv_layout`, migration 0030; JSON `header_row`,
    `data_row`, `date_column`, `debit_credit`): after a CSV for one picked account
    imports, the result carries the `layout` it used (the date column only when
    the file had several date-like columns) and the drop zone offers **Remember
    this layout for <account>** (`POST account-upload-prefs` with `csv_layout`;
    checked by `upload_page.clean_layout`: a header row from 1, a data row below
    it or none, a column name of at most 200 characters). A later import for that
    account fills in what the request leaves blank from it: the header and data
    rows as a pair (giving either overrides both) and the date column on its
    own; `saved_layout=0` imports without it. Each result says `layout_source`
    (`saved`, `given` or `auto`); the page shows "Using <account>'s saved layout
    · change" before sending, and a file the saved layout doesn't fit offers
    "Try without the saved layout". Cleared with `clear_csv_layout=1` there or on
    the account's page (**Uploads**: also **Skip the PDF confirmation step for
    this account**, `upload_prefs_form` marks the group).
  - **Debit/Credit:** the column gives the direction (checking/savings: debit
    out, credit in; credit card: debit = purchase, positive; credit =
    payment/refund, negative). Both or neither filled is a row error.
  - **Status column** (optional): only "posted" or "cleared" rows (any case) are
    imported; others are counted as skipped.
  - Duplicates (same account, date, amount, description — earlier rows of the
    same file included) are skipped and listed.
  - Blank-category rows go through section 9 in one batch.
  - Results show in each file's row of the drop zone; Upload history (section 13)
    shows account(s), the period (first–last date), the count and a status chip;
    admins get a read-only debug page. A CSV import can be deleted
    as a unit (section 11).
  - A bank's QFX/OFX download goes to the statement upload instead (section 4a): it
    becomes a statement, with the account number and closing balance from the file.
- **CSV export** (Transactions page) exports exactly what the filter form holds,
  streamed line by line (`csv_export.stream`, shared `app/common/csv_export.py`).
  Text cells starting with `= + - @` (or tab/CR) get a leading `'` so
  spreadsheets don't run them as formulas (`csv_export.guard`); the file is byte
  for byte what it was.

## 11. Account management, deleting, restoring, purging

- **Notes** (`accounts.notes`, migration 0033; ≤ 4000 characters, empty → NULL): `POST account-notes {id, notes}`
  (the person's own account; 404 otherwise; 400 longer), shown at the top of the account's page (line breaks
  kept, never as HTML) with **Add notes** / **Edit notes**. The Accounts list shows the notes under the name
  (`.acct-notes-preview`: 📝 and the text, line breaks kept, cut to three lines, a link to
  `account?id=…#account-notes`, `title` = the first 300 characters). `width: 0; min-width: 100%` keeps them out of
  the column's size, so they wrap inside the cell and never widen the table.
- Setup → Accounts: "+ Add account" (collapsed, at the top), then the list with
  type, bank, last 4, preferred upload method, Archive/Unarchive and Delete; the
  **Expected statement** group on Add account and Edit details and the **Next
  statement** column are section 27.
- Transactions → **Accounts** tab (`transactions-accounts`): every live,
  unarchived account with its **latest transaction** (newest live transaction
  date, "—" when none), transaction count and preferred upload method, oldest
  first so the accounts due a new statement are at the top; links to the
  account's transactions and to Upload (`uploads?account=<id>`: that account
  picked); a **Next statement** column for the owner (section 27).
- **Edit details** (account page): name, bank, last 4 (sanitised server-side to at
  most four digits). Names are read live everywhere, so a rename needs no
  re-import — but a multi-account CSV's Account column matches today's name.
- **Preferred upload method** is advisory: a mismatched file is marked in the drop
  zone, nothing more. Stored `both` / `pdf` / `csv` / `qfx` (CHECK, migrations
  0014 and 0028; `_sanitize_upload_method` turns anything else into `both`), shown
  in the menus as "Any (PDF, CSV or QFX)", "PDF only", "CSV only", "QFX / OFX only"
  and in the lists as "Any", "PDF only", "CSV only", "QFX only". Set on Add account,
  Edit details and the Upload form's new-account fields; an account created from a
  QFX file starts as `qfx`. The nudge (`static/pages/upload-logic.js` `mismatch`): a
  file in the drop zone (PDF, QFX by `.qfx`/`.ofx`/`.qbo`, or CSV, by its name) whose
  chosen account prefers another type gets a small "not this account's usual type"
  mark in its row (its title names the preferred type), never a dialog or a block;
  `both`, "Match by account number", a CSV's own Account column and a new account
  never do.
- **Website** (optional, editable on Add account and Edit details): the bank's
  login or statements page. Only `http(s)://` addresses are kept (`https://` is
  added when no scheme is typed; `javascript:`, `data:` and the like are
  dropped); blank clears it. Shown as an "Open ↗" link, opening in a new
  window (the phone's browser in the Home Assistant app), on Setup → Accounts,
  the account page and Transactions → Accounts.
- **Archive** hides an account from the default list and current-period
  dashboard; one click to reverse.
- **Soft delete with a 30-day grace period** for a statement, a CSV import (its
  transactions with it), a transaction, a utility bill, a toll statement (its
  passes with it), an account (its live statements and transactions with it;
  refused while one is processing) and, for the admin, **Wipe all my data**
  (everything the acting user owns, utility bills and toll statements included). Rows deleted together share
  one timestamp, so Restore brings back exactly that batch.
- Destructive actions show counts first and need something typed (the account
  name, the file name, the user's display name, or the word `delete`).
- **Recently deleted is admin only**: the nav item, the page, every Restore,
  **Purge** (erase now) and Wipe all my data. Everyone can still delete; the
  confirm pages say the admin can restore it within 30 days. The admin uses the
  user switch to restore someone else's items.
- A daily sweep (`app/purge.py`) erases anything past 30 days, with its PDFs; a
  PDF shared by two utility bills stays while either still exists; an account is
  only purged once nothing live points at it (and its statements' PDFs go with
  it). A purged statement or CSV import takes all its soft-deleted transactions.
  Files are removed only after the rows' deletion is committed.
- A restore brings back only what was deleted with it (one stamp), and is refused
  while the item's account is deleted.

## 12. Tech stack and data

- Python 3.13, FastAPI, Jinja2 + htmx 2, raw `sqlite3`, poppler's
  `pdftotext`/`pdftoppm`, stdlib `urllib` (the AI providers) and `csv`. Dependencies are
  pinned in `requirements.txt`; add one only when the stdlib can't do it.
- SQLite in WAL mode with `busy_timeout` (5000), `foreign_keys` and `synchronous=NORMAL`
  on every connection (`get_db()` = `db_core.connect` from the shared
  `app/common/db_core.py`, connection class `db._Connection` =
  `db_core.ClosingConnection`); `with get_db() as conn` commits and closes.
- **Migrations:** `migrations/NNNN_*.sql`, applied in order at startup and
  recorded in `schema_version` (each file inserts its own row). Never edit an
  applied migration — add a new file. Each file runs in one transaction
  (`BEGIN IMMEDIATE … COMMIT`; its own `PRAGMA foreign_keys` lines are applied
  around it), so a failure leaves the database as it was; a migration that
  leaves foreign-key violations is rolled back and not recorded. Before the
  first pending migration a copy is kept as `finance.db.pre-NNNN` (latest only).
  The newest, **0032**, gives categories a kind and the Categories page its data (section 9):
  `custom_categories.kind` (TEXT NOT NULL DEFAULT 'spending', CHECK spending/income) and `colour`,
  `category_rules.last_matched_at`, `category_prefs` (per person: a built-in's `hidden` and `colour`) and
  `category_suggestion_dismissals` (user, merchant, category); it renames the category "Income" to "Other income" in
  `transactions`, `category_rules` and `skipped_duplicates`, and drops a person's own category named like a new
  built-in. **0031** added a credit card's payment due day (`accounts.payment_due_day`,
  `payment_due_set_at`) and the tables of the card payment and subscription change notifications
  (`notify_prefs`, `payment_dismissals`, `payment_reminders`, `subscription_dismissals`,
  `subscription_alerts`; sections 29–31). **0030** added `accounts.csv_layout` (TEXT, JSON; NULL = none
  saved) and `accounts.skip_confirmation` (INTEGER CHECK 0/1; NULL = never chosen): what the Upload page
  remembers per account (sections 4, 10).
- Dates are ISO text so string order is date order; legacy non-ISO dates are
  normalised at startup.
- Ollama is usually plain HTTP on the LAN, so statement page images cross the
  local network unencrypted; point its address (Admin → App settings) at an HTTPS
  reverse proxy if that matters. Cloud providers are HTTPS.

## 13. User interface

- **Transactions page.** Nothing is queried on a plain page load. **Search** (or
  Enter) runs the query with whatever the form holds and always sends
  `searched=1`, so "All accounts" with nothing else set shows everything; links
  arriving with a filter (dashboard drill-downs) run at once. Filters: note text,
  description contains, account, category (grouped Spending / Income, section 9), money in / money out (account-type
  aware, matching the dashboard; the quick filter **All income**, `#quick-all-income`, is `flow=income`: money in on
  checking and savings), excluded (show all / excluded only / hide
  excluded; with money in or out, "excluded only" shows the excluded rows of
  that direction), date range, amount range. CSV export follows the same
  filters. A running total of
  what's shown. Per row: category (with save-as-rule), exclude, note, "find
  recurring" lookup, link to the transfer partner. **Select multiple…**
  (collapsed): categorize, exclude, un-exclude, delete; a bulk action returns to
  the same filtered view. The form has no submit button on purpose — a form's
  only submit button is triggered by Enter in any field (it once silently fired
  Export).
- **Six sections.** The nav has Home, Transactions, Upload, Bills, Reports, Setup
  and (admin only) Admin; each page has a tab bar for its section:

  | Section | Tabs | Pages |
  |---|---|---|
  | Home | Overview · Compare | `dashboard`, `dashboard-compare` |
  | Transactions | All · Transfers · Recurring · Accounts | `transactions`, `transfers`, `recurring`, `transactions-accounts` |
  | Upload | Statements · Review · Utility bill · toll statement | `uploads`, `review` (Back returns to Statements), `utilities?tab=upload`, `tolls?tab=upload` (each with its history) |
  | Bills | Utilities (Dashboard · Compare) · Tolls (Dashboard · Compare · Analyze) | `utilities`, `utility-comparison`, `tolls`, `toll-compare`, `toll-analyze` |
  | Reports | — | `reports`, `report` |
  | Setup | Accounts · Categories · Settings | `accounts`, `account`, `categories` (tabs Spending · Income · Rules, section 9a), `my-settings` (the person's own settings: My reminders, section 27; Card payments and Subscription changes, section 31) |
  | Admin | Storage · Query · Users · Recently deleted · AI usage · App settings | `admin-storage`, `recently-deleted`, `ai-usage`, `settings` |

  A page's section comes from its `active_page` (utilities/tolls pages count as
  Upload on their upload tab, Bills otherwise). URLs are unchanged.
- **Staying in Upload.** Debug, review and PDF pages of an upload belong to the
  Upload section, and their Back link returns to that upload page (Statements,
  Utility bill or toll statement). Actions on an upload — upload, delete,
  resolve, restart — come back to the same upload page, never another one. The
  Upload nav item reopens the upload page used last (remembered per browser).
- **Upload → Statements** (`uploads_list.html`, `static/pages/uploads.js` with the pure helpers in
  `static/pages/upload-logic.js`, server parts in `app/upload_page.py`), top to bottom:
  - the overdue-statements notice (section 27, `_statements_due.html`), then the card payments due notice
    (section 30, `_payments_due.html`);
  - the **accounts strip**, inside a fold (`<details id="accounts-fold">`, **closed by default**; its summary is
    "Accounts N" plus "k overdue · m with a missing month", recounted by the script after a refresh; whether it
    was left open is remembered in this browser, `localStorage` `finance.accountsFoldOpen`, guarded; no fold at
    all with no accounts) (`_accounts_strip.html`, also `GET uploads-strip`): a card per live, unarchived
    account — name and last 4, "up to Sep 2026" (the newest of its uploaded transactions' dates — from a
    statement or a CSV import, never typed in — and its statements' `period_end`), a gap warning
    (`missing_months`: with an expected date, each cycle Ek-1 < date ≤ Ek between the first upload and the
    latest cycle with no uploaded transaction, the latest cycle itself being the overdue notice's; without
    one, each calendar month with none between the first and the newest month that has one; at most 12
    months back; "Aug missing", "Jul, Aug missing", "3 months missing"), "Overdue N days" / "Due today" for
    the owner (section 27), the preferred method and **Upload** (a link to `uploads?account=<id>`; the script
    instead picks the account and opens the picker with `accept` set to its type, then puts the full list
    back). Wraps on a wide screen, scrolls sideways on a phone;
  - tabs **Upload files** · **Add by hand** (`role="tablist"`, arrow keys; without the script both parts show
    one after the other), each with one line of help and a **How this works** disclosure (the CSV columns,
    the sign rules, what happens to a PDF, QFX notes);
  - the **drop zone** (`#drop-zone`, a label for the file input, made `role="button"` with Enter/Space by the
    script; on phones a big **Choose files** button): PDF, QFX/OFX/QBO and CSV files together, by drag and drop
    or the picker. Each file becomes a row (`#file-list .file-row`): type badge (by name), name, size, its
    account (`upload-logic.guessAccount`: an account picked above the zone; else for QFX "Match by account
    number"; for a CSV whose header (read in the browser) has an Account column "From the file's Account
    column"; for a PDF the one account whose last 4 digits are in the file name, else the account used last
    time (`localStorage`, per acting person, guarded), else "Pick an account"), a menu to change it (with
    **+ Create new account…**, created first on Upload), the not-usual-type mark and ✕. Per-type options show
    only while a file of that type is listed: **Skip the PDF confirmation step** (its starting state is the
    PDFs' accounts' saved choice; once changed, **Remember this for …** saves it per account and the upload
    sends it), the QFX note, and for CSVs the saved-layout chip and **Header and data rows** (the preview and
    tap picker). **Upload** (`#upload-button`, kept at the bottom of the screen above the phone's menu bar
    while files are listed) sends statement files per chosen account to `upload` and CSVs per chosen account
    to `transactions-import-csv`; each row shows queued → reading → done with counts / needs review /
    awaiting confirmation / error, and its own question (QFX account, CSV date column or rows). Status
    changes are announced (`#upload-announcer`, `aria-live`). When every file has an outcome, one summary
    card (`#upload-summary`: "3 files · 2 statements, 1 CSV · 412 transactions · 9 duplicates skipped · 1
    needs review", updated as PDFs finish) with **Review now**; the history and the strip are fetched again
    in place — no page reload. Without the script it is a plain multi-file form posting to `upload`
    (section 4);
  - **Waiting for you** (`#upload-waiting`): statements awaiting confirmation (Open PDF, Confirm), needing
    review (Review) or failed (Restart for a PDF, Delete), newest first, at most 8 and "and N more"; pinned
    above the history whatever its filters. A failed CSV import isn't listed (nothing to do but import again);
  - **Upload history** (`_upload_history.html`, also `GET uploads-history`, the fragment the page swaps in):
    statements (PDF and QFX) and CSV imports in one list (`upload_page.unify`), newest first, nine
    columns — file with type badge, account, uploaded (the date; the time in its tooltip), period,
    transactions, **money in** and **money out** (both sortable, `h_sort=in|out`; for statements and CSV
    imports alike, from the account's point of view: a card's payments are money in and its purchases money
    out, a mixed-account CSV adds each account up its own way; "—" with no transactions), status chip with the same actions as before (Open PDF, Confirm, Review, Re-extract,
    Restart; a statement row still polls and swaps itself, `_statement_row.html`), Delete and the admin's
    debug link in one cell, so it fits a 1280 px window. Filter chips (buttons with `aria-pressed` in GET
    forms: `h_type` pdf/qfx/csv, `h_status` waiting/processing/done/error, `h_account`), sort and paging
    (`TableView`, prefix `h_`) are all in the address and work without the script; the script fetches the
    same address from `uploads-history` and keeps the page's address in step. Phones show the rows as cards.
- **Themes:** midnight (default), slate, daylight and auto (Daylight on a light
  device, else Midnight), shared with the other household apps: the colours come
  from `static/common/themes.css` (`static/style.css` adds the green accent and
  Finance's own colours), and `static/common/theme-boot.js` applies the saved
  `theme` in `<head>` before paint (also in `pdf_layout_embed.html`). The old
  `sandstone` maps to daylight. Pickers in the sidenav and the phone **More**
  panel (`HouseholdTheme.bindSelect`, from `static/base.js`). The collapsed
  sidenav keeps its own `navCollapsed` key and `nav-collapsed` class, re-applied
  in `<head>` by `static/nav-boot.js`.
- **No inline scripts** (CSP `script-src 'self'`). `base.html` loads
  `static/common/theme-boot.js`, `static/nav-boot.js` and `static/htmx.min.js` in
  `<head>`, and `static/base.js`, `static/common/ui.js` and `static/ui.js` at the
  end of `<body>`. `static/base.js` holds every page's own behaviour (the user
  switches, the phone More panel, the Upload nav memory, the sidenav collapse,
  the theme pickers, the re-extract dialog, the bulk actions) and delegated
  replacements for the old `on…` attributes: `form[data-confirm]`,
  `select[data-autosubmit="<names to disable>"]`, `select[data-go]`,
  `select[data-click-sibling]`, `select[data-go-param]`, `[data-export]`,
  `fieldset[data-for-type]` (shown only while the form's `type` menu has that value: Add account's Payment due),
  `form[data-enter-clicks]`. Page scripts are `static/pages/confirm-text.js`,
  `resend.js`, `dashboard.js`, `settings.js`, `pdf-view.js`, `toll-upload.js`,
  `utility-upload.js`, `upload-logic.js` and `uploads.js`, with the
  server's values in `data-*` attributes (JSON through `tojson`). The saved-report
  id after a Query save is a hidden `data-saved-report-id` span that
  `static/query.js` applies; the Query variables box listens for the custom event
  `q-def-type-change` sent by `query.js` (it was an htmx trigger filter).
- **Navigation:** the sidenav collapses to icons on desktop; on phones it's a
  fixed bottom bar with Home, Transactions, Upload, Bills, Reports and **More**
  (Setup, Admin for the admin, "how the app sees you", theme, version).
- **Tables:** every table sorts by clicking a header (dates, numbers and text
  detected per column; phones get a sort select). Long histories (statements,
  CSV imports — one Upload history —, utility and toll uploads) are sorted and paged on the server
  (10/20/50/All, state in the URL with a per-table prefix).
- **Nothing stays stuck:** Back/Forward loads the full page, polling refreshes
  whole rows, a failed request shows a "Reload page" banner, a bfcache-restored
  page reloads.
- Text inserted into HTML from JavaScript goes through `escapeHtml`
  (`window.escapeHtml`, set by `static/ui.js` from the shared
  `static/common/ui.js`'s `UI.escapeHtml`, which also escapes quotes).

## 14. Operational discipline

- Bump `config.yaml`'s `version` on every rebuild (Supervisor compares it as a
  string); it also busts static-file caches and shows in the sidenav, which tells
  "not redeployed" apart from a real bug.
- Run `python3 -m pytest` (in `finance/`) before every release; add a test for
  every fix.
- Commit to git with a message saying why; the history replaces the old
  round-by-round notes.
- If financial data is ever pushed to HA as sensors: aggregates only.

## 15. Utilities (separate from finance)

Utility bills never touch accounts or transactions (no matching a bill to its
checking-account payment).

- **Data:** `utility_bills` — type (electric/gas/water), provider, exact billing
  period dates (cycles don't follow calendar months), usage and unit, cost
  (including every pass-through fee, which aren't itemised), due date, last 4,
  and the same lifecycle columns as statements. Electric bills also have
  `electric_meter_details`: grid import, solar export, net delivered and net
  generated, each on-peak / off-peak / total, plus on/off-peak rate and charge.
  Total solar generation never appears on a bill and isn't modelled.
- **Upload:** provider chosen on the form (Xcel Energy / Aurora Water), several
  PDFs, same size/type limits and queue as statements. A PDF with no amounts, or
  that never names the chosen provider in full ("xcel energy", "aurora water"),
  is rejected before the vision call.
- **Parsing:** the vision pass extracts the bill(s); one Xcel PDF can hold
  electric and gas and becomes two rows sharing the file. Seasonal rate changes
  are summed into one bill; Aurora's tiers are stored as totals. Each bill's cost
  must be printed in the PDF text — and for dual-fuel the combined total too — or
  the bill waits for review.
- **No bill lost silently:** the AI's `utility_type` is read with its usual variants
  ("Natural Gas", "Electricity"…; `utility_vision.utility_type_of`); an entry it lists
  without a billing period or total is recorded as skipped. When the PDF text shows a
  utility's charges ("Natural Gas Service/Charges" or a figure in therms; "Electric(ity)
  Service/Charges" or kWh) but no bill of that type was read, or an entry was skipped,
  every bill from the PDF waits for review with that note (`missing_bills`), even with
  Skip the confirmation step.
- **Meter table from the text** (`parser/utility_meter.py`): the twelve meter
  rows ("On Peak Delivered by Xcel" … "Net Generated by Customer") are also read
  from the PDF's own text (pdftotext), each row's USAGE (the number before
  "kWh"); a row printed twice with different figures is ignored. A printed figure
  replaces the AI's; missing or inconsistent ones follow the meter arithmetic
  (net delivered = import − export when import is larger, else 0; net generated
  = export − import when export is larger, else 0; total = on + off), never
  over a printed one. What changed is stored in `utility_bills.corrections` and
  listed on the review page. A missing usage takes the grid-import total.
- **Confirmation:** unless "Skip the confirmation step" is ticked at upload
  (`needs_confirmation` 0; bills from before count as confirmed), every bill
  ends `pending_review` with `review_status` clean and no message — "Awaiting
  confirmation" in the history, with Open PDF, **Check & confirm** (the review
  page, titled Confirm) and **Re-extract** (the same dialog as statements: notes
  sent to the AI, the upload read again, the list reloads). The PDF is kept
  until every bill from it is confirmed.
- **Duplicates:** same file hash; the same provider/type/period/last-4 already
  live; or listed twice in one PDF. All duplicates → the upload fails and keeps
  its PDF. Restart first removes what the failed run saved.
- **Review** (`utility-review`): confirm or correct the values (meter details
  included), or Re-extract with notes; resolving deletes the PDF once no other
  bill from it is waiting.
- **Tabs:** Dashboard (default; provider/type/period filters; electric with the
  full meter detail, gas and water usage and cost; re-polls while anything is
  processing), Upload (form + paged, sortable history with status, delete, admin
  debug), Compare (gas/water charts with a table fallback, electric table, two
  chosen months side by side with deltas; unconfirmed bills included and marked).

## 16. Recurring charges

- Money out only. The unit is a **series**: one merchant family on one account
  at one amount (a merchant taking two amounts each month shows as two lines).
- Merchant key: digits, punctuation and masked numbers stripped, first 32
  characters; on one account a specific key (3+ words or 20+ characters) that is
  a word-prefix of another joins its family.
- Amounts: exact repeats anchor a series; others join within 20% or $3; the rest
  cluster (a variable bill shows a range).
- Cadence: weekly (7 ± 3 days), monthly (30 ± 6), quarterly (91 ± 12), annual
  (365 ± 20); at least half the gaps one period and 80% fitting; skipped periods
  (2–3) allowed except weekly.
- 3+ charges on a cadence = recurring; 2 = "possibly recurring" (confirm or
  dismiss), listed below the recurring charges (then Dismissed). Detection runs at query time; nothing is
  stored per row.
- Overrides (`recurring_overrides`) per merchant family or per amount series
  (series wins): mark recurring (even from one charge), dismiss, back to
  automatic. "Find recurring in all transactions" re-scans; each transaction has
  a lookup modal.
- Filtering to one card gives the card-migration view: recurring charges on that
  card and, separately, every merchant that ever charged it.
- A totals card groups active charges by cadence with per-month and per-week
  equivalents.
- **Subscription changes** (price changes and new subscriptions, with Dismiss) sit above the lists for the
  owner (section 29), narrowed to the account when one is picked.

## 16a. In-app PDF viewer

- No page links to a raw PDF: "Open PDF" opens `pdf-view` in an in-page modal (or
  as a page), because the HA phone app hands a new-tab link to a browser with no
  session. Pages are PNGs rendered at 200 DPI by `pdf-page`.
- Highlights what was read, on every page where printed, lists those pages, and says so when a figure isn't
  found: a statement's money in (green), money out (red) and opening / closing balance (purple); a bill's total
  (blue), usage (teal, the number as printed, commas ignored) and period start, period end and due date (amber;
  each date in its usual printed forms — 12/05/2026, 12/5/2026, 12/05/26, Dec 5, 2026, December 5, 2026,
  5 Dec 2026); a toll statement's Grand Totals (blue). Figures shown, not looked for: a statement's
  **Transactions** count and period; a toll statement's **Passes**, what they add up to and how many the
  readings disagree on (with the pre-selected choices). Search box.
- **Confirm bar** (`_resolve`'s `state`, `notice`, `confirm`, `review`), the same for the three kinds, for the
  owner while the document waits: the badge, why it needs review, **Confirm — matches the PDF** and the check
  page's link. Statement: `statement-confirm {id}` while awaiting confirmation (a note when transactions still
  need review); needs review → only **Review**. Bill: `utility-resolve` with the values as read as hidden fields
  (meter details included), awaiting or flagged, when it has a cost and both period dates (otherwise only the
  link). Toll statement: `toll-resolve {id}` — the pre-selected reading of each pass the readings disagree on,
  said in a note; a Grand Totals difference is noted as acknowledged. Embedded, the form targets `_parent`; when
  the page holding the modal has `form[data-review-form="<kind>:<id>"]` (the document's own check page),
  `pdf-view.js` closes the modal and submits that form instead, so the person's edits are what is confirmed.
- The toolbar (figures, search, Confirm) is a sticky header; page-jump links land
  below it.
- Pinch-to-zoom (1×–4×) is handled by the page itself — the viewer is often
  several iframes deep, where native pinch is unreliable; one-finger scrolling
  pans.

## 16b. Dashboard and Compare

- Periods: this week, this month (default), last month, this year, last year, all
  time, a specific month or year; optional account filter.
- Income (checking/savings inflows, whatever their category) and Spend (account-type aware, a card's Refunds a
  negative spend; transfers and excluded rows out; section 9's counting), with drill-down into Transactions.
- **By category** splits Spend; **Income by category** (`#income-by-category`) splits the Income total the same
  way — each category (Uncategorized included) with its amount and share, largest first, adding up to the total,
  each row opening `transactions?category=…&flow=income` with the period. Each table has a share bar and colour dots
  in the categories' colours (section 9).
- **Compare** (`dashboard-compare`): two months or two years side by side, income
  and spend by category (each with its colour dot), with change and percent change.
- Above the filters: the overdue-statements notice (section 27) and the card payments due notice (section 30).
  Below Income and Spend, before By category: **Subscription changes** (section 29).

## 17. Non-goals and open points

- Not planned: bank logins or aggregators, budgets or forecasting, OCR for
  scanned PDFs, a general-purpose bank-CSV parser, itemised utility fees, total
  solar generation, linking tolls or bills to bank transactions.
- Open: the confirm page has no "numbers don't match" outcome (fix rows through
  Transactions or Review); recurring and toll-trip constants are tuned on limited
  real data.

## 18. toll statements (separate from finance and utilities)

### 18.1 The statement

A summary block and, per device ("Transactions For Device # … Plate #
PLATE-ST"), one line per pass: date/time, agency, road, plaza, lane, direction,
a Toll Status column (read past, never stored) and a positive amount. The plate
is split on its last hyphen (plate, state). The only summary figure used is
**Grand Totals** (its absolute value); Total Tolls, Previous Balance,
Adjustments and Payments are ignored. A pass line whose amount is negative or
$0.00 is an unparsed line.

### 18.2 Pages

Nav item **Tolls**: Dashboard, Upload, Compare and Analyze tabs; Review and admin
Debug per statement; PDFs through the viewer (`kind=toll`).

### 18.3 Data

`toll_statements` (same lifecycle columns as utility bills, plus the printed
Grand Totals in `total_tolls_printed`), `toll_transactions` (one per pass, with a
`dedupe_key`), `toll_devices` (found on statements; the plate follows the newest
statement), `toll_cars` (created by the person; devices are assigned to them),
`toll_trips` (a cache, rebuilt), `toll_patterns` (tags), `toll_pattern_groups`,
`toll_trip_overrides` (manual per-trip choices, keyed so they survive rebuilds).

### 18.4 Parsing and checks

Two readings are compared: the deterministic text reader
(`toll_deterministic.py`; every date-and-time line it can't parse is recorded as
an unparsed line) and the vision reader (asked for date and time as printed, with
AM/PM; the 24-hour conversion happens in code). AI lines filed under a car with
no device and no plate continue the heading above them. Checks ($0.005
tolerance): the passes agree (device, moment, amount) and so do the cars; no
unparsed lines; the passes add up to Grand Totals; both readings read the same
Grand Totals; per-device subtotals match when printed. All pass → `complete`
(PDF deleted); otherwise `pending_review`, each failed check listed with its
numbers, and held passes count nowhere until confirmed. Duplicates: the same file
is refused; a pass another live statement already holds (same device, moment,
road, plaza, lane, direction, amount — plate ignored) is skipped and counted; all
duplicates → error, PDF kept.

### 18.5 Upload tab, devices and cars

Upload form and paged history (period, cars, passes, the passes' total against
the printed Grand Totals, status actions). **Cars** and **Devices** sections,
collapsed, with counts (unassigned devices highlighted). Devices are added
automatically; cars are created, renamed, archived and deleted by the person;
each device is assigned to a car or left unassigned (then shown as itself
everywhere). Deleting a car keeps its devices and passes.

### 18.6 Dashboard

Car and period filters; the total; one row per tag group plus ungrouped tags,
"Not tagged" and the total; by car; a monthly chart; the paged toll list.

### 18.7 Compare

Two months or years with "By group over time" and "By car over time" stacked
charts covering every period between them.

### 18.8 Analyze: trips and tags

A pass within 45 minutes of the previous one, same direction, joins the trip
(per car, or per unassigned device). Suggested regular trips: the same route,
start times clustered within 60 minutes, **more than 30 trips**, on 2+ days of
some week; window = earliest − 15 min to latest + 15 min. Tag or ignore a
suggestion; a tag matches any car, now and in future statements, including a
contiguous part of its route; groups combine tags; a manual per-trip choice beats
the automatic match. The constants live at the top of `toll_trips.py`.

### 18.9 Review and Debug

Review: Grand Totals against the passes, the failed checks, both readings side by
side with a sentence explaining why a pass is missing from one (a different
device, an unreadable line, not in the PDF text, or not returned by the AI);
per pass: deterministic / AI / edit / leave out; up to three passes can be added;
Grand Totals can be corrected. Confirm completes the statement. Debug (admin):
extracted text, both readings, the check table, unparsed lines, timings and a
re-run of the AI.

## 19. Query tab and Reports

### 19.1 Where and who

- **Storage → Query tab** (`admin-storage?tab=query`): admin only. The admin writes read-only SQL over the data of the acting user (themselves, or the user picked in the switch), sees the results, and saves queries as reports. The Storage page has three tabs: Storage (the default), Query and Users (section 20).
- **Reports page** (`reports`, `report?id=N`): in everyone's nav, after Tolls. Anyone can run any saved report; each run uses the data of whoever runs it. For a regular user that is their own data, or the shared data they're using (section 20); for the admin it is the acting user. Only the admin creates, edits, duplicates or deletes reports, runs "Check reports", or sees a report's SQL. A report that fails shows other users a plain "ask the admin" message; input mistakes ("must be a number") are shown to everyone; SQLite's error text only to the admin.
- Writing SQL is desktop-first (wide editor, Reference box beside it); the Reports list and run pages are laid out for phones too (stacked form, results as labelled cards, a sort dropdown).

### 19.2 How a run is kept read-only and scoped (`app/query_engine.py`)

- Every run gets a private in-memory database. The real database is attached read-only, only the acting user's live rows of the registered tables are copied in (one snapshot), and it is detached before the SQL runs. The SQL therefore can't see anyone else's rows or the real file, whatever it says (`main.transactions` just names the copy).
- An authorizer then allows only SELECT, reads and ordinary functions: no PRAGMA, ATTACH, writes, schema changes, `sqlite_master` or `load_extension`. The connection is also `query_only`. One statement per run; it must start with SELECT or WITH.
- **Registry.** `REGISTRY` lists each queryable table with its short description and the rule that scopes it to one user (`reminder_prefs` by its user, `statement_dismissals` by its account's owner). Hidden, never copied: `known_users`, `schema_version`, `sqlite_sequence`, `saved_reports`, `statement_reminders` (a send log) and `user_notify`. A test fails if a table is in neither list, so a table added later stays hidden until registered.
- **Deleted rows never appear.** A row is left out when it or its parent is soft-deleted: statements and transactions of a deleted account; transactions of a deleted statement or CSV import; meter details of a deleted utility bill; toll transactions of a deleted toll statement. `user_id` and `deleted_at` are not copied.
- `transactions_with_account` is a convenience view: live transactions with `account_name`, `account_bank`, `account_last4`.
- `categories` is a view of every category the person has (section 9): `name`, `kind` (`'spending'`, `'income'`, or
  NULL for Payments and Uncategorized), `built_in`, `hidden`, `colour` — the built-ins from the app's code, their own
  from `custom_categories`. Join `transactions.category = categories.name` to group by kind; whether a row is income
  is still its direction. `category_prefs` and `category_suggestion_dismissals` are registered (the person's own).
- **Limits:** 10 s per run unless "No time limit" is on (19.6); SQL up to 20 KB; at most 100,000 rows (cut with a note); a result over 64 MB is refused; single values capped at 10 MB (Python 3.11+). Runs happen in a worker thread, never on the event loop, and never in the Ollama job lock.
- Variables reach SQLite as bound named parameters, never pasted into the SQL.

### 19.3 Query tab

- SQL editor (Run, Ctrl/⌘+Enter, Clear, Tab indents); the last query is remembered per browser.
- **Variables panel.** Every `:name` in the SQL appears with its definition (type, label, default, Allow All) and a value box for this run. A pair `:x_start` + `:x_end` is one period variable `x`. Types are suggested from the name (`account`, `period_start/_end`, `category`, `since`/`*_date` → date, `min_*`/`max_*` → number, else text).
- **Reference box**, docked on the right and minimized by default (open/closed and the last section are remembered per browser), with four sections: **Tables** (every visible table and view, its description, row count for the acting user, columns; Preview runs `SELECT * … LIMIT 100`; clicking a name inserts it), **Dates** (how each date column is stored, with format and grouping snippets), **Variables** (each type, its parameters and a ready-made NULL-tolerant filter), **Tips** (money in/out, dashboard-style exclusions, rounding). Every snippet has an Insert button.
- **Save as report / Report settings:** name (unique, case-insensitive), description, totals on/off and columns to leave out, chart type/X/Y/keep signs, No time limit.
- Paging, page size and sort of a Query-tab result happen in place (not in the URL).

### 19.4 Results (shared by both pages)

- Status line: row count, time, whose data; Download CSV.
- **Pagination** above 100 rows: 100 (default), 250, 500 or All, remembered per browser; First / Prev / "Page 2 of 7 · rows 101–200 of 653" / Next / Last. "All" warns above 5,000 rows.
- Sorting by a header (or the phone sort dropdown) sorts the whole result; empty values last.
- **Totals row** sums every all-number column except `id`/`*_id`/`*_ref` and listed columns, over the whole result, rounded to cents, on every page.
- Money-looking columns (name has amount/total/cost/balance/charge/spent/income/paid/price/money/net, or all values are cents) use money formatting; negatives in red. Text over 200 characters is cut with a click to expand.
- The last result is kept in memory for 10 minutes, per person, acting user, query and values (64 MB overall, oldest dropped first). Paging, sorting, chart and CSV reuse it; for a report whose result expired, the page simply runs it again (a no-time-limit report asks you to press Run).
- **CSV:** the whole result in the current sort, no totals row, formula-injection escaping on text cells (`csv_export.guard`, written by the shared `app/common/csv_export.py`), file `<report-name>-<date>.csv`.

### 19.5 Saved reports (`saved_reports`, migration 0017)

- Columns: name, description, sql, variables_json, totals_json, chart_json, no_time_limit, created_at, updated_at, last_run_at. App-wide, not per user: a user's "Wipe all data" leaves them; the admin DB download/import includes them.
- Report page: the variable form, then results; a normal report runs as soon as it opens with its defaults. Links carry the values (`report?id=3&v_account=5&v_period=last_month`), so they can be bookmarked; the same link opened by another user shows their own data.
- **Starter reports:** Spending by category (account, period), Money in / out by month (account, period), Top 20 merchants (account, period, category), Utility cost by month (period). No toll report: the Tolls tab covers that.
- **Check reports** (admin) runs every report with its defaults on the acting user's data and lists any that fail.

### 19.6 Charts and No time limit

- **Chart** (per report, or tried from the Query tab settings): bar or line; X = one column, Y = up to five numeric columns (default: all numeric ones). Several series sit side by side (bars) or as separate lines, colours by series. Amounts are drawn as positive unless "Keep signs" is on, which draws a zero line with negatives below. Skipped with a note above 500 points. Server-side SVG from `charts.py`.
- **No time limit** (Query-tab checkbox, or a report setting shown as "Can take a while"): the run goes to the background and the page polls every 3 s ("Running… 1 min 12 s"), so no request is held open. Only one runs at a time across the app; starting another says so (your own: cancel it first; someone else's: try again, and the admin can cancel it). Cancel stops it at once; a restart also ends it. A no-time-limit report waits for Run, never runs inline, and a link from another site never starts one. While a long read is open SQLite's WAL can't fully checkpoint, so cancel runs you no longer need.

### 19.7 Write SQL from plain English (`app/sql_assist.py`)

- Query tab only (admin). A box above the editor takes a question ("How much did I spend on dining each month?") and **Write SQL** asks the AI (the text model if one is set, else the model; Admin → App settings) to write the query. "Use report variables" (on by default) asks for `:account`, `:period_start`/`:period_end`, `:category` filters written so NULL means All.
- **Never interrupts a PDF.** Before anything is sent the app checks that no uploaded PDF is being read or waiting; if one is, it says so and offers **Try again**. While the request runs it holds the same lock as PDF parsing, so no PDF starts meanwhile. Only one request at a time.
- **Says "hi" first** (Ollama only): a tiny call that confirms Ollama answers (and loads the model; allowed 2 minutes). If it doesn't answer, the error says so with **Try again**.
- **What the model is told:** every visible table and view with its description, columns and types and the acting user's row counts, their account names and categories, the sign/date/transfer conventions, and the variable patterns. Nothing else of their data, and nothing about other users.
- The SQL that comes back is checked by preparing it against the acting user's copy (all variables NULL). If SQLite rejects it, the error goes back to the model once for a fix; if it still fails the SQL is shown with the remaining error.
- The SQL is put in the editor (with **Undo** to restore what was there) and the variables panel follows; nothing runs until **Run** (or **Run it**). Every failure — busy, no answer, bad JSON, timeout (5 minutes) — offers **Try again**.

## 20. Users tab and shared access

- **Storage → Users tab** (`admin-storage?tab=users`, admin only) lists everyone who has opened the app (`known_users`): name, Home Assistant id, last seen, and whether they're an admin.
- **Shared access.** For each regular user the admin can add one or more other users whose data they may use (`user_access`: viewer, owner, who granted it, when), and remove any of them. Typical use: a household member uses the statements already uploaded instead of uploading them twice. Admins can't be given shared access; they already use the user switch.
- **Full rights.** With shared access the viewer works on the owner's data exactly as the owner would: uploads, CSV imports, edits, confirmations, deletes all land in the owner's data. Nothing admin-only opens up (Storage, Query, Users, Recently deleted and restores, debug pages, report editing).
- **Opens straight into it.** A viewer with shared access lands in the first-granted owner's data (no `?as_user=`). A switch at the top right lists those owners and "My own data"; a banner says whose data it is, with a link to their own. `?as_user=` naming anyone not granted is ignored (they get the data they open into). Removing access takes effect on their next page.
- Reports and everything else follow the same rule, because every route works on the acting user (section 2).
- **Notify** (per person, `user_notify`, the same shape as the other household apps): extra notify services
  (`notify.<name>`, checked by `ha_notify.normalize_service`) the person's reminders and notifications also go to
  (overdue statements, section 27; card payments and subscription changes, section 31), besides the phones Home
  Assistant links to the person. `user-notify-add` / `user-notify-remove`, admin only;
  the text box suggests Home Assistant's notify services when it can be asked.

## 20a. One person's data: export, import, delete

The household's shared design is the repository's `PERSON_DATA_SPEC.md` (§2 for every app, §5 for this one); the
file format, its checks and the id remapping are the shared `app/common/person_data.py`, the dialogs the shared
`static/common/person-data.js`. Finance's part: `app/people_data.py` (tables, duplicates, row checks, delete) and
`app/routes/people_data.py` (the endpoints).

- **Where.** Admin → Users (`admin-storage?tab=users`, `storage_users.html`): a **⋯ Data** menu on each person's card
  (Export their data / Import into this person / Delete their data…) and **Import a person's data…** above the
  list, mounted by `static/pages/people-data.js` (loaded after `common/ui.js` through base.html's `page_scripts`
  block; `person-data.css` through `head_extra`). After an import or delete the page fetches itself again and swaps
  the list in. **Wipe all data** (`/user-wipe`, section 11) stays the soft, undoable wipe and links here for "for
  good".
- **Who may.** Admin only, the real signed-in admin (`require_admin`; `?as_user=` changes nothing), behind the
  ingress-only and cross-site guards (section 1). Every endpoint answers 403 to anyone else.
- **Endpoints** (relative, JSON; errors are `{detail}` — 400/422 with a sentence, 404 for a person not in
  `known_users`, 409 for a wrong typed name, 423 while another import or delete runs or a backup restore is
  swapping the database):

| Method | Path | What |
|---|---|---|
| GET | `api/admin/people/{id}/data` | counts for the dialogs (all rows, Recently deleted included), the export options, what stays, what a delete can't reach |
| POST | `api/admin/people/{id}/data/export` | `{options: {pdfs, deleted, text}}` → the .zip; with PDFs going in, `{job}` |
| GET | `api/admin/people/data/jobs/{job}` | `{state, done, total, filename, error?}` |
| GET | `api/admin/people/data/jobs/{job}/file` | the finished .zip (kept an hour, for the admin who started it) |
| POST | `api/admin/people/data/import` | multipart `file` (up to 2 GB, the backup import's size) → `{token, preview}`; kept an hour |
| POST | `api/admin/people/{id}/data/import/{token}` | `{mode: add\|replace, confirm}` → `{message, added, skipped}` |
| POST | `api/admin/people/{id}/data/delete` | `{confirm, forget}` → `{message, counts}` |

- **The file.** `finance-<person>-<YYYYMMDD-HHMM>.zip`: `manifest.json` (`app: "finance"`, `schema`, counts,
  options, checksums), `data/<table>.json` (rows by column name, as stored, without `user_id`; ids kept so
  references can be remapped), `files/…` (the PDFs still kept, at their path inside the person's folder:
  `x.pdf`, `utility-bills/…`, `toll-statements/…`), `README.txt`.
- **`schema`** is the newest migration number (`migrations/NNNN_*.sql`; 32 today). Newer is refused; older is
  brought up to date by `people_data.UPGRADES` (one step per migration that changes a table below): from 27,
  every statement gets `source = 'pdf'` (`fitid`, `period_start`/`period_end` and `import_details` start empty);
  from 28, every account gets `reminders_on = 1` (its expected statement starts Off; section 27); from 29,
  nothing to fill in (an account's `csv_layout` and `skip_confirmation`, migration 0030, start as nothing saved);
  from 30, nothing to fill in either (a card's `payment_due_day`, migration 0031, starts Off; the new tables start
  empty); from 31, every custom category gets `kind = 'spending'`, one named like a new built-in income category is
  left out, and "Income" becomes "Other income" in transactions, rules and skipped rows (migration 0032; the new
  tables start empty). A custom category's `kind` must be spending or income and a `colour` a palette key; a
  `category_prefs` row must name a built-in; a dismissed suggestion needs a merchant and category; a custom category
  named like a built-in counts as already there. Those columns travel with `accounts`; a `payment_due_day` must be on a credit card and 0–31; an imported `csv_layout` must be a layout `upload_page.clean_layout` accepts
  (stored in its cleaned form) and `skip_confirmation` 0, 1 or empty, else the file is refused.
  Columns are read from the database itself (`PRAGMA table_info`), so a new column needs no change here.
- **Tables, in load order:** `accounts`, `csv_imports`, `statements`, `transactions`, `skipped_duplicates`,
  `category_rules`, `custom_categories`, `category_prefs` (one per built-in), `category_suggestion_dismissals`,
  `recurring_overrides`, `utility_bills`, `electric_meter_details` (by its
  bill), `toll_cars`, `toll_devices`, `toll_statements`, `toll_transactions`, `toll_pattern_groups`,
  `toll_patterns`, `toll_trip_overrides`, `reminder_prefs` (My reminders; one per person: on Add, theirs is kept
  when they already have one), `statement_dismissals` (by its account), `notify_prefs` (Card payments and
  Subscription changes; one per person and kind, kept the same way; its kind, mode, days and time must be ones
  `alerts.parse_form` accepts), `payment_dismissals` and `subscription_dismissals` (by their account). The accounts' expected-statement columns
  travel with `accounts`. `toll_trips` is a cache (not exported; `trip_id` dropped; rebuilt after an import).
  Never exported: `user_access` grants, `saved_reports`, `ai_usage_log`, `app_settings`, `known_users` (the person
  is in the manifest), the app-message tables, the send logs `statement_reminders`, `payment_reminders` and
  `subscription_alerts`, and `user_notify` (Admin → Users' setup).
- **Export options.** *Include statement PDFs* (on): without it a row's `pdf_path` is empty and `pdf_deleted_at`
  set, as for a PDF already deleted. *Include Recently deleted items* (off): rows with `deleted_at`, and whatever
  hangs on a row left out, stay out. *Include the text read from statements* (on): `llm_raw_response`,
  `categorization_llm_*`, `deterministic_amounts` / `deterministic_value`, `import_details` (a QFX reading), `llm_value`, `unparsed_json`,
  `raw_line`. Small exports download at once; with PDFs it is a background job (`person_data.Jobs`), the file next
  to the database as `finance-person-*.zip`, deleted after an hour (and by the purge sweep after a restart).
- **Import checks.** The shared reader's checks (a real zip, safe member names, size and member caps, every
  checksum, this app, schema not newer), then every row as the app's own input: types by column, the forms' length
  limits (account name 100, description 500, category 60, note 1000, rule 200, tag route 2000, …), account type,
  last 4 digits only, an http(s) web address, an `expected_from` month, reminder days from the offered ones (at most
  6) and an `HH:MM` time, ISO dates, a non-zero amount (rounded to cents), no blank names; a
  refusal names the table and row ("transactions, row 12: …"). Unknown columns are dropped. Every PDF is sniffed
  as an upload is (`%PDF-`, at most the PDF size limit). A row still `processing` comes in as a failed upload.
- **Import.** Refused while one of the person's uploads is being read (as Wipe all data). One transaction
  (`BEGIN IMMEDIATE`, inside `GATE.work()`): **Replace** first deletes their data as below (keeping them; shared
  access goes too, as the shared spec's delete says), then every row is inserted with a new id; references are
  remapped (`IdMap`), transfer pairs set once both sides are in, then `relink` pairs what's newly unambiguous.
  PDFs are copied to a staging folder first and moved into `PENDING_DIR/<new owner>/…` under a new random name
  after the commit; then `rebuild_trips`. The uploaded file is deleted after the import.
- **A duplicate (Add)** is skipped, counted, and its id mapped to the row already there (so what hangs on it finds
  it): an account with the same name (any case) and last 4 digits; a statement or toll statement with the same PDF
  hash; a utility bill with the same hash and type (a dual-fuel PDF is two bills); a transaction with the same
  account, date, amount in cents and description (section 6); a CSV import with the same file name, time and row
  count; a toll pass with the same dedupe key; a rule with the same pattern and match type; a category, car or tag
  group with the same name (any case); a recurring choice with the same merchant; a toll device with the same tag
  (or plate and state); a tag with the same route and window; a trip choice for the same trip. Live rows count
  against live rows only (a deleted row never blocks, as with an upload); a Recently deleted row from the file
  against any row. A skipped statement's or CSV import's skipped-duplicate lines and a skipped bill's meter
  readings are skipped with it.
- **Delete.** Refused while an upload is being read; one transaction: `statement_dismissals`,
  `statement_reminders`, `reminder_prefs`, `payment_dismissals`, `subscription_dismissals`, `payment_reminders`,
  `subscription_alerts`, `notify_prefs` and `user_notify` (sections 27, 31), `electric_meter_details`, then
  `skipped_duplicates`, `transactions`, `statements`, `csv_imports`, `accounts`, `utility_bills`,
  `toll_trip_overrides`, `toll_trips`, `toll_transactions` (before `toll_devices`: that key has no `ON DELETE`),
  `toll_statements`, `toll_devices`, `toll_cars`, `toll_patterns`, `toll_pattern_groups`, `category_rules`,
  `custom_categories`, `category_prefs`, `category_suggestion_dismissals`, `recurring_overrides`, both sides of
  `user_access`, and with **forget them** the
  `known_users` row. After the commit their `PENDING_DIR/<id>/` folder goes. `app_settings.updated_by` and
  `user_access.granted_by` naming them stay (admin history); no Home Assistant sensors to remove. The dialog says
  what it can't reach: earlier backups and `finance.db.pre-NNNN`.
- **Log.** One line per export, import and delete in the app's log: who, whom, the counts (and the mode) — never
  the content. (Finance has no audit table.)
- One import or delete at a time (`person_data.one_at_a_time`; 423 otherwise). Tests: `tests/test_people_data.py`.

## 21. App settings and AI usage

### 21.1 Admin → App settings (`settings`, admin only)

- An App settings tab on Admin (and a link under Admin in the More panel), for the admin only; a regular user gets 403. The settings are app-wide, not per user, whoever the admin is acting as.
- Stored in `app_settings` (key, value, updated_at, updated_by; migration 0022). Reads come from an in-memory copy refreshed whenever the database changed (`PRAGMA data_version` on one long-lived read connection, `db.WATCHER`; a restore's new file is noticed by its inode), so **a change applies at once, without restarting the app**: the next PDF job, CSV categorization, debug re-send or Write SQL request uses it; nothing already running is interrupted (a job keeps the settings it started with).
- **AI:** provider, address, model, access key, text model, longest answer (section 22), most pages per PDF (1–500, default 30).
- **Household Assistant:** answer the Household Assistant (section 23a) and the app-messages signing key (secret; the same key in every household app; with a key, unsigned bus messages are refused).
- **AI usage on debug pages:** Show AI token usage (on by default) and prices per million input and output tokens (default 0; a local model costs nothing but time). The prices are also used for the cost on Admin → AI usage (section 21.3).
- **Features:** Utilities and tolls on or off (section 23).
- **Statement reminders:** on by default (`statement_reminders`). Off: no phone reminders, no overdue notices and no
  Upload badge for anyone; every account's expected statement and everyone's My reminders are kept (section 27).
- **Card payments and subscriptions:** **Card payment reminders** (`card_payment_reminders`, on by default; off: no
  Payment due notices, column or account-page line and no phone reminders, every card's due day and everyone's
  Card payments choice kept; section 30) and **Subscription change alerts** (`subscription_alerts`, on by default;
  off: no Subscription changes card on Home or Recurring and no notifications, dismissals and choices kept;
  section 29).
- **Not app options.** The AI settings are set only on this page (keys `ai_*`; migration 0023 renamed the earlier `ollama_url` / `ollama_model`). An older install's leftover `ollama_url` / `ollama_model` in `/data/options.json` (or `OLLAMA_URL` / `OLLAMA_MODEL` in the environment, for local development) fill in the address and model once if they're still empty ("Copied from the old app options"; the stored `updated_by` marker stays `add-on options`). While the AI isn't set up (no model; Ollama without an address; Claude without a key) App settings and the Statements, Utility bill and Tolls upload pages say so (the admin gets a link to App settings), and a PDF job fails with the same message.
- Saving checks every value first; if one is wrong (bad address, unknown provider, Ollama without an address, a longest answer outside 256–200,000, negative or non-numeric price) nothing is saved and the form keeps what was typed, with the errors listed. Each field shows when it was last changed and by whom.
- New settings are added to `app/settings.py` (`SETTINGS` and a `GROUPS` entry) and appear on the page automatically (kinds: url, text, bool, price, int, choice, secret).
- `app_settings` and `ai_usage_log` are hidden from the Query tab.

### 21.2 AI usage per request (`app/ai_usage.py`)

- Every request to the model is recorded: purpose (Warm-up, Extraction (attempt n), Categorization, Debug re-send, Hi / Write SQL / Fix SQL), model, input tokens and output tokens as the provider reports them (Ollama `prompt_eval_count` / `eval_count`; OpenAI-compatible `usage.prompt_tokens` / `completion_tokens`; Claude `usage.input_tokens` plus cache reads and writes / `output_tokens`), time (Ollama's `total_duration`, else measured) and, for a failed request, the error.
- A PDF job (statement, utility bill, toll statement) stores its requests on its row (`ai_usage` JSON), including the categorization it triggers; a re-run replaces the earlier run's. A CSV import stores its categorization request on `csv_imports.ai_usage`.
- Shown, when Show AI token usage is on, as **AI usage — last processing run** on the statement, utility bill and toll debug pages (**AI usage — categorization** on the CSV import debug page): one row per request, with a totals row when there are several. A debug re-send shows **AI usage — this re-send** for that call. Write SQL shows one line with requests, tokens, time (and cost).
- **Cost** = input tokens × input price + output tokens × output price, per million, at today's prices on Settings; with both prices 0 it shows "—".

### 21.3 Running total (Admin → AI usage, `ai-usage`, admin only)

- **Every request is also added to `ai_usage_log`** (migration 0024): time (UTC), purpose, provider, model, input and output tokens, seconds, error. Unlike a document's `ai_usage`, which keeps only its last run, the log keeps every request, so the total counts every run and re-send, Write SQL and failed requests, and is never lowered by a re-run, a delete, the 30-day purge or wiping a user. It holds no user ids or document ids.
- **Recording never holds up the AI request.** `ai_usage.add` queues the request and a short-lived background thread writes it, waiting up to 30 seconds for a busy database (a CSV import asks for categories before it commits its own transaction) and retrying up to 20 times, 3 seconds apart. Anything still queued is written when the next request is made or Admin → AI usage is opened; the queue is capped at the latest 1,000. A failure is logged at info level and never raised.
- **Older databases.** Migration 0024 starts the log from what the database already holds: each statement's, utility bill's, toll statement's and CSV import's stored `ai_usage` (its last run, dated by `processed_at`, else `uploaded_at`; `imported_at` for CSV imports), marked `earlier = 1`. Anything there that isn't a list of objects (bad JSON, a stray value, non-numeric token counts) is skipped or left blank, never an error, and the copy runs only once. The same happens to an imported backup from an older version, since importing runs the migrations (section 3).
- **The page:** **All time** (requests with how many failed, input, output and total tokens, time the AI took, cost) with the dates covered; then **By month** (UTC, newest first), **By kind of request** (Extraction attempts counted together; Categorization, Warm-up, Debug re-send, Hi / Write SQL / Fix SQL) and **By model**, each with the same columns. When some of the total came from documents already in the app, the page says how many requests and tokens, and that earlier re-runs and anything already deleted weren't counted. Cost uses today's prices on App settings ("—" with both prices 0). With no requests yet it says so; if the database has no `ai_usage_log` (an imported backup whose migrations failed) it asks for a restart.
- It doesn't depend on Show AI token usage, which is only for the debug pages. There is no reset.

## 22. AI providers (`app/ai_client.py`)

### 22.1 Choosing one

- On Admin → App settings → AI: **Provider** — Ollama (on your network, the default), OpenAI-compatible (OpenAI, OpenRouter, Groq, LM Studio, vLLM, Ollama's own `/v1`, …) or Anthropic Claude. **Address** — Ollama's is required; blank means `https://api.openai.com/v1` or `https://api.anthropic.com`. **Model** — reads the PDFs, so it must accept images. **Access key** — required for Claude, optional for OpenAI-compatible (local servers need none), unused by Ollama. **Text model (optional)** — used instead of the model for categorization and Write SQL. **Longest answer (tokens)** — Claude's `max_tokens` for a PDF (default 16,000).
- The requests, retries, the 400 fall-backs, error mapping and model listing are
  the shared `app/common/ai_client.py` (`Client`, `Wording`); Finance's
  `app/ai_client.py` keeps `Config`, `current()`, `generate()`, its usage notes
  and its wording.
- Every AI use goes through one client: statement, utility-bill and toll extraction, categorization, Write SQL and the debug re-sends. The provider and key are read at each request, so a change applies to the next one.
- **Requests.** Ollama: `POST {address}/api/generate` (images as base64, `format: json`). OpenAI-compatible: `POST {address}/chat/completions` with `Authorization: Bearer <key>` when a key is set, the prompt and page images (PNG data URLs) in one user message, `response_format: json_object` — retried once without it (or with `max_completion_tokens`) if the server rejects that. Claude: `POST {address}/v1/messages` with `x-api-key` and `anthropic-version: 2023-06-01`, images as base64 blocks before the prompt, `max_tokens` from the setting — lowered to the limit the model names (else 8,192) if the model allows less.
- **Warm-up and "hi" are Ollama-only**: a cloud provider has no model to load, and a "hi" would only cost tokens.
- **Errors say what to do.** 401/403: the key was refused (check it on App settings). 429, 500, 502, 503, 504, 529: retried up to 3 times, waiting `Retry-After` (capped at 60 s) or 5, 15, 45 s; then "rate-limiting" / "overloaded, try again later". 404: check the address and model. Unreachable and timeouts name the provider and address. The provider's own error message is included; the key never is.
- **Test connection** asks the provider for its model list (`GET /api/tags`, `GET {address}/models`, `GET /v1/models`) with what is typed (a blank key field uses the saved key): nothing is generated, so it costs nothing and never disturbs a PDF. It says whether the model is offered and lists up to 40 models.
- Jobs still run one at a time behind the same lock, whatever the provider.

### 22.2 The access key

- Stored in `app_settings` (`ai_api_key`). The page never shows it: the box is empty, with "A key is saved (…last 4)"; a blank box keeps the saved key; **Remove the saved key** clears it.
- Only ever sent in a request header, never in a URL, a log line, an error message or a page. `app_settings` is hidden from the Query tab.
- **Database download** (Admin → Storage) blanks it in the copy. **Import** of a backup keeps the key this install already has.

### 22.3 Home network or not

- The AI counts as outside the home network when its address is a public host: not a private, loopback or link-local IP, not `localhost` or a single-label name, not `.local`, `.lan`, `.home`, `.internal`, `.localdomain`, `.home.arpa` (nor the reserved `.localhost`, `.test`, `.invalid`).

### 22.4 Privacy notice

- While the AI is outside the home network, **Home**, **App settings** and the **Statements, Utility bill and Tolls upload pages** show, to everyone: "Your documents go to <provider>" — PDFs are sent as page images to <host>, transaction descriptions for categories (and the admin's Write SQL sends table names, accounts and categories), and that service's own privacy and retention rules apply. The admin gets a link to App settings.

## 23. Optional parts: Utilities and Tolls

- **App settings → Features:** Utilities and tolls, each on or off. A new install starts with both off; an upgrade that already has utility bills (or toll statements) keeps that part on (migration 0023).
- **Off** hides it everywhere — the Bills nav item (when both are off), the Upload tabs Utility bill / toll statement, the Bills tabs — and every one of its pages and actions answers 404 "<part> is turned off" (the admin gets a link to App settings). Nothing is deleted; switching it back on shows everything again, without a restart. `request.state.features` carries the switches to every page (`app/features.py`).
- **Other utility providers.** Xcel Energy and Aurora Water keep their tuned prompt and the check that the PDF names the provider. **Other provider…** on the upload form takes a name (up to 60 characters; a typed known name maps to it): the bill is read with a general electric / gas / water prompt naming that provider and **always waits for review** ("isn't one of the providers the app reads by itself…"). The person checks the values against the PDF, corrects them and Confirms, or **Re-extracts** with notes.
- **Re-extract a utility bill** (the review page, any provider, while the PDF is kept and the bill isn't confirmed): notes on what was wrong (up to 2,000 characters) are saved on the bill being reviewed (`utility_bills.extraction_notes`) and sent with the PDF; the whole upload is read again from that bill (Xcel's gas with its electric) and returns to Upload → Utility bill. Refused while another bill from the same PDF is already confirmed (the re-read would replace it). The debug re-send uses the same prompt and notes.
- Other providers appear in the Dashboard's provider filter once they have bills.

## 23a. The household apps bus and the Household Assistant (`app/app_messages.py`, `app/tools.py`)

- The shared `app_bus.py` (with `ha_ws.py`) starts in the lifespan on the app's own database (`db.get_db`); it makes
  its tables (`bus_outbox`, `bus_seen`, `bus_apps`) itself, and `query_engine.HIDDEN_TABLES` keeps them out of
  Query and Reports. Its own WebSocket; the outbox thread only with a Supervisor token. The tools read (and
  `finance.expense.add` writes one row) inside the bus's transaction.
- It answers the **Household Assistant** (`assist.tools.list`, `assist.tool.call`; the shared `assist_tools.py`,
  APP_MESSAGES_SPEC §6.6). `requested_by` must be in `known_users` (has opened the app), else `nack not_allowed
  no_access`. Whose data: theirs, or with `person` (a name or id) an owner `user_access` lets them see; anyone else
  is `nack not_found person`. The admin's "act as" never applies.
  - `finance.expense.add` (`acts`; `amount`, `description`, `category?`, `date?`, `account?`): only with `confirm:
    true`, and only on the asker's own accounts (no `person`). The account: the one named (name, or a part of it, or
    its last 4 digits), else their only live account, else the one with "cash" in its name; none fits → the text lists
    their accounts and nothing is added. Inserted by `_insert_manual_transaction` (the Uploads page's *Add one by
    hand*: a spend is negative on checking/savings, positive on a card), `category_source` manual (none given:
    Uncategorized, left to the categorizer), then `relink`.
  - `finance.merchant` (`merchant`, `months?` 1–24, default 12): spend rows (the Overview's rules) whose bank
    description contains the words, compared without case, spaces or punctuation; the total, each month's, and the 10
    latest as `{date, merchant, amount, account}` (never `note`). Fewer than 2 letters → `nack invalid merchant`.
  - `finance.balances`: each active account (not deleted or archived) with its latest complete statement's
    `new_balance` and `statement_period`; a card's balance is what's owed (negative: in credit). Its quick words
    include "net worth" (the nearest answer since 1.12.0; without it the Assistant's own INCOME word "net" would send
    "What's our net worth?" to `finance.summary`).
  - `finance.summary` (`month?`): income, spending, net and the top 5 categories, with the Overview's rules (clean
    rows; no transfers or excluded rows; income only on checking/savings; a card purchase is spend; a card's Refunds
    a negative spend), then the top 3 income categories: "… Income 5,200.00: Salary 4,800.00, Refunds 387.60,
    Interest 12.40." (items `{category, income}`).
  - `finance.income` (`month?`, `category?`, `person?`): without `category`, the month's income by category (Home's
    Income breakdown), largest first, items `{category, income, share}`; with `category` (one of the person's income
    categories, any case, or the only one containing it; else the text lists them), that category this year so far
    month by month (or in `month`), with the 5 largest payments `{date, merchant, amount, account}` — never `note`.
    Quick words, plain only (no INCOME concept: that is the month's `finance.summary`): "income breakdown", "income by
    category", "sources of income", "interest earned", "dividends received", "refunds received" — chosen so no phrase
    of the Assistant's corpus changes its answer ("How much did I earn in September?" stays `finance.summary`).
  - `finance.spending` (`month?`, `category?`): spend by category, or a category's 10 largest charges as
    `{date, merchant (the bank's description), amount, account}` — **never `note`**.
  - `finance.recurring` (`merchant?`, `account?`): `recurring.scan_recurring`'s recurring series on live, unarchived
    accounts as `{merchant, amount, frequency, next, last, category, account, yearly, was, until}` — narrowed to one
    merchant (matched like `finance.merchant`) or one account (name, any case, or last 4 digits). Each charge's
    yearly cost is its amount times the charges a year (365.25 days over its cadence, as `frequency_totals`), "≈
    215.88 a year"; its last price change "was 15.49 until Sep 12" (the change `subscriptions.changes` found, dismissed
    or not, else the series' own last change of amount; a variable bill has none). The text ends "In all about 142.30
    a month, 1,707.60 a year." (`frequency_totals`' monthly total, times 12); the rest of its wording is as before.
  - `finance.bills` (`days?` 1–60, default 14): those whose next date falls in the window, plus each card payment due
    in it that is unpaid (as `finance.payments_due` reads it; paid and marked as paid left out) as "2026-10-22 Visa ••4242 payment
    (card payment, last statement 440.00)", sorted by date with the charges; the first sentence then adds "in
    recurring charges, plus N card payment(s)". A card payment and a recurring charge on the same card are both listed.
  - `finance.statements` (`account?`): per live, unarchived account (or the one named, by name or last 4 digits):
    the expected schedule ("monthly on the 12th", "every 3 months on the last day", "not set"), the latest cycle's
    status from `statement_due.cycle_status` (overdue N days, due today, dismissed, received, upcoming; not set), the
    next expected date, the last upload (`statement_due.last_upload`'s rules: date, PDF / QFX / CSV, its statement
    month or newest transaction date) and the months with nothing uploaded (`upload_page.strip_cards`' gap list).
    Overdue first. None set: "None of your accounts has an expected statement date. You can set one on the account's
    page." with the last uploads. Link: `/uploads` or `/uploads/<id>` for one account.
  - `finance.payments_due` (`account?`, `days?` 1–60): per live, unarchived credit card, `card_payments.status`: the
    due date that matters (the previous one while it's overdue, else the next), days left or "was due Oct 15, 4 days
    ago", and its state — paid (the payment's date and amount), unpaid, marked as paid, or not set; the previous due
    date when that one was paid or marked; the last payment (a live negative transaction on the card: date and amount)
    and the latest statement's balance (`card_payments.latest_statement`, what was owed) and date. **Never a payment's
    description.** `days`: only cards due within that many days (overdue ones included), the cards with no day named.
    No cards: "You have no credit card accounts in Finance." Links: each card's `/accounts/<id>`.
  - `finance.subscription_changes` (`merchant?`, `days?` 1–365, default 90): `subscriptions.changes` with dismissed
    ones included and marked "(dismissed)" (dismissing only hides Home's card), from the last `days` days (a new
    subscription by the day it became one), each `subscriptions.text` and the account. Link: `/recurring`.
  - `finance.dates` (`days?` 1–60, default 14): one list — statements (overdue, due today, or the next expected date
    in the window), card payments (unpaid and not marked as paid: overdue or due in the window) and recurring charges
    expected in the window; overdue first, then soonest; received, paid, marked as paid and dismissed left out. Ends
    "2 overdue, 4 more in the next 14 days."; none: "Nothing due in the next 14 days, and nothing overdue." Link:
    `/dashboard`.
  - `finance.overview`: three parts, in order: (1) `finance.dates`' list for 14 days with at most 8 lines ("; and N
    more — ask for the finance dates") and its count line, (2) this month so far (the same income, spending and net
    as `finance.summary` for this month), (3) subscription changes from the last 30 days, at most 3; a part with
    nothing to say is left out (none: "Nothing to report yet: nothing due in the next 14 days and no transactions in
    October 2026."). Someone else's (`person`): it starts "Finance overview (Robin's): ". No accounts: "You have no
    accounts in Finance yet." Link: `/dashboard`. (Net worth, its first part in 1.11.0, was removed in 1.12.0.)
    `finance.summary` keeps one month's figures ("How did we do this month?", a named month).
  - **All of them only read** (`acts` false), answer from live, unarchived accounts only, show an account as its name
    and at most its last 4 digits ("Visa ••4242"; any run of five or more digits in a name or a bank description is
    masked), never a transaction's note, and use `statement_due.today()` for today. The Card payment reminders,
    Statement reminders and Subscription change alerts App settings and the owners-only rule of the notices don't
    apply: those are about notifications and notices; answering follows the two switches below and `person`.
  - **Quick answers** (HOUSEHOLD_ASSISTANT_SPEC.md §17.4): plain words only, e.g. "statement due", "card payment",
    "price change", "finance dates", "finance summary", with default `days` where a tool has it (cards
    60, subscription changes 90, dates 14). No concept is given: the Assistant reads a tool's concept alone as well as
    its built-in rule's, so `BILL`, `BALANCE`, `RECURRING` or `PRICE` would turn "Any bills due?", "What's the balance
    on my accounts?" or "What subscriptions do we pay for?" into a choice. Words the Assistant already uses for Todo
    or the older tools ("what's due", "overdue", "coming up", "payment due", "how much do I owe", "balance in") are
    left out, and "went up" / "go up" are its comparison words (those questions go to the AI). "finance summary"
    reaches `finance.overview`. The Household Assistant's tests route these with this catalogue
    (`household_assistant/tests/data/finance_tools.json`, checked against the real one by Finance's tests).
  - Tests: `tests/test_tools.py`, `tests/test_assistant_tools.py`.
- **Off by default** (App settings → Household Assistant → `assistant_answers`, `nack not_allowed off`): money is
  private. Each person's own *Let the Household Assistant answer for me* (`known_users.assistant_ok`, migration 0025,
  on by default): a card on Who am I while the admin's switch is on; POST `whoami/assistant` (`assistant_ok` 1/0,
  always the signed-in person's own, never the "view as" person's; 303 back); off → `nack not_allowed person_off`.
  Links: the sidebar page from `assist_tools.sidebar_page`,
  with `/month/<YYYY-MM>` (summary, spending), `/recurring` (recurring, bills, subscription changes), `/dashboard`
  (Home: dates, overview), `/accounts/<id>` (an account's page) or `/uploads[/<id>]` (Upload, with that
  account picked).
- **Sub-path links**: `/<page>/month/<YYYY-MM>`, `/<page>/dashboard`, `/<page>/recurring`, `/<page>/accounts/<id>`,
  `/<page>/uploads[/<id>]` (the routes `GET /accounts/<id>` and `GET /uploads/<id>` redirect to `../account?id=<id>`
  and `../uploads?account=<id>`, sections 27 and 31). Every page carries the
  sidebar page in `<body data-page>` (set by the `_features` middleware); `static/base.js` hands it to the shared
  `common/static/deeplink.js`, which reads the rest of the path and goes to `dashboard?period=<month>`, `dashboard` or
  `recurring`. A request for `/month/<YYYY-MM>` reaching the app itself is redirected to `../dashboard?period=…`.

## 24. Packaging for other installs

- **App repository:** `repository.yaml` at the root (name, url `https://github.com/sameerkotra/ha-apps`, maintainer), shared with the other household apps; this app in `finance/`. Home Assistant builds the image on install from the `Dockerfile` (multi-arch Python base; amd64 and aarch64); no prebuilt images.
- **64-bit only:** `arch` is `amd64` and `aarch64` (the `python:3.13-slim-trixie` base); README.md and DOCS.md say so, and the app isn't offered on 32-bit systems (armv7, armhf, i386).
- **Store and Documentation tabs:** `finance/README.md` (short description) and `finance/DOCS.md` (setup and everything the app does, for users). `icon.png` (128×128) and `logo.png` (250×100) are the app's own artwork. `translations/en.yaml` names and explains the two options. `CHANGELOG.md` (shown in Home Assistant's update dialog) starts at the release version, newest first: its top `## <version>` section equals `config.yaml`'s version (a test checks); each later release adds its section above.
- **Options:** only `admin_users` and `trusted_client_ips`, both empty by default; everything else is on Admin → App settings. Nothing in the shipped files names the author's network or accounts (a test checks the tracked files).
- **First run:** while `admin_users` is empty, every page shows **No admin yet** with the viewer's Home Assistant user name, saying to add it to `admin_users` on the app's Configuration tab, save, and restart the app, then set up the AI on App settings (section 3; the restart path is on How the app sees you). Nobody is admin until then.
- New installs start with Utilities and Tolls off and no AI configured (section 23, 22).

## 25. Layout, status and limitations

### 25.1 Layout

```
finance/                    the app (slug "finance")
  config.yaml  Dockerfile  bootstrap.py  requirements.txt  requirements-dev.txt  DEV.md
  README.md  DOCS.md  CHANGELOG.md  icon.png  logo.png  translations/en.yaml  .dockerignore  pytest.ini
  spec/         SPEC.md (this file)  finance_schema.sql
  app/          FastAPI app
    main.py security.py auth.py db.py storage.py jobs.py purge.py
    settings.py ai_client.py ai_usage.py features.py ofx.py qfx_import.py statement_due.py
    card_payments.py subscriptions.py alerts.py ...
    common/     shared Python (copies of the repository's common/): whoami, auth_core,
                db_core, web_security, backup_core, ai_client, csv_export, ha_client,
                ha_people, ha_notify, …
    parser/     text readers, vision readers, the three pipelines, shared row helpers
    routes/     one module per area (accounts, transactions, csv_import, review,
                upload, admin_storage, ai_usage_page, settings_page, utilities, tolls, ...)
    templates/  static/  (style.css, ui.js, base.js, nav-boot.js, query.js, htmx.min.js, pages/*.js;
                static/common/: theme-boot.js, themes.css, ui.js — shared copies)
  migrations/   0001-0032, applied at startup (and after a database import)
  tests/        pytest suite (python3 -m pytest); tests/common_tests/: shared helpers and tests (copies)
```
`app/common/`, `app/static/common/` and `tests/common_tests/` are written by
`tools/sync_common.py` from `common/manifest.json` (see `common/README.md`); never
edit a copy (`tests/common_tests/test_shared_copies.py` fails if one was changed).
Finance gets `ha_client`, `ha_people` and `ha_notify` for the statement reminders
(section 27; `app/config.py` gives `ha_client` the Core API address and token, and
`db.get_conn` is `ha_notify`'s name for `get_db`), but none of `ha_time`,
`housekeeping`, `settings_core`, `people_admin` or the shared settings/people pages:
its time zone comes from `bootstrap.py` (`TZ`), and its App settings page and Users
tab are its own.

### 25.2 Verified

- About 180 automated tests pass (`finance/tests`): every page renders empty
  and with data; the statement pipeline (zero-amount lines, duplicates,
  re-extract, restart, interrupted jobs); CSV import rules; review filtering;
  toll statements end to end; utility bills from a provider the app doesn't know
  (confirm and re-extract with notes); security (ingress-only, cross-site POSTs,
  upload limits, stored-path confinement, backup/restore, purge); Query tab and
  Reports; shared access; App settings (validation, no restart, the access key
  never shown or downloaded); the three AI providers' requests, usage, errors
  and retries (faked); the privacy notice; Features on and off; the packaging
  files (changelog, 64-bit notice) and first-run notice.
- Real-world with Ollama: statements from the household's banks and cards, Xcel
  dual-fuel and Aurora Water bills, and real toll statements. The
  OpenAI-compatible and Claude providers are tested against faked responses
  only so far: try one statement with each before relying on it.

### 25.3 Known limitations and things to watch

- The vision model is not deterministic: a statement can come back wrong once
  and right on **Re-extract**.
- Password-protected PDFs and scanned (image-only) PDFs are not supported.
- The confirm page has no "numbers don't match" outcome; fix rows through
  Transactions or Review.
- Recurring detection tolerances (`app/recurring.py`) and toll-trip constants
  (`app/toll_trips.py`) are tuned on limited real data; adjust there if a
  merchant or a trip is grouped wrongly.
- Ollama traffic is plain HTTP on the LAN.

## 26. Build, test and release

- **Tests:** `cd finance && python3 -m pip install -r requirements-dev.txt` once, then
  `python3 -m pytest`. Every change gets a test. `tests/common_tests/` holds the shared
  pieces (copies): `packaging_core.py` (the packaging checks `test_packaging.py` runs
  with Finance's values), `test_shared_copies.py` and the shared modules' tests
  (`test_whoami_shared`, `test_auth_core`, `test_db_core`, `test_web_security`,
  `test_backup_core`, `test_ai_client`, `test_csv_export`).
- **Version:** bump `version` in `config.yaml` for every release, or Supervisor won't offer
  the update.
- **Local install:** copy this folder to `/addons/finance` on the Home Assistant host, then
  Settings → Apps → Install app → ⋮ → Check for updates; it appears under Local apps.
- **Public release** (GitHub `sameerkotra/ha-apps`, the repository shared with the other
  household apps): commit this folder's changes there (not `__pycache__`, `.pytest_cache` or
  local databases) with a short release message and push. The repository root holds
  `repository.yaml` (url `https://github.com/sameerkotra/ha-apps`, maintainer `sameerkotra`), `README.md`
  and `LICENSE` (MIT).

## 27. Expected statement dates and overdue reminders (`app/statement_due.py`)

An account can have an **expected statement date**; when it passes with nothing uploaded, the account's owner is
reminded on their phone (through Home Assistant) and in the app. The design and its decisions are the repository's
`FINANCE_STATEMENT_REMINDERS_SPEC.md`.

### 27.1 The expected date (per account)

- **Where.** The **Expected statement** group (`_expected_fields.html`) on Setup → Accounts' Add account and the
  account page's Edit details: **Expected statement** Off · Monthly · Every 2 / 3 / 6 months · Yearly; **On day**
  1–31 or **Last day of the month**; **Starting** (`YYYY-MM`, the month an every-N-months series counts from; not
  used for monthly); **Remind me** (this account's phone reminders, on by default). The forms carry
  `expected_form=1`; without it (the Upload page's new-account fields, older callers) a new account is Off and an
  edit leaves the setting as it was. With anything but Off, saving needs a day, and a starting month when not
  monthly (`statement_due.parse_account_form`). Finance never works the day out from past statements.
- **Columns** (`accounts`, migration 0029): `expected_every_months` (1, 2, 3, 6, 12; NULL = Off), `expected_day`
  (1–31, 0 = last day), `expected_from`, `reminders_on` (default 1), `expected_set_at` (UTC; set when the account is
  created, when the period, day or starting month changes, and when it is unarchived or restored).
- **Dates** (`expected_dates(account, start, end)`): one per month (or every N months from the starting month) on
  the day; day 29–31 in a shorter month is its last day (Feb 30 → Feb 28/29); 0 is always the last day. Worked out in
  code, never stored, so a changed setting leaves nothing stale.
- **Shown** (owner only, while the App setting is on): a **Next statement** column on Setup → Accounts and
  Transactions → Accounts — the next expected date ("Oct 12"; the expected date itself on the day), "Overdue 3
  days" (warning colour), "Dismissed", or blank when Off; the account page says when the last statement arrived
  and when the next is expected.

### 27.2 Cycles: received, dismissed, overdue (`cycle_status(conn, account, today)`)

- Cycle Eₖ runs from the day after Eₖ₋₁ to Eₖ. **Only the latest** is looked at: the newest Eₖ on or before today.
  Once Eₖ₊₁ arrives, Eₖ is no longer reminded about or shown, received or not.
- **Received:** the account has an upload on or after Eₖ (local date of `statements.uploaded_at` /
  `csv_imports.imported_at`): a statement (PDF or QFX) in any status but `error` (`processing` counts, so nobody is
  reminded while it's read), or a CSV import with at least one live row in the account. Hand-entered transactions
  don't count; deleted statements and imports don't.
- **Dismissed:** a `statement_dismissals` row (account, cycle date). **Dismiss** (`statement-dismiss`, Home and
  Upload) only takes the account's latest cycle; there's no undo, uploading still works.
- **Overdue** from the day after Eₖ when neither; **due** on Eₖ itself; **upcoming** while no cycle counts: none yet,
  or only ones before the day of `expected_set_at` (a new or changed setting, or a restore / unarchive, never makes
  an earlier cycle overdue). Archived and deleted accounts have no status.

### 27.3 My reminders (per person)

- **Where.** Setup → **Settings** (`my-settings`, `my_settings.html`; `my-settings-reminders` saves): the person's
  own settings, never App settings. An admin acting as someone sees and changes that person's; someone using
  another person's data through shared access edits their own.
- `reminder_prefs` (one row per person: `user_id` UNIQUE, `mode` `off` / `remind`, `offsets` a JSON list of days,
  `repeat_days` 0 / 7 / 14, `at_time` `HH:MM`, `updated_at`). **No row = No notifications**; rows are only written
  when the person saves. Until then the card says "You won't be reminded about overdue statements until you choose
  when."
- **Remind me** needs 1 to 6 of: On the day (0), 1, 2, 3, 5 days, 1 week (7), 10 days, 2, 3, 4 weeks (14, 21, 28)
  — toggle chips (`static/pages/my-settings.js` stops at 6; the server checks too: "Pick at least one, or choose No
  notifications." / "Pick at most 6."). **Then keep reminding** Never / Every week / Every 2 weeks continues after
  the last chosen day, until received or dismissed, and never on or past the next expected date. **At** is a time
  of day (default 09:00) in Home Assistant's time zone (the process's `TZ`, bootstrap.py).
- With Remind me and no phone or notify service found, the card says "No phone found for you in Home Assistant".
  With the App setting off it says reminders are off for the whole app.

### 27.4 Sending (`due_reminders(conn, now)`, `run_check()`, `loop()`)

- A background loop, started in `main.py`'s lifespan with `ha_people.loop` only when there is a Supervisor token
  (never in the tests), checks every 15 minutes, off the event loop and never sending while it holds a database
  connection. It is the app's one reminders loop: each check (`run_all`) runs this `run_check`, then the card
  payment and subscription change notifications' (`alerts.run_check`, section 31); one failing doesn't stop the
  other.
- For each person with Remind me and each of their accounts that has an expected date, its own Remind me on, isn't
  archived or deleted and whose latest cycle is due or overdue: the **newest** reminder (Eₖ + days, at the time)
  that has passed. One already in `statement_reminders` (user, account, cycle date, days; UNIQUE) isn't sent again,
  so a restart never repeats one; older missed ones are never sent, so after the app was off only the newest goes.
- Everything due for a person in one check is **one** notification: "Statement overdue" / "Visa — expected Oct 12,
  5 days ago. Upload it in Finance." or "2 statements overdue" / "Checking (Oct 10), Visa (Oct 12). Upload them in
  Finance." Only the account's name, never a number (its last 4 and any run of five or more digits are masked).
- **Where to:** every phone Home Assistant links to the owner (`ha_people`: Settings → People → Track device) plus
  Admin → Users' **Notify** services (`user_notify`), through `ha_notify.services_for` / `send_to_services`.
  With none, nothing is sent and the row is `no_phone`.
- **Tap:** `data.url` / `clickAction` = `/<sidebar page>/uploads/<account id>` (with several accounts
  `/<sidebar page>/uploads`); the page's deep-link handling (`static/base.js` with the shared `deeplink.js`) and the
  route `GET /uploads/<id>` (a relative redirect to `../uploads?account=<id>`) open Upload with that account picked.
  Without a known sidebar page the notification has no link.
- **Failures:** a send that reached no service is `failed`, its `sent_at` the first try; it's retried at each check
  for six hours from then, then given up and logged once. A later success turns it `sent`.
- `statement_reminders` rows older than a year are purged by the daily sweep (`purge.purge_soft_deleted`).

### 27.5 In the app

- **Home** (above the charts) and **Upload** (above the form): an amber card (`_statements_due.html`) listing each
  overdue statement with **Upload** (`uploads?account=<id>`) and **Dismiss**. Upload's statement form picks
  `?account=<id>`, else the first overdue account, else the first account.
- **Menu:** the Upload item has a count badge (`request.state.statement_badge`, set by `auth.py`, worked out only when
  a page draws the menu).
- **Owners only:** the notices, badge, column and reminders are for the account's owner (`statement_due.can_see`:
  the person themself, or an admin acting as them); someone it's shared with sees none of them. They show whatever
  the person's My reminders says — No notifications stops phone reminders only.
- **App setting off** (section 21.1): no reminders, notices, badge or column; settings kept.

### 27.6 Data

- Migration **0029**: the account columns, `reminder_prefs`, `statement_dismissals` (account_id, cycle_date,
  dismissed_by, dismissed_at; UNIQUE(account_id, cycle_date)), `statement_reminders` (user_id, account_id,
  cycle_date, offset_days, sent_at, result `sent` / `no_phone` / `failed`), `user_notify` (user_id, service,
  created_at, created_by). The dismissal and send-log rows go with their account (ON DELETE CASCADE).
  `reminder_prefs` and `statement_dismissals` have an `id` column so one person's data can carry them (section 20a).
- **One person's data** (section 20a): the account columns travel with `accounts`; `reminder_prefs` and
  `statement_dismissals` are exported; `statement_reminders` and `user_notify` aren't. Delete takes all four, and
  so does **Wipe all my data** (for good: they aren't restorable data).
- **Backups / restore** carry the tables; a restored database doesn't resend old reminders (the sent rows come
  back with it).
- **Query tab** (section 19): `reminder_prefs` and `statement_dismissals` are described; `statement_reminders` and
  `user_notify` hidden.
- Tests: `tests/test_statement_reminders.py`.

## 28. (Removed) Balance over time and net worth

Added in 1.10.0, removed in 1.12.0: the account page's **Balance over time** chart, Home's **Net worth** card,
`app/balances.py` and the Household Assistant's `finance.balance_history` (and the overview's net worth part). Nothing
was stored for them, so no migration. The latest statement's balance a card payment answer quotes is now
`card_payments.latest_statement` (section 30); `finance.balances` (each account's latest printed balance) stays.

## 29. Subscription price changes and new subscriptions (`app/subscriptions.py`)

Built on the recurring detection (section 16), at query time (its cached scan): only series whose status is
`recurring` (money out; 3+ charges on a cadence, or marked recurring), on the person's live, unarchived accounts.

- **Price change** (`price_change`): the series' latest charge differs from the one before it by more than a cent,
  and the two or more charges before it were all at that old amount (within a cent): "NETFLIX 15.49 → 17.99 (+16%)
  since Sep 12" (the percent rounded; the date the latest charge's).
- **Carrying on.** A new price more than 20% / $3 away lands in a series of its own (section 16's amount clusters).
  A later series of the same merchant family on the same account whose first charge comes one to three of the old
  series' periods after its last (± the cadence's tolerance) is read as the old one going on: its charges are
  appended before looking at the latest. Two series seeing the same change give it once.
- **Variable bills**: a series whose earlier charges (the last 12 before the latest) mostly differ from one charge
  to the next (fewer than half equal to the one before) isn't held to the rule above: only a latest charge outside
  their range (by more than a cent) counts, "CITY ELECTRIC usually 80.12–95.40 → 140.00 (+47%) on Oct 18" (percent
  against the end it left).
- **New subscription**: a series that became recurring within the last 45 days — the date of its third charge (on a
  cadence), or the day it was marked recurring (`recurring_overrides.created_at`, merchant or matching amount),
  whichever is first — and no other series of the same merchant on the account began before it with two or more
  charges (a merchant's earlier series at another price): "New: SPOTIFY 9.99 monthly since Aug 20" (its first
  charge).
- A price change is listed while its charge is from the last 90 days (so a cancelled subscription's last change
  doesn't stay for ever); newest first.
- **Keys**: `series` = the series' merchant key (its family), `change_key` = `price:<old>><new>:<date>` (also for a
  variable bill) or `new:<series key>`. **Dismiss** (`POST subscription-dismiss`: account_id, series, change_key,
  next `dashboard` | `recurring`) stores (account, series, change_key) in `subscription_dismissals` — only for a
  change that is there now, on the acting person's account, by the owner — so it never comes back; a later,
  different change of the series has another key and shows again.
- **Shown** (`visible`, owner only — `statement_due.can_see` — and while **Subscription change alerts** is on,
  section 21.1): the **Subscription changes** card (`_subscription_changes.html`, `#subscription-changes`; each
  `li.sub-change.sub-<kind>` with the account's name and **Dismiss**) on Home and at the top of Recurring (narrowed
  to the account picked there).
- Tests: `tests/test_subscription_changes.py`.

## 30. Credit card payment due dates (`app/card_payments.py`)

- **The day** (credit cards only): **Payment due** (`_payment_due_fields.html`, next to Expected statement on Add
  account — `#payment-due-add`, `data-for-type="credit_card"`, hidden by base.js for the other types — and on a
  card's Edit details, `#payment-due-edit`): Off · Monthly on day 1–31 · Monthly on the last day. The forms carry
  `payment_form=1` (without it an edit leaves the day as it was; a new account is Off); `payment_due_day` "" = Off,
  1–31, `last` = 0; anything else is refused ("Pick the day the card's payment is due …"); for another type it is
  ignored. Set by the person, never read from statements.
- **Columns** (`accounts`, migration 0031): `payment_due_day` (1–31, 0 = last day, NULL = Off; CHECK 0–31) and
  `payment_due_set_at` (UTC; set when the day is first set or changed, and when the card is unarchived or restored).
- **Due dates** (`due_dates`): monthly on the day, clamped like the expected dates (section 27.1: 29–31 → a shorter
  month's last day; 0 always the last day); worked out, never stored. A due date before the day of
  `payment_due_set_at` never counts (`before_setting`).
- **Paid** (`paid_dates`): a due date D (previous due date P, next N) is paid by a payment to the card recorded on or
  after P: a live negative transaction on the card (a payment or credit, or the card's side of a linked transfer,
  which is negative too, section 8). Each payment pays one due date: D takes the latest unused payment dated P … D,
  else — a late payment, and only for a due date that counts — the first unused one after D up to N; due dates are
  taken oldest first (the four before the latest are looked at), so a payment made on its due day doesn't pay the
  next one too. Or **Mark as paid** (`POST card-payment-paid`: account_id, due_date, next `dashboard` | `uploads` |
  `account`; only the date the card's notice shows, by the owner) → `payment_dismissals` (account, due date).
- **Status** (`status(conn, account, on)`, None for Off, archived or deleted): `previous` (the latest due date
  before today) and `next` (today or later), each `unpaid`, `paid`, `dismissed` or `before_setting`. The **notice**
  is the previous one while unpaid and the next one hasn't arrived ("Was due 2 days ago", kind `overdue`), else the
  next one when unpaid and at most 7 days away ("Due Oct 22 (in 3 days)", `soon`; "Due today", `today`).
- **Shown** (owner only — `statement_due.can_see` — while **Card payment reminders** is on): the amber **Payment
  due** notice on Home and Upload (`_payments_due.html`, `#payments-due`, soonest due date first, each with **Mark as
  paid**; it clears by itself once a payment is uploaded); a **Payment due** column (`td.payment-due`, shown when any
  card has a day) on Setup → Accounts and Transactions → Accounts: "Was due 2 days ago" (`due-overdue`), "Due today"
  (`due-today`), "Oct 22 (in 3 days)" (`due-soon` within 7 days), "Paid · due Nov 5" / "Marked paid · due Nov 5"
  (`due-paid`); and a **Payment due** line on the card's page (`#payment-due`, with Mark as paid).
- **What was owed** (`latest_statement(conn, account_id, on)`, for the Household Assistant's card payment answers,
  section 23a): the `new_balance` of the account's live statement whose status isn't `error` (one awaiting
  confirmation or in Review counts) with the latest **end date** on or before `on` — `period_end` (QFX), else its
  newest live transaction's date, else the last day of `statement_period`; two ending the same day: the newer
  (higher id). A card's balance is what is owed (negative: a credit). Nothing: no figure.
- Tests: `tests/test_card_payments.py`, `tests/test_assistant_tools.py`.

## 31. Card payment and subscription change notifications (`app/alerts.py`)

The overdue statement reminders' machinery (section 27; decisions in `FINANCE_STATEMENT_REMINDERS_SPEC.md`), for two
more kinds, run by the same background loop (`statement_due.loop` → `run_all`).

- **Where.** Setup → Settings (`my-settings`), next to My reminders: **Card payments** (`#notify-cards`,
  `#cards-form`) and **Subscription changes** (`#notify-subs`, `#subs-form`), saved by `POST my-settings-notify`
  (`kind` `card_payments` | `subscriptions`, `mode` `off` | `on`, `offsets`, `at_time`; back to
  `my-settings?saved=cards|subs#notify-…`). Whose: as section 27.3. With the App setting off the card says so.
- `notify_prefs` (`user_id`, `kind`, UNIQUE(user_id, kind), `mode`, `offsets` JSON, `at_time`, `updated_at`). **No row
  = No notifications**; rows are only written when the person saves ("No card payment reminders until you choose
  when." / "No subscription change notifications until you choose them.").
- **Card payments: Remind me** needs 1 to 6 of 7 days before (−7), 5, 3, 2, 1 days before, On the day (0), 1 day
  after, 3 days after — chips limited by `static/pages/my-settings.js` (each `form[data-max]`), checked by the server
  ("Pick at least one, or choose No notifications." / "Pick at most 6.") — **At** `HH:MM` (default 09:00, Home
  Assistant's time zone). Per card with a day, not archived or deleted, whose previous (until the next due date) or
  next due date is unpaid and not marked as paid (section 30, `before_setting` never): the **newest** reminder (due
  date + days, at the time) that has passed; once per (user, card, due date, days) in `payment_reminders` (UNIQUE), so
  a restart never repeats one and after downtime only the newest goes. One notification per person per check: "Card
  payment due" / "Visa — payment due Nov 5, in 3 days." ("payment due today (Nov 5)"; "Card payment overdue" /
  "payment was due Nov 5, 2 days ago."), or "2 card payments due" / "Visa (Nov 5), Amex (Nov 7)." Tap: one card
  `/<sidebar page>/accounts/<id>` (the route `GET /accounts/<id>` redirects to `../account?id=<id>`; base.js's deep
  link opens the same), several `/<sidebar page>/dashboard`.
- **Subscription changes: Notify me** at a time: each change (section 29, dismissed ones never) once. The check that
  first sees it records it in `subscription_alerts` as `pending` with `found_at`; it is sent at the first check at or
  after the person's time on or after `found_at` (found before the time: that day; after: the next day), with every
  other change then due in one notification: "Subscription price change" / "NETFLIX 15.49 → 17.99 (+16%) since Sep
  12.", "New subscription", or "3 subscription changes" / the first four and "and N more". Tap:
  `/<sidebar page>/recurring`.
- **As section 27.4:** only the account's owner (no row is ever made for someone the data is shared with: the
  changes and cards are the person's own accounts); phones from `ha_notify.services_for` plus Admin → Users'
  Notify; none → `no_phone`; a send that reached no service is `failed` and retried at each check for six hours from
  its first try (`sent_at`), then given up and logged once; a later success turns it `sent`. Never an account
  number (`statement_due.safe_name`: the account's last 4 and any run of five or more digits masked, in card names
  and merchant descriptions alike).
- **App settings** (section 21.1): **Card payment reminders** and **Subscription change alerts** off stop their
  notifications (and hide their notices); every choice is kept.
- **Data** (migration 0031): `notify_prefs`, `payment_dismissals` (account_id, due_date, dismissed_by, dismissed_at;
  UNIQUE(account_id, due_date)), `payment_reminders` (user_id, account_id, due_date, offset_days, sent_at, result
  `sent` / `no_phone` / `failed`), `subscription_dismissals` (account_id, series, change_key, dismissed_by,
  dismissed_at; UNIQUE(account_id, series, change_key)), `subscription_alerts` (user_id, account_id, series,
  change_key, found_at, sent_at, result `pending` / `sent` / `no_phone` / `failed`); the account-linked rows go with
  their account (ON DELETE CASCADE). One person's data (section 20a) carries `notify_prefs` and the two dismissal
  tables, not the send logs; Delete and **Wipe all my data** remove all five (for good). The send logs older than a
  year are purged by the daily sweep (`subscription_alerts` by `found_at`). Query tab (section 19): `notify_prefs`,
  `payment_dismissals`, `subscription_dismissals` described; `payment_reminders`, `subscription_alerts` hidden.
- Tests: `tests/test_alerts.py`.

## Security notes (2026-10)

From the October 2026 security review (`SHARED_CODE_PLAN.md` §11):

- **Ingress source check**: uvicorn starts with proxy headers off (`--no-proxy-headers` in the Dockerfile CMD: here `bootstrap.py`, as before), so `request.client.host` is always the TCP peer; `tools/check_build.py` checks it.
- **Cross-site requests**: `security.py` runs the shared `web_security.refuse_cross_site` right after the ingress check — any method but GET/HEAD/OPTIONS whose `Sec-Fetch-Site` is `cross-site` or `same-site` gets a plain-text 403 "Forbidden: cross-site request" (as before); `same-origin`, `none` and a missing header pass.
- **Backups without secrets**: the download blanks the secret App settings (`ai_api_key`, stored as raw text: blank is `''`) in the copy (`backup_core.blank_settings`); a restore keeps this install's value for each one the file leaves blank (`backup_core.saved_settings` before the swap, `keep_settings` after the migrations, `updated_by` 'kept on import'; a value the file carries is used).
- **PDF tools** (`pdftotext` in `parser/deterministic.py` and `pdfview.py`, `pdftoppm` in `parser/vision.py` and `pdfview.py`) run through `app/common/sandbox_run.py`: on a copy in a scratch folder, as the unprivileged `pdfworker` user made in the Dockerfile (no supplementary groups), with limits (1 GiB address space, 120 s CPU, 512 MB files, 64 open files, 64 processes, no core dumps) and the same timeouts as before; `lock_down` closes the data folder to other users at start-up. Without root (tests) only the limits apply.
- `config.yaml` spells out `apparmor: true`, `hassio_api`, `auth_api`, `docker_api`, `full_access: false`.
