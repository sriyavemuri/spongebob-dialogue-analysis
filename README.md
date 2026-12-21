# SpongeBob Dialogue Analysis

A data project built on the transcripts of the first three seasons of *SpongeBob SquarePants* (115 episodes). A Python pipeline scrapes the fan-written transcripts from Spongepedia, cleans them into one row per line of dialogue, and turns that into summary tables for a Tableau Public dashboard.

**Dashboard:** coming soon on Tableau Public

## Questions the dashboard answers

Every chart can be filtered by season.

- Which characters get mentioned the most?
- Which characters appear in the most episodes?
- How many words does each character say per episode they're in?
- Which words are most distinctive to each character?
- Who talks about whom? (e.g. which character SpongeBob mentions most)

## Pipeline

Blue boxes are scripts, sand-colored boxes are data files, and yellow is the finished dashboard. Files with a dashed red border hold actual dialogue. Those stay on my computer and are **not in this repo** (see [Data and copyright](#data-and-copyright)). Everything else is here.

```mermaid
flowchart TD
    EP["list_of_episodes.csv<br/>115 episode titles in air order"]
    S1["generated_season_to_episode.py<br/>groups episodes by season"]
    S2["script_to_csv.py<br/>downloads each transcript from Spongepedia"]
    RAW["unclean_spongebob_dialogue.csv<br/>raw scrape, about 12,000 rows"]
    S3["csv_cleaner.py<br/>cleans lines, fixes speaker names"]
    CLEAN["cleaned_spongebob_dialogue.csv<br/>one row per line of dialogue"]
    S4["prep_for_tableau.py<br/>counts words, mentions and distinctive words"]
    subgraph TD_FOLDER["tableau data/ (counts only, no dialogue)"]
        L["lines.csv"]
        W["words.csv"]
        M["mentions.csv"]
        DW["distinctive_words.csv"]
    end
    DASH["Tableau Public dashboard"]

    EP --> S1 --> S2 --> RAW --> S3 --> CLEAN --> S4
    S4 --> L & W & M & DW
    L & W & M & DW --> DASH

    classDef script fill:#D6EEF8,stroke:#1B6A8F,color:#0B3B52
    classDef data fill:#FBF1DC,stroke:#C9A86A,color:#4A3A1C
    classDef excluded fill:#FFF4F2,stroke:#D9534F,stroke-width:2px,stroke-dasharray:6 4,color:#7A1F1A
    classDef output fill:#FFF16B,stroke:#C9A400,stroke-width:2px,color:#3D3300
    class S1,S2,S3,S4 script
    class EP,L,W,M,DW data
    class RAW,CLEAN excluded
    class DASH output
    style TD_FOLDER fill:#EEF7FB,stroke:#8CC3DA,color:#0B3B52
```

`run_pipeline.sh` runs all four scripts in order.

## What's in this repo

| File | What it is | In repo? |
|---|---|---|
| `list_of_episodes.csv` | Every episode title and season, in air order | Yes |
| `generated_season_to_episode.py` | Groups the episode list by season for the scraper | Yes |
| `script_to_csv.py` | The scraper | Yes |
| `csv_cleaner.py` | The cleaner | Yes |
| `prep_for_tableau.py` | Builds the Tableau files | Yes |
| `run_pipeline.sh` | Runs the four scripts in order | Yes |
| `tableau data/` | Four summary tables with counts only | Yes |
| `unclean_spongebob_dialogue.csv` | Raw scraped dialogue | **No** (copyright) |
| `cleaned_spongebob_dialogue.csv` | Cleaned dialogue | **No** (copyright) |

## How each step works

**1. Episode list.** `generated_season_to_episode.py` reads `list_of_episodes.csv` into a dictionary of seasons and episode titles. Titles keep the wiki's page-name format (underscores, curly apostrophes) so the scraper can find each page.

**2. Scraping.** `script_to_csv.py` requests each `Episode_Transcript:_<title>` page from the Spongepedia API and keeps only the Dialogue section. It removes wiki markup and stage directions, then splits the text into speaker turns.
- A `Name:` at the start of a line only counts as a new speaker if it looks like a name, so text like `8:30 sharp` stays attached to the previous speaker.
- Lines spoken together (`SpongeBob and Patrick:`) become one row per speaker with the same `line_index`.
- It waits 1 second between requests, retries failed requests up to 3 times, and follows wiki redirects.

**3. Cleaning.** `csv_cleaner.py` runs in three passes.
- **Episode trims.** *Shanghaied* has several versions on one page. The cleaner keeps the original broadcast with SpongeBob's ending.
- **Line cleanup.** Drops junk rows (wiki tables, song rows), merges fragments that were wrongly split at a colon, splits lines with a second speaker buried inside, and strips leftover markup, dashes and colons.
- **Speaker names.** Merges spelling variants, so `Mr Krabs`, `Eugene H. Krabs` and `Krabs` all become `Mr. Krabs`.

The result is 12,000 lines of dialogue from 388 speakers across all 115 episodes.

**4. Tableau prep.** `prep_for_tableau.py` adds episode order and a speaker type (Main, Recurring, Framing, Group or Minor) to every row, then writes four summary tables. None of them contain dialogue text.

## Tableau data

| File | One row per | Key columns |
|---|---|---|
| `lines.csv` | line of dialogue | `season`, `episode`, `episode_number`, `speaker`, `speaker_type`, `word_count` |
| `words.csv` | word × speaker × episode | `word`, `count` |
| `mentions.csv` | mentioned character × speaker × episode | `mentioned_character`, `mention_count` |
| `distinctive_words.csv` | top 10 words per speaker, per season and overall | `rank`, `word`, `times_more_often`, `score` |

- `episode_number` is the overall air order (1 to 115), and `episode_in_season` restarts at 1 each season.
- `speaker_type` lets charts focus on the main and recurring cast instead of one-off characters like "Fish #3."
- `words.csv` leaves out common filler words, sound effects and character names, so each character's own vocabulary shows through.
- `mentions.csv` counts nicknames too ("Squid" counts as Squidward, "Krabs" as Mr. Krabs). Matching is case-sensitive so the beach word "sandy" isn't counted as Sandy. Characters naming themselves aren't counted.
- `lines.csv`, `words.csv` and `mentions.csv` relate in Tableau on `season`, `episode` and `speaker`. `distinctive_words.csv` is already summarized, so it's loaded as its own data source.

### How "distinctive words" works

Raw word counts make every character sound alike, because everyone says "ready," "sure" and "sorry." Instead, each word is scored by how much more often a character says it than the rest of the cast does.

- `times_more_often` is the character's rate per 1,000 words divided by everyone else's rate.
- `score` multiplies that by the log of the word count, so a word said 40 times outranks one said 5 times.
- A word only qualifies if the character says it at least 5 times, across at least 2 episodes in a season (3 overall). This keeps one song or running gag from filling a character's list.

Some results across all three seasons:

| Character | Most distinctive words |
|---|---|
| Squidward | moron, bother, disgusting, talent |
| Mr. Krabs | lad, money, boys, dollar |
| Sandy | critter, y'all, yee, haw |
| Plankton | command, bucket, formula, chum |
| Mrs. Puff | student, class, boating, school |

## Run it yourself

Requires Python 3.10 or newer and the `requests` package.

```bash
pip3 install requests         # first time only
chmod +x run_pipeline.sh      # first time only
./run_pipeline.sh             # scrapes, cleans and builds the Tableau files (a few minutes)
```

To redo a later step without scraping again:

```bash
python3 csv_cleaner.py        # re-clean the existing scrape
python3 prep_for_tableau.py   # rebuild the Tableau files
```

## Data and copyright

The dialogue belongs to Nickelodeon/Paramount, and the transcripts were written by Spongepedia's contributors. This repo shares the code and summary counts, not the dialogue itself. Anyone can rebuild the full dataset by running the pipeline.

The two dialogue files are listed in `.gitignore` so they're never uploaded. The Tableau files contain only counts, so the published dashboard doesn't host any script text either.

Data source: [Spongepedia](http://en.spongepedia.org/) episode transcripts.

## Known limitations

- Spongepedia transcripts are fan-written, so some lines are paraphrased or have typos.
- Group speakers (`All`, `Both`, `Crowd`) are kept as their own speaker. Use `speaker_type` to filter them out.
- Mentions only count the names in the nickname list. Generic forms of address, like Mr. Krabs calling SpongeBob "boy," aren't counted.

## Tools

Python (standard library and `requests`) · Bash · Tableau Public
