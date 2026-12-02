---
name: effects
description: 20 Hebrew video effects for a vertical talking-head reel (9:16), in one command, free and on this computer (HyperFrames). The effects find the face and stay off it, sit inside Instagram's safe zone, and many sit BEHIND the person (cut out of the room). Use when the user types /effects, or asks for an effect on a clip in Hebrew: "תוסיף אפקט", "אפקט על הסרטון", "תשים מאחוריי", or names one of the effects below (ווידג׳טים מזכוכית, לוגו בתלת מימד, רילס במעגל, גרף מאחורייך, רשימת משימות, מילים מאחורייך, תגיבו, כיתוב על הקיר, מונה, יומן מלא, פתקים דביקים, מסך על הקיר, גרף עם כרטיס, תג מחיר, ביקורת, מבצע, לפני ואחרי, צעדים, הזמנה חדשה, פרומפט). Made by Dana Gerichter. Not for editing a whole reel.
---

# effects

One clip in, the same clip with one effect out (mp4, sound kept). Reply to the user in Hebrew, short and plain.

## 1. First time on this computer

Run `bash .claude/skills/effects/scripts/setup.sh` (or `~/.claude/skills/effects/scripts/setup.sh`). It checks ffmpeg, Node.js and Python 3 and installs the free face and cutout tools into the skill folder. If something is missing, tell the user in one line what to install. The first render also downloads HyperFrames through `npx` (free).

## 2. From the user's sentence to one command

```bash
python3 <skill>/scripts/render.py <clip.mp4> <effect> [--at S] [--until E | --dur L] [--on X] [--<option> value ...]
```

* `<effect>`: the English name or the Hebrew name from the table (both work).
* **When:** "משנייה 3 עד 5" = `--at 3 --until 5`. "על המילה X" = `--on X` (finds when X is said, needs whisper.cpp; if it is not installed, ask for the seconds). Nothing said = from the start of the clip to its end. An effect needs at least 1.2 s; 2.5 to 3.5 s reads best.
* **What it says:** the user's words go into the options (`--text`, `--word`, `--values`...). Lists are joined with `|`. Take their wording as is; never invent a number, a price or a quote they did not give: use the effect's example only when they asked for "the example".
* **Files:** a logo, a profile photo, a screenshot or a folder of covers is a path (`--logos`, `--avatar`, `--image`, `--images`).
* Run `render.py --list` to see every option and its default.

The command measures the face, cuts the person out of the room when the effect sits behind them (first time: about a second per second of video, then cached), renders, and checks the result: nothing on the face, everything inside x 60-960, y 250-1545. If the check fails, it says so: move or shorten the text, never ship a failed check. The result is written next to the clip (`<clip>-<effect>.mp4`, never overwriting).

Clip rules: vertical 1080x1920 with one face in it. Other sizes: scale first with ffmpeg.

## 3. The 20 effects

| # | Name | Hebrew | What it does | Options | Where |
|---|---|---|---|---|---|
| 1 | `glass-widgets` | ווידג׳טים מזכוכית | Frosted glass widgets open on both sides of the head: a number that counts up, a small chart, progress, a percent ring, a reminder, a name card, and a label under the chin | `number` ("12\|לקוחות חדשים"), `chart`, `progress` ("הצעת מחיר\|72"), `ring` ("96%\|מרוצים"), `note`, `name`, `pill` | in front |
| 2 | `3d-logo` | לוגו בתלת מימד | Official logos in 3D fly in from deep behind and float on both sides of the head, behind the person | `logos` (files with \|, default Claude and ChatGPT), `colors`, `size` | behind |
| 3 | `orbit` | רילס במעגל | Reel cards circle the head in 3D: behind at the top, in front only low, never over the face | `images` (folder of covers), `text`, `count`, `turns` | behind |
| 4 | `chart-behind` | גרף מאחורייך | The room dims and a big bar chart rises behind the person, the tallest bar in gold, the title above the head | `text`, `word` (coloured), `values` ("81K\|35K\|...") | behind |
| 5 | `checklist` | רשימת משימות | A glass card under the chin: Claude works down a list, each line spins, then gets a green tick | `text` (lines with \|), `title`, `logo`, `ticks` | in front |
| 6 | `words-behind` | מילים מאחורייך | The room dims and two lines of huge words land behind the person, one word coloured | `text` ("בלי *קוד.*\|בלי *מתכנת.*", `*word*` = coloured), `color` | behind |
| 7 | `cta` | תגיבו | The ending: "תגיבו" and the code word huge behind the person, and under the chin an Instagram comment with the word and their reply "שלחתי לך ב-DM" | `word`, `handle`, `avatar` (their photo), `reply`, `commenter` (made-up), `text` | behind + front |
| 8 | `words-wall` | כיתוב על הקיר | Huge letters on the wall behind the person, part of the room: letters with a shadow, paint, or projector light | `text`, `look` (letters / paint / light), `color` | behind |
| 9 | `counter` | מונה | A huge number behind the head, the digits roll like a meter, a small line above it | `to` ("₪12,400"), `text` | behind |
| 10 | `calendar` | יומן מלא | A big month calendar on the wall behind the person, the days fill one by one until it is full | `text`, `month` ("2026-12"), `free` (שבת / שישי ושבת) | behind |
| 11 | `sticky-notes` | פתקים דביקים | Yellow sticky notes slap onto the wall behind the person, one after another | `text` (2-4 with \|), `color` | behind |
| 12 | `screen-wall` | מסך על הקיר | A browser window with a screenshot switches on on the wall beside the head | `image` (screenshot), `text`, `url` | behind |
| 13 | `chart-card` | גרף עם כרטיס | The person drops into a card in the bottom half; above, a page with a title and rising bars | `text`, `word`, `values`, `labels`, `avg` | whole frame |
| 14 | `price-tag` | תג מחיר | A paper price tag hangs beside the head and sways; the old price is crossed out and the new one lands | `text`, `from` ("₪4,000"), `to` ("₪0"), `side` | in front |
| 15 | `review` | ביקורת | A client review card rises under the chin: stars light one by one, the quote writes itself | `text` (quote), `name` (made-up), `role`, `stars` | in front |
| 16 | `sale-timer` | מבצע | A red card under the chin with a clock really counting down | `text`, `from` ("23:59:59"), `units` | in front |
| 17 | `before-after` | לפני ואחרי | A card with two bars: "before" long and grey, "after" short and green | `text`, `before`, `after`, `ratio`, `labels` | in front |
| 18 | `steps` | צעדים | A dark band above the head with 2-4 numbered steps that light up in turn | `text` (steps with \|), `ticks` | in front |
| 19 | `new-order` | הזמנה חדשה | A black pill opens above the head with a new order, again and again: the amount changes, the count goes up | `text`, `amounts` ("₪350\|₪820\|₪1,200"), `sub` | in front |
| 20 | `prompt` | פרומפט | A chat input above the head: the prompt types itself, the send button is pressed, a thin line runs | `text` | in front |

## 4. Rules that come with the effects

* Never on the face; inside the safe zone; the check runs on every render.
* A person shown commenting is made up (`ron_01`, grey avatar), never a real name or photo.
* Logos only from their official files. No emoji on screen. No long dash.
* Numbers, prices and claims are the user's own. Say "בחרתי:" for anything you chose yourself.
* Show the result: the path of the mp4, and one line on what was done. Offer one change, not a menu.

## 5. How it is built (for changes)

`fx/<name>.html`: one effect = a meta block (names, options, `behind`), its style, its markup (`back` = behind the person, `front` = in front) and `FX.build(tl, P, F, A, L)`. `core/fx.js`: springs, placement around the face (`A.zones`), counting, fitting text. `scripts/render.py` builds a HyperFrames project per render; `track.py` measures the face and cuts the person out (MediaPipe, local); `check.py` compares the result with the clip; `words.py` finds when a word is said. Motion: springs that settle, exits the way things came, no bouncy overshoot on text.
