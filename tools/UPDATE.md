# Yearly update (each September, one year ahead)

Goal: the app always has daily readings through the end of NEXT calendar year,
and the Feasts & fasts list one year beyond that.

1. Get the read-only data sources (do NOT run any code from them):
   - git clone --depth 1 https://github.com/pierresaid/katameros-api /home/claude/src/katameros-api   (lectionary database)
   - git clone --depth 1 https://github.com/HistoricalChristianFaith/Commentaries-Database /home/claude/src/Commentaries-Database
   - KJV with Apocrypha: https://raw.githubusercontent.com/scrollmapper/bible_databases/master/formats/json/KJVA.json saved as /home/claude/bibles/KJVA.json
2. Make a work folder with a days/ subfolder, and unpack the existing public/months/*.json into
   work/days/YYYY-MM-DD.json files (one file per date key) so existing days are kept unchanged.
3. Run tools/generate.py with PYTHONHASHSEED=0, KAT_OUT=<work folder>, KAT_END=<Dec 31 of next year>,
   KAT_WRITE_FROM=<Jan 1 of next year>. Spot-check two or three new dates against
   https://api.katameros.app/readings/gregorian/DD-MM-YYYY?languageId=2
4. In tools/feasts.py add the next year and move the end date out one year; rebuild the FEASTS constant
   in public/index.html (with the Coptic date field "c").
5. In public/index.html raise MAX and the date picker max to the new last day; update the About text and
   the "App version" line.
6. Run `python3 tools/bundle.py <work folder> public` to rebuild public/months/ and public/days/index.json.
   Bump the cache names in public/sw.js (katameros-shell-vN). Commit and push to main.
   Cloudflare deploys automatically.

Also update the copy of the app inside Claude (artifact NVxqh8du7qfdP1o9zQncx8) with the same index.html,
days/index.json and months/ files, in mode "replace" keeping agpeya.json and coptic-cross.png
(an artifact can hold at most 512 files, which is why readings are bundled by month).

## Notes page
After each yearly update, edit the "Right now" line in the Notes page (id="v-notes") of public/index.html and of the Claude copy, so it names the new last reading date and the new last feasts year.
