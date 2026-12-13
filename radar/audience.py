"""Who a notice is for: fields (IT, teaching, medical…), qualification, and whether it is
an opening at all.

The tiers in profile.yaml answer one person's question ("does this suit me?"). The public
dashboard serves anyone, so each notice also carries these tags, and every visitor's own
choice of field and qualification (kept on their phone) decides what "For you" shows.

A title names the post, so loose words count there. An advert's text is full of words that
say nothing about the post ("medical examination", "police verification"), so only a degree
or a post name counts.

Raise VERSION after changing any pattern here: stored tags are then worked out again.
"""

import re

VERSION = 1

# code -> (label, title pattern, advert-text pattern)
_F = {
    "it": ("Computer / IT",
           r"computer|\bIT\b(?-i:)|information\s+technology|software|programmer|\bMCA\b|\bBCA\b|data\s+(scien|analy|entry)|developer|cyber|artificial\s+intelligence|"
           r"\bsystems?\s+(analyst|officer|admin|engineer|manager)|network\s+(engineer|admin)|\bMIS\b|कम्प्यूटर|कंप्यूटर|प्रोग्रामर|डाटा\s*एंट्री|डेटा\s*एंट्री|सूचना\s*प्रौद्योगिकी",
           r"computer\s+(science|application|engineer|operator|programm)|\b[MB]\.?\s?C\.?\s?A\b\.?(?!\s*[/&]?\s*(inter|final))|programmer|software\s+(engineer|develop)|data\s+entry\s+operator|कम्प्यूटर\s*(ऑपरेटर|साइंस|एप्ली)|कंप्यूटर\s*(ऑपरेटर|साइंस|एप्ली)|डाटा\s*एंट्री"),
    "teach": ("Teaching",
              r"teacher|lecturer|professor|(?<!non-)(?<!non )faculty(?!\s+(of|development))|\b[TP]GT\b|\bPRT\b|\bprincipal\b(?!\s+(scien|library|secretary|invest|project|engineer|consult|bench|advis|account|chief|director|private|system|tech|research))|tutor|instructor|\bTET\b|शिक्षक|व्याख्याता|प्राध्यापक|अतिथि",
              r"\bB\.?\s?Ed\b|\bD\.?\s?El\.?\s?Ed\b|assistant\s+professor|trained\s+graduate\s+teacher|post\s+graduate\s+teacher|शिक्षक|व्याख्याता|सहायक\s*प्राध्यापक"),
    "med": ("Doctor / medical",
            r"medical\s+(officer|consultant|superintendent|specialist)|doctor(?!al|ate)|\bresidents?\b|\bMBBS\b|\bGDMO\b|physician|surgeon|dental|dentist|ayush|ayurved|homoeo|anaesthe|radiolog|paediatric|चिकित्सक|चिकित्सा\s*अधिकारी",
            r"\bM\.?B\.?B\.?S\b|\bB\.?D\.?S\b|\bB\.?A\.?M\.?S\b|\bB\.?H\.?M\.?S\b|चिकित्सा\s*अधिकारी"),
    "nurse": ("Nursing / paramedical",
              r"nurs(e|ing)\b(?!\s+homes?)|\b[AG]NM\b|pharmacist|\bpharmacy\b|lab(oratory)?\s+(technician|technologist|assistant)|paramedic|physiotherap|radiograph|x-?ray|\bOT\s+(technician|assistant)|health\s+worker|\bCHO\b|optometr|dieti[ct]ian|नर्स|फार्मासिस्ट|लैब\s*टेक्नीशियन",
              r"staff\s+nurse|nursing\s+(officer|council)|\bG\.?N\.?M\b|\bA\.?N\.?M\b|\b[BD]\.?\s?Pharm|\bD\.?M\.?L\.?T\b|\bB\.?P\.?T\b|स्टाफ\s*नर्स|फार्मासिस्ट"),
    "civil": ("Civil engineering", r"\bcivil\b(?!\s+(services?|judge|court|aviation|hospital|suppl))|sub[\s-]?engineer|architect|surveyor(?!s?\s+qualif)|उप\s*अभियंता|उपअभियंता",
              r"civil\s+engineering|(degree|diploma)\s+in\s+civil|\bB\.?\s?Arch\b|उप\s*अभियंता"),
    "elec": ("Electrical / electronics", r"electrical|electronics|\bECE\b|\bE\s?&\s?C\b|instrumentation|telecom",
             r"(electrical|electronics|instrumentation)\s+(engineering|and|&)|(degree|diploma)\s+in\s+electr"),
    "mech": ("Mechanical / chemical / other engineering", r"mechanical|chemical\s+engineer|metallurg|mining|production\s+engineer|automobile|aeronaut|aerospace|petroleum\s+engineer|textile",
             r"(mechanical|chemical|mining|metallurgical|production|automobile)\s+engineering|(degree|diploma)\s+in\s+mech"),
    "fin": ("Accounts / finance", r"account(s|ant|ancy)?\b|financ|chartered|\bCA\b|\bCMA\b|\bICWA\b|actuar|audit|treasur|company\s+secretary|लेखापाल|लेखा",
            r"chartered\s+accountant|\bICWA\b|\bCMA\b|\bB\.?\s?Com\b|\bM\.?\s?Com\b|लेखापाल"),
    "law": ("Law", r"\blaw\b|legal|advocate|\bLL\.?[BM]\b|judge|judicial|counsel\b|prosecut|notary|विधि|न्याय|अधिवक्ता",
            r"\bLL\.?\s?[BM]\b|law\s+(officer|graduate|clerk)|legal\s+(officer|assistant|consultant)|degree\s+in\s+law"),
    "mgmt": ("Management / HR / marketing", r"\bMBA\b|management\s+trainee|\bHR\b|human\s+resource|marketing|public\s+relation|personnel\s+(officer|manager)|\bmanager\b",
             r"\bMBA\b|\bPGDM\b|\bPGDBM\b|business\s+administration"),
    "bank": ("Banking / insurance", r"\bbank\b(?!\s+guarantee)|\bIBPS\b|\bPO\b|probationary\s+officer|insurance(?!\s+medical)|\bLIC\b|grade\s*.?[AB]\b.{0,20}officer|officer.{0,12}grade\s*.?[AB]\b|बैंक",
             r"probationary\s+officer|junior\s+associate|administrative\s+officers?\s*\(?\s*(generalist|scale)"),
    "office": ("Clerk / office / steno", r"clerk|steno|typist|\b[LU]DC\b|office\s+(assistant|superintendent|attendant|executive)|\bassistant\s+(grade|section)|junior\s+(assistant|secretariat)|senior\s+assistant|multi[\s-]?tasking|\bMTS\b|private\s+secretary|personal\s+assistant|secretar(y|ial)|receptionist|administrative\s+(assistant|officer)|लिपिक|सहायक\s*ग्रेड|स्टेनो|भृत्य|कार्यालय\s*सहायक",
               r"lower\s+division\s+clerk|upper\s+division\s+clerk|junior\s+secretariat\s+assistant|stenographer|multi[\s-]tasking\s+staff|सहायक\s*ग्रेड|स्टेनो"),
    "police": ("Police / defence", r"constable|sub[\s-]?inspector|police|\b(CRPF|BSF|CISF|ITBP|SSB|CAPF|NDA|CDS)\b|agniveer|\barmy\b|\bnavy\b|air\s*force|fireman|fire\s+(officer|service)|security\s+(guard|officer|assistant)|home\s*guard|forest\s+guard|jail|आरक्षक|पुलिस|नगर\s*सैनिक|वनरक्षक",
               r"constable|agniveer|rifleman|आरक्षक"),
    "sci": ("Science / research", r"\b(JRF|SRF)\b|research\s+(associate|assistant|fellow|scientist|officer)|project\s+(associate|assistant|scientist|fellow|staff)|scientist|scientific|post[\s-]?doc|field\s+(assistant|investigator|worker)|young\s+professional|chemist|physic(s|ist)|biolog|biotech|statistic|geolog",
            r"junior\s+research\s+fellow|senior\s+research\s+fellow|project\s+associate|\bM\.?\s?Sc\.?\s+(in\s+)?(physic|chemi|bio|life|botan|zoo|math|stat|geo|micro|environ)|life\s+sciences?\b"),
    "agri": ("Agriculture / forest / veterinary", r"agricult|horticult|veterinar|animal\s+husband|fisher|forest|dairy|soil|plant\s+(patholog|breed)|krishi|कृषि|पशु\s*चिकित्स|उद्यान|वन\s*विभाग",
             r"\bB\.?\s?Sc\.?\s*\(?\s*agri|degree\s+in\s+(agricultur|horticultur|veterinar)|\bB\.?\s?V\.?\s?Sc\b"),
    "trade": ("ITI / apprentice / trades", r"\bITI\b|\bI\.T\.I\b|apprentic|fitter|electrician|welder|machinist|mechanic\b|driver|technician|helper|\bcook\b|attendant|plumber|carpenter|khalasi|trackman|(?<!entry\s)(?<!computer\s)operator|peon|sweeper|watchman|वाहन\s*चालक|चौकीदार|अप्रेंटिस|प्रशिक्षु|रसोइया",
              r"\bITI\b|\bNCVT\b|\bNTC\b|trade\s+apprentice|apprentices\s+act|आई\.?टी\.?आई"),
    "social": ("Social work / welfare", r"social\s+work|counsell?or|anganwadi|child\s+protection|protection\s+officer|outreach|case\s+worker|community\s+(mobili|organi)|\bNGO\b|welfare|block\s+coordinator|district\s+coordinator|आंगनबाड़ी|कार्यकर्ता|सहायिका|परामर्शदाता|संरक्षण|मितानिन",
               r"\bM\.?S\.?W\b|social\s+work|anganwadi|आंगनबाड़ी"),
}
FIELDS = {code: label for code, (label, _t, _b) in _F.items()}


def _compile(pattern: str) -> re.Pattern:
    return re.compile(pattern.replace("(?-i:)", ""), re.I)


_TITLE = {c: _compile(t) for c, (_l, t, _b) in _F.items()}
_BODY = {c: _compile(b) for c, (_l, _t, b) in _F.items()}
_IT_WORD = re.compile(r"\bIT\b")        # capitals only: "it" is an English word

# Lowest qualification first; the number is its rank. Someone can look at an advert that
# accepts anything at or below their own rank.
LEVELS = {1: "Below 10th", 2: "10th pass", 3: "12th pass / ITI", 4: "Diploma", 5: "Graduate", 6: "Post-graduate", 7: "PhD"}
# "Matriculation certificate as proof of date of birth" is in nearly every advert: not a qualification.
_DOB = r"(?![^.;\n]{0,60}(certificate|birth|proof|marks?\s*sheet|mark\s*list|onwards))"
_LEVEL = {
    1: r"\b(5th|8th|fifth|eighth|VIII(th)?)\s*(class|std|standard|pass)|\b(class|standard)\s+(5|8|VIII)\b|आठवीं|पांचवीं|8वीं|5वीं",
    2: r"(\b(10th|tenth)\b|matric(ulat(e|ion))?\b|\bSSLC\b|\bS\.?S\.?C\.?\s+(pass|exam)|high\s+school\s+(pass|exam)|दसवीं|10वीं|हाई\s*स्कूल)" + _DOB,
    3: r"(\b(12th|twelfth)\b|\b10\s*\+\s*2\b|intermediate\s+(pass|exam)|higher\s+secondary|\bHSC\b|senior\s+secondary|\bITI\b|\bNCVT\b|बारहवीं|12वीं|हायर\s*सेकेण्डरी)" + _DOB,
    4: r"\bdiploma\b(?!\s+(certificate|in\s+(computer\s+application|education|elementary)))|polytechnic|डिप्लोमा",
    5: r"\bgraduat(e|ion)\b|bachelor|\bB\.?\s?(E|Tech|Sc|Com|A|Ed|Pharm|C\.?A|B\.?A)\b|\bMBBS\b|\bLL\.?B\b|any\s+degree|degree\s+in|chartered\s+accountant|स्नातक",
    6: r"post[\s-]?graduat|master'?s?\s+(degree|in|of)|\bM\.?\s?(Tech|Sc|Com|C\.?A|B\.?A|Phil|S\.?W)\b|\bMD\s*/\s*MS\b|\bLL\.?M\b|स्नातकोत्तर",
    7: r"\bPh\.?\s?D\b|doctorate",
}
_LEVELS = {n: re.compile(p, re.I) for n, p in _LEVEL.items()}
# Posts that need a degree even when the advert couldn't be read.
_NEEDS = ((7, re.compile(r"post[\s-]?doc", re.I)),
          (6, re.compile(r"\b[JS]RF\b|(junior|senior)\s+research\s+fellow|research\s+associate|professor|\bPGT\b|senior\s+resident", re.I)),
          (5, re.compile(r"medical\s+officer|\bTGT\b|scientist|junior\s+resident|law\s+officer|research\s+assistant", re.I)))
_MANY = re.compile(r"\bmore\b|various|multiple|\d{2,}\s+posts|,", re.I)
_PG = re.compile(r"(post[\s-]?graduat\w*|master'?s?|doctoral)(\s+degree)?(\s+in\b)?|स्नातकोत्तर", re.I)

# An advert, not a news item, menu link, admission, tender or a step of a drive already running.
_JOB = re.compile(
    r"recruit|vacanc|\badvt|advert|\bposts?\b|appl(y|ications?)\b|walk[\s-]?in|engage(ment)?\b|appointment|hiring|\bpositions?\b|"
    r"\bopenings?\b|opportunit|internship|\binterns?\b|fellow|\b[JS]RF\b|apprentic|trainee|online\s+form|"
    r"भर्ती|विज्ञापन|रिक्त|नियुक्ति|आवेदन|संविदा|पदों|पद\b", re.I)
_NOT_JOB = re.compile(
    r"\badmissions?\b|entrance|counsell?ing\b|scholarship|\btenders?\b|\bbids?\b|quotation|auction|vendors?\b|suppliers|\bRFP\b|empanelment\s+of\s+(the\s+)?(hospital|nursing|book|agenc|firm|vendor|bank|contractor|audit|catering)|"
    r"schedule\s+(of|for)|programme\s+of\s+interview|interview\s+(schedule|programme)|of\s+interviews?\s+to\s+be|interview\s+of\s+candidates|scrutiny|handout|syllabus|exam\s+(pattern|calendar)|how\s+to\s+(apply|register|prepare)|"
    r"display\s+of|roll\s+(no|number)|approval\s+letter|joining\s+(report|letter)|declaration\s+of\s+(marks|screening)|objection|conduct\s+of\s+CBT|re-?registration|short[\s-]?list|(provisionally|finally)\s+select|selected\s+candidates|\bresults?\b|answer\s+key|admit\s+card|representations?\b|screening\s+(committee|of)|(proficiency|skill)\s+test|tentative\s+date|"
    r"question\s+paper|previous\s+year|\bFAQs?\b|user\s+manual|instructions?\s+(for|to)|^\W*(application\s+)?(pro-?forma|form(at)?)\b|^\W*annexure|\bpolicy\W*$|review\s+of\s+policy|recruitment\s+rules|"
    r"seminar|webinar|workshop(?!\s+(super|assist|instruct|attend))|conference|symposium|exhibition|inaugurat|celebrat|congratulat|delivered|participates?\b|\bwins\b|\bawards?\b|lecture\s+series|excel\s+at|suspends|protest|community\s+interaction|"
    r"\bcourses?\b(?!\s+(coord|direct|assoc|writer))|training\s+program|reservation\s+roster|annual\s+report|promotion\s+(to|of|under)|creation\s+of\s+posts|\bportal\W*$|helpdesk|notice\s*board|student\s+corner|\bwebsite\W*$|faculty\s+list|verification\s+link|^\W*(view|download)\s+(all|word)\s+documents|"
    r"प्रवेश|निविदा|प्रशिक्षण\s*कार्यक्रम|भू-?राजस्व|भू\s*अर्जन|साक्षात्कार\s*आयोजन|परिणाम|land\s+(acquisition|revenue|survey)|survey\s+report|prescribed\s+meals|lok\s+adalat", re.I)
_WALK_IN = re.compile(r"walk[\s-]?in|वॉक-?\s?इन", re.I)
_SERVING = re.compile(r"deputation|absorption|\bISTC\b|\bLDCE\b|nominations?\b|\bdepartmental\s+(exam|candidate|promotion)|serving\s+(officer|employee|govt|government)|प्रतिनियुक्ति", re.I)
_RETIRED = re.compile(r"\bretired\b|superannuat|ex-?\s?service\s?m[ae]n\b(?!\s+contributory)|सेवानिवृत्त", re.I)
# Titles that say nothing on their own ("Details Apply", "View / Download", "डाउनलोड करें (pdf) (2800 KB)").
_EMPTY_WORDS = re.compile(
    r"\b(click|here|view|more|details?|download|apply|online|now|new|pdf|file|size|kb|mb|advertisements?|notifications?|notices?|careers?|recruitments?|vacanc(y|ies)|"
    r"jobs?|openings?|current|read|link|info|information|window|site|page|applications?|for|the|of|to|and|full|latest|announcements?|opportunit(y|ies)|opens|in|a|tab|english|hindi|no|dated?|updated|on|last|advt)\b|"
    r"डाउनलोड|करें|देखें|विज्ञापन|सूचना|यहां|यहाँ|क्लिक|विस्तृत|जानकारी|हेतु|भर्ती|नया|और|पढ़ें|पीडीएफ|साइज़|सभी|दस्तावेज़|[\W\d_]", re.I)
NEW_FOR_DAYS = 45       # an advert with no last date counts as open this long


def is_vague(title: str) -> bool:
    """The title alone doesn't say what the notice is."""
    return len(_EMPTY_WORDS.sub("", title or "")) < 4


_SERIAL = re.compile(r"^\s*\d{1,3}[.)]?\s+(?=(re-?)?(advert|advt|recruit|notif|walk|applic|vacan|filling|engage|appoint|notice|corrig|\d\d?[./-]\d))", re.I)
_REPEAT = re.compile(r"^(.+? Vacancy 20\d\d - .+? Posts?) \S.*Vacancy 20\d\d$")
_TAIL = re.compile(r"\s*(\|\s*Last\s+Date\s*:?\s*[\d/.-]+|\d\d-\d\d-\d{4}\s+Get\s+Details|Get\s+Details|\(opens\s+(as|in)\s+a\s+new\s+\w+\)|(View|Download|Click\s+here)(\s+(View|Download))*)\s*$", re.I)


def clean_title(title: str) -> str:
    """Without the row number, the "Get Details" link text and a portal's repeated ending."""
    title = re.sub(r"\s+", " ", title or "").strip()
    short = _TAIL.sub("", _SERIAL.sub("", title))
    return _REPEAT.sub(r"\1", short) if len(short) > 8 else title


def limited_to(title: str) -> str:
    """"serving" / "retired" staff only, or "" when anyone can apply."""
    return "retired" if _RETIRED.search(title or "") else "serving" if _SERVING.search(title or "") else ""


def is_opening(title: str, deadline: str | None, first_seen: str, today: str, recent: str) -> bool:
    """A post someone can still apply for. `recent`: the oldest date an advert without a
    last date may have been found on."""
    title = title or ""
    if deadline and deadline < today:
        return False
    if _NOT_JOB.search(title) and not (deadline and _WALK_IN.search(title)):
        return False
    # With no last date, the title has to sound like an advert: the rest is menu links and news.
    return bool(deadline) or (first_seen >= recent and not is_vague(title) and bool(_JOB.search(title)))


_BANK = re.compile(r"\bbank\b|\b(NABARD|SIDBI|IBPS|LIC)\b|(?<!state )insurance|reinsurance|assurance", re.I)


def fields(title: str, body: str = "", employer: str = "") -> tuple[list[str], list[str]]:
    """(field codes the title names, field codes only the advert text names)"""
    title, body = title or "", body or ""
    named = [c for c, rx in _TITLE.items() if rx.search(title) and not (c == "it" and _only_it_pronoun(title))]
    if not named and _BANK.search(employer or ""):
        named = ["bank"]
    return named, [c for c, rx in _BODY.items() if c not in named and body and rx.search(body)]


def _only_it_pronoun(title: str) -> bool:
    """The only computer word in the title is a lower-case "it"."""
    return not _IT_WORD.search(title) and not _TITLE["it"].search(re.sub(r"\bit\b", " ", title, flags=re.I))


def level(title: str, body: str = "") -> int:
    """Rank of the lowest qualification named: by the title if it names one, else by the
    advert. 0 when neither does."""
    title = title or ""
    needs = 0 if _MANY.search(title) else next((n for n, rx in _NEEDS if rx.search(title)), 0)
    for text in (title, body or ""):
        for n, rx in _LEVELS.items():
            if rx.search(_PG.sub(" ", text) if n == 5 else text):
                return max(n, needs)
    return needs


def tags(title: str, body: str = "", employer: str = "") -> dict:
    """What the dashboard needs: t = fields the title names, b = fields only the advert
    names, q = lowest qualification."""
    named, inside = fields(title, body, employer)
    return {"t": named, "b": inside, "q": level(title, body)}
