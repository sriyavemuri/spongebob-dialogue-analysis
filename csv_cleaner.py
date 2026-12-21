"""
Clean the raw scraped SpongeBob dialogue into an analysis-ready dataset.

Input : unclean_spongebob_dialogue.csv  (season, episode, speaker, line, line_index)
Output: cleaned_spongebob_dialogue.csv  (same columns)

Two passes:
  1. Row-level cleanup, junk removal, merging continuation fragments,
     splitting embedded "Name: ..." turns.
  2. Speaker-name normalization across the whole dataset
     (e.g. "Mr Krabs", "Mr.Krabs", "Eugene H. Krabs" -> "Mr. Krabs").
"""
import csv
import re
from collections import Counter, defaultdict

# --------------------------------------------------------------------------
# Regex helpers
# --------------------------------------------------------------------------
WIKI_QUOTES_RE = re.compile(r"''+")                          # '' ''' ''''
PARENS_RE = re.compile(r"\([^()]*\)")                        # (stage direction)
BRACKETS_RE = re.compile(r"\[[^\[\]]*\]")                    # [SINGING]
WIKI_LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")  # [[Page|Text]]
WIKI_HEADING_RE = re.compile(r"=={1,}[^=]+=={1,}")           # ===Main Ending===
ELLIPSES_RE = re.compile(r"(?:\.{2,}|…)+")
MULTI_DASH_RE = re.compile(r"-{2,}|—|–")
SINGLE_DASH_RE = re.compile(r"-")
REMOVE_LINE_CHARS_RE = re.compile(r"[\[\]:{}|]")

# "<sentence end> <Name>: <rest>"  -> two turns
EMBEDDED_SPEAKER_RE = re.compile(
    r"(?P<before>.*?[.!?])\s+(?P<speaker>[A-Za-z0-9][^:\n]{0,79}?)\s*:(?!\d)\s*(?P<rest>.+)$",  # (?!\d) skips 8:00
    flags=re.DOTALL,
)

# Words that start continuation text, never a speaker label
BAD_SPEAKER_START_WORDS = {
    "but", "and", "or", "so", "because", "then", "if", "when", "while", "now", "well",
    "oh", "ah", "uh", "umm", "hmm", "wait", "first", "repeat", "just", "discover",
    "that", "it", "you", "i", "really", "remember", "step", "cut", "into", "the", "a", "an",
}

# Labels seen in the data that are really part of the dialogue, not speakers
NOT_SPEAKERS = {"hosted by", "response", "destruct"}

# Abbreviations allowed to carry a period inside a speaker name
ABBREV_TOKEN_RE = re.compile(r"^(?:Mr|Mrs|Ms|Dr|St|Jr|Sr|Lt|Sgt|Capt)\.$|^(?:[A-Z]\.)+[A-Z]?\.?$")

JUNK_SPEAKER_PREFIXES = ("[", "|", "#", "{")

# Speakers that are really just the music/song, not a character
NON_CHARACTER_SPEAKERS = {"song", "music", "singing"}

# Explicit aliases: map variant -> canonical. Matching is case/period-insensitive
# (see _alias_key), so "Mr Krabs", "mr. krabs" and "Mr.Krabs" all hit "mr krabs".
SPEAKER_ALIASES = {
    "spongebob squarepants": "SpongeBob",
    "spongebob": "SpongeBob",
    "first half of spongebob": "SpongeBob",
    "second half of spongebob": "SpongeBob",
    "patrick star": "Patrick",
    "patrick friend ship ring": "Patrick",
    "squidward tentacles": "Squidward",
    "squidward j q tentacles": "Squidward",
    "squiudward": "Squidward",
    "mr krabs": "Mr. Krabs",
    "eugene h krabs": "Mr. Krabs",
    "eugene krabs": "Mr. Krabs",
    "krabs": "Mr. Krabs",
    "sandy cheeks": "Sandy",
    "sheldon j plankton": "Plankton",
    "sheldon plankton": "Plankton",
    "gary the snail": "Gary",
    "mrs puff": "Mrs. Puff",
    "mrs squarepants": "Mrs. SquarePants",
    "mr squarepants": "Mr. SquarePants",
    "pearl krabs": "Pearl",
    "barnacle bboy": "Barnacle Boy",
    "lary": "Larry",
    "larry the lobster": "Larry",
    "doctor gill gilliam": "Dr. Gill Gilliam",
    "realisitic fish head": "Realistic Fish Head",
    "squilliam fancyson": "Squilliam",
    "officer durado": "Officer Duraldo",
    "ederly man": "Elderly Man",
    "ederly woman": "Elderly Woman",
    "tattletale strangler": "Strangler",
}


# --------------------------------------------------------------------------
# Small text utilities
# --------------------------------------------------------------------------
def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _normalize_quotes(s: str) -> str:
    return (s.replace("’", "'").replace("‘", "'")
             .replace("“", '"').replace("”", '"'))


def _repeat_sub(pattern: re.Pattern, repl: str, s: str) -> str:
    """Apply a substitution until nothing changes (handles nested parens)."""
    prev = None
    while prev != s:
        prev, s = s, pattern.sub(repl, s)
    return s


def strip_unbalanced_parens(s: str) -> str:
    """
    After balanced (...) are removed, a stray ')' means a stage direction
    started before this text (or on a previous wiki line). Drop the text from
    the previous sentence boundary up to the ')'. A stray '(' drops to the end
    of its sentence.
    """
    while ")" in s:
        i = s.index(")")
        head = s[:i]
        m = None
        for m in re.finditer(r"[.!?]\s", head):
            pass
        start = m.end() if m else 0
        s = s[:start] + " " + s[i + 1:]
    while "(" in s:
        i = s.index("(")
        m = re.search(r"[.!?](\s|$)", s[i:])
        end = i + m.end() if m else len(s)
        s = s[:i] + " " + s[end:]
    return s


def unwrap_links(s: str, keep: str) -> str:
    def _repl(m: re.Match) -> str:
        left = (m.group(1) or "").strip()
        right = (m.group(2) or "").strip()
        if keep == "left":
            return left
        return right or left
    return WIKI_LINK_RE.sub(_repl, s)


# --------------------------------------------------------------------------
# Field cleaners
# --------------------------------------------------------------------------
def clean_episode(s: str) -> str:
    return _ws(_normalize_quotes((s or "").replace("_", " ")))


def clean_speaker(s: str) -> str:
    if not s:
        return ""
    s = _normalize_quotes(s.strip())

    # "Sandy chuckles) Sandy" -> "Sandy" (tail of a stage direction)
    if ")" in s and "(" not in s.split(")")[0]:
        s = s.rsplit(")", 1)[1]

    s = re.sub(r"^(?:and\s+|&\s+)+", "", s.strip(), flags=re.IGNORECASE)
    s = unwrap_links(s, keep="left")
    s = _repeat_sub(PARENS_RE, " ", s)          # "Karen (Computer Voice)" -> "Karen"
    s = WIKI_QUOTES_RE.sub("", s)
    s = s.strip(" '\"*:")                       # "'Squidward", "Squidward'"
    s = re.sub(r"\.(?=[A-Za-z]{2})", ". ", s)   # "Mr.Krabs" -> "Mr. Krabs"
    return _ws(s)


def clean_line(s: str) -> str:
    """General cleanup. Keeps ':' because the embedded-turn split needs it."""
    if not s:
        return ""
    s = _normalize_quotes(s.strip())
    s = WIKI_HEADING_RE.sub(" ", s)             # "===Main Ending===" headings
    s = unwrap_links(s, keep="right")
    s = WIKI_QUOTES_RE.sub("", s)
    s = re.sub(r"<[^<>]*>", " ", s)             # HTML tags
    s = re.sub(r"<\s*/?\s*br\b\s*/?>?|\bbr\s*/?>", " ", s)  # broken <br> fragments: "<br", "br>"
    s = s.replace("<", " ").replace(">", " ")  # any leftover angle brackets
    s = _repeat_sub(PARENS_RE, " ", s)
    s = _repeat_sub(BRACKETS_RE, " ", s)
    s = strip_unbalanced_parens(s)
    s = s.replace("[", " ").replace("]", " ")
    s = ELLIPSES_RE.sub(" ", s)
    return _ws(s)


def finalize_line_for_analysis(s: str) -> str:
    """Last pass: drop dashes, colons and leftover markup characters."""
    if not s:
        return ""
    s = MULTI_DASH_RE.sub("", s)                # I---'m -> I'm
    s = SINGLE_DASH_RE.sub(" ", s)              # well-being -> well being
    s = REMOVE_LINE_CHARS_RE.sub(" ", s)
    return _ws(s)


# --------------------------------------------------------------------------
# Speaker plausibility
# --------------------------------------------------------------------------
def is_junk_row(raw_speaker: str, speaker: str, line: str) -> bool:
    raw = (raw_speaker or "").strip()
    if not speaker and not line:
        return True
    low = raw.lower()
    if raw.startswith(JUNK_SPEAKER_PREFIXES) or low.startswith("#redirect"):
        return True
    if any(x in raw for x in ("align=", "rowspan=", "{|", "|}", "Category")):
        return True
    if low.startswith("episode article") or "==characters==" in (line or "").lower():
        return True
    if raw.startswith("("):                     # "(SpongeBob: Outside of ...)" = stage direction
        return True
    if speaker.lower() in NON_CHARACTER_SPEAKERS:
        return True
    return False


def looks_like_name(s: str, max_words: int = 5, max_len: int = 40) -> bool:
    """True if `s` reads like a speaker label rather than a sentence fragment."""
    if not s:
        return False
    if not re.match(r"^[A-Z0-9]", s):
        return False
    if re.search(r"[,!?;\"]", s):
        return False
    words = s.split()
    if len(words) > max_words or len(s) > max_len:
        return False
    if words[0].lower().rstrip(".") in BAD_SPEAKER_START_WORDS or s.lower() in NOT_SPEAKERS:
        return False
    # periods only allowed in abbreviations: Mr., Dr., P.A., E.V.I.L.
    for w in words:
        if "." in w and not ABBREV_TOKEN_RE.match(w):
            return False
    return True


def is_plausible_embedded_label(s: str) -> bool:
    """Stricter gate for splitting "...end. Name: rest" inside a line."""
    if not looks_like_name(s, max_words=4, max_len=35):
        return False
    if not re.search(r"[A-Za-z]", s):           # blocks times like 8:30
        return False
    return True


def split_embedded_turn(primary_speaker: str, line_text: str) -> list[tuple[str, str]]:
    m = EMBEDDED_SPEAKER_RE.match(line_text)
    if not m:
        return [(primary_speaker, line_text)]
    other = clean_speaker(m.group("speaker"))
    if not is_plausible_embedded_label(other):
        return [(primary_speaker, line_text)]
    before, after = m.group("before").strip(), m.group("rest").strip()
    out = []
    if before:
        out.append((primary_speaker, before))
    # the remainder might itself contain another embedded turn
    out.extend(split_embedded_turn(other, after) if after else [])
    return out or [(primary_speaker, line_text)]


# --------------------------------------------------------------------------
# Episode-specific trims (pass 0)
# --------------------------------------------------------------------------
# Some transcripts contain several versions of the same episode. Each cut
# drops rows from `drop_from` up to (not including) `resume_at`, where both are
# text anchors matched against the line. None = start/end of the episode.
# `resume_offset` lets you keep N rows before the resume anchor.
#
# Shanghaied: the wiki page has the "Patchy's Pick" rerun intro, the original
# "You Wish Spectacular Special" broadcast, a voting segment and all three
# endings. We keep the original broadcast with SpongeBob's ending (the
# Dutchman turns vegetarian and they end up as fruit).
EPISODE_CUTS = {
    "Shanghaied": [
        # Patchy's Pick rerun intro -> start at the original special's intro
        {"drop_from": None, "resume_at": "Ahoy kids! It's time for", "resume_offset": 0},
        # voting segment + Patrick's and Squidward's endings -> resume at the
        # Dutchman's "You are it!" right before SpongeBob's vegetarian wish
        {"drop_from": "All hands! All hands! Time to vote",
         "resume_at": "Now, think, SpongeBob! We're about to get eaten", "resume_offset": 1},
        # Patchy's Pick rerun outro -> keep the original special's outro
        {"drop_from": "Ahoy, children! I'm back!",
         "resume_at": "Hold on! Sorry about that, kids!", "resume_offset": 0},
    ],
}


def apply_episode_cuts(raw_rows: list[dict]) -> tuple[list[dict], int]:
    by_ep = defaultdict(list)
    order = []
    for r in raw_rows:
        ep = clean_episode(r.get("episode", ""))
        if ep not in by_ep:
            order.append(ep)
        by_ep[ep].append(r)

    def find(rows, anchor, start=0):
        for i in range(start, len(rows)):
            if anchor in _normalize_quotes(rows[i].get("line", "")):
                return i
        raise ValueError(f"Episode cut anchor not found: {anchor!r}")

    dropped = 0
    for ep, cuts in EPISODE_CUTS.items():
        rows = by_ep.get(ep)
        if not rows:
            continue
        drop = set()
        pos = 0
        for c in cuts:
            a = 0 if c["drop_from"] is None else find(rows, c["drop_from"], pos)
            b = len(rows) if c["resume_at"] is None else find(rows, c["resume_at"], a)
            b = max(a, b - c.get("resume_offset", 0))
            drop.update(range(a, b))
            pos = b
        by_ep[ep] = [r for i, r in enumerate(rows) if i not in drop]
        dropped += len(drop)

    return [r for ep in order for r in by_ep[ep]], dropped


# --------------------------------------------------------------------------
# Speaker normalization (pass 2)
# --------------------------------------------------------------------------
def _alias_key(name: str) -> str:
    return _ws(name.replace(".", " ").replace("'", "'")).lower()


def build_speaker_map(speakers: list[str]) -> dict[str, str]:
    """
    Map every observed speaker to a canonical form:
      1. explicit aliases (SPEAKER_ALIASES)
      2. otherwise, variants differing only in case/periods/spacing collapse
         to their most frequent spelling ("Old man" -> "Old Man").
    """
    counts = Counter(speakers)
    groups = defaultdict(list)
    for sp in counts:
        groups[_alias_key(sp)].append(sp)

    mapping = {}
    for key, variants in groups.items():
        if key in SPEAKER_ALIASES:
            canon = SPEAKER_ALIASES[key]
        else:
            # prefer a variant with a period (Mrs. X) if tied, then most frequent
            canon = max(variants, key=lambda v: (counts[v], "." in v, v[:1].isupper()))
        for v in variants:
            mapping[v] = canon
    return mapping


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def clean_csv(in_path: str, out_path: str) -> None:
    with open(in_path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        raw_rows = list(reader)
    if not fieldnames:
        raise RuntimeError("Input CSV has no header row.")

    out_rows: list[dict] = []
    pending: dict | None = None
    stats = Counter()

    n_input = len(raw_rows)
    raw_rows, n_cut = apply_episode_cuts(raw_rows)
    stats["alternate_version_rows_dropped"] = n_cut

    def flush():
        nonlocal pending
        if pending is not None:
            pending["line"] = finalize_line_for_analysis(pending["line"])
            if pending["line"]:
                out_rows.append(pending)
            pending = None

    for raw in raw_rows:
        ep = clean_episode(raw.get("episode", ""))
        raw_sp = raw.get("speaker", "") or ""
        sp = clean_speaker(raw_sp)
        ln = clean_line(raw.get("line", ""))

        if is_junk_row(raw_sp, sp, ln) or not ep:
            stats["junk_dropped"] += 1
            continue
        if not ln:
            stats["empty_line_dropped"] += 1
            continue

        # "speaker" isn't a name -> this row is the rest of the previous line.
        # e.g. "First, repeat after me: I have no talent." was split at the colon.
        if not looks_like_name(sp):
            if pending is not None and pending["episode"] == ep:
                fragment = clean_line(raw_sp)
                pending["line"] = f"{pending['line']} {fragment} {ln}"
                stats["continuations_merged"] += 1
            else:
                stats["orphan_fragments_dropped"] += 1
            continue

        flush()
        base = dict(raw, episode=ep)
        turns = split_embedded_turn(sp, ln)
        if len(turns) > 1:
            stats["embedded_splits"] += len(turns) - 1
        for t_sp, t_ln in turns[:-1]:
            line_done = finalize_line_for_analysis(t_ln)
            if line_done:
                out_rows.append(dict(base, speaker=t_sp, line=line_done))
        last_sp, last_ln = turns[-1]
        pending = dict(base, speaker=last_sp, line=last_ln)
    flush()

    # pass 2: canonical speaker names
    speaker_map = build_speaker_map([r["speaker"] for r in out_rows])
    renamed = 0
    for r in out_rows:
        new = speaker_map[r["speaker"]]
        if new != r["speaker"]:
            renamed += 1
            r["speaker"] = new

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out_rows)

    print(f"Input rows:  {n_input:,}")
    print(f"Output rows: {len(out_rows):,}")
    for k, v in stats.items():
        print(f"  {k}: {v:,}")
    print(f"  speaker_names_normalized: {renamed:,}")
    print(f"  distinct speakers: {len(set(r['speaker'] for r in out_rows)):,}")
    print(f"  episodes: {len(set(r['episode'] for r in out_rows)):,}")


if __name__ == "__main__":
    INPUT_CSV = "unclean_spongebob_dialogue.csv"
    OUTPUT_CSV = "cleaned_spongebob_dialogue.csv"
    clean_csv(INPUT_CSV, OUTPUT_CSV)
    print(f"Cleaned CSV written to: {OUTPUT_CSV}")
