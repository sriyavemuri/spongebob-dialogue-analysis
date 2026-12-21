#!/usr/bin/env bash
# Runs the SpongeBob dataset pipeline:
#   1. generated_season_to_episode.py  (reads list_of_episodes.csv)
#   2. script_to_csv.py                (scrapes -> unclean_spongebob_dialogue.csv)
#   3. csv_cleaner.py                  (cleans  -> cleaned_spongebob_dialogue.csv)
#
# Usage: ./run_pipeline.sh

set -euo pipefail

# Run from the folder this script lives in, so relative CSV paths work.
cd "$(dirname "$0")"

if ! python3 -c "import requests" >/dev/null 2>&1; then
  echo "The scraper needs the 'requests' package. Install it once with:"
  echo "  pip3 install requests"
  exit 1
fi

echo "== Step 1/4: Building episode list ..."
python3 generated_season_to_episode.py

echo "== Step 2/4: Scraping transcripts (about 2-3 minutes) ..."
python3 script_to_csv.py

echo
echo "== Step 3/4: Cleaning ..."
python3 csv_cleaner.py

echo
echo "== Step 4/4: Building Tableau files ..."
python3 prep_for_tableau.py

echo
echo "Done. Final dataset: cleaned_spongebob_dialogue.csv"
