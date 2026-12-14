import json
import re
from pathlib import Path


GROUPS = json.loads((Path(__file__).parent / "data/clubs.json").read_text(encoding="utf-8"))
CLUBS = [club for group in GROUPS.values() for club in group]
OPTIONS = [group + " clubs" for group in GROUPS] + ["View all clubs"]
SUMMARY = f"Our Heritage directory lists {len(CLUBS)} clubs and student organizations."
JOIN_INFO = "I don’t have verified recruitment details. Please check with the Students’ Council."


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def contains(text, phrase):
    return f" {normalize(phrase)} " in f" {text} "


def directory(message, predicted=False):
    """Return a reply and suggested follow-ups, or defer to the regular classifier."""
    text = normalize(message)
    explicit = bool(re.search(r"\b(clubs?|societies|society)\b", text))
    joining = bool(re.search(r"\b(join|register|recruitment|apply)\b", text))
    interest = bool(re.search(r"\b(i like|interested in|passionate about)\b", text))
    for group, members in GROUPS.items():
        if explicit and contains(text, group):
            return group + " clubs\n" + listing(members), ["View all clubs"]
    matches = []
    for name, focus, *aliases in CLUBS:
        # Avoid matching generic interests like 'science' in academic questions.
        if contains(text, name) or any(
            contains(text, term) and (explicit or interest or text == normalize(term)
                                      or term in {"HFC", "desoc", "reasonance", "ghunghroo"})
            for term in [focus, *aliases]
        ):
            matches.append((name, focus))
    if matches:
        answer = "\n".join(f"{name} — {focus}" for name, focus in matches)
        if joining:
            answer += "\n" + JOIN_INFO
        return answer, ["View all clubs"]

    if not explicit and not predicted:
        return None
    if joining and not contains(text, "which"):
        return SUMMARY + "\n" + JOIN_INFO, OPTIONS
    if re.search(r"\b(list|all|every|which|names)\b", text):
        sections = [group + "\n" + listing(members) for group, members in GROUPS.items()]
        return SUMMARY + "\n\n" + "\n\n".join(sections), []
    return SUMMARY + "\nChoose a category or ask about a club by name.", OPTIONS


def listing(members):
    return "\n".join(f"• {name} — {focus}" for name, focus, *_ in members)
