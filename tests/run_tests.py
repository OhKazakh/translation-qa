#!/usr/bin/env python3
"""Runs l10n_qa.py on the fixtures and checks every planted bug is found
and the clean strings stay clean. Usage: python3 -I tests/run_tests.py"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "translation-qa", "scripts", "l10n_qa.py")
FX = os.path.join(HERE, "fixtures")

# (fixture dirs, extra args, expected (check, lang, key), keys that must stay clean)
CASES = [
    (["ios"], ["--glossary", os.path.join(FX, "glossary.csv")], [
        ("missing", "de", "logout"),
        ("placeholder", "de", "balance"),
        ("placeholder-order", "de", "sent_to"),
        ("plural", "ru", "items_count"),
        ("mixed-letters", "ru", "bonus_title"),
        ("glossary", "ru", "bonus_title"),
        ("untranslated", "ko", "deposit"),
        ("untranslated", "de", "forgot_pw"),
        ("too-long", "de", "play"),
        ("fr-spacing", "fr", "great"),
        ("state", "ru", "terms"),
        ("empty", "de", "help"),
        ("script-mix", "uz", "profile"),
        ("address", "de", "bonus_title"),
    ], ["welcome", "settings", "spins_left", "app_name"]),
    (["android"], [], [
        ("placeholder", "ru", "greeting"),
        ("markup", "ru", "win_banner"),
        ("duplicate-key", "ru", "cancel"),
        ("obsolete", "ru", "old_promo"),
        ("missing", "de", "cancel"),
        ("missing", "de", "tip"),
        ("plural", "de", "days_left"),
    ], ["app_name", "tabs[0]", "tabs[1]"]),
    (["apple-strings"], [], [
        ("duplicate-key", "de", "save"),
        ("missing", "de", "close"),
        ("quotes", "de", "greeting"),
    ], ["ok"]),
    (["web"], [], [
        ("placeholder", "ru", "hello"),
        ("plural", "ru", "coins"),
        ("plural", "de", "spins"),
        ("missing", "de", "quote"),
        ("obsolete", "ru", "legacy"),
        ("untranslated", "de", "nav.wallet"),  # minor: one word, may be fine
        ("quotes", "ru", "quote"),
    ], ["nav.home"]),
    (["xcstrings-edge"], ["--glossary", os.path.join(FX, "xcstrings-edge", "glossary.csv"),
                          "--only", "quotes,fr-spacing,address,glossary,placeholder,plural,state"], [
        ("quotes", "de", "quotes.english"),
        ("quotes", "ru", "quotes.english"),
        ("quotes", "de", "quotes.closing"),
        ("quotes", "ru", "quotes.closing"),
        ("quotes", "de", "quotes.french"),
        ("fr-spacing", "fr", "fr.paren"),
        ("fr-spacing", "fr", "fr.placeholder"),
        ("address", "de", "tone.both"),
        ("address", "fr", "tone.both"),
        ("address", "es", "tone.both"),
        ("address", "de", "tie.formal"),
        ("address", "de", "tie.informal"),
        ("glossary", "en-GB", "gloss.region"),
        ("placeholder", "de", "sub.undefined"),
        ("placeholder", "de", "sub.type {period}"),
        ("plural", "en", "source.plural"),
        ("state", "de", "phrases"),
    ], ["quotes.ok", "quotes.html", "fr.timer", "fr.canada", "tone.a", "tone.neutral", "gloss.region_ok", "sub.ok"]),
    # Correct strings that look wrong, each next to a real bug of the same kind.
    (["false-alarms"], ["--glossary", os.path.join(FX, "false-alarms", "glossary.csv")], [
        ("placeholder", "de", "percent.real"),
        ("placeholder", "de", "percent.escaped"),
        ("glossary", "de", "term.both"),
        ("glossary", "de", "term.two_rows"),
        ("missing", "de", "sub.missing"),
        ("plural", "ru", "days.single"),
        ("placeholder-missing", "lv", "files.lv [zero]"),
        ("placeholder-missing", "ko", "days.dropped"),
        ("plural", "ko", "days_xml"),
        ("too-short", "ja", "cut"),
    ], ["", "percent", "term.longer", "sub.missing {count}", "files", "term.yo", "days", "acronym"]),
]

failed = 0
for dirs, extra, expected, clean in CASES:
    cmd = [sys.executable, "-I", SCRIPT, *[os.path.join(FX, d) for d in dirs], "--format", "json",
           "--fail-on", "none", *extra]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print("FAIL run", dirs, res.stderr); failed += 1; continue
    issues = json.loads(res.stdout)["issues"]
    found = {(i["check"], i["lang"], i["key"]) for i in issues}
    for e in expected:
        ok = e in found
        failed += not ok
        print(("ok   " if ok else "MISS ") + " ".join(e))
    for k in clean:
        bad = [i for i in issues if i["key"] == k or i["key"].startswith(k + " ")]
        failed += bool(bad)
        print(("ok   clean " if not bad else "FP   ") + k + ("" if not bad else f" {[(b['check'], b['lang']) for b in bad]}"))
    planted = set(expected)
    extra_found = sorted(found - planted)
    if extra_found:
        print("  also reported (check these are real):", extra_found)
# A glossary with other column names must be refused, not silently ignored.
bad_glossary = os.path.join(FX, "ios", "Localizable.xcstrings")
res = subprocess.run([sys.executable, "-I", SCRIPT, os.path.join(FX, "ios"), "--glossary", bad_glossary],
                     capture_output=True, text=True)
ok = res.returncode == 2 and "source,lang,target" in res.stderr
failed += not ok
print(("ok   " if ok else "MISS ") + "glossary without the right columns is refused")

print("FAILED" if failed else "ALL PASSED", f"({failed} problems)")
sys.exit(1 if failed else 0)
