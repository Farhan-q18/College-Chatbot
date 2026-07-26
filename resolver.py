"""Maps (intent, student profile) -> answer.

The intent classifier in model.py decides *what* a student is asking for.
This module decides *which* answer they get, based on the branch and year in
their profile. Intents tagged "global" in intents.json skip the profile
entirely -- fees, admission, contact and friends read the same for everyone.
"""
import io
import json
import os
import re
from datetime import date

BASE = os.path.dirname(os.path.abspath(__file__))

with io.open(os.path.join(BASE, "data", "departments.json"), encoding="utf-8") as fh:
    DEPARTMENTS = json.load(fh)["departments"]

_EXAM_PATH = os.path.join(BASE, "data", "exam_schedule.json")
if os.path.exists(_EXAM_PATH):
    with io.open(_EXAM_PATH, encoding="utf-8") as fh:
        EXAM_SCHEDULE = json.load(fh)
else:
    EXAM_SCHEDULE = {"windows": []}

_FAC_PATH = os.path.join(BASE, "data", "faculty.json")
if os.path.exists(_FAC_PATH):
    with io.open(_FAC_PATH, encoding="utf-8") as fh:
        FACULTY = json.load(fh)["departments"]
else:
    FACULTY = {}

_HOL_PATH = os.path.join(BASE, "data", "holidays.json")
if os.path.exists(_HOL_PATH):
    with io.open(_HOL_PATH, encoding="utf-8") as fh:
        _HOL_DOC = json.load(fh)
    HOLIDAYS = _HOL_DOC["holidays"]
    HOLIDAY_PDF = _HOL_DOC["_meta"]["source_pdf"]
else:
    HOLIDAYS, HOLIDAY_PDF = [], ""

_CAL_PATH = os.path.join(BASE, "data", "academic_calendar.json")
if os.path.exists(_CAL_PATH):
    with io.open(_CAL_PATH, encoding="utf-8") as fh:
        CALENDAR = json.load(fh)
else:
    CALENDAR = {"odd_semester": {"from": "07-01", "to": "12-31"}}

ROUTINE_FALLBACK = "https://www.heritageit.edu/routines.aspx"

YEAR_WORDS = {
    "first": 1, "1st": 1, "one": 1,
    "second": 2, "2nd": 2, "two": 2,
    "third": 3, "3rd": 3, "three": 3,
    "fourth": 4, "4th": 4, "four": 4, "final": 4,
}
# words that make a colliding code ("ME", "IT") unambiguous
CONTEXT_WORDS = ("branch", "dept", "department", "stream", "course", "in", "from", "of")


def _norm(s):
    """Lowercase and reduce punctuation to spaces, so 'CSE(AIML)' == 'cse aiml'."""
    return " " + re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip() + " "


# alias -> code, longest alias first so "cse aiml" beats "cse"
_ALIAS_INDEX = []
for _code, _d in DEPARTMENTS.items():
    _forms = set(_d["aliases"]) | {_code, _d["short"], _d["name"]}
    for _a in _forms:
        _na = _norm(_a).strip()
        if _na:
            _ALIAS_INDEX.append((_na, _code, _d["alias_needs_context"]))
_ALIAS_INDEX.sort(key=lambda t: -len(t[0]))


def find_branch(text):
    """Return a branch code mentioned in `text`, or None.

    Codes flagged alias_needs_context (IT, ME, EE, CE, BT, CHE, DS) collide with
    ordinary English, so they only match next to a context word -- otherwise
    "give ME the routine" would silently select Mechanical Engineering.
    """
    t = _norm(text)
    for alias, code, needs_context in _ALIAS_INDEX:
        if (" " + alias + " ") not in t:
            continue
        if not needs_context or len(alias) > 3:
            return code
        near = r"(?:%s)\s+%s\b|\b%s\s+(?:%s)" % (
            "|".join(CONTEXT_WORDS), re.escape(alias),
            re.escape(alias), "|".join(CONTEXT_WORDS),
        )
        if re.search(near, t):
            return code
    return None


def find_year(text):
    """Return 1-4 from '3rd year', 'third year', 'year 3', or '5th semester'."""
    t = _norm(text)
    m = re.search(r"\b(\d)\s*(?:st|nd|rd|th)?\s*year\b|\byear\s*(\d)\b", t)
    if m:
        y = int(m.group(1) or m.group(2))
        if 1 <= y <= 4:
            return y
    for word, y in YEAR_WORDS.items():
        if re.search(r"\b%s\s+year\b" % word, t):
            return y
    m = re.search(r"\b(\d)\s*(?:st|nd|rd|th)?\s*(?:sem|semester)\b|\b(?:sem|semester)\s*(\d)\b", t)
    if m:
        s = int(m.group(1) or m.group(2))
        if 1 <= s <= 8:
            return (s + 1) // 2
    return None


def parse_profile(text):
    """Extract whatever branch/year the sentence mentions. Never guesses."""
    return {"branch": find_branch(text), "year": find_year(text)}


def branch_list():
    """Branches for the UI dropdown, alphabetical by display name."""
    return [
        {"code": c, "name": d["name"], "short": d["short"]}
        for c, d in sorted(DEPARTMENTS.items(), key=lambda kv: kv[1]["name"])
    ]


def _syllabus_url(dept, year):
    return "%s#page=%d" % (dept["syllabus_pdf"], dept["years"][str(year)]["syllabus_page"])


def _subject_block(dept, year):
    y = dept["years"][str(year)]
    subs = y["core_subjects"]
    if not subs:
        return "(subject list not available for this year)", ""
    lines = "\n".join("\u2022 %s (%s)" % (s["name"], s["code"]) for s in subs)
    slots = y["elective_slots"]
    if slots:
        note = "Plus %d elective slot%s (%s) \u2014 the full option list is in the PDF:" % (
            len(slots), "" if len(slots) == 1 else "s", ", ".join(slots))
    else:
        note = "Full details in the PDF:"
    return lines, note


# Long staff lists are unreadable in a chat bubble; show this many, then say
# how many more there are and point at the department page.
STAFF_LIMIT = 12


def _person_line(p):
    bits = [p["name"]]
    if p.get("designation"):
        bits.append(p["designation"])
    line = "• " + " — ".join(bits)
    if p.get("email"):
        line += "\n   " + p["email"]
    return line


def _staff_block(dept_code, key, label):
    dept = FACULTY.get(dept_code)
    if not dept:
        return None
    people = dept.get(key, [])
    if not people:
        return "No %s are listed for this department yet.\n%s" % (label, dept["source"])

    shown = people[:STAFF_LIMIT]
    lines = [_person_line(p) for p in shown]
    head = "%s — %d %s" % (DEPARTMENTS[dept_code]["short"], len(people), label)
    tail = ""
    if len(people) > STAFF_LIMIT:
        tail = "\n\n…and %d more. Full list: %s" % (
            len(people) - STAFF_LIMIT, dept["source"])
    return head + "\n" + "\n".join(lines) + tail


def _resolve_hod(dept_code):
    dept = FACULTY.get(dept_code)
    short = DEPARTMENTS[dept_code]["short"]
    if not dept:
        return "I don't have staff details for %s yet." % short
    for p in dept.get("faculty", []):
        if p.get("hod"):
            line = "\U0001F393 HOD of %s: %s" % (short, p["name"])
            if p.get("designation"):
                line += " (%s)" % p["designation"]
            if p.get("email"):
                line += "\n" + p["email"]
            return line
    return "The HOD isn't marked for %s. Full staff list: %s" % (short, dept["source"])


MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}


def _fmt_holiday(h, today=None):
    """'Durga Puja & Lakshmi Puja — 17–25 October (5 days off)'"""
    start = date.fromisoformat(h["start"])
    end = date.fromisoformat(h["end"])
    month = start.strftime("%B")
    when = ("%d %s" % (start.day, month) if start == end
            else "%d–%d %s" % (start.day, end.day, month))
    line = "• %s — %s" % (h["occasion"], when)
    if h.get("days_off", 1) == 0:
        line += " (a Saturday, so no class day lost)"
    elif h.get("days_off", 1) > 1:
        line += " (%d days)" % h["days_off"]
    if today and start > today:
        days = (start - today).days
        line += "  — in %d day%s" % (days, "" if days == 1 else "s")
    return line


def _resolve_holidays(message, responses, today=None):
    """One intent, several questions: the whole list, a given month, or what's next."""
    today = today or date.today()
    if not HOLIDAYS:
        return responses[0]

    text = _norm(message)
    upcoming = [h for h in HOLIDAYS if date.fromisoformat(h["end"]) >= today]

    def block(items, head, empty):
        if not items:
            return empty + "\n" + HOLIDAY_PDF
        body = "\n".join(_fmt_holiday(h, today) for h in items)
        return "%s\n%s\n\n%s" % (head, body, HOLIDAY_PDF)

    # "next holiday" / "when is the next holiday"
    if re.search(r"\bnext holiday\b|\bupcoming holiday\b|\bwhen is the next\b", text):
        if not upcoming:
            return "No holidays left in %d.\n%s" % (today.year, HOLIDAY_PDF)
        return "\U0001F3D6 Next holiday\n%s\n\n%s" % (
            _fmt_holiday(upcoming[0], today), HOLIDAY_PDF)

    # "how many holidays"
    if re.search(r"\bhow many\b|\btotal\b|\bnumber of\b", text):
        total = _HOL_DOC["_meta"]["total_days"]
        return ("There are %d holiday days in %d, across %d occasions. "
                "%d occasion%s still to come.\n%s"
                % (total, today.year, len(HOLIDAYS), len(upcoming),
                   "" if len(upcoming) == 1 else "s", HOLIDAY_PDF))

    # a named festival: "when is durga puja", "diwali holiday"
    named = []
    for h in HOLIDAYS:
        words = [w for w in re.split(r"[^a-z]+", h["occasion"].lower())
                 if len(w) > 3 and w not in ("birthday", "puja", "holiday", "list")]
        if words and all(re.search(r"\b%s\b" % re.escape(w), text) for w in words[:2]):
            named.append(h)
    if not named:                       # looser: any distinctive single word
        for h in HOLIDAYS:
            for w in re.split(r"[^a-z]+", h["occasion"].lower()):
                if len(w) > 4 and w not in ("birthday", "holiday", "shree", "panchami") \
                        and re.search(r"\b%s\b" % re.escape(w), text):
                    named.append(h)
                    break
    if named:
        head = "\U0001F3D6 " + ("Holiday" if len(named) == 1 else "Holidays")
        return block(named, head, "Not in the holiday list.")

    # "holidays this month" / "next month" / "in October"
    want_month = None
    if re.search(r"\bthis month\b", text):
        want_month = today.month
    elif re.search(r"\bnext month\b", text):
        want_month = today.month % 12 + 1
    else:
        for name, num in MONTHS.items():
            if re.search(r"\b%s\b" % name, text):
                want_month = num
                break

    if want_month:
        label = date(today.year, want_month, 1).strftime("%B")
        items = [h for h in HOLIDAYS
                 if date.fromisoformat(h["start"]).month == want_month
                 or date.fromisoformat(h["end"]).month == want_month]
        return block(items, "\U0001F3D6 Holidays in %s %d" % (label, today.year),
                     "No holidays in %s %d." % (label, today.year))

    # default: what's left this year, which is more useful than the whole year
    if upcoming:
        return block(upcoming[:8],
                     "\U0001F3D6 Remaining holidays in %d" % today.year,
                     "No holidays left this year.")
    return responses[0]


def current_semester_in_year(today=None):
    """1 for the odd semester (absolute 1/3/5/7), 2 for the even one.

    Which half of the academic year we're in decides the routine a student
    needs, so it's read from config rather than hard-coded to today's term.
    """
    today = today or date.today()
    stamp = "%02d-%02d" % (today.month, today.day)
    odd = CALENDAR.get("odd_semester", {})
    if odd.get("from", "07-01") <= stamp <= odd.get("to", "12-31"):
        return 1
    return 2


def absolute_semester(year, sem_in_year):
    """Year 3 + semester 1 -> semester 5, the number printed on the documents."""
    return (year - 1) * 2 + sem_in_year


def _resolve_routine(dept, year):
    sem = current_semester_in_year()
    entry = (dept.get("routines", {}).get(str(year), {}) or {}).get(str(sem))
    absolute = absolute_semester(year, sem)

    if not entry:
        # "not yet released by the college" is different from "we haven't
        # collected it" - only the second is worth sending a student to look for.
        if CALENDAR.get("routine_status", {}).get(str(year)) == "not_published":
            return (
                "The Year %d routine hasn't been published by the college yet.\n"
                "Once it's out it'll show up here, and on the official page: %s"
                % (year, ROUTINE_FALLBACK)
            )
        return (
            "I don't have the %s routine for Year %d, Semester %d (Sem %d overall) yet.\n"
            "You can check the official routine page: %s"
            % (dept["short"], year, sem, absolute, ROUTINE_FALLBACK)
        )

    lines = ["\U0001F4C5 %s — Year %d, Semester %d (Sem %d) class routine"
             % (dept["short"], year, sem, absolute)]
    lines.append("Session %s, effective %s." % (entry["session"], entry["effective_from"]))
    if entry.get("multi_section"):
        lines.append("This file covers every section — check the heading for yours.")
    lines.append(entry["pdf"])
    return "\n".join(lines)


def _active_exam_window(today=None):
    today = today or date.today()
    for w in EXAM_SCHEDULE.get("windows", []):
        try:
            start = date.fromisoformat(w["start"])
            end = date.fromisoformat(w["end"])
        except (KeyError, ValueError):
            continue
        if start <= today <= end:
            return w
    return None


def _next_exam_window(today=None):
    today = today or date.today()
    upcoming = []
    for w in EXAM_SCHEDULE.get("windows", []):
        try:
            start = date.fromisoformat(w["start"])
        except (KeyError, ValueError):
            continue
        if start > today:
            upcoming.append((start, w))
    return min(upcoming)[1] if upcoming else None


def resolve(tag, scope, responses, profile, message=""):
    """Turn a predicted intent into the reply a student should see.

    Returns (reply, needs) where `needs` is "branch" or "year" when the answer
    cannot be produced until the student supplies that slot, else None.
    """
    profile = profile or {}

    # an inline mention overrides the stored profile for this question only
    inline = parse_profile(message)
    branch = inline["branch"] or profile.get("branch")
    year = inline["year"] or profile.get("year")

    if tag == "holiday_list":
        return _resolve_holidays(message, responses), None

    if scope == "conditional":
        return _resolve_exam(responses), None

    # Staff don't change with the year, so these only need a branch.
    if scope == "branch":
        if branch not in DEPARTMENTS:
            return ("Which branch are you in? Pick it below and I'll look it up.",
                    "branch")
        if tag == "hod":
            return _resolve_hod(branch), None
        key, label = (("technical_assistants", "technical assistants")
                      if tag == "technical_assistant" else ("faculty", "faculty"))
        block = _staff_block(branch, key, label)
        return (block or responses[0]), None

    if scope != "branch_year":
        return responses[0], None

    if branch not in DEPARTMENTS:
        return ("Which branch are you in? Pick it below and I'll fetch the right one.",
                "branch")
    if year not in (1, 2, 3, 4):
        return ("Which year are you in?", "year")

    dept = DEPARTMENTS[branch]
    url = _syllabus_url(dept, year)
    template = responses[0]

    if tag == "subjects":
        listing, note = _subject_block(dept, year)
        return template.format(
            year=year, branch_name=dept["name"], subject_list=listing,
            elective_note=note, syllabus_url=url, page=dept["years"][str(year)]["syllabus_page"],
        ), None

    if tag == "syllabus":
        return template.format(
            year=year, branch_name=dept["name"],
            page=dept["years"][str(year)]["syllabus_page"], syllabus_url=url,
        ), None

    if tag == "class_routine":
        return _resolve_routine(dept, year), None

    # any other branch_year intent: acknowledge the profile, use its own text
    return "For %s, Year %d:\n%s" % (dept["short"], year, responses[0]), None


def _resolve_exam(responses):
    active = _active_exam_window()
    if active:
        url = active.get("routine_url") or responses[0]
        return "\U0001F4DD %s is on now (%s to %s).\n%s" % (
            active.get("name", "An exam"), active["start"], active["end"], url)
    nxt = _next_exam_window()
    if nxt:
        return "No exam is running right now. The next one (%s) starts on %s." % (
            nxt.get("name", "exam period"), nxt["start"])
    return ("No exam is currently scheduled. Exam routines are published on the "
            "notice board: https://www.heritageit.edu/Notice.aspx")
