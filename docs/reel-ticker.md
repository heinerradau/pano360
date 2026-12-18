# Portrait reel overlay

Run with Python 3.9+, Pillow 9.1+ and FFmpeg. Use an approved snapshot for each
render. The command only reads local files. Keep private data and fonts outside Git.

```sh
set -o pipefail
ffmpeg -v error -i clean.mp4 -vf fps=24,scale=540:960 -pix_fmt rgb24 -f rawvideo - |
python3 reel_ticker.py snapshot.json fonts.json 540 24 |
ffmpeg -v error -f rawvideo -pix_fmt rgb24 -s 540x960 -r 24 -i - -i clean.mp4 -map 0:v -map '1:a?' -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -movflags +faststart preview.mp4
```

Use a 9:16 clean source. Match both dimensions and the frame rate at every stage.
The fonts JSON maps display, narrow, bold and speech to local font paths.
Example snapshot with fictional values:

```json
{
  "city":"EXAMPLE", "day":1, "pot":500, "base":500, "baseline":true,
  "spent":90, "earned":30, "fixed":30, "fixed_days":30,
  "travel_food":60, "travel_days":10, "income":150, "income_days":30,
  "income_label":"NET SALES / DAY", "estimate":true, "speed":185,
  "cities":[["ABC",-60],["XYZ",120]], "subtitles":[[1,3,["Line one","Line two"]]]
}
```

Amounts are EUR. Pot is the adjusted available balance. Set baseline only for
a reference snapshot at index 100. Use actual observation periods, positive
day counts and non-overlapping cost categories. Zero travel spend at home
uses travel_food=0 and travel_days=1. Use income_days=0 to omit missing data.
Runway floors the pot divided by daily gross spend without income. Zero burn
omits the forecast. Speed is in 1080-wide pixels per second. Inspect
Ticker.width / speed for the loop duration. Captions use absolute seconds,
one or two lines, and the same bottom baseline throughout.

## Staged entrance and result card

To leave the cover clean, set cover_end, outro_start and clip_end in seconds
on the final timeline. The header opens after the cover. Day, location,
balance, index, then the two bars appear in sequence. The tape drops from
under the completed header after 1.65 s. It retracts over 1.6 s before the
outro. The header fades in the last 1.15 s. Use a clean, darkened closing
shot with show_result=true, next_city as an integer, and two additional
font paths (story and label). The result text and CTA follow earned minus
spent. The header follows the overall pot relative to base. For a simulated
single-city scenario set single_city_demo=true and baseline=false with
pot = base + earned - spent. Never subtract city costs again from live data.

With detail=true set progress (for example "1/100") and optionally add
breakdown as a list of [label, amount] pairs. Choose a short contiguous
list of city comparisons after the financial figures. Check all amounts
against the approved snapshot. Avoid treating a partial sales channel as
total income. Preview the transition at the intended output resolution.

## Cover bridge and organic placement

Set cover_bridge to true, provide badge and title strings, a two-line hook
array and the label and story fonts. Use footage without a burned-in cover.
The badge expands into the translucent band before cover_end. Header and
tape have identical 178/255 black backing. header_y is the top edge of the
band, excluding the raised day numeral. caption_y is the last baseline.
The defaults are 213 and 1428 in 1080x1920 layout coordinates. The caption
axis is always the screen center. Preview with each platform's own controls.
For looping edits use continuous source footage across the seam and bridge
the audio ambience. Never append a duplicate of the first frame.
