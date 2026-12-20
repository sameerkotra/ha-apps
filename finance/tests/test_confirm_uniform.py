"""Checking an upload against its PDF works the same way for a bank statement, a utility bill and a toll statement
(SPEC.md section 7.6): the viewer highlights what was read, shows the figures (a statement's number of transactions,
a toll statement's passes), and has Confirm; each check page's form is marked so the viewer submits it (with the
person's edits); the upload lists offer Open PDF and Check & confirm / Review, never a confirm without the PDF.
And an account's notes (section 6). All amounts, names and accounts here are invented."""
import re

PDF_LINES = ["Statement period 10/01/2026 - 10/31/2026", "Previous balance 1,000.00", "Deposits 2,500.00",
             "Withdrawals 1,234.56", "New balance 2,265.44"]


def _statement(env, needs_confirmation=1, flagged=False):
    a = env.account()
    sid = env.insert("statements", user_id="tester", account_id=a, pdf_path=env.pdf(PDF_LINES), status="pending_review",
                     needs_confirmation=needs_confirmation, original_filename="oct.pdf", previous_balance=1000.0,
                     new_balance=2265.44)
    env.txn(a, "2026-10-02", 2500.0, "PAYROLL", statement_id=sid)
    env.txn(a, "2026-10-05", -1000.0, "RENT", statement_id=sid)
    env.txn(a, "2026-10-09", -234.56, "GROCERY", statement_id=sid,
            **({"review_status": "pending_review"} if flagged else {}))
    return a, sid


def test_statement_viewer_figures_highlights_and_confirm(env):
    _a, sid = _statement(env)
    page = env.get(f"pdf-view?kind=statement&id={sid}&embed=1").text
    assert "Transactions <strong>3</strong>" in page and "Awaiting confirmation" in page
    for label in ("Money in", "Money out", "Opening balance", "Closing balance"):
        assert re.search(rf"<strong>{label}</strong> [\d,.]+\s*&mdash; found on page", page), label
    assert page.count('class="pdf-hit pdf-hit-') >= 4                      # 2,500.00 1,234.56 1,000.00 2,265.44
    form = re.search(r'<form method="post" action="statement-confirm"[^>]*>', page).group(0)
    assert f'data-review-form="statement:{sid}"' in form and 'target="_parent"' in form
    assert f'href="statement-confirm?id={sid}"' in page                    # the full check page too
    assert env.post("statement-confirm", data={"id": sid}).status_code == 303
    with env.db() as c:
        assert c.execute("SELECT confirmed_at FROM statements WHERE id=?", (sid,)).fetchone()[0]
    assert "Awaiting confirmation" not in env.get(f"pdf-view?kind=statement&id={sid}").text


def test_statement_with_rows_to_review_points_at_review(env):
    _a, sid = _statement(env, needs_confirmation=0, flagged=True)
    page = env.get(f"pdf-view?kind=statement&id={sid}").text
    assert "Needs review" in page and "1 transaction needs review" in page
    assert 'class="pdf-confirm"' not in page and f'href="review?statement_id={sid}"' in page


def test_upload_lists_never_confirm_without_the_pdf(env):
    _a, sid = _statement(env)
    history = env.get("uploads").text
    assert f'href="statement-confirm?id={sid}"' in history and "Check &amp; confirm" in history
    assert 'hx-post="statement-confirm' not in history                     # no blind Confirm in the list
    assert f'data-pdf-url="pdf-view?kind=statement&amp;id={sid}' in history


def test_check_pages_are_marked_for_the_viewer(env):
    _a, sid = _statement(env)
    page = env.get(f"statement-confirm?id={sid}").text
    assert f'data-review-form="statement:{sid}"' in page and "Transactions <strong>3</strong>" in page
    assert "Check &amp; confirm: Checking" in page
    bid = env.insert("utility_bills", user_id="tester", provider="Xcel Energy", status="pending_review",
                     utility_type="gas", period_start_date="2026-01-01", period_end_date="2026-01-31", cost=41.2,
                     needs_confirmation=1, pdf_path=env.pdf(["Gas total $41.20"]))
    page = env.get(f"utility-review?id={bid}").text
    assert f'data-review-form="utility:{bid}"' in page and "Confirm &mdash; matches the PDF" in page
    assert re.search(r'class="sticky-bar confirm-bar">.*?pdf-open-btn', page, re.S)
    tid = env.insert("toll_statements", user_id="tester", status="pending_review", original_filename="t.pdf",
                     pdf_path=env.pdf(["Grand Totals -12.50"]), total_tolls_printed=12.5)
    page = env.get(f"toll-review?id={tid}").text
    assert f'data-review-form="toll:{tid}"' in page and "Confirm &mdash; matches the PDF" in page


def test_bill_viewer_highlights_and_confirms_as_read(env):
    lines = ["Gas service 01/05/2026 - 02/03/2026", "Usage 64 therms", "Total amount due $41.20",
             "Pay by Feb 24, 2026"]
    bid = env.insert("utility_bills", user_id="tester", provider="Xcel Energy", status="pending_review",
                     utility_type="gas", period_start_date="2026-01-05", period_end_date="2026-02-03", cost=41.2,
                     usage_amount=64, usage_unit="therms", due_date="2026-02-24", needs_confirmation=1,
                     pdf_path=env.pdf(lines), original_filename="gas.pdf")
    page = env.get(f"pdf-view?kind=utility&id={bid}&embed=1").text
    for label in ("Bill total", "Usage", "Period start", "Period end", "Due date"):
        assert re.search(rf"<strong>{label}</strong> [^<]+&mdash; found on page", page), label
    form = re.search(r'<form method="post" action="utility-resolve".*?</form>', page, re.S).group(0)
    fields = dict(re.findall(r'name="([^"]+)" value="([^"]*)"', form))
    assert fields == {"id": str(bid), "period_start_date": "2026-01-05", "period_end_date": "2026-02-03",
                      "cost": "41.20", "usage_amount": "64", "usage_unit": "therms", "due_date": "2026-02-24",
                      "account_number_last4": ""}
    assert env.post("utility-resolve", data=fields).status_code == 303
    with env.db() as c:
        row = c.execute("SELECT status, cost, usage_amount, due_date FROM utility_bills WHERE id=?", (bid,)).fetchone()
    assert tuple(row) == ("complete", 41.2, 64, "2026-02-24")


def test_a_bill_missing_its_cost_is_sent_to_the_review_page(env):
    bid = env.insert("utility_bills", user_id="tester", provider="Xcel Energy", status="pending_review",
                     utility_type="gas", period_start_date="2026-01-05", period_end_date="2026-02-03",
                     needs_confirmation=1, pdf_path=env.pdf(["Gas"]))
    page = env.get(f"pdf-view?kind=utility&id={bid}").text
    assert 'class="pdf-confirm"' not in page and "wasn&#39;t read" in page
    assert f'href="utility-review?id={bid}"' in page


def test_toll_viewer_confirms_the_preselected_readings(env):
    tid = env.insert("toll_statements", user_id="tester", status="pending_review", original_filename="t.pdf",
                     pdf_path=env.pdf(["Grand Totals -12.50"]), total_tolls_printed=12.5)
    page = env.get(f"pdf-view?kind=toll&id={tid}").text
    assert "Passes <strong>0</strong>" in page and "Needs review" in page
    assert re.search(r"<strong>Grand Totals</strong> 12\.50\s*&mdash; found on page", page)
    assert f'action="toll-resolve"' in page and f'data-review-form="toll:{tid}"' in page
    assert "the Grand Totals is 12.50" in page and f'href="toll-review?id={tid}"' in page


def test_account_notes(env):
    a = env.account()
    page = env.get(f"account?id={a}").text
    assert 'id="account-notes"' in page and "No notes yet" in page
    note = "Paper statements arrive mid-month.\nBranch: 555-0100"
    assert env.post("account-notes", data={"id": a, "notes": "  " + note + "  "}).status_code == 303
    page = env.get(f"account?id={a}").text
    assert "Paper statements arrive mid-month.\nBranch: 555-0100</div>" in page and "Edit notes" in page
    assert env.post("account-notes", data={"id": a, "notes": "<script>x</script>"}).status_code == 303
    assert "&lt;script&gt;x&lt;/script&gt;" in env.get(f"account?id={a}").text
    assert env.post("account-notes", data={"id": a, "notes": "x" * 4001}).status_code == 400
    other = env.account(name="Hers", user="someone")
    assert env.post("account-notes", data={"id": other, "notes": "mine"}).status_code == 404
    assert env.post("account-notes", data={"id": a, "notes": "   "}).status_code == 303
    with env.db() as c:
        assert c.execute("SELECT notes FROM accounts WHERE id=?", (a,)).fetchone()[0] is None
        assert c.execute("SELECT notes FROM accounts WHERE id=?", (other,)).fetchone()[0] is None


def test_no_browser_pop_ups_in_the_pages():
    # alert / confirm / prompt look foreign in the Home Assistant app and some phone web views don't show them: the
    # app's own toasts and dialog (static/common/ui.js) are used instead
    import re
    from pathlib import Path
    static = Path(__file__).resolve().parents[1] / "app" / "static"
    popup = re.compile(r"(?<![.\w])(?:alert|confirm|prompt)\(")
    for js in list(static.glob("*.js")) + list((static / "pages").glob("*.js")):
        if js.name == "htmx.min.js":
            continue
        assert popup.findall(js.read_text(encoding="utf-8")) == [], js.name
    base = (static / "base.js").read_text(encoding="utf-8")
    assert "UI.confirmDialog(" in base and 'on("submit", "form[data-confirm]"' in base
    assert 'data-confirmed' in base                       # OK submits the form again, and that submit passes


def test_accounts_list_shows_the_notes_under_the_name(env):
    a, b = env.account(), env.account(name="No notes")
    assert env.post("account-notes", data={"id": a, "notes": "Joint with <b>Asha</b>\nPaper statements"}).status_code == 303
    page = env.get("accounts").text
    assert page.count('class="acct-notes-preview"') == 1 and f'href="account?id={a}#account-notes"' in page
    assert "Joint with &lt;b&gt;Asha&lt;/b&gt;\nPaper statements</span></a>" in page and "<b>Asha</b>" not in page
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "app" / "static" / "style.css").read_text(encoding="utf-8")
    rule = css[css.index(".acct-notes-preview {"):]
    assert "width: 0; min-width: 100%" in rule[:rule.index("}")]          # never widens the table


def test_recurring_page_lists_possibly_recurring_below_the_recurring_charges():
    from pathlib import Path
    page = (Path(__file__).resolve().parents[1] / "app" / "templates" / "recurring.html").read_text(encoding="utf-8")
    assert page.index("<h2>All recurring charges</h2>") < page.index("<h2>Possibly recurring</h2>") < page.index("Dismissed (")


def test_account_notes_wrap_in_every_browser():
    # overflow-wrap: anywhere isn't in Safari before 15.4: break-word comes first so long links still wrap there
    import re
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "app" / "static" / "style.css").read_text(encoding="utf-8")
    rule = re.search(r"\.account-notes-text \{([^}]*)\}", css).group(1)
    assert "white-space: pre-wrap" in rule and "word-break: break-word" in rule
    assert rule.index("overflow-wrap: break-word") < rule.index("overflow-wrap: anywhere")
