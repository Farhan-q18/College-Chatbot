import json
import re
from pathlib import Path


DATA = Path(__file__).parent / "data"
GROUPS = json.loads((DATA / "clubs.json").read_text(encoding="utf-8"))
PROFILES = json.loads((DATA / "club_profiles.json").read_text(encoding="utf-8"))
CLUBS = [club for group in GROUPS.values() for club in group]
OPTIONS = [group + " clubs" for group in GROUPS] + ["View all clubs"]
SUMMARY = f"Our Heritage directory lists {len(CLUBS)} clubs and student organizations."
JOIN_INFO = ("How to join\nCheck the college notice board for current registration dates and forms. "
             "If no notice is posted, ask the Students’ Council about the next intake.\n"
             "https://www.heritageit.edu/Notice.aspx")


def profile(name, focus, group):
    details = PROFILES["clubs"].get(name)
    lines = [f"{name} — {focus}", f"Category: {group}"]
    if details:
        note = details.get("coordinator_note")
        heading = "Faculty and staff coordinators"
        lines.extend(["", details["overview"], "",
                      heading if note else f"{heading} ({PROFILES['year']})"])
        lines.extend("• " + person for person in details["coordinators"])
        if note:
            lines.append(note)
        lines.extend(["College notice for that year (registration closed)", PROFILES["source"]])
    lines.extend(["", JOIN_INFO])
    return "\n".join(lines)


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def contains(text, phrase):
    return f" {normalize(phrase)} " in f" {text} "


def directory(message, predicted=False):
    """Return a reply and suggested follow-ups, or defer to the regular classifier."""
    text = normalize(message)
    explicit = bool(re.search(r"\b(clubs?|societies|society)\b", text))
    joining = bool(re.search(r"\b(join|register|recruitment|apply|membership)\b", text))
    lookup = bool(re.search(r"\b(coordinators?|in charge|overview)\b", text))
    interest = bool(re.search(r"\b(i like|interested in|passionate about)\b", text))
    for group, members in GROUPS.items():
        if explicit and contains(text, group):
            return group + " clubs\n" + listing(members), [m[0] for m in members] + ["View all clubs"]
    matches = []
    for name, focus, *aliases in CLUBS:
        # Avoid matching generic interests like 'science' in academic questions.
        if contains(text, name) or any(
            contains(text, term) and (explicit or interest or joining or lookup or text == normalize(term)
                                      or term in {"HFC", "desoc", "reasonance", "ghunghroo"})
            for term in [focus, *aliases]
        ):
            matches.append((name, focus))
    if len(matches) == 1:
        name, focus = matches[0]
        group = next(g for g, members in GROUPS.items() if any(m[0] == name for m in members))
        return profile(name, focus, group), [group + " clubs", "View all clubs"]
    if matches:
        return listing(matches), [name for name, _ in matches]

    if not explicit and not predicted:
        return None
    if joining and not contains(text, "which"):
        return SUMMARY + "\n" + JOIN_INFO, OPTIONS
    if re.search(r"\b(list|all|every|which|names)\b", text):
        sections = [group + "\n" + listing(members) for group, members in GROUPS.items()]
        return SUMMARY + "\n\n" + "\n\n".join(sections) + "\n\nAsk about any club by name for its overview and coordinators.", OPTIONS[:-1]
    return SUMMARY + "\nChoose a category or ask about a club by name.", OPTIONS


def listing(members):
    return "\n".join(f"• {name} — {focus}" for name, focus, *_ in members)
