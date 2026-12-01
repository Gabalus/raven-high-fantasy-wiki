# Refresh the Raven wiki

From the wiki repository, run `python tools/build_wiki_data.py <Prism instance minecraft folder> <Minecraft 1.21.1 client JAR>`. Use the live Production baseline and install Pillow in your Python environment. The generator reads JARs and FTB Quests files, recreates the sprite sheet, and writes the two reference snapshots. The vanilla JAR is under `PrismLauncher/libraries/com/mojang/minecraft/1.21.1` in the standard Windows profile.

Review the generated quest and item pages before publishing. The catalog documents static textures, configured weapon-skill assignments from `reference/weapon-skills.csv`, and common shaped or shapeless recipes. The game remains the source for rendered variants, per-stack stats, and recipe overrides. Update the weapon-skill CSV when the pack changes those assignments.

For each verified Production update, add the display version, date, and player-visible changes near the top of `changelog.html`. Distinguish client, server, and Test builds when they are released separately. Link to a public manifest or upstream release file where available. Update the changelog only after publication is verified. For progression changes, also update the written walkthrough if a prerequisite or a route changed.
