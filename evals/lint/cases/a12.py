"""A12 · a login on `review_ignore_logins` never makes a review item unheard
(#547) — replay A12 proves what the scanner and the review turn do with the
list; the static layer: the key is one name on every surface, the scanner is
handed the list, each site that reads a CR for something to answer carries
the same two-part test (the author is listed, the body opens with no agent
marker), and the fast track's address-review and review-clean leave an
ignored-only thread out. The marker half is what keeps a team that lists its
own bot from having every answered item read as unheard again.
"""

import re

from lib.lintkit import c, read, section, src

META = {
    "id": "A12",
}

KEY = "`review_ignore_logins`"
NORMAL = "case-insensitively, `app/` prefix and `[bot]` suffix stripped"
_scan = read("references/patrol-scan.md")
_test = re.sub(r"\s+", " ", section(_scan, r"^### The ignored-login test", r"^## The table"))
_ra1 = re.sub(r"\s+", " ", section(read("commands/review-answers.md"), r"^## 1\. ", r"^## 2\. "))

c.expect("pattern", "A12: the brief's test reads the list the main agent hands over",
         "hands you the config block's %s list" % KEY in _test)
c.expect("pattern", "A12: the brief's test compares normalized logins", NORMAL in _test)
c.expect("pattern", "A12: the brief's test never ignores a marker entry",
         "**and** its body does not open with `**[` or `✅ [`" in _test)
c.expect("pattern", "A12: the brief's test skips ignored entries when finding the latest",
         "The latest entry is the latest one not ignored" in _test)
c.expect("pattern", "A12: an item made only of ignored entries is not one",
         "A thread or an item with no other entry is not one" in _test
         and "does not keep a fast CR from review-clean" in _test)
c.expect("pattern", "A12: `bot_login` gets no implicit treatment in the test",
         "bot_login" not in _test)
for _row, _lit in (
        ("in-spec-review", "is a human answer (does not start with `**[` / `✅ [`; ignored "
                           "entries left out — the ignored-login test, below)"),
        ("track: fast", "**open review threads** (a thread whose every comment is ignored — "
                        "the ignored-login test, below — is not one, in this row's every test)"),
        ("in-user-review", "Any item whose latest entry — ignored entries left out (the "
                           "ignored-login test, below) — does **not** start with")):
    src("A12: the brief's `%s` row applies the test" % _row, "references/patrol-scan.md", _lit)
src("A12: patrol hands the scanner the list, normalized", "commands/patrol.md",
    "config block's `review_ignore_logins` list (normalized the same way; empty\n"
    "when the key is absent) for the scanner's ignored-login test")
c.expect("pattern", "A12: the fast track's address-review leaves ignored comments out",
         "an ignored comment gets no fix and no reply, and a thread made only of them is not an "
         "open review thread, here or in step 3"
         in re.sub(r"\s+", " ", read("commands/patrol.md")))
c.expect("pattern", "A12: review-answers § 1 reads the key from the block",
         "the config block's %s (optional, comma-separated logins; absent or empty → nothing "
         "is ignored)" % KEY in _ra1)
c.expect("pattern", "A12: review-answers § 1 compares normalized logins and keeps marker "
         "entries", NORMAL in _ra1 and "and it does not open with `**[` or `✅ [`" in _ra1)
c.expect("pattern", "A12: review-answers § 1 — a person's comment followed by an ignored one "
         "is still unheard; an ignored-only item is not an item",
         "a person's comment followed by an ignored one is still unheard, and an item with no "
         "other entry is not an item" in _ra1)
src("A12: tip leaves ignored entries out of its unheard count", "commands/tip.md",
    "entries the block's `review_ignore_logins` ignores are left out first")
src("A12: init documents the key", "commands/init.md",
    "- `review_ignore_logins` — optional: comma-separated forge logins whose")
src("A12: README's block carries the key", "README.md",
    "- review_ignore_logins: <login>, <login>   # optional — logins whose review comments are "
    "never answered; absent = everyone is answered, bots included")
src("A12: the onboarding builder offers the key", "docs/onboarding.html",
    "['review_ignore_logins', () => $('f_ignore').value.trim()],")
