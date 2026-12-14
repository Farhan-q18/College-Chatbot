"""Heritage MAR reference and progress estimates. No student records are stored."""
import re

RULES = "https://www.heritageit.edu/PDF/HIT%20Statutes_Rules_And_Regulations.pdf#page=51"
TABLE = "https://www.heritageit.edu/PDF/BTech_CE_2025%20onwards.pdf#page=170"
CSBS = "https://www.heritageit.edu/PDF/CSBS%20Syllabus%202023%20onward_updated%2013-12-24%20upto%205th%20Semester%20website.pdf#page=129"
GUIDES = (f"Degree requirements (page 51)\n{RULES}\n\nActivity list (Civil Engineering, page 170)\n{TABLE}"
          f"\n\nCSBS activity list (page 129)\n{CSBS}")
INTRO = ("MAR stands for Mandatory Additional Requirements. Students earn points through approved activities outside regular coursework.\n\n"
         "B.Tech degree requirements\n• Regular entry: 100 points\n• Lateral entry: 75 points\n"
         "• Both routes: at least 25 points in each academic year. Meeting the total alone is insufficient.")
MENU = ["What is MAR?", "MAR requirements", "MAR activity breakdown", "MAR online courses",
        "MAR sports and culture", "MAR calculator", "Official MAR guidelines"]
COURSES = ("Online courses • 40 points maximum across all courses\n"
           "SWAYAM, NPTEL, Spoken Tutorials and other approved courses\n"
           "• 12 weeks / 40 hours → 20 points\n• 8 weeks / 30 hours → 15 points\n"
           "• 4 weeks / 20 hours → 10 points\n• 2 weeks / 10 hours → 5 points")
SPORTS = """Sports, games, trekking and yoga camps
• Personal: 10 (20)
• College: 5 (10)
• University: 10 (20)
• District: 12 (24)
• State: 15 (30)
• National or international: 20 (20)

Culture and events
• Debate, quizzes, workshops, seminars, performing arts, painting, photography or filmmaking: 10 (20 combined)
• Organizing a fest, Teachers’ Day or freshers’ welcome: 5 (10)
• Participating in those events: 3 (6 in Civil Engineering, 5 in CSBS)"""
OTHER = """Service and outreach
• Rural reporting: 5 in Civil Engineering or 3 in CSBS (10)
• Planting and maintaining a tree: 1 (10)
• Collecting relief supplies or funds: 5; relief team work: 20 (40 combined)
• Giving blood: 8 (16)
• Organizing a donation camp: 10 (20)
• Community service: 10 (20)

Projects and professional activities
• Newspaper, magazine or blog publication: 10 (20)
• Research paper: 15 (30)
• Innovative project outside coursework: 30 (60)
• Professional society or student chapter activity: 10 (20)
• Relevant industry visit or hotel/event management training with report, minimum 3 days: 10 (20)

Entrepreneurship
• Organizing a programme or workshop: 10 (20)
• Certified workshop participation: 5 (10)
• Making an entrepreneurship video: 10 (20)
• Submitting a business plan: 10 (20)
• Working at a startup or as an entrepreneur: 20 (40)"""
NOTE = "The 2023–24 activity lists differ by syllabus. Check your department’s rules before counting points."
CALC = "Enter approved points, including this year in your total. Choose your entry route to check progress."


def result(response, options=None, **extra):
    return dict(intent="mar", needs=None, response=response, options=options or [], **extra)


def progress(total, route=None, year=None):
    if year is not None and year > total:
        return result("This year’s points cannot exceed the total. Please check both values.", calculator=True)
    lines = [f"Approved MAR points entered: {total}"]
    bars = []
    for label, target in [("Regular", 100), ("Lateral", 75)]:
        if route and route != label.lower():
            continue
        remaining = max(0, target - total)
        percent = min(100, round(total * 100 / target))
        lines.append(f"{label} entry: {remaining} remaining out of {target} ({percent}% complete)")
        bars.append(dict(label=label, earned=min(total, target), target=target))
    if year is not None:
        lines.append(f"This academic year: {year} earned, {max(0, 25-year)} remaining to reach 25.")
    lines.append("Check each year separately. At least 25 points are required every academic year.")
    gap = max(0, (75 if route == "lateral" else 100) - total, 25 - year if year is not None else 0)
    if gap:
        lines.append("\nPossible activities if eligible and below the listed caps:")
        if gap >= 15:
            lines.append("• 8-week course: 15 points (40 across all courses)")
        if gap >= 10:
            lines.append("• Community service: 10 points (20 maximum)")
        if gap >= 5:
            lines.append("• Organize a fest: 5 points (10 maximum)")
        if gap < 5:
            lines.append("• Plant and maintain a tree: 1 point per tree (10 maximum)")
        lines.append("Confirm approval and any unused allowance with your department.")
    return result("\n".join(lines), ["MAR calculator", "MAR activity breakdown", "Official MAR guidelines"], bars=bars)


def answer(message, predicted=False):
    text = message.lower()
    # Keep calendar abbreviations such as "15 Mar" out of the points flow.
    if not predicted and not re.search(r"\b(mar|mandatory additional requirements?|activity points?)\b", text):
        return None
    if "point" not in text and re.search(r"\b(?:holidays?|calendar|march|\d{1,2} mar|mar \d{1,2})\b", text):
        return None
    links = ["MAR calculator", "Official MAR guidelines"]
    if re.search(r"\b(guidelines?|rules|pdf|official|sources?|links?)\b", text):
        return result(GUIDES, ["MAR points"])
    if re.search(r"course|swayam|nptel|mooc|tutorial|weeks?|hours?", text):
        return result(COURSES + "\n\n" + NOTE, links)
    if re.search(r"sport|cultur|music|dance|drama|fest|quiz|debate|yoga|trek|photograph|seminar", text):
        return result("Points per activity (maximum)\n\n" + SPORTS + "\n\n" + NOTE, links)
    if re.search(r"\b(?:requirements?|minimum|mandatory|compulsory)\b|how many .* do i need", text) and not re.search(r"\d", text):
        return result(INTRO, links)
    if re.search(r"breakdown|activities|activity list|tree|blood|research|publication|entrepreneur|project|service|relief|rural|\bearn\b|how to get", text):
        return result("\n\n".join(["Points per activity (maximum)", COURSES, SPORTS, OTHER, NOTE]), links)
    numbers = re.findall(r"\d+", text)
    if numbers or "calculat" in text:
        ambiguous = re.search(
            r"-\s*\d|\b(need|target|require|left|remaining|yearly)\b.*\d"
            r"|\d+\s*(?:mar\s*)?points?\s*(?:left|remaining|required)|this year", text)
        earned = re.search(
            r"\b(have|got|completed|earned|scored|collected|calculate|total)\b"
            r"|^\d+\s*mar|^mar points?\s*[:=]?\s*\d+", text)
        if len(numbers) == 1 and len(numbers[0]) <= 4 and not ambiguous and earned:
            route = "lateral" if "lateral" in text else "regular" if "regular" in text else None
            return progress(int(numbers[0]), route)
        return result(CALC, calculator=True)
    return result(INTRO, MENU)
