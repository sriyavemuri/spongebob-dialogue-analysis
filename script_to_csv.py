import re
import csv
import time
import requests
from generated_season_to_episode import season_to_episodes
from csv_cleaner import clean_speaker, looks_like_name


API_BASE = "http://en.spongepedia.org/api.php"
HEADERS = {"User-Agent": "spongebob-dialogue-research/1.0 (personal data project)"}
REQUEST_DELAY_SEC = 1.0   # be polite to the wiki
MAX_RETRIES = 3


# ---------- 1) Fetch wikitext from Spongepedia ----------
def fetch_dialogue_wikitext(episode_title: str) -> str:
    """
    episode_title: the part after 'Episode_Transcript:_' on the wiki page, e.g. 'Hooky'.
    `redirects=1` makes the API follow #REDIRECT pages (e.g. 'Ugh!' -> 'Ugh'),
    which previously came back as a single junk row.
    """
    params = {
        "action": "parse",
        "page": f"Episode_Transcript:_{episode_title}",
        "prop": "wikitext",
        "format": "json",
        "redirects": 1,
    }
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = requests.get(API_BASE, params=params, headers=HEADERS, timeout=30)
            r.raise_for_status()
            data = r.json()
            if "error" in data:
                raise RuntimeError(data["error"].get("info", data["error"]))
            return data["parse"]["wikitext"]["*"]
        except (requests.RequestException, ValueError, KeyError, RuntimeError) as e:
            last_err = e
            time.sleep(2 * attempt)
    raise RuntimeError(f"Failed to fetch {episode_title!r}: {last_err}")


def extract_dialogue_section(wt: str) -> str:
    m = re.search(r"^==\s*Dialogue\s*==\s*$", wt, flags=re.IGNORECASE | re.MULTILINE)
    if m:
        wt = wt[m.end():]
        n = re.search(r"^==[^=].*[^=]==\s*$", wt, flags=re.MULTILINE)  # next top-level heading
        if n:
            wt = wt[:n.start()]
    return wt.strip()


# ---------- 2) Remove non-dialogue wiki content ----------
def strip_wiki_noise(text: str) -> str:
    text = re.sub(r"\[\[Category:[^\]]+\]\]", "", text)
    text = re.sub(r"\[\{Category:[^\]]+\]\]", "", text)          # typo'd category seen in data
    text = re.sub(r"\[\[[a-z\-]+:[^\]]+\]\]", "", text)          # interwiki [[de:...]]
    text = re.sub(r"\{\{[^}]*\}\}", "", text)                    # templates
    text = re.sub(r"^\{\|.*?^\|\}", "", text, flags=re.DOTALL | re.MULTILINE)  # wiki tables (must start/end a line)
    text = re.sub(r"<[^<>\n]*>", "", text)                       # HTML tags (single line only)
    return text


def strip_non_dialogue_lines(text: str) -> str:
    """Drop headings, bullet lists and 'Episode Article' lines (pages with no ==Dialogue==)."""
    keep = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(("=", "*", "#", "|")) or s.lower().startswith("episode article"):
            continue
        keep.append(line)
    return "\n".join(keep)


def strip_stage_directions(text: str) -> str:
    """
    Remove (stage directions) from the WHOLE transcript before finding speaker
    turns. Doing this per-chunk (as before) let text like '(SpongeBob: Outside the
    B.B.P.D.)' be mistaken for a speaker turn. Loop handles nested parens.

    Matches never cross a line break. The wiki has typos like
    "(notices Mermaid Man's belt and gasps]" with no closing ')'; a pattern that
    spans lines would delete everything up to the next ')' further down the page
    (this wiped ~100 lines of Mermaid Man and Barnacle Boy IV). A '(' closed by a
    ']' on the same line is treated as a stage direction too. Anything still
    unbalanced is handled per-line by the cleaner.
    """
    prev = None
    while prev != text:
        prev, text = text, re.sub(r"\([^()\n]*[)\]]", "", text)
    return text


# ---------- 3) Parse into (speaker, text) records ----------
# '''SpongeBob:''' text   |   '''SpongeBob''': text   |   SpongeBob: text
TURN_START_RE = re.compile(
    r"^\s*(?:'''(?P<speaker1>[^:\n']{1,80}?)\s*:\s*'''|'''(?P<speaker3>[^:\n']{1,80}?)'''\s*:"
    r"|(?P<speaker2>[^:\n]{1,80}?)\s*:(?!\d))\s*",
    flags=re.MULTILINE,
)


def split_multi_speakers(speaker_raw: str) -> list[str]:
    """'SpongeBob and Patrick' / 'SpongeBob, Patrick & Sandy' -> separate speakers."""
    s = speaker_raw.strip().replace("&amp;", "&")
    parts = re.split(r"\s+and\s+|\s+&\s+|\s+\+\s+|,\s*", s)
    return [p.strip() for p in (re.sub(r"''+", "", p) for p in parts) if p.strip()]


def is_real_turn(speaker_raw: str) -> bool:
    """A turn start is only real if every speaker in it looks like a name."""
    parts = split_multi_speakers(speaker_raw)
    return bool(parts) and all(looks_like_name(clean_speaker(p)) for p in parts)


def parse_dialogue(wikitext: str, season: int, episode: str) -> list[dict]:
    wt = strip_wiki_noise(wikitext)
    wt = extract_dialogue_section(wt)
    wt = strip_non_dialogue_lines(wt)
    wt = strip_stage_directions(wt)

    # Only keep matches whose 'speaker' is a plausible name. A line like
    # "8:30 sharp" or "Krabs! It's a game:" is NOT a new turn, so its text
    # stays attached to the previous speaker instead of being lost.
    starts = []
    for m in TURN_START_RE.finditer(wt):
        sp = (m.group("speaker1") or m.group("speaker3") or m.group("speaker2") or "").strip()
        if is_real_turn(sp):
            starts.append((m, sp))

    rows = []
    line_index = 0
    for i, (m, speaker_raw) in enumerate(starts):
        next_start = starts[i + 1][0].start() if i + 1 < len(starts) else len(wt)
        chunk = re.sub(r"\s+", " ", wt[m.end():next_start]).strip()
        if not chunk:
            continue

        line_index += 1
        for sp in split_multi_speakers(speaker_raw):
            if sp.lower() in {"song", "music"}:
                continue
            rows.append({
                "season": season,
                "episode": episode,
                "speaker": sp,
                "line": chunk,
                "line_index": line_index,
            })
    return rows


# ---------- 4) Write CSV ----------
def write_csv(rows: list[dict], out_path: str) -> None:
    fieldnames = ["season", "episode", "speaker", "line", "line_index"]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


# ---------- 5) Main driver ----------
def run(season_to_episodes: dict[int, list[str]], out_csv: str) -> None:
    all_rows, failed = [], []
    for season, episodes in season_to_episodes.items():
        for ep_title in episodes:
            try:
                wt = fetch_dialogue_wikitext(ep_title)
            except RuntimeError as e:
                print(f"  !! {e}")
                failed.append(ep_title)
                continue
            rows = parse_dialogue(wt, season=season, episode=ep_title)
            all_rows.extend(rows)
            flag = "  <-- suspiciously few rows, check the page" if len(rows) < 30 else ""
            print(f"Season {season} - {ep_title}: {len(rows)} rows{flag}")
            time.sleep(REQUEST_DELAY_SEC)

    write_csv(all_rows, out_csv)
    print(f"\nWrote {len(all_rows)} total rows to {out_csv}")
    if failed:
        print(f"Failed episodes ({len(failed)}): {failed}")


if __name__ == "__main__":
    # DEBUG: run a single episode
    # run({3: ["Ugh!"]}, out_csv="debug.csv")
    run(season_to_episodes, out_csv="unclean_spongebob_dialogue.csv")
