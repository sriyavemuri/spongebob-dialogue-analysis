"""
Build Tableau-ready tables from the cleaned dialogue.

Input : cleaned_spongebob_dialogue.csv, list_of_episodes.csv
Output: "tableau data/" folder (created if missing) with
    lines.csv              one row per line of dialogue: word_count, episode order,
                           speaker_type (no dialogue text, see below)
    words.csv              word counts per season / episode / speaker (stopwords removed)
    mentions.csv           how often each speaker names each character (self-mentions excluded)
    distinctive_words.csv  each character's most distinctive words, per season and overall

lines.csv, words.csv and mentions.csv relate on season + episode + speaker.
distinctive_words.csv is already summarized, so load it as its own data source.

No dialogue text goes into "tableau data/". Tableau Public hosts every file you
publish, so the dashboard only uses counts. The full text stays in
cleaned_spongebob_dialogue.csv on your computer.

Standard library only: no pandas needed.
"""
import csv
import math
import os
import re
from collections import Counter, defaultdict

CLEANED_CSV = "cleaned_spongebob_dialogue.csv"
EPISODES_CSV = "list_of_episodes.csv"
OUT_DIR = "tableau data"

# --------------------------------------------------------------------------
# Speaker categories (filter these in Tableau instead of hand-picking names)
# --------------------------------------------------------------------------
MAIN_CAST = {
    "SpongeBob", "Patrick", "Squidward", "Mr. Krabs", "Sandy",
    "Plankton", "Gary", "Mrs. Puff", "Pearl", "Karen",
}
RECURRING = {
    "Mermaid Man", "Barnacle Boy", "Flying Dutchman", "Larry", "Squilliam",
    "Man-Ray", "Dirty Bubble", "King Neptune", "Bubble Buddy", "Kevin",
    "Mrs. SquarePants", "Mr. SquarePants", "Grandma", "Bubble Bass",
}
FRAMING = {  # live-action hosts and narration, not cartoon characters
    "Patchy", "Potty", "Narrator", "French Narrator", "British Narrator",
}
GROUP = {  # several characters speaking at once
    "All", "All 3", "Both", "Crowd", "Unison", "Everyone", "Group", "Mob",
    "Citizens", "Customers", "Line of Customers", "Kids", "Children", "Girls",
    "Pirates", "Protesters", "Teenagers", "Partygoers", "Family", "Nematodes",
    "Seagulls", "Shrunken People", "All Other SpongeBob Clones",
}


def speaker_type(name: str) -> str:
    if name in MAIN_CAST:
        return "Main"
    if name in RECURRING:
        return "Recurring"
    if name in FRAMING:
        return "Framing"
    if name in GROUP:
        return "Group"
    return "Minor"


# --------------------------------------------------------------------------
# Character mentions: what each character gets called in dialogue
# Matching is case-sensitive so "Sandy" the squirrel isn't "sandy" the beach.
# --------------------------------------------------------------------------
NICKNAMES = {
    "SpongeBob": ["SpongeBob SquarePants", "SpongeBob", "Spongebob", "Mr. SquarePants"],
    "Patrick": ["Patrick Star", "Patrick", "Pat"],
    "Squidward": ["Squidward Tentacles", "Mr. Squidward", "Squidward", "Mr. Tentacles", "Squid"],
    "Mr. Krabs": ["Mr. Krabs", "Mr Krabs", "Eugene", "Krabs"],
    "Sandy": ["Sandy Cheeks", "Sandy"],
    "Plankton": ["Sheldon", "Plankton"],
    "Gary": ["Gary"],
    "Mrs. Puff": ["Mrs. Puff", "Puff"],
    "Pearl": ["Pearl"],
    "Karen": ["Karen"],
    "Mermaid Man": ["Mermaid Man"],
    "Barnacle Boy": ["Barnacle Boy"],
    "Flying Dutchman": ["Flying Dutchman", "Dutchman"],
    "Larry": ["Larry"],
    "Squilliam": ["Squilliam"],
}
_alias_to_char = {alias: char for char, aliases in NICKNAMES.items() for alias in aliases}
# longest alias first so "SpongeBob SquarePants" counts once, not twice
MENTION_RE = re.compile(
    r"(?<![\w'])(" + "|".join(re.escape(a) for a in sorted(_alias_to_char, key=len, reverse=True))
    + r")(?:'s)?(?![\w])"
)

# --------------------------------------------------------------------------
# Words
# --------------------------------------------------------------------------
STOPWORDS = set("""
a about above after again against all am an and any are aren't as at be because been before being
below between both but by can can't cannot could couldn't did didn't do does doesn't doing don't down
during each few for from further had hadn't has hasn't have haven't having he he'd he'll he's her here
here's hers herself him himself his how how's i i'd i'll i'm i've if in into is isn't it it's its itself
let's me more most mustn't my myself no nor not of off on once only or other ought our ours ourselves
out over own same shan't she she'd she'll she's should shouldn't so some such than that that's the their
theirs them themselves then there there's these they they'd they'll they're they've this those through
to too under until up very was wasn't we we'd we'll we're we've were weren't what what's when when's
where where's which while who who's whom why why's with won't would wouldn't you you'd you'll you're
you've your yours yourself yourselves
just gonna gotta wanna get got go going yeah yes ok okay oh uh um uhh umm hmm huh ah ahh aah ha hey
well like now can come know see right really one also us im dont youre thats ill ive cant
""".split())

STOPWORDS |= {"let", "will", "mr", "mrs", "ms"}
# Everyday filler that topped every character's raw word counts
STOPWORDS |= {"good", "look", "think", "wait", "back", "want", "take", "say", "never",
              "make", "time", "thing", "way", "need", "two", "tell", "something", "little"}
# Singing and sound effects, which aren't vocabulary (Sandy's "yee haw" stays in)
STOPWORDS |= {"la", "da", "doo", "dee", "dum", "na", "rawr", "shh", "woo", "whoo", "wee",
              "ow", "ouch", "aw", "aww", "ooh", "ugh", "boo", "ay", "haha", "hahaha", "heh", "hee"}
# Character names are already counted in mentions.csv; leaving them out of
# words.csv lets each character's actual vocabulary show (e.g. Mr. Krabs -> "money").
NAME_WORDS = {w.lower() for aliases in NICKNAMES.values() for a in aliases for w in re.findall(r"[A-Za-z]+", a)}

WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)*")

# --------------------------------------------------------------------------
# Distinctive words
# --------------------------------------------------------------------------
# A word is "distinctive" for a character when they say it much more often than
# everyone else does. For each character and word:
#   character_rate = times the character said it / all words the character said
#   others_rate    = times everyone else said it / all words everyone else said
#   lift           = character_rate / others_rate
#   score          = lift x ln(count)
# The ln(count) part favours words a character says often, not one-off oddities.
# others_rate adds 1 to the count so a word nobody else says doesn't divide by zero.
# Words must also come up in several episodes, so one song ("eedle leedle") or
# one running gag ("snellie") can't fill a character's list.
MIN_WORD_COUNT = 5          # a character must say the word at least this often
MIN_EPISODES = {"season": 2, "all": 3}   # ...in at least this many different episodes
MIN_SPEAKER_WORDS = 300     # skip speakers with too little dialogue to judge
TOP_N = 10                  # words kept per character per season


def words_in(line: str) -> list[str]:
    out = []
    for w in WORD_RE.findall(line.lower()):
        if w.endswith("'s"):
            w = w[:-2]
        if len(w) < 2 or w in STOPWORDS or w in NAME_WORDS:
            continue
        out.append(w)
    return out


def distinctive_words(by_speaker: dict[str, Counter], episodes: dict[tuple, set], scope: str) -> list[dict]:
    """Score every (speaker, word) pair within one season (or all seasons)."""
    word_totals = Counter()
    for counts in by_speaker.values():
        word_totals.update(counts)
    grand_total = sum(word_totals.values())
    min_eps = MIN_EPISODES["all" if scope == "All" else "season"]

    rows = []
    for speaker, counts in by_speaker.items():
        speaker_total = sum(counts.values())
        others_total = grand_total - speaker_total
        if speaker_total < MIN_SPEAKER_WORDS or others_total == 0:
            continue
        scored = []
        for word, n in counts.items():
            if n < MIN_WORD_COUNT or len(episodes[(speaker, word)]) < min_eps:
                continue
            character_rate = n / speaker_total
            others_rate = (word_totals[word] - n + 1) / others_total
            lift = character_rate / others_rate
            scored.append((lift * math.log(n), word, n, character_rate, others_rate, lift))
        scored.sort(reverse=True)
        for rank, (score, word, n, c_rate, o_rate, lift) in enumerate(scored[:TOP_N], start=1):
            rows.append({
                "season": scope,
                "speaker": speaker,
                "speaker_type": speaker_type(speaker),
                "rank": rank,
                "word": word,
                "count": n,
                "per_1000_words": round(1000 * c_rate, 2),
                "others_per_1000_words": round(1000 * o_rate, 2),
                "times_more_often": round(lift, 1),
                "score": round(score, 2),
            })
    return rows


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def normalize_episode(title: str) -> str:
    return re.sub(r"\s+", " ", title.replace("_", " ").replace("’", "'")).strip()


def load_episode_order() -> dict[str, tuple[int, int]]:
    """episode title -> (overall air order, number within its season)"""
    order, per_season = {}, Counter()
    with open(EPISODES_CSV, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), start=1):
            season = int(row["Season"])
            per_season[season] += 1
            order[normalize_episode(row["Episode"])] = (i, per_season[season])
    return order


def write_csv(name: str, fieldnames: list[str], rows: list[dict]) -> None:
    path = os.path.join(OUT_DIR, name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"  {path}: {len(rows):,} rows")


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    episode_order = load_episode_order()

    with open(CLEANED_CSV, newline="", encoding="utf-8") as f:
        dialogue = list(csv.DictReader(f))

    lines_out = []
    word_counts = Counter()
    mention_counts = Counter()
    words_by_season = defaultdict(lambda: defaultdict(Counter))   # season -> speaker -> words
    word_episodes = defaultdict(lambda: defaultdict(set))         # season -> (speaker, word) -> episodes
    missing_order = set()

    for r in dialogue:
        season, episode, speaker = int(r["season"]), r["episode"], r["speaker"]
        if episode not in episode_order:
            missing_order.add(episode)
        ep_num, ep_in_season = episode_order.get(episode, (0, 0))
        stype = speaker_type(speaker)
        key = (season, ep_num, ep_in_season, episode, speaker, stype)

        lines_out.append({
            "season": season,
            "episode_number": ep_num,
            "episode_in_season": ep_in_season,
            "episode": episode,
            "speaker": speaker,
            "speaker_type": stype,
            "line_index": r["line_index"],
            "word_count": len(r["line"].split()),
        })

        for w in words_in(r["line"]):
            word_counts[key + (w,)] += 1
            words_by_season[season][speaker][w] += 1
            word_episodes[season][(speaker, w)].add(episode)

        for m in MENTION_RE.finditer(r["line"]):
            mentioned = _alias_to_char[m.group(1)]
            if mentioned != speaker:  # skip characters naming themselves
                mention_counts[key + (mentioned,)] += 1

    # distinctive words: each season on its own, then all seasons together
    distinctive = []
    all_seasons = defaultdict(Counter)
    all_episodes = defaultdict(set)
    for season in sorted(words_by_season):
        distinctive += distinctive_words(words_by_season[season], word_episodes[season], str(season))
        for speaker, counts in words_by_season[season].items():
            all_seasons[speaker].update(counts)
        for pair, eps in word_episodes[season].items():
            all_episodes[pair] |= eps
    distinctive += distinctive_words(all_seasons, all_episodes, "All")

    base = ["season", "episode_number", "episode_in_season", "episode", "speaker", "speaker_type"]

    print(f"Writing to '{OUT_DIR}/':")
    write_csv("lines.csv", base + ["line_index", "word_count"], lines_out)
    write_csv("words.csv", base + ["word", "count"],
              [dict(zip(base + ["word", "count"], k + (v,))) for k, v in sorted(word_counts.items())])
    write_csv("mentions.csv", base + ["mentioned_character", "mention_count"],
              [dict(zip(base + ["mentioned_character", "mention_count"], k + (v,)))
               for k, v in sorted(mention_counts.items())])
    write_csv("distinctive_words.csv",
              ["season", "speaker", "speaker_type", "rank", "word", "count", "per_1000_words",
               "others_per_1000_words", "times_more_often", "score"],
              distinctive)

    if missing_order:
        print(f"  Warning: no air order found for {sorted(missing_order)} (episode_number = 0)")


if __name__ == "__main__":
    main()