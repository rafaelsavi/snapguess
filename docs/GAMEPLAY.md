# How to Play SnapGuess

SnapGuess turns photos from your Immich library into a guessing game. See how well you remember where a photo was taken, when it was captured, or both.

The game supports two distinct play modes:

1. **🕹️ Local Game (Pass & Play)**: Gather around a single computer, tablet, or living room TV and take turns passing the device between rounds.
2. **⚔️ Challenges**: Generate a challenge link or QR code so friends and family can play from their own phones or computers at their own pace.

---

## Setting Up a Game

Choose your game settings, then select **🎮 Prepare Game** to start a **Local Game** or create a **Challenge**.

### 1. Game Mode

- **🎯 Pinpoint**: Guess the location and/or the month and year for one photo each round.
- **🔀 Unshuffle**: 3 photos per round. Players match photos to lettered map pins (**A**, **B**, **C**) and/or arrange the photos in chronological sequence along a timeline.

### 2. What to Guess

- **Location only**: Guess where the photo was taken on the world map.
- **Date only**: Guess the month and year the photo was captured.
- **Location & Date**: Score points for both geographical proximity and temporal accuracy.

### 3. Game Settings

- **Rounds**: Choose **5**, **10**, or **20** rounds per game.
- **Time per Round**: Set a turn timer: **30s**, **1 min**, **2 min**, **5 min**, or **Unlimited**.
  - A countdown shows how much time remains. When time runs out, inputs lock in: any map pins, dates, or timeline orders you already set earn partial credit, while untouched goals score `0` points.
- **Remembered Settings**: Your game mode, guesses, round count, and timer are remembered for next time.

### 4. Photo Filters (Optional)

Use **Photo Filters** to choose which photos can appear in the game:

- **Libraries**: Select one or more Immich media libraries, or select all.
- **Albums**: Search and select specific albums (e.g. *"Summer Vacation 2024"*).
- **Date Range**: Choose a range of years and months.
- **Countries & Cities**: Choose places; selecting a country narrows the city choices.
- **People / Faces**: Choose who should appear. **Any** includes photos with at least one selected person; **All** requires every selected person.
- **Shared & Partner Media**: Toggles to include or exclude shared albums and partner photos.

### 5. Photo Count

As you change your settings, the photo count updates to show whether there are enough photos for the game. If there are too few, adjust your filters or choose fewer rounds.

---

## Play Style 1: 🕹️ Local Game (Pass & Play)

Designed for parties, family gatherings, or solo play on a single screen.

### 1. Setup & Player Roster

- In the **Local Game** tab, add each player's name and press **Enter** or **,**.
- Each player gets a color and map marker so guesses are easy to tell apart.
- Click **Start Game** to launch the game.

### 2. Pass the Device

- Before each turn, a screen hides the photo and shows whose turn it is.
- Pass the device to that player. They can select **I'm Ready** to see the photo and begin their turn.

### 3. Making Your Guess

- **Inspect Photo**: Select the photo or expand button (`⛶`) to view it larger.
- **Pinpoint Location**: Select a place on the map to set or move your guess. Use **Focus region** to return to the photo area's map view.
- **Pinpoint Date**: Pick the month and year using the date selectors.
- **Unshuffle Matching**: Match each photo to a map pin (**A**, **B**, or **C**).
- **Unshuffle Timeline**: Put the photos in chronological order using the ▲ and ▼ buttons.
- **Round Timer**: When playing with a countdown timer, any map pins, dates, or timeline orders you set before `0s` are locked in for partial credit when time runs out, while untouched goals score `0` points.
- Click **Submit Guess** when finished (or **Continue** if time expires).

### 4. Round Reveal

- After everyone has guessed, compare the answers with the photo's location and date. The map shows how close each location guess was, and the results show points earned.
- If a photo's location or date looks wrong, select **🚩 Report Issue** and describe the problem.
- Click **Next Round** to continue to the next turn.

### 5. Game Summary & Review Deck

- When all rounds are complete, see the final results:
  - **Winner Podium**: See the top players and their places.
  - **Standings Table**: Full breakdown of total scores, location points, date points, and accuracy percentages.
  - **Performance Awards**: Earned badges for exceptional play (🎯 *Sniper*, ⏳ *Time Traveler*, ⚡ *Speed Demon*).
- Review the game with **🎬 Match Replay**, **🗺️ Journey Map**, and **📸 Photo Memories**. Move through rounds, revisit guesses, and browse the photos.
- Choose **Start New Game** to play again or **Share Game** to send the results.

---

## Play Style 2: ⚔️ Challenges

Challenges let friends play the same game on their own devices, whenever they are ready.

### 1. Generating a Challenge

- In the **Challenge Link** tab, choose how long the challenge stays open and add an optional title.
- Select **Create Challenge Link**, then share the link or QR code with friends.

### 2. Joining a Challenge

- Friends open the link on mobile or desktop without needing an account.
- **New Players**: Enter a name and see the player color and initials before joining. When verified identity locking (`CF_LOCK_PLAYER_NAME=true`) is enabled on the server, authenticated players have their name locked automatically with a **🔒 Verified Identity** badge.
- **Returning Players**: If a player has played on the device before, a two-path layout offers:
  1. *Resume Active Session*: Return to the round where they left off.
  2. *Play as Someone Else*: Form to start a fresh attempt under a different name.

### 3. Gameplay Rounds

- Players make their location and date guesses on their own devices, using the map, date choices, photo viewer, and timer.
- Restart buttons are hidden to prevent accidental session abandonment.

### 4. Seeing Friends' Guesses

- After submitting a guess, players see how close they were and how many points they earned.
- While players review the round, friends' guesses and scores appear as they finish.

### 5. Invite Friends After the Final Round

- After the final round, players can invite friends who have not finished yet. The screen includes sharing options and a live tally:
  > *"You + 2 friends have finished"*
- Select **🏆 See Results** to view the standings and review the game.

### 6. Results & Review

- The results show the standings and podium:
  - **Provisional Standings**: Displayed if only 1 player has completed the game.
  - **Settled Podium**: Shows final places once players have finished.
- **Mode-Specific Review**:
  - *Pinpoint*: Revisit each photo, the players' map guesses, and their date guesses.
  - *Unshuffle*: Follow the places in the **Journey Map** and browse **Photo Memories**.
- Use the available actions to share the invite or results, browse other challenges, or return home.

---

## Challenges

Open **Challenges** to find games you've created or joined:

- Find a challenge by searching its title, host, album, or person. Filter by whether it is active or expired, or by game mode.
- Share a challenge link or QR code, check how players are progressing, or open a finished game's results.

---

## Match Replays

Completed local games and challenges are available to review:

- **Replays Catalog**:
  - Search for a match or player, filter by game mode or match type, and sort by newest, oldest, highest accuracy, or number of players.
  - **My Matches** shows games associated with your player name.
  - Open a match to revisit its results, guesses, and photos.
- See the match settings and final standings, then switch between **🎬 Match Replay**, **🗺️ Journey Map**, and **📸 Photo Memories**.

---

## Player Directory & Profiles

See how players have done across completed games:

- Browse player records, wins, and recent activity in the directory.
- Open a profile to see a player's strengths in location and date guesses, personal records, and past games.

---

## Reporting a Photo Problem

- If a photo's location or date is incorrect, report it from the round reveal. Include a note to help the host find the problem in Immich.

---

## Scoring & Awards

- **Scoring**: Location guesses score more points when they are closer to the true place. Date guesses score more points when the month and year are closer to the photo's capture date. See [SCORING.md](SCORING.md) for details.
- **Performance Awards**: Earned at the end of matches for exceptional play:
  - 🎯 **Sniper**: Most perfect location guesses (<100m).
  - ⏳ **Time Traveler**: Most perfect date guesses (exact month & year).
  - ⚡ **Speed Demon**: Most fast rounds (answered within ≤ 50% of the round timer) with zero timeouts in timed games.
  - Full award criteria are detailed in [AWARDS.md](AWARDS.md).
- **Leaderboard**: Compare results from local games and challenges on the home page.
