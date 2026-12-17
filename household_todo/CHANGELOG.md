# Changelog

## 2.10.0

- **Questions in the app's own dialog**: deleting a task, list, place, type, file or upkeep item, changing a repeat, replacing the database and the other "Are you sure?" questions now use the app's own dialog instead of the browser's pop-up box, which looked out of place in the Home Assistant app (and some phone web views didn't show it at all). The button says what happens ("Delete list", "Remove now", "Set it up") and is red when something goes away; Esc or Cancel keeps things as they were.
- **Updated dependencies:** FastAPI 0.168.1, Uvicorn 0.58.0, python-multipart 0.0.36. Security and bug fixes.

## 2.9.0

- **A task from a calendar file**: in a list's Add-a-task box, **📅 From a calendar file** reads an `.ics` (an invite,
  an appointment, an export) and fills in the form — title, date, time, notes, link — without adding anything; you
  check it and press **Add**. The location is matched to your saved places, or a new place is filled in with its
  name and address for you to check. A file with several events lets you pick one.

## 2.8.4

- **Updated dependencies:** FastAPI 0.165.0, Uvicorn 0.55.0, python-multipart 0.0.34. Security and bug fixes; nothing changes in how the app works.

## 2.8.3

- **Updated dependencies:** FastAPI 0.162.0, python-multipart 0.0.33. Security and bug fixes; nothing changes in how the app works.

## 2.8.2

- **Updated dependencies:** FastAPI 0.146.0, Uvicorn 0.54.0, Pillow 13.0.0, the base image (Python 3.12, Alpine 3.24). Security and bug fixes; nothing changes in how the app works.

## 2.8.1

- Shared code updated (back navigation and page helpers); nothing visible changes.

## 2.8.0

- **Back and reloads keep your place.** Every page has its own address — an open list, My week, Quick tasks, an Admin section — so a reload stays where you were, and Back returns to the page you came from.
- **Lists on a phone: two levels.** Tap a list to open it on its own page; **‹ Lists** or Back returns to the lists. The lists are grouped under **Shared** and **Personal**; **Rename** and **Delete** are under the list's **⋯**; the filters are behind one **⚙ Filters** button that says how many are on.
- **＋ follows the page:** a new place on Places, a new item on Maintenance and Schedule, a task in the open list on Lists, and the task / quick task / schedule item choice on the Calendar. On a phone it replaces the page's own **+ New …** button.
- **☀️ Today is now ☀️ My week**, and the calendar's **Today** button is **This month**. My week shows its counts as one line (tap one to jump to it), **Coming up** sits above the upcoming tasks, and **Household workload** is last, folded.
- **Calendar:** the day panel stays beside the month down to a laptop-sized window (below that, tapping a day scrolls to it); overdue and undated tasks are one line under the toolbar; a day lists its timed entries in time order, then the rest.
- **Task dialog:** title, when, who and priority first, then the checklist and notes; link, type, place, completion and list fold under **More** (which names the ones that are set).
- **Schedule:** soonest first under **This week** and **Later**; tap a row to edit it, with **Delete** and the entity id in the edit dialog; the explanation folds under one line.
- **Maintenance** opens on **Needs doing** when something does, and **Coming up** rows have **✓ Done** too.
- **Places:** **Open in maps** stays on each place, the rest is under **⋯**; the search box shows once there are more than 8 places.
- **Settings:** **Appearance** (theme and the week's first day) on every screen; **How the app sees you** is last and folded. On a phone, **⋯ More** also opens it.
- **Phones:** a bigger bottom bar that clears the home indicator, with larger labels; ＋ sits above it.

## 2.7.9

- **Back goes to the page you came from.** The phone's back gesture (and the browser's Back) now steps back through the pages you opened in the app, instead of jumping straight to the start page; dialogs still close first, and Back on the start page still leaves the app.

## 2.7.8

- **Maintenance:** **History** and **Suggestions** now both start folded, on a phone and a computer; open either with a tap, and it stays the way you left it.

## 2.7.7

- **Maintenance: tabs.** **Needs doing**, **Coming up**, **Open jobs** and **All upkeep** are now tabs with their counts (a 2 × 2 grid on a phone); the page opens on **Coming up**, and after adding an item it shows the tab the item is on. **History** and then **Suggestions** sit below; Suggestions starts folded.

## 2.7.6

- **Maintenance: copy an item.** **+ New item** has a **Copy from** list, and an item's page has **⧉ Copy**: the new item starts with that one's settings (repeats, reminders, assignee, who is told, place, link, notes and how-to), ready to rename. Its history, files and last done date aren't copied.

## 2.7.5

- **Fewer tabs**: the Dashboard is now **☀️ Today**, a view of the Calendar tab (Calendar · Today · Quick tasks; the tab still opens on the calendar, and old Dashboard links open Today). Places, Settings and Admin sit below a line in the sidebar, and on a phone under **⋯ More** — the bottom bar is Calendar, Lists, Schedule, Maintenance (when on) and More.
- **＋ on every page**: add a task (to the list you pick, with a date if you want), a quick task or a schedule item from anywhere.
- **Calendar**: one **⚙ Filters** button for type, person, show completed, the week start and schedule items, with how many are on; on the agenda, the next two weeks as a strip of days; the day panel goes below the month on narrower screens.
- **Phones**: swipe a task right to tick it off, left to move it to tomorrow (a quick task either way to remove it); bigger tick boxes; a smaller heading.
- **Lists**: completed tasks fold up under the open ones (**Completed ▸**); overdue tasks have a red left edge.
- **Quick tasks**: drag to reorder, and **→ List** turns one into a task on a list.
- Empty pages say what to do next, with the button to do it.

## 2.7.4

- **Quick tasks**: the Calendar tab has a second view, **⚡ Quick tasks** — a simple list of your own to add items to and remove them from, with no dates or reminders. The tab still opens on the calendar.

## 2.7.3

- **The Household Assistant's quick answers know Todo's words for the schedule** ("bin day", "recycling day", "boiler service", …), so "when is bin day?" is answered in a second without the AI (Household Assistant 1.4.0).

## 2.7.2

### Security

- **Pictures are checked before they're opened**: a photo of more than 40 million pixels is kept as a file without a preview, instead of being decoded — a tiny file can claim to be gigapixels. Previews are made from a scaled-down JPEG, at most two at a time.
- **Limits on Maintenance files**: at most 50 files on a maintenance item, 20 on a Mark done record and 10 on a job (like any task), and a job that's done takes no new files.
- **New setting "Keep this much disk space free"** (Admin → App settings → Files, default 1 GB, 0 = don't check): a file is refused when saving it would leave less free space than that on the files folder's disk.
- Every request now has a size limit, also when it doesn't say its size up front: 1 MB, a file upload 26 MB, a backup restore 2 GB.
- A household schedule item made private stops being published to Home Assistant (where every user can read it) unless you tick **Publish to Home Assistant** again.
- "Assigned to you" notifications: at most 5 from the same person to the same person in 10 minutes (the assignments themselves always go through).
- A Mark done cost of `NaN` or `Infinity` is refused, and a maintenance item's place or person must be an id.
- **New setting "App-messages signing key"** (Admin → App settings → Household Assistant, empty by default): put the same key in every household app and messages between them are signed; without it nothing changes. It isn't included in backups, and a restore keeps this install's key.
- The app's image is pinned to one Alpine release.

### Changed

- **A deleted shared list is kept for 30 days**: an admin can bring it back — with its tasks, checklists and files — or delete it for good from **Admin → Storage → Deleted lists**. A personal list is still deleted at once.
- **One reminder instead of a burst**: when several "N before" reminders for a task or schedule item are due at once (the app was off, or the task was just added), you get one notification that says how long is really left ("due in 40 minutes"), instead of one per reminder with the wrong times.
- **The calendar and pages refresh themselves**: coming back to the app after more than a minute, or every five minutes while it's open, the page shows what others changed meanwhile (not while a dialog is open or you're typing).
- Faster: signing in no longer writes to the database on every request (only when your name changed) and is done off the main thread; repeating schedule items work out their next date directly instead of trying every day (the same dates, checked against the old way); Maintenance notifications are worked out only when it's someone's time; Places, Task types and the Maintenance tab need far fewer database queries; the calendar no longer loads the whole dashboard for its overdue count; a restore is checked and swapped in without holding up the app; files of ticked-off tasks are moved without holding the database.
- Old "already sent" records of digests and weekly summaries are cleared after 30 days, and leftover backup temp files after 6 hours.
- **Shared code**: the app can sign its messages to the other household apps with an optional key (above); API answers are never stored by the browser; the app's script and style files are cached until the next version, so pages open faster; the database saves with one disk flush less per change.

### Fixed

- **A late digest time works past midnight**: a digest (or weekly summary, or Maintenance notification) at 23:30 can still go out at 00:15 if Home Assistant was slow; and a digest whose time came while the app was restarting is sent up to three hours late.
- **"N before" reminders across a clock change** come exactly that long before (a 12-hour reminder the night the clocks go forward came an hour late).
- When Home Assistant doesn't answer at all, the reminder pass stops and tries again a minute later, instead of waiting 10 seconds for every reminder in turn.
- Assigning an existing task to someone now names its place in their notification, as a new task's does.
- Purged tasks' photo previews are removed from the files folder's `_thumbs` along with them.
- Renaming a file the files folder won't let you rename says so instead of failing with an error.

## 2.7.1

- **Open ticket shows the PDF in Chrome**: a ticket opened from the reminder (or a PDF opened from a task or a Maintenance job) now shows in Chrome's PDF viewer instead of a blank page.
- **A file is what's in it**: a file named `.pdf` or `.jpg` that isn't really a PDF or a picture is now offered as a download instead of being shown, and a real PDF or photo is recognised even without the right extension. Renaming a file no longer changes what kind of file it is.
- **Too-big files are refused straight away**: a file over 25 MB is turned down at once, instead of after the app has received all of it.
- Files on a task on your personal list are private to you — and to an admin acting as you, who can see that list anyway.
- **Shared code**: the Household Assistant tools answer only calls that come from the Household Assistant itself; pages no longer use inline event handlers; saving App settings is safer, and backup restores say clearly when a file is too large.

## 2.7.0

- **Files on tasks (tickets)**: attach a concert ticket, a boarding pass, a booking confirmation or a photo to any task — **Edit task → Files → + Attach** (or drop them; a phone can take a photo). Up to 10 files per task, 25 MB each, kept in the files folder (`Tasks/<task>/`); the task row shows 📎 and how many. Only people who can see the task can open them, so a task on your personal list keeps its files private to you (and to an admin acting as you).
- **Gone when it's done**: ticking a task off removes its files — unless **Keep after done** is on for a file — and unticking it within 30 days brings them back. Deleting a task (or its list) removes all its files; the folder keeps them in `_deleted` for 30 days. With the folder not connected, the files move once it's back.
- **Open ticket**: a task's reminder (and "Remind me at") for a task with exactly one PDF has an **Open ticket** button, which opens the file in the app with **Open** and **Download**.
- The Household Assistant mentions how many files a task has ("Flight (today, 2 files attached)"); it never reads or sends them.
- App settings: *Maintenance files folder* is now **Files folder** (Maintenance doesn't need to be on to attach files to tasks). Files already on Maintenance jobs, and new ones, start with Keep after done on, so jobs keep their receipts and photos as before.

## 2.6.0

- **Take turns**: a household schedule item can go round people in order (*Take turns* in its form) — bins week by week to Asha, Kabir, Meera … Each date shows whose turn it is (and can be handed to someone else for that one date); the calendar, "Mine", the dashboard, the daily digest and "before it starts" reminders follow whose turn it is, and the Home Assistant sensor has a `turn` attribute. Skipping a date doesn't change whose the next one is.
- **"Remind me at 5 pm"**: the Household Assistant can set a reminder for a time — it adds the task to your list and sends one notification at that time.

## 2.5.0

- **More for the Household Assistant**: tick off a task ("I took the bins out") or move one to another day ("move the plumber to Friday") — only after you tap the exact change it proposes; when several open tasks match, nothing changes and it asks which. It can also say who has what: "What's Meera doing this week?", "What's left that nobody has?".

## 2.4.4

- **Home Assistant's time zone, always**: when the app started before Home Assistant was answering (after a reboot), it stayed on UTC — so in the Americas "today" turned into tomorrow in the evening. Now it uses the zone the Supervisor gives every app (Home Assistant's own) until Home Assistant answers, keeps asking until it does, checks again every six hours (a changed zone needs no restart), and the whole app follows that zone.
- **Steady connection to Home Assistant's events**: the log showed "Home Assistant event connection: TimeoutError" and a reconnect every minute. Answering the Supervisor's keep-alive ping left the app waiting for a message that didn't come, so its own keep-alive stopped and the read timed out; for a few seconds each minute, messages between the household apps could be missed. It now answers and carries on.

## 2.4.3

- **The Household Assistant sees the schedule too**: asked for tasks for today, tomorrow or the week, Todo also
  says what's on the Schedule those days (as the Calendar shows both), so "tasks for today and tomorrow" no longer
  misses a dentist appointment or trash day. A new *tomorrow* choice, and when the days asked about have no tasks,
  the next ones due after them, so "nothing today" isn't read as "nothing this week".

## 2.4.2

- **Links open the right page**: a maintenance notification opens the Maintenance tab, and the Household Assistant's answers open the Dashboard, the list they talk about, Lists or Schedule. `#/lists/<id>` opens a list.

## 2.4.1

- **Notifications open the app for everyone**: tapping a maintenance notification opened the admin's Settings → Apps page (`/hassio/ingress/…`) — or nothing, for anyone who isn't an admin. It now opens Todo's own sidebar page, learnt from the Supervisor at start-up; an app that isn't in the sidebar sends notifications without a link.

## 2.4.0

- **Answers the Household Assistant**: the new Household Assistant app can ask Todo for a person's tasks ("What's on my list today?" — today's and overdue, this week's, overdue or all; titles, dates, lists and who, never notes), their lists, and what's coming up on the schedule, with a link back to Todo. It can also **add a task** to one of their lists, but only after the person taps the exact change it proposes; the task shows "from Assistant". On by default; an admin can turn it off in **App settings → Household Assistant**, and each person on **Settings → Household Assistant**.

## 2.3.2

- **Shared code**: a link or notification that opens a page inside the app no longer counts as pressing Back, so the next Back goes to the page you came from instead of closing the app.

## 2.3.1

- **Security**: the app now ignores forwarded-address headers (`X-Forwarded-For`): only Home Assistant's ingress proxy itself can reach it, whatever a request claims. No visible change.
- **Security**: cross-site form posts are refused — a change sent to the app from a page on another website is turned away. The app's own pages and the Home Assistant app work as before.

## 2.3.0

- **Checklists from Household Docs**: *Make a Todo list* in the new Household Docs app turns a checklist into tasks here — in a new list (private or shared) or one you pick. Indented items become the task's checklist, ticked items arrive completed, and each task shows **from Docs**. Todo checks you may add to that list, exactly as in the app; dates, assignees and reminders are then set here as usual, and nobody is notified when the tasks arrive.
- **Admin → App settings → Connected apps**: the other household apps this one exchanges messages with, their version, when they were last heard from and what they can do. Read only.
- The household apps' messages travel over Home Assistant's own event bus — no new permissions. DOCS.md shows how to keep them out of Home Assistant's history.

## 2.2.0

- **Themes**: Midnight, Slate, Daylight and **Auto** (follows your device) — the same four in every household app. Ink is now Midnight; your saved choice carries over.
- **App settings page redrawn**: one card per group, each setting with its range and default under it, problems shown at the field before saving, and Save / Discard with a count of unsaved changes. Every setting, default and limit is unchanged. The maintenance folder is saved with the page's **Save** after **Check**.
- **Admin → People**: one card per person; the notify editor says **Send a test** and shows a result for each service.
- **How the app sees you** and the **No admin yet** banner use the same wording in every household app; the banner names the user name to add to `admin_users`.
- **Done history CSV**: text cells that start with `=`, `+`, `-`, `@` or a tab get a leading `'`, so a spreadsheet can't run them as formulas. Dates and costs are unchanged.
- **Security**: pages now send a Content-Security-Policy and `nosniff` header; scripts moved out of the pages into files. No visible change.
- Under the hood: this app now shares its code for Home Assistant sign-in, people and notifications, settings, backups and the page helpers with the other household apps (one copy, kept in step), so fixes reach every app at once. Nothing was removed.

## 2.1.0

- Reminders and "assigned to you" notifications for a task or schedule item with a place now show the place's address and phone, with **Directions** and **Call** buttons on phones with the Home Assistant Companion app. The daily digest and weekly summary add the address and phone under the item.
- "Assigned to you" notifications now include the place's name, and tapping them opens the item's link.
- New App setting **Place details in reminders** (on by default) to send only the place's name instead.

## 2.0.0

First public release, in the Household apps repository (https://github.com/sameerkotra/ha-apps).

- Shared household lists and a private list for each person, with due dates, priorities, assignees, checklists and links.
- Calendar and dashboard: month and agenda views, overdue and upcoming tiles, and a workload card per person.
- A schedule of recurring things like trash day, with skips and moved dates, published to Home Assistant as sensors if you want.
- Reminders to each person's phone through Home Assistant: daily digest, weekly summary, "N before" reminders and "assigned to you" pings.
- Places address book with optional drive times from home (off by default; uses OpenStreetMap services when turned on).
- House maintenance with suggestions, Mark done, history, costs, files and reminders.
- Sign-in with your Home Assistant account, in-app admin settings, "act as" another person, and database backup and restore.
