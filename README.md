# translation-qa

A Claude Code skill that checks app translations the way a localization QA reviewer does, then reviews them for meaning.

It reads **Xcode String Catalogs (.xcstrings)**, **Apple .strings**, **Android strings.xml** and **JSON locale files** (i18next, ICU, flat or nested), and reports by severity:

- **Critical:** placeholder mismatches that crash `String(format:)` or `getString()` (`%d` → `%@`, missing `{{name}}`, swapped order without `%1$@`)
- **Major:** missing or empty translations, missing CLDR plural forms (Russian `few`/`many`, Arabic's six forms), untranslated text, Latin text in Korean or Russian, look-alike Latin letters inside Cyrillic words (`бoнус` with a Latin `o`), broken markup, glossary violations, duplicate keys
- **Minor:** text likely too long for buttons, formal and informal "you" mixed (Sie/du, vous/tu, вы/ты, сіз/сен), French spacing, quotes, whitespace and punctuation, `needs_review` states

Then Claude reads the translations for what a script can't see: changed meaning, inconsistent terms, wrong register.

The checks run as a plain Python 3 script with no dependencies, so they're fast on catalogs with thousands of strings and work in CI.

## Install

As a plugin, in Claude Code:

```
/plugin marketplace add OhKazakh/translation-qa
/plugin install translation-qa@baluanov-l10n
```

Or with the skills CLI:

```
npx skills add OhKazakh/translation-qa
```

Or copy `skills/translation-qa/` into `~/.claude/skills/`.

## Use

Ask Claude in plain words:

> Check the translations in this project before the release

> QA the German and Russian strings in Localizable.xcstrings, we use informal du

> The translator sent back values-ru/strings.xml, anything broken?

## Run the checks without Claude

```bash
python3 skills/translation-qa/scripts/l10n_qa.py path/to/project
python3 skills/translation-qa/scripts/l10n_qa.py Localizable.xcstrings --glossary terms.csv --address de=informal --format csv > report.csv
```

Exit code 1 when a critical issue is found (`--fail-on` changes this), so it can gate a CI job. All options: `--help`. Every check is explained in [`skills/translation-qa/references/checks.md`](skills/translation-qa/references/checks.md).

## Tests

```bash
python3 -I tests/run_tests.py
```

The fixtures in `tests/fixtures/` hold planted bugs in all four formats; the test checks every one is found and the clean strings stay clean.

## Want a report you can hand to a translator?

**[String Catalog Checker for Mac](https://danbalua.gumroad.com/l/string-catalog-checker)** opens a String Catalog in a window, lets you filter and fix issues, manage your glossary, and exports an HTML or CSV report grouped by severity. Made by the author of this skill.

## License

MIT
