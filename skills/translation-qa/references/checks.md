# Checks reference

Every check id the script prints, what it catches, and why it matters.

| Check | Severity | What it means |
|---|---|---|
| `placeholder` | Critical | Format specifiers (`%@`, `%d`, `%lld`, `%1$s`) or named placeholders (`{{name}}`, `{name}`) differ. An extra or changed specifier can crash `String(format:)` / `getString()` or print garbage. Also a String Catalog substitution that isn't defined, or shows a different type than its own. |
| `placeholder-order` | Critical | Same specifiers, different order, no positions. Swap them to `%1$@` / `%2$d` so arguments land in the right slot. |
| `placeholder-missing` | Major | The target drops a value the source shows. Not a crash, but the user loses information. Not reported for a `zero` form (except Latvian), or for `one`/`two` in languages where `one` means exactly 1. |
| `missing` | Major | No translation for the key in this language. |
| `empty` | Major | The translation exists but is blank. |
| `plural` | Major | Required CLDR plural forms are missing, or the source is plural and the target is a single string (fine in languages with only `other`, except on Android). Missing forms in the source are reported too, except in JSON. |
| `plural-extra` | Minor | Forms the language never uses (e.g. `one` in Japanese). Harmless, usually leftovers. `zero` is always allowed. |
| `untranslated` | Major / Minor | Target identical to source. Minor for a single word, which is often correct. |
| `wrong-script` | Major | Mostly Latin text in a language written in another script (Russian, Korean, Japanese, Arabic...). Brand names inside a translated sentence are allowed. |
| `script-mix` | Major | For languages without a fixed script (Uzbek, Serbian Latin...), a string in a different script from the rest. Catches Cyrillic Uzbek in a Latin Uzbek catalog. |
| `mixed-letters` | Major | One word mixes Latin and Cyrillic letters, e.g. Latin "o" or "C" inside a Russian word. Looks right, breaks search, sorting and spell check. |
| `markup` | Major | HTML/XML tags differ (`<b>`, `<a>`). |
| `glossary` | Major | A glossary term in the source isn't rendered as the glossary says. Matching is by stem (first letters) to allow for inflection, so check by reading in heavily inflected languages. A row for the exact locale (`en-GB`) beats a row for the language (`en`) or `*`. Inside a longer glossary term ("free bet"), the shorter one ("bet") isn't checked. |
| `duplicate-key` | Major | Key defined twice in one file; the last one silently wins. |
| `too-long` | Minor | Target much longer than source (ratio depends on source length; CJK characters count double). Likely overflow in buttons and labels. |
| `too-short` | Minor | Target much shorter than a long source; part may be missing. Acronyms are skipped. |
| `state` | Minor | String Catalog state is `new`, `needs_review` or `stale`. |
| `address` | Minor | Formal and informal "you" mixed within one language or one string. The majority wins; on a tie both sides are listed. `--address` sets the house style. |
| `whitespace` | Minor | Leading/trailing spaces differ from source (breaks concatenation) or a double space. |
| `end-punctuation` | Minor | Source and target end differently (period, ?, !, :, ellipsis). Script equivalents (`。`, `？`, `؟`) count as the same. |
| `fr-spacing` | Minor | French needs a (narrow) no-break space before `! ? ; :` and inside `« »`. Canadian French only before `:`. |
| `quotes` | Minor | Straight `"…"` where the language uses „…“ (German, Czech), „…” (Polish) or «…» (Russian, Ukrainian, French, Kazakh, Swiss German). For German and Russian, also another language's curly quotes. |
| `obsolete` | Minor | Key exists in a translation but not in the source. |
| `no-source` | Major | The source language file wasn't found. Pass `--source-lang`. |

## Plural rules used

Required forms (optional forms in brackets):

- `other` only: ja, ko, zh, th, vi, id, ms and others
- `one, other`: en, de, nl, sv, da, nb, fi, et, el, hu, tr, bg, kk, uz, hi and others
- `one, other` [`many`]: fr, es, it, pt, ca (`many` is for millions, often left out)
- `one, few, many, other`: ru, uk, be, pl
- `one, few, other` [`many`]: cs, sk, lt
- `one, few, other`: hr, sr, bs, ro
- `one, two, few, other`: sl
- `zero, one, other`: lv
- `one, two, other`: he
- `zero, one, two, few, many, other`: ar, cy

## How languages are detected

- `.xcstrings`: from the file (`sourceLanguage`, `localizations`).
- `.strings`: the `.lproj` folder (`Base.lproj` counts as the source).
- Android: the `values-xx`, `values-xx-rYY` or `values-b+xx+Script` folder; `values` is the source.
- JSON: the file name (`de.json`) or the nearest folder named like a language (`locales/de/common.json`). Other JSON files are ignored.

## Known limits

- `.stringsdict`, `.xliff`, `.po`, `.arb` are not parsed.
- String Catalog substitutions (`%#@name@`) are checked inside each substitution, not against the parent string's specifiers.
- Address detection is word-list based; ambiguous words are expected.
- Length checks don't know the real UI width.
