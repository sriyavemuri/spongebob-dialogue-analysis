<h1><img src="images/headings/spongebob-dialogue-analysis.svg" alt="SpongeBob Dialogue Analysis" height="60"></h1>
 
A two-part data project on the first three seasons of *SpongeBob SquarePants* (115 episodes). Part 1 is a Python pipeline that scrapes the episode transcripts from Spongepedia, cleans them into one row per line of dialogue, and turns that into summary tables. Part 2 is a Tableau Public dashboard, built from those tables, that answers four questions.
 
1. Who mentions whom the most, and which character gets mentioned most overall?
2. Which characters appear in the most episodes each season?
3. Who dominates the dialogue?
4. How talkative is each character, and who talks in short bursts versus long speeches?
 
**[View the interactive dashboard on Tableau Public](https://public.tableau.com/views/SpongeBobDialogueAnalysis/SpongeBobDialogueAnalysis)**
 
[![SpongeBob Dialogue Analysis dashboard](https://public.tableau.com/static/images/Sp/SpongeBobDialogueAnalysis/SpongeBobDialogueAnalysis/1.png)](https://public.tableau.com/views/SpongeBobDialogueAnalysis/SpongeBobDialogueAnalysis)
 
<h2><img src="images/headings/repository-files.svg" alt="Repository Files" height="40"></h2>
 
| File | What it is | In repo? |
|---|---|---|
| `list_of_episodes.csv` | Every episode title and season, in air order | Yes |
| `generated_season_to_episode.py` | Groups the episode list by season | Yes |
| `script_to_csv.py` | The scraper | Yes |
| `csv_cleaner.py` | The cleaner | Yes |
| `prep_for_tableau.py` | Builds the summary tables | Yes |
| `run_pipeline.sh` | Runs the four scripts in order | Yes |
| `tableau data/` | Three summary tables (counts only) | Yes |
| `unclean_spongebob_dialogue.csv` | Raw scraped dialogue | No, see [Data and Copyright](#data-and-copyright) |
| `cleaned_spongebob_dialogue.csv` | Cleaned dialogue | No, see [Data and Copyright](#data-and-copyright) |
 
<h2><img src="images/headings/part-1-python-pipeline.svg" alt="Part 1: Python Pipeline" height="40"></h2>
 
![Pipeline from the episode list through scraping, cleaning and summary tables to the Tableau dashboard](images/pipeline.svg)
 
<h3><img src="images/headings/how-it-works.svg" alt="How it works" height="28"></h3>
 
1. **Episode list.** `generated_season_to_episode.py` reads `list_of_episodes.csv`, which I compiled by hand, and groups the titles by season.
2. **Scraping.** `script_to_csv.py` downloads each episode's transcript from the Spongepedia API, keeps the dialogue, removes wiki markup and stage directions, and splits the text into one row per speaker turn. It waits a second between requests and retries failed ones.
3. **Cleaning.** `csv_cleaner.py` drops junk rows, repairs lines that were split in the wrong place, and merges spelling variants of names (`Mr Krabs` and `Eugene H. Krabs` both become `Mr. Krabs`). For *Shanghaied*, whose page holds several versions of the episode, it keeps only the original broadcast. The result is 12,000 lines of dialogue from 388 speakers.
4. **Summary tables.** `prep_for_tableau.py` adds episode order and a speaker type (Main, Recurring, Framing, Group or Minor) to every line, then writes three summary tables with no dialogue text in them.
 
<h3><img src="images/headings/run-it-yourself.svg" alt="Run it yourself" height="28"></h3>
 
Requires Python 3.10 or newer and the `requests` package.
 
```bash
pip3 install requests         # first time only
chmod +x run_pipeline.sh      # first time only
./run_pipeline.sh             # scrapes, cleans and builds the summary tables (a few minutes)
```
 
To rebuild a later step without scraping again, run `python3 csv_cleaner.py` or `python3 prep_for_tableau.py` on its own.
 
<h2><img src="images/headings/part-2-tableau-dashboard.svg" alt="Part 2: Tableau Dashboard" height="40"></h2>
 
Each chart answers one of the four questions. A season dropdown filters all of them, and the charts show main and recurring characters who speak in at least 5 episodes.
 
1. **Who mentions whom** (heatmap). Speakers run down the side and the characters they name run across the top. The darkest square in each row is that speaker's most-mentioned character, and the totals row shows who gets mentioned most overall.
2. **Speaking appearances** (ranked bar chart). The number of episodes in which each character has at least one line.
3. **Share of the dialogue** (bar chart). Each character's words as a percentage of all words spoken.
4. **How each character talks** (scatter plot). One dot per character, placed by words per episode and words per line.
 
<h3><img src="images/headings/summary-tables.svg" alt="Summary tables" height="28"></h3>
 
| File | One row per | Used for |
|---|---|---|
| `lines.csv` | line of dialogue, with its word count | Charts 2, 3 and 4 |
| `mentions.csv` | speaker × mentioned character × episode | Chart 1 |
| `distinctive_words.csv` | top 10 words per character, per season and overall | The bonus table below |
 
`lines.csv` and `mentions.csv` are related in Tableau on season, episode and speaker. Mentions include nicknames, so "Squid" counts as Squidward.
 
<h3><img src="images/headings/bonus-distinctive-words.svg" alt="Bonus: distinctive words" height="28"></h3>
 
Counting each character's most common words doesn't say much, because everyone says "ready," "sure" and "sorry." So each word is scored on how much more often a character says it than the rest of the cast does, with extra weight for words they say often. A word has to come up at least 5 times across at least 3 episodes, so one song or running gag can't fill a list.
 
| Character | Most distinctive words |
|---|---|
| Squidward | moron, bother, disgusting, talent |
| Mr. Krabs | lad, money, boys, dollar |
| Sandy | critter, y'all, yee, haw |
| Plankton | command, bucket, formula, chum |
| Mrs. Puff | student, class, boating, school |
 
<a name="data-and-copyright"></a>
<h2><img src="images/headings/data-and-copyright.svg" alt="Data and Copyright" height="40"></h2>
 
The dialogue belongs to Nickelodeon/Paramount, and the transcripts were written by [Spongepedia](http://en.spongepedia.org/)'s contributors. This repo shares the code and summary counts, not the dialogue. The two dialogue files are listed in `.gitignore`, and the dashboard is built only from counts, so no script text is published anywhere. Anyone can rebuild the full dataset by running the pipeline.
 
<h2><img src="images/headings/known-limitations.svg" alt="Known Limitations" height="40"></h2>
 
- The transcripts are fan-written, so some lines are paraphrased or have typos.
- "Appearances" only counts episodes where a character speaks. A character who is on screen but silent isn't counted.
- Mentions only count names on the nickname list, so Mr. Krabs calling SpongeBob "boy" isn't counted.
 
---
 
Python (standard library and `requests`) · Bash · Tableau Public
 
Headings use the [Some Time Later](https://github.com/ctrlcctrlv/some-time-later) font, and the sub-headings and pipeline chart use [Patrick Hand](https://fonts.google.com/specimen/Patrick+Hand). Both are under the SIL Open Font License.
 
