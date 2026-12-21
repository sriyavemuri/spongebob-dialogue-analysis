import csv

# opening csv module to write to dictionary
with open("list_of_episodes.csv", "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    season_to_episodes = {}
    for row in reader:
        season = int(row["Season"])
        episode = row["Episode"]
        if season not in season_to_episodes:
            season_to_episodes[season] = []
        season_to_episodes[season].append(episode)
    print("season_to_episodes created successfully\n")