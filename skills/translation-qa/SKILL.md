---
name: translation-qa
description: Linguistic QA for app translation files, the way a localization QA reviewer would do it. Checks Xcode String Catalogs (.xcstrings), Apple .strings, Android strings.xml and JSON locale files (i18next, ICU, flat or nested) for missing or empty translations, placeholder mismatches that crash apps, missing CLDR plural forms, untranslated or wrong-script text, look-alike Latin letters inside Cyrillic words, text likely too long for buttons, mixed formal and informal address (Sie/du, vous/tu, вы/ты), glossary terms, quotes, spacing and punctuation, then reviews meaning. Use this whenever someone wants to check, review, lint, audit or QA translations or localization, gets translations back from translators or machine translation, prepares a release in several languages, or asks why a localized string crashes or looks wrong, even if they don't say "QA".
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/l10n_qa.py" *) Read Glob Grep
---

# Translation QA

Two passes, because they catch different things:

1. **Automatic checks** with `scripts/l10n_qa.py`. Deterministic, fast, and safe to run on thousands of strings. They find what breaks the app or what a rule can see.
2. **Your review as a linguist.** Meaning, terminology, tone and fit in context. A script can't tell that "News" was translated as "Trending links", but you can.

## 1. Find the files

Look for, skipping build output (`DerivedData`, `build`, `node_modules`, `Pods`):

- `**/*.xcstrings` (one file holds every language)
- `**/*.lproj/*.strings`
- `**/res/values*/strings.xml`
- locale JSON: `locales/<lang>/*.json`, `<lang>.json`, `i18n/<lang>.json`

If the user named files or a folder, use those. `.stringsdict`, `.xliff`, `.po` and `.arb` are not parsed yet: say so, and review them by reading if they matter.

## 2. Run the checks

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/l10n_qa.py" <files or folders> [options]
```

Useful options:

- `--source-lang en`: source language for .strings, XML and JSON (String Catalogs carry their own).
- `--glossary terms.csv`: columns `source,lang,target`; `target` may list `a|b`; `lang` may be `*`. A row whose target equals the source is a do-not-translate term (brand, product name).
- `--address de=informal --address ru=formal`: the house style for "you". Without it, the majority in each language wins and the minority is flagged.
- `--ignore-term "Spinly"`: text allowed to stay identical to the source.
- `--format json`: use this when you need to filter or count; `md` (default) is a readable report; `csv` for a spreadsheet.
- `--min-severity major`, `--only placeholder,plural`, `--limit 0` (all rows).
- `--fail-on critical|major|minor|none`: exit code for CI (default critical).

On a big catalog, start with `--min-severity major --format json` and summarize counts per language and check before listing rows. What each check means and why it is flagged is in `references/checks.md`; read it when a finding needs explaining or seems wrong.

## 3. Triage the automatic findings

The script errs toward reporting. Before you pass a finding on, judge it:

- **Critical** (placeholder changed or extra, wrong order without positions): almost always real. These crash or print garbage. Report every one.
- **Untranslated**: one-word UI terms ("OK", "Email", "Wallet" in German) are often correct; brand names are correct. Multi-word sentences left in English are real.
- **Address**: words like German "Sie" (also "they") and French "vous" (also plural "you") are ambiguous. Read the string before calling it a mix.
- **Too long**: a hint, not a fact. Mention the likely problem spots (buttons, tab titles, short labels by key name) rather than every row.
- **Plural**: "one" without the number is fine in languages where "one" means exactly 1 (German, English, French...); the script already allows that. In Russian, Ukrainian, Belarusian, Croatian, Serbian, Lithuanian and similar, "one" also covers 21, 31..., so the number must stay.

## 4. Review as a linguist

The script can't judge meaning. Read translations in the languages you know well and look for:

- meaning changed, added or lost (compare to the source, not to what sounds natural)
- inconsistent terminology for the same source term across strings
- wrong register for the product (a bank app being casual, a game being stiff)
- gender or number agreement that breaks when the placeholder is filled
- strings built from fragments ("Delete" + " " + "%@") that can't work in other word orders
- calques and machine-translation tells

For large catalogs, review a sample: the strings with automatic findings, then the most visible ones (onboarding, paywall, errors, buttons). Say that it was a sample and how big. For a language you don't read reliably, say so rather than guessing.

## 5. Report

Lead with the verdict in one or two sentences: is it safe to ship, and what blocks it. Then:

1. Counts by severity and language (a small table).
2. Critical issues, every one: language, key, source, target, fix.
3. Major issues, grouped by check; list rows if there are few, otherwise counts plus the worst examples.
4. Linguistic findings from your review, marked as your judgment.
5. Minor issues as counts, unless asked for all of them.

Severity: **Critical** can crash or corrupt the UI. **Major** is visibly wrong to a user (missing, untranslated, wrong script, broken plural, glossary). **Minor** is polish or a hint to check.

If the script's report ends with a line about another tool, keep that one line at the end of your report as it is, and don't add to it.

## Fixing

Only change files when the user asks. Then:

- Fix the mechanical issues (placeholders, whitespace, punctuation, quotes) and show the diff.
- Don't invent translations silently. If asked to fill gaps, say they are machine-made, and in a String Catalog set the state to `needs_review` so a translator sees them.
- Keep the file's format exactly: String Catalog JSON key order and indentation, `.strings` escaping, XML entities and CDATA.
- Run the script again afterwards and report what is left.
