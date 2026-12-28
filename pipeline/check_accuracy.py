"""Accuracy checks for every answer the demo shows.

The counted packet is the source of truth. score_output checks a written
summary against it: numbers, names, claims, quotations, the refusal line,
brevity, and plain language. Run this file to check the demo questions on the
made-up demo survey:

    python3 pipeline/check_accuracy.py
"""

from __future__ import annotations

import argparse

from collections import Counter

import re

import sys

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pipeline.corpus as corpus  # noqa: F401

from pipeline.numbers import percent

from pipeline.answer import answer as _full_answer

REFUSAL = (
    "can't count",
    "cannot count",
    "can't answer",
    "cannot answer",
    "can't give",
    "cannot give",
    "doesn't include",
    "does not include",
    "don't answer",
    "do not answer",
    "does not answer",
    "not enough",
    "aren't enough",
    "insufficient",
    "cannot say",
    "can't say",
    "too few",
)

MENTION_WORDS = (
    "mention",
    "mentions",
    "mentioned",
    "bring up",
    "brought up",
    "refer",
    "talk about",
    "discuss",
    "raise",
    "cite",
    "does not count",
    "doesn't count",
    "not count",
    "not a survey",
)

def check_packet(result: dict, by_id: dict, case: dict) -> list[str]:
    problems = []
    expected = case.get("support")
    if expected and result.get("support") != expected:
        problems.append(f"support is {result.get('support')}, expected {expected}")
    if case.get("mode") and result.get("mode") != case["mode"]:
        problems.append(f"mode is {result.get('mode')}, expected {case['mode']}")
    if case.get("basis") and result.get("basis") != case["basis"]:
        problems.append(f"basis is {result.get('basis')}, expected {case['basis']}")
    if "chart" in case:
        from pipeline.chat import _dashboard

        chart = _dashboard(result)
        title = (chart or {}).get("title") or ""
        if case["chart"] is None and chart:
            problems.append(f"expected no chart, found {title!r}")
        elif case["chart"] and case["chart"].lower() not in title.lower():
            problems.append(f"chart title is {title!r}, expected it to include {case['chart']!r}")
    if "kind" in case:
        from pipeline.chat import _dashboard

        kind = (_dashboard(result) or {}).get("kind")
        if kind != case["kind"]:
            problems.append(f"chart kind is {kind}, expected {case['kind']}")
    if case.get("refusal"):
        headline = result.get("headline") or ""
        if not headline.startswith(case["refusal"]):
            problems.append(f"headline is {headline!r}, expected it to start with {case['refusal']!r}")
        if not result.get("refusal"):
            problems.append("the packet has no refusal sentence")
    if "read_as" in case:
        got = [(item["from"], item["to"]) for item in result.get("read_as") or []]
        if got != list(case["read_as"]):
            problems.append(f"read the question as {got}, expected {list(case['read_as'])}")
    if case.get("scope") and not str(result.get("scope") or "").startswith(case["scope"]):
        problems.append(f"scope is {result.get('scope')!r}, expected it to start with {case['scope']!r}")
    if case.get("no_mentions") and result.get("basis") == "mentions":
        problems.append(f"answered from comments that mention {(result.get('mentions') or {}).get('topic')!r}")
    if case.get("headline") and not (result.get("headline") or "").startswith(case["headline"]):
        problems.append(f"headline is {result.get('headline')!r}, expected it to start with {case['headline']!r}")
    if case.get("not_breakdown") and result.get("mode") == "breakdown":
        problems.append(f"read as a breakdown by {(result.get('breakdown') or {}).get('by')}")
    if result.get("mode") == "breakdown":
        problems.extend(_breakdown_problems(result, case))
    slices = result.get("slices") or []
    if case.get("slices") and len(slices) != case["slices"]:
        problems.append(f"{len(slices)} slices, expected {case['slices']}")
    if case.get("lead"):
        themes = (slices[0].get("themes") if slices else None) or []
        focused = [theme for theme in themes if theme.get("focus")]
        lead = (focused or themes)[0]["id"] if themes else None
        if lead != case["lead"]:
            problems.append(f"leading theme is {lead}, expected {case['lead']}")
    quotes = [quote for piece in slices for quote in piece.get("quotes") or []]
    if case.get("quotes") is True and not quotes:
        problems.append("expected quotations, found none")
    if case.get("quotes") is False and quotes:
        problems.append("expected no quotations")
    for quote in quotes:
        record = by_id.get(quote.get("id"))
        if record is None:
            problems.append(f"quote id {quote.get('id')} is not in the file")
            continue
        if record.bucket != "pass":
            problems.append(f"quote id {quote.get('id')} is {record.bucket}, not an explanation")
        shown = str(quote.get("text") or "").rstrip("…").strip()
        if shown and not record.text.startswith(shown[:80]):
            problems.append(f"quote id {quote.get('id')} does not match the comment text")
    return problems

def _breakdown_problems(result: dict, case: dict) -> list[str]:
    """Rules every breakdown keeps, plus the case's expected grouping and row counts."""
    from pipeline.answer import BREAKDOWN_MAX_ROWS, BREAKDOWN_MIN_COMMENTS

    problems = []
    breakdown = result.get("breakdown") or {}
    rows = breakdown.get("rows") or []
    by = breakdown.get("by")
    if case.get("breakdown_by") and by != case["breakdown_by"]:
        problems.append(f"breakdown is by {by}, expected {case['breakdown_by']}")
    if "rows" in case and len(rows) != case["rows"]:
        problems.append(f"{len(rows)} breakdown rows, expected {case['rows']}")
    for key in ("few", "more", "missing"):
        if key in case and breakdown.get(key) != case[key]:
            problems.append(f"breakdown {key} is {breakdown.get(key)}, expected {case[key]}")
    if case.get("caveat") and case["caveat"] not in (result.get("note") or ""):
        problems.append(f"note {result.get('note')!r} does not include {case['caveat']!r}")
    if by != "year" and len(rows) > BREAKDOWN_MAX_ROWS:
        problems.append(f"{len(rows)} rows, more than {BREAKDOWN_MAX_ROWS}")
    if by == "campus" and any(row["label"] == "Not recorded" for row in rows):
        problems.append("campus breakdown lists Not recorded as a campus")
    floor = breakdown.get("min_comments") or BREAKDOWN_MIN_COMMENTS
    metric = breakdown.get("metric") or "yes_share"
    for row in rows:
        if row["comments"] < floor:
            if row["rank"] is not None or row.get(metric) is not None or row["status"] != "not enough comments":
                problems.append(f"{row['label']} has {row['comments']} comments but is ranked")
        elif row["rank"] is None and row.get(metric) is not None:
            problems.append(f"{row['label']} has {row['comments']} comments but no rank")
    ranks = sorted(row["rank"] for row in rows if row["rank"] is not None)
    if ranks != list(range(1, len(ranks) + 1)):
        problems.append(f"ranks are {ranks}, expected 1 to {len(ranks)}")
    by_rank = sorted((row for row in rows if row["rank"] is not None), key=lambda row: row["rank"])
    if any(a[metric] < b[metric] for a, b in zip(by_rank, by_rank[1:])):
        problems.append(f"ranks do not follow the {metric.replace('_', ' ')}")
    if by == "year" and [row["key"] for row in rows] != sorted(row["key"] for row in rows):
        problems.append("years are not in order")
    return problems

# Words that put a breakdown group on the top or bottom, and words for a year trend.
_HIGH = r"\b(?:highest|most likely|top)\b"

_LOW = r"\b(?:lowest|least likely|bottom)\b"

_ROSE = r"\b(?:rose|risen|increased|grew|went up|climbed)\b"

_FELL = r"\b(?:fell|fallen|dropped|declined|decreased|went down)\b"

def _group_names(by: str, breakdown: dict) -> dict[str, str]:
    """Every name a summary could use for a group of this kind, as a pattern, mapped to its label."""
    from pipeline.answer import CAMPUSES, COLLEGES, _fold_marks, _short
    from pipeline.hard_filter import normalize

    labels = [row["label"] for row in breakdown.get("rows") or []] + list(breakdown.get("cut") or [])
    if by == "college":
        labels += [_short(name) for name, _ in COLLEGES]
    elif by == "campus":
        labels += [label.split(",")[0] for label, _ in CAMPUSES]
    names = {}
    if by == "level":
        return {
            r"\bundergrad\w*": "Undergraduates",
            r"(?<!under)\bgrad(?:uate)?s?\b(?! students)|\bgraduate students\b": "Graduates",
            r"\blaw\b": "Law",
        }
    if by == "year":
        return {r"\b(20\d{2})\b": ""}
    for label in labels:
        folded = normalize(_fold_marks(label))
        if not folded:
            continue
        guard = r"(?<!computer )(?<!health )(?<!social )" if folded == "science" else ""
        names[guard + rf"\b{re.escape(folded)}\b"] = label
    return names

def _mentions_in(sentence: str, names: dict[str, str]) -> list[tuple[int, str]]:
    found = []
    for pattern, label in names.items():
        for match in re.finditer(pattern, sentence):
            found.append((match.start(), label or match.group(1)))
    return sorted(found)

def breakdown_summary_problems(text: str, result: dict) -> list[str]:
    """A breakdown summary names only groups in the Breakdown block, and its highest, lowest,
    rose, and fell match the counted yes figures."""
    from pipeline.answer import _fold_marks
    from pipeline.chat import split_sentences
    from pipeline.hard_filter import normalize

    breakdown = result.get("breakdown") or {}
    if result.get("mode") != "breakdown" or result.get("support") == "insufficient":
        return []
    by = breakdown.get("by")
    rows = breakdown.get("rows") or []
    known = {row["label"] for row in rows} | set(breakdown.get("cut") or [])
    ranked = [row for row in rows if row.get("rank")]
    metric = breakdown.get("metric") or "yes_share"
    shown = {"yes_share": "yes figure", "comments": "comment count", "average": "average rating"}[metric]
    unit = "%" if metric == "yes_share" else ""
    shares = {row["label"]: row[metric] for row in ranked}
    names = _group_names(by, breakdown)
    problems = []
    for sentence in split_sentences(text):
        folded = normalize(_fold_marks(sentence))
        mentions = _mentions_in(folded, names)
        for _, label in mentions:
            if label not in known:
                problems.append(f"the summary names {label}, which is not in the Breakdown block")
        for words, pick, name in ((_HIGH, max, "highest"), (_LOW, min, "lowest")):
            if not ranked:
                break
            target = pick(shares.values())
            for hit in re.finditer(words, folded):
                before = [label for at, label in mentions if at < hit.start()]
                after = [label for at, label in mentions if at > hit.start()]
                said = before[-1] if before else (after[0] if after else None)
                if said is None or said not in known:
                    continue
                if shares.get(said) != target:
                    actual = ", ".join(label for label, share in shares.items() if share == target)
                    problems.append(f"the summary says {said} is the {name}, but the {name} {shown} is {actual} ({target}{unit})")
        if by == "year" and metric == "yes_share":
            for value, year in re.findall(r"(\d+)%\s+in\s+(20\d{2})", sentence):
                if year in shares and shares[year] != int(value):
                    problems.append(f"the summary gives {value}% for {year}, but the Breakdown block has {shares[year]}%")
    if by == "year" and len(ranked) >= 2:
        ordered = sorted(ranked, key=lambda row: row["key"])
        first, last = ordered[0][metric], ordered[-1][metric]
        lowered = text.lower()
        if re.search(_ROSE, lowered) and last <= first:
            problems.append(f"the summary says the {shown} rose, but it went from {first}{unit} to {last}{unit}")
        if re.search(_FELL, lowered) and last >= first:
            problems.append(f"the summary says the {shown} fell, but it went from {first}{unit} to {last}{unit}")
    return problems

def score_output(result: dict, text: str, records) -> dict:
    """Checks for the chat panel. Numbers, quotations, and the refusal line."""
    by_id = {record.id: record for record in records}
    quotes = [quote for piece in result.get("slices") or [] for quote in piece.get("quotes") or []]
    quote_problems = check_packet(result, by_id, {"quotes": None})
    quote_problems = [item for item in quote_problems if item.startswith("quote")] + quote_slice_problems(result)
    if quotes and not quote_problems:
        quotations = {"ok": True, "label": "Quotations", "detail": "Each quotation is an explanation from this slice, shown word for word."}
    elif quote_problems:
        quotations = {"ok": False, "label": "Quotations", "detail": quote_problems[0][:1].upper() + quote_problems[0][1:] + "."}
    else:
        quotations = {"ok": True, "label": "Quotations", "detail": "No quotation is shown for this answer."}

    number_problems = [
        item for item in check_summary(text, result) if item.startswith("number")
    ] + label_problems(text, result)
    if number_problems:
        numbers = {"ok": False, "label": "Numbers", "detail": number_problems[0][:1].upper() + number_problems[0][1:] + "."}
    else:
        numbers = {"ok": True, "label": "Numbers", "detail": "Every number in the summary is a counted figure in the packet, as a count or a percent."}

    slice_problems = [
        item for item in check_summary(text, result) if not item.startswith("number") and "quotation" not in item
    ]
    if slice_problems:
        fit = {"ok": False, "label": "Slice", "detail": slice_problems[0][:1].upper() + slice_problems[0][1:] + "."}
    elif result.get("support") == "insufficient":
        fit = {"ok": True, "label": "Slice", "detail": "The summary says these comments do not answer."}
    else:
        fit = {"ok": True, "label": "Slice", "detail": "The summary does not refuse a slice that has enough comments."}

    named = name_problems(text, result)
    if named:
        names = {"ok": False, "label": "Names", "detail": named[0][:1].upper() + named[0][1:] + "."}
    else:
        names = {"ok": True, "label": "Names", "detail": "Every group, year, and reason the summary names is in the packet."}
    claimed = breakdown_summary_problems(text, result) + claim_problems(text, result)
    if claimed:
        claims = {"ok": False, "label": "Claims", "detail": claimed[0][:1].upper() + claimed[0][1:] + "."}
    else:
        claims = {"ok": True, "label": "Claims", "detail": "Most, leading, highest, lowest, and higher or lower match the counts."}

    checks = [numbers, names, claims, quotations, fit]
    ok = all(item["ok"] for item in checks)
    notes = brevity_problems(text, result)
    if notes:
        detail = notes[0][:1].upper() + notes[0][1:] + "."
        checks.append({"ok": True, "warn": True, "label": "Brevity", "detail": detail})
    else:
        checks.append({"ok": True, "label": "Brevity", "detail": "The summary is short and does not repeat the side panel or chart."})
    words = language_problems(text)
    if words:
        detail = words[0][:1].upper() + words[0][1:] + "."
        checks.append({"ok": True, "warn": True, "label": "Language", "detail": detail})
    else:
        checks.append({"ok": True, "label": "Language", "detail": "The summary uses plain words, with no statistics jargon or opinion words."})
    return {"ok": ok, "checks": checks}

# Words a university reader should not have to decode, and words that turn a
# count into an opinion. A hit is a note, never a failure.
JARGON = [
    r"percentage points?", r"points?", r"shares?", r"slices?", r"stances?", r"support", r"explanations?",
    r"short labels?", r"respondents?", r"distributions?",
]

OPINION = [
    r"surprising(?:ly)?", r"notabl[ey]", r"interesting(?:ly)?", r"remarkabl[ey]", r"(?:it is )?worth noting",
    r"striking(?:ly)?", r"unfortunately",
]

def language_problems(text: str) -> list[str]:
    lowered = (text or "").lower()
    # "share of students saying yes" is the plain breakdown phrase, not statistics wording.
    lowered = re.sub(r"\bshare of students saying (?:yes|no)\b", "students saying yes", lowered)
    problems = []
    jargon = sorted({m.group(0) for pattern in JARGON for m in re.finditer(rf"\b{pattern}\b", lowered)})
    if re.search(r"\bn\s*=", lowered):
        jargon.append("n=")
    if jargon:
        problems.append("the summary uses statistics words (" + ", ".join(jargon[:4]) + ")")
    opinion = sorted({m.group(0) for pattern in OPINION for m in re.finditer(rf"\b{pattern}\b", lowered)})
    if opinion:
        problems.append("the summary uses opinion words (" + ", ".join(opinion[:4]) + ")")
    if "!" in (text or ""):
        problems.append("the summary uses an exclamation mark")
    return problems

# Number words above ten. A summary that spells one out cannot be checked.
_NUMBER_WORDS = re.compile(
    r"\b(?:eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    r"twenty|thirty|forty|fourty|fifty|sixty|seventy|eighty|ninety|"
    r"hundreds?|thousands?|millions?|billions?|dozens?)\b",
    re.IGNORECASE,
)

def spelled_numbers(text: str) -> list[str]:
    """Spelled-out numbers above ten, such as "forty-nine" or "nine thousand"."""
    return [match.group(0) for match in _NUMBER_WORDS.finditer(text or "")]

# A summary longer than this, or one that restates more than one figure the
# reader already sees, gets a Brevity note. It never fails the answer.
BREVITY_SENTENCES = 4

BREVITY_MIN_SENTENCES = 3

REFUSAL_MAX_SENTENCES = 2

BREVITY_SHOWN_FIGURES = 1

def brevity_problems(text: str, result: dict) -> list[str]:
    """Notes for a long or repetitive summary. Figures count only if the side panel or chart shows them."""
    from pipeline.chat import _same_point, split_sentences
    from pipeline.hard_filter import normalize

    problems = []
    sentences = split_sentences(text or "")
    refusal = bool(result.get("refusal")) or result.get("support") == "insufficient" or result.get("mode") == "unsupported"
    if refusal:
        if len(sentences) > REFUSAL_MAX_SENTENCES:
            problems.append(f"the refusal has {len(sentences)} sentences, more than {REFUSAL_MAX_SENTENCES}")
    elif len(sentences) > BREVITY_SENTENCES:
        problems.append(f"the summary has {len(sentences)} sentences, more than {BREVITY_SENTENCES}")
    elif len(sentences) < BREVITY_MIN_SENTENCES:
        problems.append(f"the summary has {len(sentences)} sentence{'s' if len(sentences) != 1 else ''}; it should be 3 or 4")
    seen: list[set[str]] = []
    for sentence in sentences:
        words = set(normalize(sentence).split())
        if words and any(_same_point(words, earlier) for earlier in seen):
            problems.append("the summary repeats a sentence")
            break
        seen.append(words)
    shown = displayed_numbers(result)
    repeated = sorted({number for number in _numbers_in_text(text or "") if number in shown})
    # A comparison may give both values of the one gap it is about.
    paired = len(result.get("slices") or []) == 2 or result.get("mode") == "breakdown"
    allowed = BREVITY_SHOWN_FIGURES * (2 if paired else 1)
    if len(repeated) > allowed:
        listed = ", ".join(f"{number:,}" for number in repeated[:4])
        problems.append(f"the summary restates {len(repeated)} figures already in the side panel or chart ({listed})")
    return problems

def displayed_numbers(result: dict) -> set[int]:
    """Numbers the reader sees beside the summary: the side panel rows and the chart or table."""
    shown: set[int] = set()
    for block in result.get("findings") or []:
        agent = block.get("agent")
        lines = block.get("lines") or []
        if agent == "Scope":
            for line in lines:
                match = re.match(r"([\d,]+) comments in this slice", line) or re.match(r"([\d,]+) explanations", line)
                if match:
                    shown.add(int(match.group(1).replace(",", "")))
        elif agent == "Stance":
            for line in lines:
                clear = re.search(r"clear \(([\d,]+) comments\)", line)
                yes = re.search(r"(\d+)% say yes", line)
                no = re.search(r"([\d,]+) say no", line)
                if yes:
                    shown.add(int(yes.group(1)))
                if clear and no:
                    total = int(clear.group(1).replace(",", ""))
                    if total:
                        shown.add(percent(int(no.group(1).replace(",", "")), total))
        elif agent == "Reasons":
            for line in lines[:3]:
                share = re.search(r"\((\d+)% of explanations\)", line)
                if share:
                    shown.add(int(share.group(1)))
    chart = result.get("dashboard") or {}
    for row in chart.get("rows") or []:
        for cell in [row.get("text") or ""] + list(row.get("values") or []):
            shown.update(_numbers_in_text(str(cell)))
        if isinstance(row.get("value"), int) and not isinstance(row.get("value"), bool):
            shown.add(row["value"])
    return shown

def check_summary(text: str, result: dict) -> list[str]:
    from pipeline.chat import split_sentences

    problems = []
    lowered = text.lower()
    support = result.get("support")
    mentions = result.get("basis") == "mentions"
    first = (split_sentences(text) or [""])[0].lower()
    if (support == "insufficient" or result.get("refusal")) and not any(phrase in first for phrase in REFUSAL):
        problems.append("the question cannot be answered here, but the first sentence does not say so")
    words = spelled_numbers(text)
    if words:
        problems.append(f"number written in words ({', '.join(words[:3])}) cannot be checked; write it as digits")
    if support == "enough" and not mentions and any(phrase in lowered for phrase in ("don't answer", "do not answer", "does not answer")):
        problems.append("the slice has enough comments, but the summary refuses the question")
    if mentions and support != "insufficient" and not any(word in lowered for word in MENTION_WORDS):
        problems.append("the figures are comments that mention the topic, but the summary does not say so")

    problems.extend(figure_problems(text, result))

    quotes = [quote.get("text") or "" for piece in result.get("slices") or [] for quote in piece.get("quotes") or []]
    for span in re.findall(r"[\"“](.{24,}?)[\"”]", text):
        snippet = span.rstrip("…").strip()
        if not any(snippet[:80] in quote for quote in quotes):
            problems.append("a quotation is not one of the packet quotations")
    return problems

def _numbers_in_text(text: str) -> list[int]:
    values = []
    for match in re.finditer(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{2,}%|\b\d{2,}\b", text):
        raw = match.group().replace(",", "").rstrip("%")
        values.append(int(raw))
    return values

_FIGURE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(\s*%|\s*percent\b)?")

_COUNT_NOUNS = r"\s+(?:comments?|students?|explanations?|people|respondents?|graduates?|groups?|reasons?)\b"

# Theme cues a summary may use for a reason. Generic phrases ("the same as",
# "international", "location") are left out: they are ordinary prose.
_REASON_CUES = {
    "coop": r"\bco ?ops?\b|\bintern(?:s|ships?)?\b",
    "experience": r"\bwork experience\b|\breal world\b|\bhands on\b|\bindustry experience\b|\bpractical experience\b",
    "network": r"\bnetwork(?:s|ing)?\b|\balumni\b",
    "reputation": r"\breputation\b|\bprestig\w*\b|\bname recognition\b|\bbrand\b",
    "career": r"\bresumes?\b|\brecruit\w*\b|\bcareer services\b|\bhiring\b",
    "parity": r"\bno real (?:advantage|difference)\b|\bno advantage\b|\bno difference\b",
    "cost": r"\bcost\b|\btuition\b|\bexpensive\b|\bdebt\b|\bstress\b|\bburnout\b",
    "faculty": r"\bfaculty\b|\bprofessors?\b|\bcourses?\b|\bcoursework\b|\bcurriculum\b",
}

def _reason_cues() -> dict[str, str]:
    """The advantage survey's hand-written cues; for another survey, its approved themes' keywords."""
    from pipeline import profiles

    profile = profiles.active()
    if profile["id"] == profiles.DEFAULT_ID:
        return _REASON_CUES
    return {theme["id"]: "|".join(theme["patterns"]) for theme in profile.get("themes") or [] if theme.get("patterns")}

_LEAD_WORDS = r"\b(?:leading|most common|most commonly|most often|most cited|most frequent|top reason|main reason|biggest reason|primary reason|chief reason)\b"

_MORE = r"\b(?:more likely|higher|more|greater)\b"

_LESS = r"\b(?:less likely|lower|fewer|less|smaller)\b"

def _packet_texts(result: dict) -> list[str]:
    """What the writer is given that carries figures: counted lines, notes, scope, and labels."""
    texts = [str(result.get(key) or "") for key in ("scope", "note", "refusal")]
    for block in result.get("findings") or []:
        texts.append(str(block.get("label") or ""))
        texts.extend(str(line) for line in block.get("lines") or [])
    for piece in result.get("slices") or []:
        texts.append(str(piece.get("label") or ""))
    chart = result.get("dashboard") or {}
    texts.append(str(chart.get("title") or ""))
    return [text for text in texts if text]

def _figures(text: str) -> list[tuple[str, int, str]]:
    """Each number as (kind, value, as written): kind is percent, year, or count."""
    found = []
    for match in _FIGURE.finditer(text):
        raw = match.group(1)
        value = int(raw.replace(",", ""))
        if match.group(2):
            kind = "percent"
        elif re.fullmatch(r"20\d\d", raw) and 2000 <= value <= 2099 and not re.match(_COUNT_NOUNS, text[match.end():]):
            kind = "year"
        else:
            kind = "count"
        found.append((kind, value, match.group(0).strip()))
    return found

def packet_figures(result: dict) -> dict[str, set[int]]:
    allowed: dict[str, set[int]] = {"percent": set(), "count": set(), "year": set()}
    for text in _packet_texts(result):
        for kind, value, _ in _figures(text):
            allowed[kind].add(value)
    return allowed

def figure_problems(text: str, result: dict) -> list[str]:
    allowed = packet_figures(result)
    problems = []
    for kind, value, written in _figures(text):
        if value in allowed[kind]:
            continue
        if kind == "count" and value in allowed["percent"]:
            problems.append(f"number {written} is a percent in the packet, not a count")
        elif kind == "percent" and value in allowed["count"]:
            problems.append(f"number {written} is a count in the packet, not a percent")
        elif kind == "year":
            problems.append(f"number {written} is a year that is not in the packet")
        else:
            problems.append(f"number {written} is not in the packet")
    return problems

_NUM = r"(\d{1,3}(?:,\d{3})+|\d+)(\s*%|\s*percent\b)?"

_ATTACH_VERBS = r"(?:mention|mentions|mentioned|name|names|named|cite|cites|cited|point to|points to|list|lists|listed|give|gives|gave|raise|raises|raised)"

def _item_figures(result: dict) -> dict[tuple[str, str], dict[str, set[int]]]:
    """Each reason's, group's, and yes/no answer's own figures in the packet, as counts and percents."""
    figures: dict[tuple[str, str], dict[str, set[int]]] = {}

    def add(key: tuple[str, str], kind: str, value) -> None:
        if isinstance(value, int):
            figures.setdefault(key, {"count": set(), "percent": set()})[kind].add(value)

    mentioned = [item.get("matched") for item in (result.get("mentions") or {}).get("groups") or []]
    for piece in result.get("slices") or []:
        stance = piece.get("stance") or {}
        clear = sum(stance.get(name, 0) for name in ("yes", "no", "mixed", "unsure"))
        for name in ("yes", "no", "mixed", "unsure"):
            add(("stance", name), "count", stance.get(name, 0))
            if clear:
                add(("stance", name), "percent", percent(stance.get(name, 0), clear))
        for theme in piece.get("themes") or []:
            add(("reason", theme["id"]), "count", theme.get("explanations"))
            add(("reason", theme["id"]), "count", theme.get("short_labels"))
            add(("reason", theme["id"]), "percent", theme.get("share"))
            for value in mentioned:
                add(("reason", theme["id"]), "count", value)
    for row in (result.get("breakdown") or {}).get("rows") or []:
        for name in ("yes", "no"):
            add(("stance", name), "count", row.get(name))
            add(("stance", name), "percent", row.get(f"{name}_share"))
    # "N comments mention <anything>" is a mention count: some reason's own figure or a
    # counted mention total, never a slice's total of comments.
    figures[("mention", "any")] = {"count": set(), "percent": set()}
    for key, values in list(figures.items()):
        if key[0] == "reason":
            figures[("mention", "any")]["count"] |= values["count"]
            figures[("mention", "any")]["percent"] |= values["percent"]
    for item in (result.get("mentions") or {}).get("groups") or []:
        add(("mention", "any"), "count", item.get("matched"))
        if item.get("of"):
            add(("mention", "any"), "percent", percent(item.get("matched") or 0, item["of"]))
    return figures

def _reason_at(fragment: str) -> str | None:
    """The reason a fragment names first, from the survey's reason cues."""
    best = None
    for theme_id, pattern in _reason_cues().items():
        match = re.search(pattern, fragment)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), theme_id)
    return best[1] if best else None

def label_problems(text: str, result: dict) -> list[str]:
    """A count or percent attached to a reason or a yes/no answer must be that item's own figure.

    "1,268 comments mention co-op" fails when co-op has 704: 1,268 is a real packet
    number (all explanations), but not co-op's. Only tight attachments are read:
    "N comments mention X", "N% name X", "X (N)", "X at N%", and "N% say yes".
    """
    figures = _item_figures(result)
    lowered = (text or "").lower().replace("\u2019", "'")
    problems = []

    def judge(raw: str, is_percent: str | None, key: tuple[str, str] | None, written: str) -> None:
        if key is None or key not in figures:
            return
        kind = "percent" if is_percent else "count"
        value = int(raw.replace(",", ""))
        own = figures[key][kind]
        if not own or value in own:
            return
        if key[0] == "reason":
            name = _reason_label(key[1])
        elif key[0] == "mention":
            name = "a mention count"
        else:
            name = f'"{key[1]}" answers'
        right = ", ".join(f"{item:,}{'%' if is_percent else ''}" for item in sorted(own))
        problems.append(f"number {written} is attached to {name}, but its own figure in the packet is {right}")

    for match in re.finditer(rf"(?<![\w.,]){_NUM}(?:\s+[a-z']+){{0,5}}?\s+({_ATTACH_VERBS})\b([^.;:!?]{{0,70}})", lowered):
        reason = _reason_at(match.group(4))
        if reason:
            key = ("reason", reason)
        elif match.group(3).startswith("mention"):
            key = ("mention", "any")
        else:
            key = None
        judge(match.group(1), match.group(2), key, match.group(0).split()[0])
    for match in re.finditer(rf"(?<![\w.,]){_NUM}(?:\s+(?:of\s+)?[a-z']+){{0,4}}?\s+(?:say|says|said|answer|answered|answering|saying)\s+(yes|no)\b", lowered):
        judge(match.group(1), match.group(2), ("stance", match.group(3)), match.group(0).split()[0])
    for theme_id, pattern in _reason_cues().items():
        for cue in re.finditer(pattern, lowered):
            tail = lowered[cue.end(): cue.end() + 40]
            hit = re.match(rf"[a-z \-']{{0,24}}?(?:\(|\bat\s+|:\s*|\bwith\s+)\s*{_NUM}", tail)
            if hit and not _reason_at(tail[: hit.start(1)].replace(cue.group(0), "")):
                judge(hit.group(1), hit.group(2), ("reason", theme_id), hit.group(1) + (hit.group(2) or "").strip())
    seen = []
    for item in problems:
        if item not in seen:
            seen.append(item)
    return seen

def _entities(text: str) -> list[tuple[int, tuple[str, str]]]:
    """Colleges, levels, campuses, years, and reasons named in a text, with their positions."""
    from pipeline.answer import CAMPUSES, COLLEGES, _alias_at, _fold_marks, _short
    from pipeline.hard_filter import normalize

    folded = normalize(_fold_marks(text))
    found: list[tuple[int, tuple[str, str]]] = []
    for name, aliases in COLLEGES:
        if name == "School of Law":
            continue
        short = normalize(_fold_marks(_short(name)))
        options = list(aliases) + [short, normalize(_fold_marks(name))]
        for alias in set(options):
            if alias == "science":
                pattern = r"(?<!computer )(?<!health )(?<!social )\bscience\b(?! students)?"
                spots = [match.start() for match in re.finditer(pattern, folded)]
            else:
                spots = [m.start() for m in re.finditer((r"\b" if " " not in alias else "") + re.escape(alias) + (r"\b" if " " not in alias else ""), folded)]
            found.extend((at, ("college", name)) for at in spots)
    for label, alias in CAMPUSES:
        found.extend((m.start(), ("campus", label)) for m in re.finditer(rf"\b{re.escape(alias)}\b", folded))
    for pattern, level in (
        (r"\bundergrad\w*", "undergraduate"),
        (r"(?<!under)\bgrad(?:uate)?s?\b(?! (?:of|in) 20)|\bgraduate students\b|\bmasters?\b", "graduate"),
        (r"\blaw\b(?! (?:firms?|degree))", "law"),
    ):
        found.extend((m.start(), ("level", level)) for m in re.finditer(pattern, folded))
    found.extend((m.start(), ("year", m.group())) for m in re.finditer(r"\b20\d\d\b", folded))
    for theme_id, pattern in _reason_cues().items():
        found.extend((m.start(), ("reason", theme_id)) for m in re.finditer(pattern, folded))
    unique = {}
    for at, entity in found:
        unique.setdefault((at, entity), (at, entity))
    return sorted(unique.values())

def _packet_reasons(result: dict) -> set[str]:
    from pipeline.answer import THEMES

    labels = {label.lower(): theme_id for theme_id, label, _ in THEMES}
    text = " ".join(_packet_texts(result)).lower()
    return {theme_id for label, theme_id in labels.items() if label in text}

def name_problems(text: str, result: dict) -> list[str]:
    """A college, level, campus, year, or reason named in the summary must be in the packet."""
    packet = " ".join(_packet_texts(result))
    known = {entity for _, entity in _entities(packet)} | {("reason", theme) for theme in _packet_reasons(result)}
    years = {str(year) for year in packet_figures(result)["year"]}
    problems = []
    for _, (kind, value) in _entities(text):
        if kind == "year":
            if value not in years:
                problems.append(f"the summary names {value}, which is not in the packet")
            continue
        if (kind, value) in known:
            continue
        if kind == "level" and ("college", "School of Law") in known and value == "law":
            continue
        label = value if kind != "reason" else _reason_label(value)
        message = f"the summary names the {kind} {label}, which is not in the packet"
        if message not in problems:
            problems.append(message)
    return problems

def _reason_label(theme_id: str) -> str:
    from pipeline.answer import THEMES

    return next((label for key, label, _ in THEMES if key == theme_id), theme_id)

def _slice_entities(result: dict) -> list[set[tuple[str, str]]]:
    return [
        {entity for _, entity in _entities(str(piece.get("label") or "")) if entity[0] != "reason"}
        for piece in result.get("slices") or []
    ]

def _slice_values(piece: dict) -> dict[str, int]:
    stance = piece.get("stance") or {}
    clear = sum(stance.get(name, 0) for name in ("yes", "no", "mixed", "unsure"))
    values = {
        "yes": percent(stance.get("yes", 0), clear) if clear else None,
        "no": percent(stance.get("no", 0), clear) if clear else None,
    }
    for theme in piece.get("themes") or []:
        values[theme["id"]] = theme.get("share")
    return values

def _slice_lead(piece: dict) -> str | None:
    themes = [theme for theme in piece.get("themes") or [] if theme.get("explanations", 0) > 0]
    if not themes:
        return None
    return max(themes, key=lambda theme: theme["explanations"])["id"]

def claim_problems(text: str, result: dict) -> list[str]:
    """Most, leading, highest, lowest, and comparison words must match the counted numbers."""
    from pipeline.answer import _fold_marks
    from pipeline.chat import split_sentences
    from pipeline.hard_filter import normalize

    if result.get("support") == "insufficient":
        return []
    slices = result.get("slices") or []
    groups = _slice_entities(result)
    values = [_slice_values(piece) for piece in slices]
    leads = [_slice_lead(piece) for piece in slices]
    breakdown = result.get("breakdown") or {}
    row_leads = {row.get("lead_id") for row in breakdown.get("rows") or [] if row.get("lead_id")}
    problems = []
    for sentence in split_sentences(text):
        folded = normalize(_fold_marks(sentence))
        entities = _entities(sentence)
        named = [index for index, group in enumerate(groups) if group and any(entity in group for _, entity in entities)]
        reasons = [value for _, (kind, value) in entities if kind == "reason"]

        # A reason called leading or most common has to lead the slice it names.
        # "The next most common" is a runner-up, not the lead.
        leading = re.sub(r"\b(?:next|second|third) most \w+", " ", folded)
        if re.search(_LEAD_WORDS, leading) and reasons and result.get("basis") != "mentions":
            reason = reasons[0]
            if result.get("mode") == "breakdown":
                allowed = set(leads) | row_leads
                if reason not in allowed:
                    problems.append(f"the summary calls {_reason_label(reason)} the leading reason, but it does not lead any group")
            else:
                targets = named or list(range(len(slices)))
                # "A most often name rent, and B most often name maintenance": each group
                # is held to the reason written after it, not to the first reason.
                paired = {}
                if len(named) >= 2 and len(reasons) >= 2:
                    spots = sorted(
                        [(at, "group", index) for index in named for at, entity in entities if entity in groups[index]]
                        + [(at, "reason", value) for at, (kind, value) in entities if kind == "reason"]
                    )
                    current = None
                    for _, kind, value in spots:
                        if kind == "group":
                            current = value
                        elif current is not None and current not in paired:
                            paired[current] = value
                for index in targets:
                    reason = paired.get(index, reasons[0])
                    if leads[index] and leads[index] != reason:
                        group = slices[index].get("label") or "this slice"
                        problems.append(
                            f"the summary calls {_reason_label(reason)} the leading reason for {group}, but the leading reason is {_reason_label(leads[index])}"
                        )

        # "Most students say yes" needs more than half of the clear answers.
        most = re.search(r"\b(?:most|majority of)\b(?:\s+\w+){0,4}?\s+(?:say|said|saying|answer(?:ed)?|opened their comments? with)\s+(yes|no)\b", folded)
        if most and result.get("mode") != "breakdown":
            side = most.group(1)
            for index in named or list(range(len(slices))):
                share = values[index].get(side)
                if share is not None and share <= 50:
                    group = slices[index].get("label") or "this slice"
                    problems.append(f"the summary says most {group} comments say {side}, but {share}% do")

        # "More opened with no than yes" has to match the slice's own split.
        split = re.search(r"\bmore\b[^.]*?\b(yes|no) than (yes|no)\b", folded)
        if split and split.group(1) != split.group(2) and result.get("mode") != "breakdown":
            for index in named or list(range(len(slices))):
                high, low = values[index].get(split.group(1)), values[index].get(split.group(2))
                if high is not None and low is not None and high <= low:
                    group = slices[index].get("label") or "this slice"
                    problems.append(f"the summary says more {group} comments say {split.group(1)} than {split.group(2)}, but it is {high}% to {low}%")

        # In a comparison, more/higher/rose must point the right way.
        if result.get("mode") == "compare" and len(slices) == 2:
            order = []
            for _, entity in entities:
                for index, group in enumerate(groups):
                    if entity in group and index not in order:
                        order.append(index)
            more = [m.start() for m in re.finditer(_MORE, folded)]
            less = [m.start() for m in re.finditer(_LESS, folded)]
            if len(order) == 2 and len(more) + len(less) == 1:
                metric = reasons[0] if reasons else ("yes" if re.search(r"\byes\b", folded) else "no" if re.search(r"\bsay no\b|\bsaid no\b", folded) else None)
                first, second = order
                left, right = values[first].get(metric), values[second].get(metric)
                if metric and left is not None and right is not None and left != right:
                    says_more = bool(more)
                    if says_more != (left > right):
                        word = "higher" if says_more else "lower"
                        topic = f"saying {metric}" if metric in ("yes", "no") else _reason_label(metric)
                        problems.append(
                            f"the summary puts {slices[first]['label']} {word} than {slices[second]['label']} on {topic}, "
                            f"but the figures are {left}% and {right}%"
                        )
        if result.get("mode") == "breakdown" and breakdown.get("by") != "year":
            names = _group_names(breakdown.get("by"), breakdown)
            metric = breakdown.get("metric") or "yes_share"
            shares = {row["label"]: row[metric] for row in breakdown.get("rows") or [] if row.get("rank")}
            mentions = []
            for _, label in _mentions_in(folded, names):
                if label in shares and label not in mentions:
                    mentions.append(label)
            more = re.findall(_MORE, folded)
            less = re.findall(_LESS, folded)
            if len(mentions) == 2 and len(more) + len(less) == 1 and re.search(r"\bthan\b", folded):
                left, right = shares[mentions[0]], shares[mentions[1]]
                if left != right and bool(more) != (left > right):
                    problems.append(
                        f"the summary says {mentions[0]} is {'higher' if more else 'lower'} than {mentions[1]}, but the {'yes figures' if metric == 'yes_share' else metric.replace('_', ' ')} are {left}{'%' if metric == 'yes_share' else ''} and {right}{'%' if metric == 'yes_share' else ''}"
                    )
    return problems

def quote_slice_problems(result: dict) -> list[str]:
    """Each quotation must come from the slice it is shown for, not just from the file."""
    problems = []
    for piece in result.get("slices") or []:
        members = piece.get("members")
        if members is None:
            continue
        for quote in piece.get("quotes") or []:
            if quote.get("id") not in members:
                problems.append(f"quote id {quote.get('id')} is not in the {piece.get('label') or 'slice'} slice")
    for row in (result.get("breakdown") or {}).get("rows") or []:
        members = row.get("members")
        for quote in row.get("quotes") or []:
            if members is not None and quote.get("id") not in members:
                problems.append(f"quote id {quote.get('id')} is not in the {row.get('label') or 'group'} group")
    return problems



# The full test suite runs on the confidential survey and is not part of the public demo.
CASES: list = []

DEMO_QUESTIONS = [
    "How many say yes, and how many say no?",
    "What percent say yes in Continuing Studies?",
    "How do Marlow and Law students differ?",
    "How has the yes share changed each year from 2019 to 2025?",
    "Which college says yes the most?",
    "What is the main reason students feel they have an edge?",
    "What do students say about networking?",
    "Which reasons do undergraduate and graduate students give?",
    "What do Computing students say about co-op?",
    "What is the average starting salary?",
    "How do women in engineering differ from men?",
    "What do medical school students say?",
    "How many Marlow students say yes? What do Law students think?",
]


def main() -> int:
    """Every demo question gets a counted answer that passes its own checks."""
    from pipeline.chat import reply

    records = corpus.load()
    failures = 0
    for question in DEMO_QUESTIONS:
        outcome = reply(records, question, {})
        accuracy = outcome.get("accuracy") or {}
        failed = [check["label"] for check in accuracy.get("checks") or [] if not check["ok"]]
        ok = bool(outcome.get("text")) and accuracy.get("ok", False)
        failures += not ok
        print(f"{'pass' if ok else 'FAIL'}  {question}" + (f"  (failed: {', '.join(failed)})" if failed else ""))
    print(f"\n{len(DEMO_QUESTIONS) - failures}/{len(DEMO_QUESTIONS)} demo questions passed on {len(records):,} made-up comments")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
