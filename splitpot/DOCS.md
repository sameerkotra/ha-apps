# Splitpot

Splitpot is a shared-expense splitter for a household, in the spirit of
Splitwise, that runs as a Home Assistant app. You open it from the Home
Assistant sidebar and it already knows who you are from your Home Assistant
login. You make groups, log who paid for what and how it's shared, and
Splitpot keeps everyone's balance, suggests the fewest payments to settle
up, and can show each person's balance as a Home Assistant sensor.

Everything is stored on your Home Assistant. Splitpot has no accounts of its
own, no cloud service and no published port.

## Getting started

1. In Home Assistant open **Settings → Apps → Install app**, click the
   **⋮** menu (top right) → **Repositories**, paste
   `https://github.com/sameerkotra/ha-apps`, click **Add** and close the
   dialog.
2. Find **Splitpot** in **Settings → Apps → Install app** (reload the page if
   it isn't listed yet) and click **Install**. The first install builds the
   app on your device, which can take a few minutes on a small machine such
   as a Raspberry Pi.
3. On the app's **Information** tab turn on **Show in sidebar** and click
   **Start**.
4. Open **Splitpot** from the sidebar. A fresh install shows a **No admin
   yet** banner at the top of every page, with your Home Assistant user name
   in it.
5. Go to the app's **Configuration** tab, add that user name to
   **Administrators** (`admin_users`), click **Save**, and **restart** the
   app (**Information** tab → **Restart**). Not sure which name to use? Click your name at the bottom of
   Splitpot's sidebar (or 👤 on a phone): **How the app sees you** shows the
   exact values.
6. Reopen Splitpot. The banner is gone and you have an **Admin** item (shield
   icon) in the sidebar. Check **Admin → App settings**, mainly the
   **currency** (USD by default).
7. Make sure everyone who should use Splitpot is a Person in Home Assistant
   (**Settings → People**) with **Allow person to login** turned on and
   linked to their user. Then create your first group under **Groups**.

Nobody becomes an administrator automatically, not even the first person to
open the app.

## People and signing in

- **There's no "add user" screen.** Everyone Splitpot can put in a group or an
  expense comes from Home Assistant's **Persons** (Settings → People), and
  only Persons linked to a Home Assistant user, so pets and device-only
  trackers don't appear. The list refreshes whenever the app opens. If
  someone is missing, add or link them in Home Assistant and reopen
  Splitpot.
- **Renaming** someone in Home Assistant renames them in Splitpot too.
  Removing someone from Home Assistant doesn't delete anything: their past
  expenses, balances and group memberships stay, they just aren't offered for
  new ones.
- **Acting as** (top right, administrators only) starts as you: Splitpot finds the Person linked to
  your Home Assistant login. If it can't (for example the Person isn't linked
  to your user yet) it falls back to your display name, but only if exactly
  one enabled person has that name. You can switch Acting as to log
  something on someone else's behalf. It only changes who is preselected as
  **Paid by**; it doesn't change what you're allowed to do.
- **How the app sees you**: click **Signed in as …** at the bottom of the
  sidebar (or 👤 at the top on a phone). It shows the user name, user id and
  display name Home Assistant sent, whether you're an administrator, and how
  many names are in the administrators list (only the count, never the
  names), plus what to do if you expected to be an administrator. It always
  shows the real signed-in person, whatever Acting as is set to.
- **Disabled users**: an administrator can disable someone in **Admin →
  Users**, for example a person who moved out. They disappear from every
  picker (Acting as, Paid by, group members) but their history and balances
  stay exactly as they were, and Home Assistant's sync never re-enables them.
  Disabled members are shown as "(disabled)" on a group's page.

## Groups

- **Create a group** with **+ New group** at the top of **Groups**: give it a
  name (up to 80 characters) and tick the people in it (you, to start with).
- **✎ Name and members** (under **⋯** at the top of the group's page, for the
  group's members and administrators): rename the group, add someone, or take someone out.
  Someone can be taken out only once their balance in that group is zero
  (record a settle-up payment first); their past expenses and payments stay.
  A group always keeps at least one member.
- The **Groups** list shows, for each group, where you stand in it ("you owe
  $12.00", "you're owed $5.00", "settled"), its members and how many expenses
  and settle-up payments it has — the group with the latest change first. The
  strip at the top adds up what you owe and are owed over all your groups (it
  needs your Home Assistant login linked to your Person). **Overall balance**
  under it unfolds everyone's net position over all their groups ("is owed",
  "owes", "settled up") — not a payment suggestion, because people in
  different groups may never have shared an expense; use each group's Settle
  up for that.
- **Default group**: click the star (☆) next to a group, or **☆ Default** on
  the group's page. Splitpot then opens straight into that group
  for you instead of the Groups list. Everyone chooses their own; clicking the
  star on your default clears it. A group that was the household's default
  before this became a personal choice stays the default for everyone who
  hasn't picked one.
- **Delete group** (administrators only, under **⋯** on the group's page) removes the
  group with all its expenses and payments, after a confirmation that says
  how many go with it. This can't be undone; the activity log keeps a record
  of it.
- **⬇ Export CSV** (everyone, under **⋯** on the group's page) downloads every
  expense and settle-up payment in the group, oldest first, as a CSV file for
  a spreadsheet: date, type, description, amount, currency, who paid, how it
  was split, and one "<name> share" column per person. A description, name or
  column heading that starts with `=`, `+`, `-` or `@` gets a `'` in front, so
  a spreadsheet shows it as text instead of running it as a formula.

## Expenses

Tap **＋ Add expense** (bottom right; on a group's page it starts in that
group) for an equal split, or **Custom split…** in it for the full form:

- **Description** (what it was for), **Amount**, **Paid by** (starts as the
  Acting as person when they're in the group) and **Date** (today by default;
  pick an earlier day for something you forgot. Dates can't be in the
  future). An earlier date counts on that day in the Summary.
- **Split**: choose who shares the expense by ticking people, then how:
  - **Equal**: the amount is divided evenly to the cent; any leftover cent
    goes to the last person, so the shares always add up exactly.
  - **Custom → By percentage** (what Custom opens with): type each person's percentage (up to 2
    decimals). Each row shows that person's amount, and a line underneath
    shows "Total … · remaining …", red until it is exactly 100%. **Split the
    rest evenly** fills the rows you left empty with what's left of 100%.
    The percentages must add up to exactly 100%. Amounts are worked out to the
    cent and always add up exactly to the expense; a leftover cent goes to
    whoever's share was rounded down the most. 0% rows are left out. The
    ledger shows e.g. "split by percentage · Ann 60% ($30.00) · Ben 40%
    ($20.00)".
  - **Custom → By amount**: type each person's share. The shares must add up
    to the expense amount (a cent or two of rounding is accepted). People
    with 0 are left out.
- **Change an expense**: tap its row in the ledger. The full form opens with
  the expense (a percentage split opens with its saved percentages); change
  anything, including switching between equal, amounts and percentages, and
  click **Save changes**, or **Cancel**. Balances update straight away. The
  activity log says exactly what changed (description, amount, who paid, the
  split and the date).
- **Delete expense** (administrators only, in that form) removes an expense
  after a confirmation.
- **The ledger** lists the group's expenses and payments, newest first, under
  a header per month with what was spent that month (in the entries shown;
  payments aren't spending), with date, payer and how it was split. Each payer has their own colour (the name
  and a coloured left edge on the row), so you can see at a glance who paid
  what. The Summary's transaction list uses the same colours.
- **Show each person's balance** (above the ledger, off by default): under
  every expense and payment, each person's balance in the group just after it
  — `+` is owed, `−` owes — worked out from every entry up to that point, in
  date order. The newest entry's line is the group's current balances. The
  choice is remembered on each device.
- **Load more**: a group opens with its **latest 20** ledger entries, so a
  long history doesn't slow the page down. Under the list, "Showing 20 of 65
  entries" and **Load 20 more** fetch the next older ones; repeat until
  everything is shown. Balances, the delete confirmation's count and **Export
  CSV** always cover every entry, however many are showing. After you add,
  edit, delete or record a payment the list keeps as many entries as you had
  loaded.

Anyone can add and edit expenses and record payments. Only administrators
can delete. Every change, including each edit and delete, is written to the
activity log with who made it.

## Balances and settling up

- **Balances** (top of a group's page) shows each member's net position in
  that group (who is owed, who owes) — yours first and highlighted. **Settle
  up** under it lists the suggested transfers that settle everything with as
  few payments as possible, the ones involving you first.
- **Record payment** next to a suggested transfer asks how much was paid; the
  full amount is filled in, and you can change it for a partial payment. The
  payment appears in the ledger as "💸 Ann paid Ben · settle-up payment" and
  moves the balances as if that money had been paid back, so a full payment
  brings both people to zero.
- **Tap a payment** in the ledger to change who paid whom, the amount and the
  date (administrators also get **Delete** there). Payments are not spending: they're left out of the Summary's totals
  and transaction list. An administrator can delete one to undo it.

## Finding your way

- The menu: **Groups** — with each of your groups listed under it on a
  computer (☆ marks your default), to jump straight in — and **Summary**. **My
  settings** and **Admin** (administrators) sit at the bottom of the sidebar; on
  a phone the bottom bar is Groups, Summary and **⋯ More**, which holds them.
- Splitpot opens on the **Groups** list, or straight in your default group.
  Every page has its own address (for example `#/g/<group>`, `#/summary`,
  `#/admin/users`), so reloading keeps your place, and the phone's back gesture
  closes what's open first, then steps back through the pages you opened.
- **＋ Add expense** (bottom right, on every page but the settings pages) adds
  an expense without opening the group: pick the group (on a group's page,
  that one; otherwise the one you used last), what for, the amount, who paid
  (Acting as, when they're in it), the day, and who shares it equally
  (everyone, untick to leave someone out). **Custom split…** opens the full
  form with what you typed, to split by percentages or amounts.

## Summary

Two views at the top: **Spending** (shown first) and **Activity**.

**Spending**:

- **Spending**: pick a **Period** — this month (shown when the page opens),
  last month, this week, last week, this year, or **Date range…** with your
  own From and To — and, if you like, words in **What for** (the expense's
  description: every word you type must be in it, in any case, so "costco
  milk" finds "Milk at Costco"), an **Amount from / to**, who it was
  **Paid by** and a **Group** (under **More filters** on a phone). The figures
  follow as you change them (**Show** runs it straight away). You see:
  - the total and how many expenses;
  - **By group**: each group's total and how many, as bars;
  - **By person**: what each person **paid** for these expenses (and how
    many), **their share** of them, and the difference (+ ahead, − behind) on
    these expenses alone;
  - **Transactions**: the expenses themselves, newest first, under a header
    per day with that day's total, with group and payer (the newest 1,000 when there are more; the totals count all).
- Days follow Home Assistant's time zone; weeks start on Monday. Settle-up
  payments aren't spending, so they're left out. **Clear** goes back to this
  month with no other filters.

**Activity** (the second view of the Summary) is the activity log: every change — groups created or renamed,
members added or taken out, expenses added/edited/deleted, payments recorded
or changed, users disabled or enabled, settings changed — with who did it and
when. It opens with the latest 50 entries, under a header per day; a search
narrows them. Search by:

- **Added by** — who made the change;
- **Group**;
- **From / To** — the days it happened;
- **Amount from / to** — for expenses and payments (after an edit, the new
  amount);
- **Words** in the entry (e.g. a description).

**Clear** goes back to the newest entries. Results come 50 at
a time, newest first; **Load more** shows older ones. Entries older than a year
are removed (App settings → Limits).

## Phone notifications

When an administrator switches on **Notify people about new charges** (Admin →
App settings → Notifications; off on a new install and after an update),
Splitpot sends a phone notification through Home Assistant whenever someone
adds a charge, to **everyone in it** — whoever paid and everyone with a
share — **except the person who added it**, e.g.

> Asha added 'Dinner' ($90.00) to Trip, paid by Ravi. Your share: $30.00.

Tapping it opens Splitpot on that group. With **Also notify settle-up
payments** (on unless switched off) the two people in a recorded settle-up
payment are told too ("Ravi paid you $25.00 in Trip"), again not whoever
recorded it. When someone **edits** an entry and changes who paid or anyone's
share, the people that affects are told ("Ravi changed 'Groceries' ($90.00) in
Flat: now paid by Ravi; your share: $45.00 (was $30.00)"), again not whoever
made the change. Deleting an entry, or an edit that only changes the
description or date, never sends a notification; the activity log shows those.

- **Which phones**: the ones Home Assistant links to the person — Settings →
  People → the person → **Track device**, picking their phone with the Home
  Assistant Companion app — plus any extra notify service an administrator
  adds under Admin → Users. A person whose Home Assistant login isn't linked
  (Settings → People → Allow person to login) or who has no phone gets
  nothing.
- **Turning them off for yourself**: **My settings** (bell icon in the
  sidebar) → **Receive notifications**. It's matched to you by your Home
  Assistant login.
- Notifications are sent in the background: adding a charge never waits for
  them, and if Home Assistant can't be reached nothing fails — the app just
  notes it in its log.
- The text (names, description, amounts, group) is handed to Home Assistant,
  which delivers it to the phone the way it delivers its own notifications
  (for the Companion app, through its push service).

## The Household Assistant

If the household also uses the **Household Assistant** app, you can ask it
"Who owes me money?" or "What did we spend on the trip?". Splitpot tells it, for
**only the groups you're in**:

- **balances** — who owes whom after the simplest settle-up, and where you stand
  overall;
- **recent expenses** — the newest 20 entries: what, who paid, how much and your
  share (optionally one group, or the last few days);
- **add an expense** — "I paid 40 for groceries, split with Meera" — split
  equally between the people named (everyone in the group when nobody is
  named), only after you tap the exact change it proposes. It is checked like
  the Add expense form, shows in the group's activity as added with the
  Household Assistant, and notifies people as an added charge does.

Inside Splitpot everyone sees every group (see *Who can see what*); the
Household Assistant is narrower: it tells each person only about the groups
they are in. It is **off until an admin turns it on** (**Admin → App
settings → Household Assistant → Answer the Household Assistant**). You can also
turn it off for yourself on **My settings → Let the Household Assistant answer
for me**. You're matched by your Home Assistant login, never by name; a person
whose login isn't linked gets no answers.

The answers travel through Home Assistant's event bus, which Home Assistant's
recorder keeps in its history unless told not to. Add this to Home Assistant's
`configuration.yaml` and restart Home Assistant:

```yaml
recorder:
  exclude:
    event_types:
      - household_apps
```

## Your balance in Household Docs

If the household also uses **Household Docs**, a sheet there can show your
Splitpot balance: type `=SPLITPOT.BALANCE()` in a cell for your overall balance,
or `=SPLITPOT.BALANCE("Trip")` for one of your groups (+ you're owed, − you owe,
in the app's currency). Each person who opens the sheet sees **their own**
balance — Splitpot only ever tells Docs about the person who's looking, matched
by their Home Assistant login. An admin can turn it off under **Admin → App
settings → Other household apps → Show balances in Household Docs** (on by
default).

## Look and navigation

- **Theme**: Midnight (dark, the default), Slate (dark blue-grey), Daylight
  (light) or Auto (Daylight when your device is set to light, Midnight when
  it is dark), at the bottom of the sidebar. The choice is remembered by your
  browser; if you had picked Paper before, you now get Midnight.
- **Collapse the sidebar** to an icon rail with the ‹ button (desktop). On a
  phone the sidebar becomes a tab bar at the bottom.
- **Back in the Home Assistant app**: the back gesture first cancels an
  expense you're editing, then returns to the start page (your default group
  or the Groups list); only Back on the start page leaves Splitpot.

## Balance sensors in Home Assistant

With **Sync balances to Home Assistant** on (Admin → App settings, on by
default), Splitpot creates one sensor per person who is in at least one
group:

- `sensor.splitpot_balance_<name>`: their overall balance across all groups
  (positive = they're owed money, negative = they owe), with the App
  settings currency as its unit and a "<Name> Splitpot Balance" name.

The sensors update right after every change and, in the background, every
few minutes (the sync interval). Use them on dashboards or in automations,
for example a notification when someone's balance passes a threshold. Like
the Summary's overall balance, this is a net position, not a "pay this
person" suggestion. No other entities are created.

Turning sync off removes the sensors from Home Assistant. They are created
through Home Assistant's API, so after a Home Assistant restart they come
back with the next sync. If someone is renamed, a sensor with the new name
appears and the old one is removed; when someone is in no group any more
(their last group was deleted), their sensor is removed. Sensors are updated
just after each change, and only those whose balance changed.

## Admin area

Administrators get an **Admin** item (shield icon) in the sidebar. For
everyone else it's hidden, opening its link says "Only admins can open this
page", and the server refuses its functions. It has three tabs.

### App settings

Household-wide settings, in six cards (Money, Home Assistant, Notifications,
Household Assistant, Other household apps and Limits), with a
line under each setting saying what it does, its range and its default. Your
changes are kept until you select **Save settings** at the bottom (it shows
how many unsaved changes there are); **Discard changes** puts everything back.
A number out of range is flagged at the field before anything is saved.
Saving applies them straight away, no restart. Changes are written to the
activity log.

| Setting | Default | What it does |
| --- | --- | --- |
| Currency code | `USD` | A 3-letter ISO 4217 code such as USD, EUR, GBP or INR (upper or lower case). Used for every amount in the app and for new activity log entries (older entries keep their text), and as the balance sensors' unit. The page shows a preview, e.g. "€1,234.50". |
| Sync balances to Home Assistant | on | Publishes the balance sensors described above. Off removes them from Home Assistant and stops updating them; on publishes them at once. If Splitpot has no connection to Home Assistant, a note says nothing is published. |
| Sensor sync interval (minutes) | `5` | How often the sensors are refreshed in the background, 1–60, on top of the instant update after every change. A new value applies from the next cycle. Greyed out while sync is off. |
| Notify people about new charges | off | Phone notifications for new charges (see *Phone notifications* above). |
| Also notify settle-up payments | on | The two people in a recorded settle-up payment are told too. Greyed out while the switch above is off. |
| Answer the Household Assistant | off | Lets the Household Assistant app tell people the balances and recent expenses of their own groups (see *The Household Assistant*). |
| Show balances in Household Docs | on | Lets a sheet in Household Docs show each person their own balance (see *Your balance in Household Docs*). Nobody gets anyone else's. |
| App-messages signing key | empty | A secret shared by every household app (paste the same key in each one's App settings). With a key, Splitpot refuses messages from other apps that aren't signed with it; without one, any app on Home Assistant's network could send messages as any other. Never shown again after saving, and left out of backups. |
| Groups per person | `200` | The most groups one person can be in. 0 = no limit. |
| Entries per group | `20000` | The most expenses and payments in one group; start a new group past it. 0 = no limit. |
| Changes per person per minute | `60` | How many changes one Home Assistant user can make in a minute; more get "Too many changes" until the minute is up. 0 = no limit. |
| Keep the activity log (days) | `365` | Older activity log entries are removed once a day. Expenses and balances are never removed. 0 = keep everything. |

### Users

Everyone Splitpot knows from Home Assistant, with how many groups they're in,
their Home Assistant Person entity, and a **Disable/Enable** button (see
*Disabled users* above). For notifications each card also shows:

- **Phones**: the phones Home Assistant links to the person (read-only; set
  them up in Home Assistant), and a note when no person or phone is linked.
- **Also**: extra notify services for this person (a speaker, a second
  service): pick one Home Assistant offers or type a name like
  `notify.mobile_app_phone`; ✕ removes it.
- **Send a test**: a short test notification to all of them.

**Check Home Assistant again** re-reads the people and phones straight away
(otherwise every few minutes).

### Storage

- **Download database (.db)**: a complete, consistent copy of all of
  Splitpot's data (groups, expenses, payments, users, activity log, App
  settings) as one SQLite file, for a manual backup or to open in an SQLite
  tool.
- **Restore from backup**: upload such a file to **replace everything**
  currently stored (after a confirmation). There is no merge and no undo;
  it's meant for recovering onto a fresh install. A file that isn't a
  Splitpot database is refused without touching your data. A backup made by
  an older Splitpot is brought up to date automatically; if it has no App
  settings, your current settings are kept.

## App configuration

The app's **Configuration** tab in Home Assistant has one option; everything else is in
Admin → App settings.

| Option | Default | What it does |
| --- | --- | --- |
| Administrators (`admin_users`) | empty | Home Assistant user names (login names) or user ids, any case, of the people who may open the Admin area and delete expenses, payments and groups. Display names are not accepted: they aren't unique, so matching them could make someone an administrator just by taking an administrator's name. While the list is empty nobody is an administrator and every page shows **No admin yet**. The list is read when the app starts, so **restart** it after a change. |

If an entry only matches someone's display name, the app's log and that
person's **How the app sees you** page say which user name or id to list
instead.

## Who can see what, and where data goes

- **Everyone** who can log in to Home Assistant can open Splitpot
  (`panel_admin: false`): everyone sees every group, expense, balance and the
  activity log, and can add or edit expenses and payments in any group. It's
  built for one household that shares its expenses openly. If there are Home
  Assistant accounts that shouldn't see this, Splitpot is not the right place
  for that data. The one narrower view is the Household Assistant's, which
  only tells each person about their own groups.
- **A group's members** (and administrators) are the only ones who can rename
  it or change who is in it. Your default group is your own choice.
- **Administrators** (the `admin_users` list) additionally get the Admin area
  and can delete. The server enforces this; hidden buttons are only a
  convenience.
- **Access** is only through Home Assistant's Ingress. The app has no
  published port, and it refuses requests that don't come through Home
  Assistant's ingress proxy with a signed-in user.
- **Home Assistant**: Splitpot reads `person.*` entities, the people's
  Companion-app phones, the notify services and Home Assistant's time zone,
  writes the balance sensors and (when switched on) sends phone
  notifications, through the
  Supervisor's API (the app asks for `homeassistant_api` for this; Home
  Assistant doesn't offer a narrower permission). Anything that can read your
  Home Assistant states can read the balance sensors.
- **Outside your home network**: nothing. Splitpot's server sends nothing
  anywhere, and the page loads everything, including its two fonts (Source
  Serif 4 and Inter, under the SIL Open Font License), from the app itself.
- **Storage**: one SQLite file, `/data/splitpot.db`, in the app's own
  storage. It isn't encrypted: anyone with access to the Home Assistant host
  or a copy of a Home Assistant backup can read it.

## Backups

Splitpot's data is in the app's own storage, so it's included in Home
Assistant's backups automatically (full backups, or partial backups that
include the Splitpot app). For an extra copy, administrators can use
**Admin → Storage → Download database (.db)**, and restore it on the same
page.

## Limits

- Someone can be taken out of a group only while their balance there is
  zero.
- Users can't be created or deleted in Splitpot; they come from Home
  Assistant Persons that are linked to a user.
- One currency for the whole app; no conversion between currencies.
- Amounts are between 0.01 and 1,000,000 with at most two decimals (more are
  refused rather than rounded). Descriptions
  are up to 80 characters in the form. Dates must be from 2000 onwards and
  not in the future.
- Splitpot doesn't track who has actually paid outside the app; it only knows
  the payments you record.
- Deletes and restores can't be undone.
- Balance sensors exist only for people in at least one group.
- Limits (App settings → Limits, generous by default): 200 groups per person,
  20,000 entries per group, 60 changes per person per minute. Requests are at
  most 1 MB (a database restore up to 512 MB).

## Troubleshooting

- **"No admin yet" won't go away**: the app reads `admin_users` only when
  it starts. Save the Configuration tab, then **restart** the app
  (**Information** tab → **Restart**). Use the
  user name or id exactly as **How the app sees you** shows it (case doesn't
  matter); display names don't work.
- **I'm listed but not an administrator**: open **How the app sees you**; it
  says whether the list is empty in the running app, whether only your
  display name matches, or which value to add.
- **Someone is missing from the pickers**: they need a Person in Home
  Assistant (Settings → People) linked to a Home Assistant user. Also check
  **Admin → Users** in case they're disabled. Then reopen Splitpot.
- **Acting as isn't set to me**: check that your Person in Home Assistant has
  your user set under **Allow person to login**.
- **"This week" looks off by a day**: Splitpot uses Home Assistant's time
  zone (Settings → System → General). If it can't read it at start, it uses
  UTC; the app's **Log** tab says so. Restart the app after fixing the cause.
- **No sensors in Home Assistant**: check **Sync balances to Home Assistant**
  in App settings, that the person is in at least one group, and the app's
  **Log** tab for warnings.
- **Something else**: the app's **Log** tab shows what Splitpot is doing,
  including any problem talking to Home Assistant.
