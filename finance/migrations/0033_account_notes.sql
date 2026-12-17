-- Notes on an account (SPEC.md section 6): the person's own free text — where the paper statements come from, the
-- branch's phone number, which card is in whose wallet — shown at the top of the account's page. NULL: none.

ALTER TABLE accounts ADD COLUMN notes TEXT;

INSERT INTO schema_version (version) VALUES (33);
