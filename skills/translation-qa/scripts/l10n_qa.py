#!/usr/bin/env python3
"""l10n_qa.py - LQA-style checks for app translation files.

Formats: Xcode String Catalogs (.xcstrings), Apple .strings, Android
strings.xml (values*/), JSON locale files (flat, nested, i18next, ICU).

Usage:
  l10n_qa.py PATH [PATH ...] [--source-lang en] [--format md|json|csv]
             [--glossary terms.csv] [--address de=informal ...]
             [--ignore-term Brand ...] [--min-severity minor]
             [--fail-on critical|major|minor|none]

PATH can be a file or a folder. Folders are searched for supported files.
The language of each file is read from its path (de.lproj, values-de,
de.json, locales/de/common.json) or from inside the file (.xcstrings).

Standard library only. Exit code 1 when an issue at or above --fail-on
is found (default: critical), else 0.
"""

import argparse
import csv
import io
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

# One line at the end of the Markdown report. Leave empty to print nothing.
PROMO = ""  # e.g. "Shareable HTML reports and more checks: String Catalog Checker for Mac, https://..."

SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2}

# ---------------------------------------------------------------------------
# CLDR cardinal plural categories. "req" must exist, "opt" may exist.
# "many" in fr/es/it/pt/ca and decimals-only "many" in cs/sk/lt is optional:
# it only applies to large or fractional numbers.
# ---------------------------------------------------------------------------
_OTHER = {"req": {"other"}, "opt": set()}
_ONE_OTHER = {"req": {"one", "other"}, "opt": set()}
_ROMANCE = {"req": {"one", "other"}, "opt": {"many"}}
PLURALS = {
    **{l: _OTHER for l in "ja ko zh yue th vi id ms km lo my jv su".split()},
    **{l: _ONE_OTHER for l in (
        "en de nl sv da nb nn no fi et el hu tr az bg ka kk uz ky hi bn ur ta te ml mr "
        "gu kn sw af eu gl is sq mn ne pa fil tl fa am ps si zu xh as or ha so").split()},
    **{l: _ROMANCE for l in "fr es it pt ca".split()},
    "ru": {"req": {"one", "few", "many", "other"}, "opt": set()},
    "uk": {"req": {"one", "few", "many", "other"}, "opt": set()},
    "be": {"req": {"one", "few", "many", "other"}, "opt": set()},
    "pl": {"req": {"one", "few", "many", "other"}, "opt": set()},
    "cs": {"req": {"one", "few", "other"}, "opt": {"many"}},
    "sk": {"req": {"one", "few", "other"}, "opt": {"many"}},
    "lt": {"req": {"one", "few", "other"}, "opt": {"many"}},
    "hr": {"req": {"one", "few", "other"}, "opt": set()},
    "sr": {"req": {"one", "few", "other"}, "opt": set()},
    "bs": {"req": {"one", "few", "other"}, "opt": set()},
    "ro": {"req": {"one", "few", "other"}, "opt": set()},
    "sl": {"req": {"one", "two", "few", "other"}, "opt": set()},
    "lv": {"req": {"zero", "one", "other"}, "opt": set()},
    "he": {"req": {"one", "two", "other"}, "opt": set()},
    "ar": {"req": {"zero", "one", "two", "few", "many", "other"}, "opt": set()},
    "ga": {"req": {"one", "two", "few", "many", "other"}, "opt": set()},
    "mt": {"req": {"one", "two", "few", "many", "other"}, "opt": set()},
    "cy": {"req": {"zero", "one", "two", "few", "many", "other"}, "opt": set()},
}
PLURAL_CATS = {"zero", "one", "two", "few", "many", "other"}
# Languages whose 'one' form also covers 21, 31, ... so it must show the number.
ONE_COVERS_MORE = set("ru uk be hr sr bs lt lv sl is mk".split())

# Expected writing script per language (base code). Latin-script languages
# are not listed: for them the "identical to source" check does the work.
SCRIPT_BY_LANG = {
    **{l: "CYRILLIC" for l in "ru uk be bg sr mk kk ky mn tg".split()},
    "ko": "HANGUL", "ja": "JAPANESE", "zh": "HAN", "yue": "HAN",
    **{l: "ARABIC" for l in "ar fa ur ps".split()},
    "he": "HEBREW", "el": "GREEK", "th": "THAI", "ka": "GEORGIAN", "hy": "ARMENIAN",
    **{l: "DEVANAGARI" for l in "hi mr ne".split()},
    "bn": "BENGALI", "ta": "TAMIL", "te": "TELUGU", "kn": "KANNADA", "ml": "MALAYALAM",
    "gu": "GUJARATI", "pa": "GURMUKHI", "km": "KHMER", "lo": "LAO", "my": "MYANMAR",
    "si": "SINHALA", "am": "ETHIOPIC",
}

# Formal vs informal "you". Patterns are matched as whole words.
ADDRESS = {
    "de": (r"Sie|Ihnen|Ihr|Ihre|Ihrem|Ihren|Ihrer|Ihres",
           r"[dD]u|[dD]ich|[dD]ir|[dD]ein|[dD]eine|[dD]einem|[dD]einen|[dD]einer|[dD]eines"),
    "fr": (r"(?<!rendez-)[vV]ous|[vV]otre|[vV]os", r"[tT]u|[tT]oi|[tT]e|(?<!(?i:le|un|du|de|ce) )[tT]on|[tT]es|[tT]a"),
    "ru": (r"[вВ]ы|[вВ]ас|[вВ]ам|[вВ]ами|[вВ]аш|[вВ]аша|[вВ]аше|[вВ]аши|[вВ]ашего|[вВ]ашей|[вВ]ашим|[вВ]аших",
           r"[тТ]ы|[тТ]ебя|[тТ]ебе|[тТ]обой|[тТ]вой|[тТ]воя|[тТ]воё|[тТ]вое|[тТ]вои|[тТ]воего|[тТ]воей|[тТ]воим|[тТ]воих"),
    "uk": (r"[вВ]и|[вВ]ас|[вВ]ам|[вВ]аш|[вВ]аша|[вВ]аше|[вВ]аші", r"[тТ]и|[тТ]ебе|[тТ]обі|[тТ]вій|[тТ]воя|[тТ]воє|[тТ]вої"),
    "kk": (r"[сС]із|[сС]ізге|[сС]ізді|[сС]іздің|[сС]ізбен", r"[сС]ен|[сС]аған|[сС]ені|[сС]енің|[сС]енімен"),
    "es": (r"[uU]sted|[uU]stedes", r"[tT]ú|[tT]us?|[tT]i|[tT]e|[cC]ontigo|[tT]uyo|[tT]uya|[tT]uyos|[tT]uyas"),
    "it": (r"Lei|Suo|Sua|Suoi|Sue", r"[tT]u|[tT]uo|[tT]ua|[tT]uoi|[tT]ue"),
    "nl": (r"[uU]|[uU]w", r"[jJ]e|[jJ]ij|[jJ]ouw|[jJ]ou"),
    "pl": (r"Pan|Pani|Pana|Panu|Państwo", r"[tT]y|[tT]wój|[tT]woja|[tT]woje|[tT]woich|[tT]obie|[cC]ię"),
    "tr": (r"[sS]iz|[sS]izin|[sS]ize", r"[sS]en|[sS]enin|[sS]ana"),
}

# Placeholders -------------------------------------------------------------
PRINTF_RE = re.compile(
    r"%(?:(\d+)\$)?[-+0#]*(?:\d+|\*)?(?:\.(?:\d+|\*))?(hh|h|ll|l|q|z|t|j|L)?([@dDiuUxXoOfFeEgGcCsSpaA])"
)
XC_SUBST_RE = re.compile(r"%(?:\d+\$)?#@(\w+)@")
MUSTACHE_RE = re.compile(r"\{\{\s*-?\s*([\w.]+)[^}]*\}\}")
ICU_ARG_RE = re.compile(r"(?<!\{)\{\s*([A-Za-z_]\w*)\s*(?:,|\})")
TAG_RE = re.compile(r"</?([a-zA-Z][\w-]*)[^<>]*?/?>")
URL_RE = re.compile(r"https?://\S+|www\.\S+|\S+@\S+\.\w+")


def printf_specs(s):
    """Return a sorted list of (position, type) for printf specifiers."""
    s = XC_SUBST_RE.sub("", s.replace("%%", ""))
    out, auto = [], 0
    if "%arg" in s:
        out.append((1, "arg"))
        s = s.replace("%arg", "")
    for m in PRINTF_RE.finditer(s):
        pos, length, conv = m.group(1), m.group(2) or "", m.group(3)
        if pos is None:
            auto += 1
            pos = auto
        t = conv.lower()
        if t in "di" or t == "u":
            t = "int"
        elif t in "feg" or t == "a":
            t = "float"
        elif t in "s@":
            t = "obj"
        out.append((int(pos), t))
    return sorted(out)


def placeholders(s):
    """All placeholders in a string, normalized for comparison."""
    pf = printf_specs(s)
    named = set(MUSTACHE_RE.findall(s))
    no_mustache = MUSTACHE_RE.sub("", s)
    named |= {"{" + n + "}" for n in ICU_ARG_RE.findall(no_mustache)
              if n not in PLURAL_CATS and n not in {"plural", "select", "selectordinal"}}
    return pf, named


def strip_markup(s, hole=" "):
    """Remove markup and links; hole replaces each placeholder."""
    s = URL_RE.sub(" ", s)
    s = XC_SUBST_RE.sub(hole, s).replace("%arg", hole)
    s = PRINTF_RE.sub(hole, s)
    s = MUSTACHE_RE.sub(hole, s)
    s = re.sub(r"\{[^{}]*\}", hole, s)
    s = TAG_RE.sub(" ", s)
    return s


def letter_script(ch):
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return None
    for key in ("LATIN", "CYRILLIC", "HANGUL", "HIRAGANA", "KATAKANA", "CJK", "ARABIC",
                "HEBREW", "GREEK", "THAI", "GEORGIAN", "ARMENIAN", "DEVANAGARI", "BENGALI",
                "TAMIL", "TELUGU", "KANNADA", "MALAYALAM", "GUJARATI", "GURMUKHI", "KHMER",
                "LAO", "MYANMAR", "SINHALA", "ETHIOPIC"):
        if name.startswith(key) or (" " + key + " ") in name:
            if key in ("HIRAGANA", "KATAKANA"):
                return "KANA"
            if key == "CJK":
                return "HAN"
            return key
    return "OTHER"


def script_counts(s):
    c = Counter()
    for ch in strip_markup(s):
        if ch.isalpha():
            sc = letter_script(ch)
            if sc:
                c[sc] += 1
    return c


def fits_script(expected, counts):
    total = sum(counts.values())
    if total < 4:
        return True
    if expected == "JAPANESE":
        native = counts["KANA"] + counts["HAN"]
    elif expected == "HANGUL":
        native = counts["HANGUL"] + counts["HAN"]
    else:
        native = counts[expected]
    # Only flag text that is mostly Latin: brand names inside a translation are fine.
    return native >= 0.25 * total or counts["LATIN"] < 0.5 * total


def base(lang):
    return re.split(r"[-_]", lang or "")[0].lower()


def display_width(s):
    w = 0
    for ch in s:
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


# Data model -----------------------------------------------------------------
class Entry:
    __slots__ = ("key", "value", "plural", "state", "file", "line", "translatable")

    def __init__(self, key, value=None, plural=None, state=None, file=None, line=None,
                 translatable=True):
        self.key, self.value, self.plural = key, value, plural
        self.state, self.file, self.line, self.translatable = state, file, line, translatable

    def texts(self):
        if self.plural:
            return list(self.plural.values())
        return [self.value or ""]


class Catalog:
    """One logical resource (e.g. Localizable) with entries per language."""

    def __init__(self, name, source_lang):
        self.name, self.source_lang = name, source_lang
        self.langs = defaultdict(dict)  # lang -> key -> Entry
        self.files = {}  # lang -> file path
        self.expected_langs = set()
        self.dupes = []  # (lang, key, file)
        self.bad_subs = []  # (lang, key, message, text): broken String Catalog substitutions
        self.parse_errors = []


# Parsers --------------------------------------------------------------------
def _xc_unit(node):
    su = node.get("stringUnit") if isinstance(node, dict) else None
    if su:
        return su.get("value", ""), su.get("state")
    phrases = node.get("stringSet") if isinstance(node, dict) else None
    if phrases:  # App Shortcut phrases
        return "\n".join(phrases.get("values") or []), phrases.get("state")
    return None, None


def _xc_bad_substitutions(key, loc):
    """Yield (key, message, text) for substitutions that are undefined or show the wrong type."""
    subs = loc.get("substitutions") or {}
    main = {k: v for k, v in loc.items() if k != "substitutions"}
    for k, value, plural, _ in _xc_flatten(key, main):
        for text in plural.values() if plural else [value]:
            for name in XC_SUBST_RE.findall(text):
                if name not in subs:
                    yield k, f"%#@{name}@ has no substitution with that name.", text
    for name, sub in subs.items():
        spec = "%" + sub.get("formatSpecifier", "lld")
        for k, value, plural, _ in _xc_flatten(f"{key} {{{name}}}", sub):
            for text in plural.values() if plural else [value]:
                for m in PRINTF_RE.finditer(text.replace("%%", "").replace("%arg", "")):
                    # Without a position it is the substitution's own number.
                    if not m.group(1) and [x[1] for x in printf_specs(m.group())] != [x[1] for x in printf_specs(spec)]:
                        yield k, f"{m.group()} doesn't match the substitution's own type {spec}.", text


def _xc_flatten(key, loc):
    """Yield (key, value, plural, state) from one xcstrings localization."""
    value, state = _xc_unit(loc)
    variations = loc.get("variations", {})
    if value is not None and not variations:
        yield key, value, None, state
    if "plural" in variations:
        plural, states = {}, []
        for cat, node in variations["plural"].items():
            v, st = _xc_unit(node)
            plural[cat] = v if v is not None else ""
            states.append(st)
        bad = [s for s in states if s and s != "translated"]
        yield key, None, plural, (bad[0] if bad else (states[0] if states else None))
    for vname, vmap in variations.items():
        if vname == "plural":
            continue
        for case, node in vmap.items():
            for k, v, p, st in _xc_flatten(f"{key} [{vname}={case}]", node):
                yield k, v, p, st
    for arg, sub in (loc.get("substitutions") or {}).items():
        for k, v, p, st in _xc_flatten(f"{key} {{{arg}}}", sub):
            yield k, v, p, st


def parse_xcstrings(path, cli_source, catalogs, errors):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f, object_pairs_hook=_dupe_hook(path, errors))
    except (OSError, ValueError) as e:
        errors.append((path, f"could not read JSON: {e}"))
        return
    src = data.get("sourceLanguage") or cli_source
    cat = Catalog(os.path.basename(path), src)
    for key, item in (data.get("strings") or {}).items():
        translatable = item.get("shouldTranslate", True) is not False
        stale = item.get("extractionState") == "stale"
        locs = item.get("localizations") or {}
        if src not in locs:
            cat.langs[src][key] = Entry(key, value=key, file=path, translatable=translatable)
        for lang, loc in locs.items():
            cat.expected_langs.add(lang)
            if translatable:
                cat.bad_subs += [(lang, *bad) for bad in _xc_bad_substitutions(key, loc)]
            for k, v, p, st in _xc_flatten(key, loc):
                st = "stale" if stale else st
                cat.langs[lang][k] = Entry(k, v, p, st, path, translatable=translatable)
    cat.files = {l: path for l in cat.expected_langs | set(cat.langs)}
    catalogs.append(cat)


def _dupe_hook(path, errors):
    def hook(pairs):
        seen = set()
        for k, _ in pairs:
            if k in seen:
                errors.append((path, f"duplicate key in JSON: {k}"))
            seen.add(k)
        return dict(pairs)
    return hook


def _read_text(path):
    raw = open(path, "rb").read()
    for bom, enc in ((b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16"), (b"\xef\xbb\xbf", "utf-8-sig")):
        if raw.startswith(bom):
            return raw.decode(enc)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-16")


_STRINGS_TOKEN = re.compile(
    r'/\*.*?\*/|//[^\n]*|"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;', re.S)


def _unescape_apple(s):
    return re.sub(r'\\(["\\nrt])', lambda m: {"n": "\n", "r": "\r", "t": "\t"}.get(m.group(1), m.group(1)), s)


def parse_strings(path):
    text = _read_text(path)
    out, dupes = {}, []
    for m in _STRINGS_TOKEN.finditer(text):
        if m.group(1) is None:
            continue
        k, v = _unescape_apple(m.group(1)), _unescape_apple(m.group(2))
        line = text.count("\n", 0, m.start()) + 1
        if k in out:
            dupes.append(k)
        out[k] = Entry(k, v, file=path, line=line)
    return out, dupes


def _android_text(el):
    s = (el.text or "") + "".join(ET.tostring(c, encoding="unicode") for c in el)
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] == '"':
        s = s[1:-1]
    return re.sub(r"\\(['\"@?nt\\])", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), s)


def parse_android(path):
    out, dupes = {}, []
    root = ET.parse(path).getroot()
    for el in root:
        name = el.get("name")
        if not name:
            continue
        tr = el.get("translatable", "true") != "false"
        if el.tag == "string":
            keys = [(name, Entry(name, _android_text(el), file=path, translatable=tr))]
        elif el.tag == "plurals":
            plural = {it.get("quantity"): _android_text(it) for it in el.findall("item")}
            keys = [(name, Entry(name, plural=plural, file=path, translatable=tr))]
        elif el.tag == "string-array":
            keys = [(f"{name}[{i}]", Entry(f"{name}[{i}]", _android_text(it), file=path, translatable=tr))
                    for i, it in enumerate(el.findall("item"))]
        else:
            continue
        for k, e in keys:
            if k in out:
                dupes.append(k)
            out[k] = e
    return out, dupes


_I18N_PLURAL = re.compile(r"^(.*)_(zero|one|two|few|many|other)$")
_ICU_PLURAL = re.compile(r"\{\s*\w+\s*,\s*(?:plural|selectordinal)\s*,")


def icu_branches(s):
    """Split the first ICU plural in s into {category: full text}. None if not ICU."""
    m = _ICU_PLURAL.search(s or "")
    if not m:
        return None
    i, depth = m.start(), 0
    for j in range(i, len(s)):  # find the end of the plural block
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                break
    else:
        return None
    prefix, body, suffix = s[:i], s[m.end():j], s[j + 1:]
    out, k = {}, 0
    sel = re.compile(r"\s*(offset:\d+\s*)?(=\d+|zero|one|two|few|many|other)\s*\{")
    while k < len(body):
        mm = sel.match(body, k)
        if not mm:
            break
        start, depth = mm.end(), 1
        e = start
        while e < len(body) and depth:
            depth += {"{": 1, "}": -1}.get(body[e], 0)
            e += 1
        out[mm.group(2)] = prefix + body[start:e - 1] + suffix
        k = e
    return out or None


def icu_plural_cats(s):
    if not _ICU_PLURAL.search(s):
        return None
    return set(re.findall(r"(?<![\w=])(zero|one|two|few|many|other)\s*\{", s))


def parse_json_locale(path, errors):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f, object_pairs_hook=_dupe_hook(path, errors))
    flat = {}

    def walk(prefix, node):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(f"{prefix}.{k}" if prefix else k, v)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(f"{prefix}[{i}]", v)
        elif isinstance(node, str):
            flat[prefix] = node
        # numbers/bools are not translatable text
    walk("", data)
    out = {}
    for k, v in flat.items():
        m = _I18N_PLURAL.match(k)
        if m:
            e = out.setdefault(m.group(1), Entry(m.group(1), plural={}, file=path))
            if e.plural is None:
                e.plural = {}
            e.plural[m.group(2)] = v
        else:
            out[k] = Entry(k, v, file=path)
    return out, []


_LANG_SHAPE = re.compile(r"^([a-z]{2,3})(?:[-_](?:[A-Za-z]{4}|[A-Z]{2}|\d{3}))*$")
KNOWN_LANGS = set(PLURALS) | set(SCRIPT_BY_LANG) | set(
    "hy mk tg ky lb fy br oc ast haw mi sm to fj ig yo rw sn ny mg ceb hmn ku sd ug tt ba cv".split())


class _LangCode:
    @staticmethod
    def match(text):
        m = _LANG_SHAPE.match(text or "")
        return bool(m) and m.group(1) in KNOWN_LANGS


LANG_CODE = _LangCode()


def lang_from_path(path, fmt):
    parts = os.path.normpath(path).split(os.sep)
    if fmt == "strings":
        for p in reversed(parts[:-1]):
            if p.endswith(".lproj"):
                code = p[:-6]
                return None if code == "Base" else code.replace("_", "-")
    if fmt == "android":
        folder = parts[-2] if len(parts) > 1 else ""
        if folder == "values":
            return None
        m = re.match(r"values-b\+(.+)$", folder)
        if m:
            return m.group(1).replace("+", "-")
        m = re.match(r"values-([a-z]{2,3})(?:-r([A-Z]{2}))?(?:-|$)", folder)
        if m:
            return m.group(1) + ("-" + m.group(2) if m.group(2) else "")
        return "?"
    if fmt == "json":
        stem = os.path.splitext(parts[-1])[0]
        if LANG_CODE.match(stem):
            return stem.replace("_", "-")
        for p in reversed(parts[:-1]):
            if LANG_CODE.match(p):
                return p.replace("_", "-")
    return "?"


def detect_format(path):
    low = path.lower()
    if low.endswith(".xcstrings"):
        return "xcstrings"
    if low.endswith(".strings"):
        return "strings"
    if low.endswith(".xml") and os.path.basename(os.path.dirname(path)).startswith("values"):
        try:
            return "android" if ET.parse(path).getroot().tag == "resources" else None
        except ET.ParseError:
            return None
    if low.endswith(".json"):
        return "json"
    return None


SKIP_DIRS = {".git", "node_modules", "build", "DerivedData", "Pods", ".build", "dist", ".gradle"}


def collect(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for n in names:
                    files.append(os.path.join(root, n))
        else:
            files.append(p)
    found = []
    for f in sorted(set(files)):
        fmt = detect_format(f)
        if fmt == "json" and lang_from_path(f, "json") == "?":
            continue  # package.json and friends
        if fmt:
            found.append((f, fmt))
    return found


def load(paths, cli_source):
    errors, catalogs = [], []
    groups = {}
    for path, fmt in collect(paths):
        if fmt == "xcstrings":
            parse_xcstrings(path, cli_source, catalogs, errors)
            continue
        lang = lang_from_path(path, fmt) or cli_source
        if lang == "?":
            errors.append((path, "could not tell the language from the path; skipped"))
            continue
        try:
            if fmt == "strings":
                entries, dupes = parse_strings(path)
            elif fmt == "android":
                entries, dupes = parse_android(path)
            else:
                entries, dupes = parse_json_locale(path, errors)
        except (ET.ParseError, ValueError, OSError) as e:
            errors.append((path, f"could not parse: {e}"))
            continue
        # Group by file name plus the folder above the language folder.
        parts = os.path.normpath(path).split(os.sep)
        if fmt == "json" and LANG_CODE.match(os.path.splitext(parts[-1])[0]):
            gkey = (fmt, os.sep.join(parts[:-1]), "*.json")
        else:
            gkey = (fmt, os.sep.join(parts[:-2]), parts[-1])
        cat = groups.get(gkey)
        if cat is None:
            cat = groups[gkey] = Catalog(f"{gkey[2]} ({gkey[1] or '.'})", cli_source)
        cat.langs[lang] = entries
        cat.files[lang] = path
        cat.expected_langs.add(lang)
        for k in dupes:
            cat.dupes.append((lang, k, path))
    catalogs.extend(groups.values())
    return catalogs, errors


# Checks ---------------------------------------------------------------------
class Report:
    def __init__(self):
        self.issues = []

    def add(self, sev, check, cat, lang, key, msg, src="", tgt="", file=""):
        self.issues.append({
            "severity": sev, "check": check, "catalog": cat.name, "lang": lang, "key": key,
            "message": msg, "source": _clip(src), "target": _clip(tgt), "file": file,
        })


def _clip(s, n=90):
    s = (s or "").replace("\n", "\\n")
    return s if len(s) <= n else s[: n - 1] + "…"


def load_glossary(path):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not {"source", "lang", "target"} <= set(reader.fieldnames or []):
            print(f"{path}: the first line must name the columns source,lang,target", file=sys.stderr)
            raise SystemExit(2)
        for r in reader:
            src = (r.get("source") or "").strip()
            if not src:
                continue
            rows.append((src, (r.get("lang") or "*").strip(),
                         [t.strip() for t in (r.get("target") or "").split("|") if t.strip()]))
    return rows


def _stem_in(term, text):
    t, x = term.lower().replace("ё", "е"), text.lower().replace("ё", "е")
    if t in x:
        return True
    stem = t[: max(4, len(t) - 2)] if len(t) > 5 else t
    return stem in x


def check_pair(rep, cat, lang, key, s, t, opts, file):
    """Checks on one source/target text pair."""
    b = base(lang)
    if t is None or t.strip() == "":
        if s.strip():
            rep.add("major", "empty", cat, lang, key, "Translation is empty.", s, t, file)
        return
    # Placeholders
    sp, sn = placeholders(s)
    tp, tn = placeholders(t)
    if not sp and "%" in s.replace("%%", ""):
        # A bare % in the source means the text is never formatted, so "100%iger" is just text.
        tp = printf_specs(re.sub(r"(?<=\d)%(?=[^\W\d_]{2})", "", t))
    if "%#@" in s or "%#@" in t:
        sp = tp = None  # String Catalog substitutions: checked in their own sub-keys
    if sp is not None and any(x[1] == "arg" for x in sp + tp):
        sp = sorted((1, "arg") for _ in sp)  # String Catalog %arg is the substitution's own value
        tp = sorted((1, "arg") for _ in tp)
    if sp != tp:
        stypes, ttypes = Counter(x[1] for x in sp), Counter(x[1] for x in tp)
        extra = ttypes - stypes
        missing = stypes - ttypes
        plural_cat = re.search(r"\[(zero|one|two)\]$", key)
        if extra:
            rep.add("critical", "placeholder", cat, lang, key,
                    f"Format specifiers differ: source {fmt_specs(sp)}, target {fmt_specs(tp)}. "
                    "An extra or changed specifier can crash the app or show garbage.", s, t, file)
        elif missing and plural_cat and (b != "lv" if plural_cat.group(1) == "zero" else b not in ONE_COVERS_MORE):
            pass  # "one item" or "no items" is fine where the form means exactly that number
        elif missing:
            rep.add("major", "placeholder-missing", cat, lang, key,
                    f"Target drops {fmt_specs(sorted(sp))[1:-1]} that the source shows"
                    + (f" ({lang} uses '{plural_cat.group(1)}' for more numbers than 1, e.g. 21)"
                       if plural_cat else "") + ".", s, t, file)
        else:
            rep.add("critical", "placeholder-order", cat, lang, key,
                    "Same specifiers but in a different order without positions (use %1$@, %2$d).",
                    s, t, file)
    if sn != tn:
        missing, extra = sorted(sn - tn), sorted(tn - sn)
        bits = []
        if missing:
            bits.append("missing " + ", ".join(missing))
        if extra:
            bits.append("extra " + ", ".join(extra))
        rep.add("critical", "placeholder", cat, lang, key,
                "Named placeholders differ: " + "; ".join(bits) + ".", s, t, file)
    # Markup tags
    stags = Counter(m.lower() for m in TAG_RE.findall(s))
    ttags = Counter(m.lower() for m in TAG_RE.findall(t))
    if stags != ttags:
        rep.add("major", "markup", cat, lang, key,
                f"HTML/markup tags differ: source {dict(stags) or '{}'}, target {dict(ttags) or '{}'}.",
                s, t, file)
    # Untranslated
    identical = b != base(cat.source_lang) and t.strip() == s.strip()
    if identical:
        letters = [c for c in strip_markup(s) if c.isalpha()]
        words = re.findall(r"[^\W\d_]{2,}", strip_markup(s))
        ignored = any(s.strip().lower() == x.lower() for x in opts.ignore_terms)
        if len(letters) >= 3 and not ignored:
            sev = "major" if len(words) >= 2 else "minor"
            rep.add(sev, "untranslated", cat, lang, key,
                    "Target is identical to the source." + (" May be fine for a single word or brand name."
                                                            if sev == "minor" else ""), s, t, file)
    # Script
    exp = SCRIPT_BY_LANG.get(b)
    if lang.lower().endswith("-latn"):
        exp = None
    counts = script_counts(t)
    if exp and not identical and not fits_script(exp, counts):
        rep.add("major", "wrong-script", cat, lang, key,
                f"Mostly Latin letters, but {lang} is written in {exp.title()} script.", s, t, file)
    for word in re.findall(r"[^\W\d_]+", strip_markup(t)):
        sc = {letter_script(c) for c in word}
        if "LATIN" in sc and "CYRILLIC" in sc:
            rep.add("major", "mixed-letters", cat, lang, key,
                    f'"{word}" mixes Latin and Cyrillic letters (look-alike characters). '
                    "Search and spell checks will miss it.", s, t, file)
            break
    # Length
    ls, lt = display_width(strip_markup(s).strip()), display_width(strip_markup(t).strip())
    if ls >= 3 and "%#@" not in s + t:
        limit = opts.max_ratio or (3.0 if ls <= 10 else 2.2 if ls <= 20 else 1.8 if ls <= 40 else 1.5)
        if lt > ls * limit and lt - ls >= 6:
            rep.add("minor", "too-long", cat, lang, key,
                    f"Target is {lt / ls:.1f}x the source length ({lt} vs {ls}). "
                    "Check it fits buttons and labels.", s, t, file)
        elif ls >= 25 and lt < ls * 0.3 and not re.fullmatch(r"[A-Z]{2,5}", t.strip()):  # not an acronym
            rep.add("minor", "too-short", cat, lang, key,
                    f"Target is much shorter than the source ({lt} vs {ls}). Part may be missing.",
                    s, t, file)
    # Whitespace and punctuation
    if (s != s.strip() or t != t.strip()) and "%arg" not in s + t:
        if (s[:1].isspace(), s[-1:].isspace()) != (t[:1].isspace(), t[-1:].isspace()):
            rep.add("minor", "whitespace", cat, lang, key,
                    "Leading or trailing spaces differ from the source.", s, t, file)
    if "  " in t and "  " not in s:
        rep.add("minor", "whitespace", cat, lang, key, "Double space in target.", s, t, file)
    sc_, tc_ = end_class(s, b), end_class(t, b)
    if sc_ != tc_ and {sc_, tc_} != {"period", "ellipsis"}:
        rep.add("minor", "end-punctuation", cat, lang, key,
                f"Ending punctuation differs: source ends with '{s.rstrip()[-1:]}', "
                f"target with '{t.rstrip()[-1:]}'.", s, t, file)
    # Punctuation next to a placeholder counts, so keep a stand-in character for it.
    plain = strip_markup(re.sub(r"&#?\w+;", "\uFFFC", TAG_RE.sub("", t)), "\uFFFC")
    if b == "fr":
        marks = ":" if lang.upper().endswith("CA") else "!?;:"  # Canadian French: only the colon
        if re.search(rf"[^\W\d_][{marks}»]|«[^\W\d_]|[)\]\d%\uFFFC][{marks}](?![\w\uFFFC])", plain):
            rep.add("minor", "fr-spacing", cat, lang, key,
                    "French needs a (narrow) no-break space before ! ? ; : and inside « ».", s, t, file)
    if b in ("de", "ru", "uk", "fr", "pl", "kk", "cs") and not identical:
        swiss = lang.upper().endswith(("-CH", "-LI"))
        want = "«…»" if swiss else {"de": "„…“", "cs": "„…“", "pl": "„…”"}.get(b, "«…»")
        # A quote after "=" or a backslash belongs to an attribute or code.
        if re.search(r'(?<![\w=\\])"(?=\S)[^"\n]+"', plain):
            rep.add("minor", "quotes", cat, lang, key, f"Straight quotes; {lang} normally uses {want}.", s, t, file)
        elif (b == "de" and re.search(r"”|(?:^|(?<=[\s(]))“" + ("" if swiss else "|«[^«»]+»"), plain)
              # „…“ is correct inside «…»
              or b == "ru" and re.search(r"[„“”]", re.sub(r"«[^«»]*»", "", plain))):
            rep.add("minor", "quotes", cat, lang, key, f"Quotes from another language; {lang} normally uses {want}.",
                    s, t, file)
    # Glossary
    regional = {src.lower() for src, glang, _ in opts.glossary if glang == lang}
    rows = [(src, targets) for src, glang, targets in opts.glossary
            if glang in ("*", lang, b) and targets
            and (glang == lang or src.lower() not in regional)]  # the row for this exact locale wins
    for src_term, targets in rows:
        term = r"(?<!\w)" + re.escape(src_term) + r"(?!\w)"
        rest = s
        for longer in {x for x, _ in rows if len(x) > len(src_term) and re.search(term, x, re.I)}:
            # "bet" inside "free bet" belongs to the longer term
            rest = re.sub(r"(?<!\w)" + re.escape(longer) + r"(?!\w)", "\uFFFC", rest, flags=re.I)
        if re.search(term, rest, re.I):
            # "color" left as is must not pass as an inflected "colour"
            left = re.search(term, t, re.I)
            if not any(x.lower() in t.lower() if left else _stem_in(x, t) for x in targets):
                dnt = [x for x in targets if x.lower() == src_term.lower()]
                what = "must stay as" if dnt else "should be translated as"
                rep.add("major", "glossary", cat, lang, key,
                        f'"{src_term}" {what} "{" | ".join(targets)}".', s, t, file)


def end_class(text, b):
    text = text.rstrip()
    if text.endswith("...") or text.endswith("…"):
        return "ellipsis"
    ch = text[-1:]
    if ch in ".。।":
        return "period"
    if ch in "!！":
        return "exclaim"
    if ch in "?？؟" or (b == "el" and ch == ";"):
        return "question"
    if ch in ":：":
        return "colon"
    return None


def fmt_specs(specs):
    return "[" + ", ".join(f"{p}:{t}" for p, t in specs) + "]" if specs else "none"


def run_checks(catalogs, opts):
    rep = Report()
    for cat in catalogs:
        src_lang = cat.source_lang
        if src_lang not in cat.langs:
            cands = [l for l in cat.langs if base(l) == base(src_lang)]
            if not cands:
                rep.add("major", "no-source", cat, src_lang, "-",
                        f"No {src_lang} source found; pass --source-lang.")
                continue
            src_lang = cands[0]
        source = cat.langs[src_lang]
        for lang, key, f in cat.dupes:
            rep.add("major", "duplicate-key", cat, lang, key, "Key defined more than once; the last one wins.",
                    file=f)
        for lang, key, msg, text in cat.bad_subs:
            rep.add("critical", "placeholder", cat, lang, key, msg, "", text, cat.files.get(lang, ""))
        for key, se in source.items():
            # In JSON a key like "reason_other" may not be a plural at all.
            if se.translatable and se.plural and not (se.file or "").endswith(".json"):
                missing = PLURALS.get(base(src_lang), _OTHER)["req"] - set(se.plural)
                if missing:
                    rep.add("major", "plural", cat, src_lang, key, "Source is missing plural forms: "
                            f"{', '.join(sorted(missing, key=_cat_order))}.", se.texts()[0], "", se.file)
        tone = defaultdict(lambda: {"formal": [], "informal": []})
        votes = defaultdict(list)
        for lang in sorted(cat.expected_langs | set(cat.langs)):
            if lang == src_lang:
                continue
            target = cat.langs.get(lang, {})
            b = base(lang)
            file = cat.files.get(lang, "")
            for key, se in source.items():
                if not se.translatable:
                    continue
                te = target.get(key)
                if te is None:
                    if not any(x.strip() for x in se.texts()):
                        continue  # nothing to translate, e.g. the empty key Xcode adds
                    parent, _, name = key[:-1].rpartition(" {")
                    if parent in source and parent not in target and f"@{name}@" in (source[parent].value or ""):
                        continue  # a substitution; its parent string is already reported
                    rep.add("major", "missing", cat, lang, key, "No translation.",
                            (se.texts() or [""])[0], "", file)
                    continue
                if te.state in ("new", "needs_review", "stale"):
                    rep.add("minor", "state", cat, lang, key, f"String Catalog state is '{te.state}'.",
                            (se.texts() or [""])[0], (te.texts() or [""])[0], file)
                # Plurals
                s_pl = se.plural or icu_branches(se.value) or None
                t_pl = te.plural or icu_branches(te.value) or None
                s_icu = t_icu = None
                if t_pl:
                    t_pl = {c: v for c, v in t_pl.items() if not c.startswith("=")} or t_pl
                rule = PLURALS.get(b)
                if s_pl or s_icu:
                    t_cats = set(t_pl) if t_pl else t_icu
                    # Where "other" is the only form, one string is enough. Android needs <plurals> anyway.
                    if t_cats is None and se.plural and rule == _OTHER and not (te.file or "").endswith(".xml"):
                        check_pair(rep, cat, lang, key, se.plural.get("other") or se.texts()[0], te.value, opts, file)
                    elif t_cats is None:
                        rep.add("major", "plural", cat, lang, key,
                                "Source has plural forms, target is a single string.",
                                se.texts()[0], te.value or "", file)
                    elif rule:
                        missing = rule["req"] - t_cats
                        extra = t_cats - rule["req"] - rule["opt"]
                        if missing:
                            rep.add("major", "plural", cat, lang, key,
                                    f"Missing plural forms for {lang}: {', '.join(sorted(missing, key=_cat_order))} "
                                    f"(needs {', '.join(sorted(rule['req'], key=_cat_order))}).",
                                    "", "", file)
                        extra.discard("zero")  # allowed everywhere by Xcode and i18next
                        if extra and extra <= PLURAL_CATS:
                            rep.add("minor", "plural-extra", cat, lang, key,
                                    f"Plural forms {lang} never uses: {', '.join(sorted(extra, key=_cat_order))}.",
                                    "", "", file)
                # Text pairs
                if s_pl and t_pl:
                    s_other = s_pl.get("other") or next(iter(s_pl.values()), "")
                    for c, tv in t_pl.items():
                        sv = s_pl.get(c) or s_other
                        check_pair(rep, cat, lang, f"{key} [{c}]", sv, tv, opts, file)
                elif not s_pl and not t_pl:
                    check_pair(rep, cat, lang, key, se.value or "", te.value, opts, file)
                if b not in SCRIPT_BY_LANG:
                    for txt in (t_pl.values() if t_pl else te.texts()):
                        c = script_counts(txt)
                        if sum(c.values()) >= 3:
                            votes[lang].append((key, se.texts()[0], txt, c.most_common(1)[0][0]))
                            break
                if b in ADDRESS:  # one string can use both
                    formal, informal = ADDRESS[b]
                    # Spanish "su" is also his/her/their, so it needs a "you" in the source.
                    if b == "es" and re.search(r"\b(?:you|yours?|yourself)\b", se.texts()[0], re.I):
                        formal += "|[sS]us?"
                    for form, pat in (("formal", formal), ("informal", informal)):
                        for txt in te.texts():
                            if re.search(r"(?<!\w)(?:" + pat + r")(?!\w)", strip_markup(txt)):
                                tone[lang][form].append((key, se.texts()[0], txt))
                                break
            for key in target:
                if key not in source and not any(key.startswith(k + " ") for k in source):
                    rep.add("minor", "obsolete", cat, lang, key, "Key exists in target but not in source.",
                            file=file)
        # Script consistency for languages without a fixed script (uz, sr-Latn...)
        for lang, rows in votes.items():
            tally = Counter(r[3] for r in rows)
            main_script, n = tally.most_common(1)[0]
            if n < 0.6 * len(rows):
                continue
            for key, s, t, sc in rows:
                if sc != main_script and sc != (script_counts(s).most_common(1) or [(None,)])[0][0]:
                    rep.add("major", "script-mix", cat, lang, key,
                            f"Written in {sc.title()}, but {n} of {len(rows)} {lang} strings use {main_script.title()}.",
                            s, t, cat.files.get(lang, ""))
        # Address consistency
        for lang, buckets in tone.items():
            want = opts.address.get(lang) or opts.address.get(base(lang))
            nf, ni = len(buckets["formal"]), len(buckets["informal"])
            if want:
                why = f"you asked for {want}"
            elif nf == 0 or ni == 0:
                continue
            elif nf == ni:
                why = "formal and informal are equally common"
            else:
                want = "formal" if nf > ni else "informal"
                why = f"most strings use {want}"
            for odd in ("formal", "informal"):
                for key, s, t in buckets[odd] if odd != want else ():
                    rep.add("minor", "address", cat, lang, key,
                            f"Uses {odd} address; {why} ({nf} formal, {ni} informal). "
                            "Check by reading: some words are ambiguous.",
                            s, t, cat.files.get(lang, ""))
    return rep


def _cat_order(c):
    return ["zero", "one", "two", "few", "many", "other"].index(c) if c in PLURAL_CATS else 9


# Output ---------------------------------------------------------------------
def _md_cell(s):
    return (s or "").replace("|", "\\|")


def render_md(rep, catalogs, errors, opts):
    out = io.StringIO()
    issues = sorted(rep.issues, key=lambda i: (SEVERITY_ORDER[i["severity"]], i["catalog"], i["lang"], i["check"], i["key"]))
    counts = Counter(i["severity"] for i in issues)
    langs = sorted({l for c in catalogs for l in c.langs})
    out.write("# Translation QA report\n\n")
    out.write(f"Catalogs: {len(catalogs)} · Languages: {', '.join(langs) or 'none'}\n\n")
    out.write(f"**{counts['critical']} critical · {counts['major']} major · {counts['minor']} minor**\n\n")
    if errors:
        out.write("## Files skipped or with problems\n\n")
        for f, msg in errors:
            out.write(f"- `{f}`: {msg}\n")
        out.write("\n")
    by_lang = defaultdict(Counter)
    for i in issues:
        by_lang[i["lang"]][i["severity"]] += 1
    if by_lang:
        out.write("| Language | Critical | Major | Minor |\n|---|---|---|---|\n")
        for l in sorted(by_lang):
            c = by_lang[l]
            out.write(f"| {l} | {c['critical']} | {c['major']} | {c['minor']} |\n")
        out.write("\n")
    for sev in ("critical", "major", "minor"):
        group = [i for i in issues if i["severity"] == sev]
        if not group:
            continue
        out.write(f"## {sev.title()} ({len(group)})\n\n")
        shown = group[: opts.limit] if opts.limit else group
        out.write("| Lang | Check | Key | Problem | Source | Target |\n|---|---|---|---|---|---|\n")
        for i in shown:
            out.write("| " + " | ".join(_md_cell(x) for x in (
                i["lang"], i["check"], f"`{i['key']}`", i["message"], i["source"], i["target"])) + " |\n")
        if len(shown) < len(group):
            out.write(f"\n…and {len(group) - len(shown)} more (use --limit 0 or --format json).\n")
        out.write("\n")
    if not issues:
        out.write("No issues found by the automatic checks.\n\n")
    if PROMO and not opts.no_promo:
        out.write(f"---\n{PROMO}\n")
    return out.getvalue()


def main(argv=None):
    ap = argparse.ArgumentParser(description="LQA checks for app translation files.")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--source-lang", default="en", help="source language for .strings/XML/JSON (default en)")
    ap.add_argument("--format", choices=("md", "json", "csv"), default="md")
    ap.add_argument("--glossary", help="CSV with columns source,lang,target (target may list a|b)")
    ap.add_argument("--address", action="append", default=[], metavar="LANG=formal|informal")
    ap.add_argument("--ignore-term", dest="ignore_terms", action="append", default=[],
                    help="text allowed to stay identical to the source (brand names)")
    ap.add_argument("--max-ratio", type=float, help="length ratio that counts as too long")
    ap.add_argument("--min-severity", choices=("critical", "major", "minor"), default="minor")
    ap.add_argument("--only", help="comma-separated check ids to keep")
    ap.add_argument("--fail-on", choices=("critical", "major", "minor", "none"), default="critical")
    ap.add_argument("--limit", type=int, default=200, help="rows per severity in Markdown (0 = all)")
    ap.add_argument("--no-promo", action="store_true")
    opts = ap.parse_args(argv)
    opts.address = dict(a.split("=", 1) for a in opts.address if "=" in a)
    opts.glossary = load_glossary(opts.glossary) if opts.glossary else []

    catalogs, errors = load(opts.paths, opts.source_lang)
    if not catalogs and not errors:
        print("No supported translation files found (.xcstrings, .strings, values*/strings.xml, <lang>.json).",
              file=sys.stderr)
        return 2
    rep = run_checks(catalogs, opts)
    for f, msg in errors:
        if "duplicate key" in msg:
            rep.issues.append({"severity": "major", "check": "duplicate-key", "catalog": os.path.basename(f),
                               "lang": "", "key": msg.split(": ", 1)[-1], "message": "Key defined more than once.",
                               "source": "", "target": "", "file": f})
    errors = [e for e in errors if "duplicate key" not in e[1]]
    floor = SEVERITY_ORDER[opts.min_severity]
    rep.issues = [i for i in rep.issues if SEVERITY_ORDER[i["severity"]] <= floor]
    if opts.only:
        keep = {x.strip() for x in opts.only.split(",")}
        rep.issues = [i for i in rep.issues if i["check"] in keep]

    if opts.format == "json":
        json.dump({"issues": rep.issues, "skipped": [{"file": f, "reason": m} for f, m in errors]},
                  sys.stdout, ensure_ascii=False, indent=1)
        print()
    elif opts.format == "csv":
        w = csv.DictWriter(sys.stdout, fieldnames=list(rep.issues[0].keys()) if rep.issues else
                           ["severity", "check", "catalog", "lang", "key", "message", "source", "target", "file"])
        w.writeheader()
        w.writerows(rep.issues)
    else:
        sys.stdout.write(render_md(rep, catalogs, errors, opts))

    if opts.fail_on != "none":
        limit = SEVERITY_ORDER[opts.fail_on]
        if any(SEVERITY_ORDER[i["severity"]] <= limit for i in rep.issues):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
