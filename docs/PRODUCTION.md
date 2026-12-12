# Production notes

This file is the working method of Mini MV Studio. Follow it in order. Do not skip the human review.

`mvs/noroshi/` is the reference film. Read its `brief.json`, `film.py`, `occluders.json`, `review.json` and `hero/jobs.json` before you start a new film.

## The studio standard

Every film must meet each point.

| Point | Requirement |
|---|---|
| Format | Square, 1080 by 1080, 30 frames per second, H.264 with yuv420p |
| Art | True pixel grid of 360 by 360, scaled 3 times with nearest neighbour |
| Style | ANU pixel art: 30 degree orthographic view, hue-shifted ramps, Bayer dither, hard shadows to screen right, a floating diorama on paper |
| Presentation | Tidy and minimal. One visual idea. The arc ends when the music ends. Empty space stays inside the square |
| Song | A complete song of about 1:30, with vocals if the brief has lyrics |
| People | Natural motion from real clips, cloth physics and planted feet. Hand-drawn stick figures are not acceptable |
| Depth | Exact occlusion on every plate. Shadows and fire obey occlusion too. No person stands inside a solid object |
| Music | Every production is a music video. People move with the music. Crowds dance |
| Continuity | A person cannot jump to a new place on the same plate. Show the journey, or cut to a different plate |
| Subtitles | The sung lyrics on top. Bahasa Indonesia below. Both lines appear for every sung line. Indonesian is first class, and poetic wording is preferred. If the song is in Bahasa Indonesia, the subtitle is the sung line only. Set `id` to an empty string |
| Time and place | The opening title names the time and place of the story, such as `Tokyo, 1985`. Put it in `place` in `brief.json`. It sits under the title and disappears with the title. `title_mask` in `pixkit.py` draws it |
| End card | `Generated in Mini MV Studio`, your handle from `studio.json` and the year of production, after the song. `render.py` adds it |
| Weight | The delivery is the one mp4 from `render.py`. Do not build a separate mobile encode. Heavy 3D stays in the bake |
| Review | The owner approves the film in the review canvas before it is final |

## Copy rules

UI text, captions, credits, README and these notes follow the ASD-STE100 register in `docs/COPY.md`. Lyrics and their translations are in-fiction voice, so they are exempt. Scan the strings before a commit.

## Tools

| Job | Tool | Notes |
|---|---|---|
| Music | `lyria-3.5` through the Gemini interactions endpoint | Key: `GEMINI_API_KEY` |
| Plates | `gpt-image-2.6-sunburst` through `tools/paint.py` | Key: `OPENAI_API_KEY` |
| Word timings | ElevenLabs `scribe_v2` | Key: `ELEVENLABS_API_KEY` |
| Generic crowd | A second Tripo model and a tinted copy of the hero body, with `outfit: false` |
| Character | `tripo3d/p2/image-to-3d` on fal | Key: `FAL_AI_KEY` |
| Motion | PINOC connector, tools named `mcp__pinoc__*` | Library clips are free. Generation costs 1 credit per second |
| Rig, cloth, bake | Blender 5.2 in background mode | Set `BLENDER` if the program is not on PATH |
| Encoding | ffmpeg | The render uses libx264 |
| Review | `tools/review/index.html` | Served by `tools/review_server.py` |

Install the Python packages with `pip install -r requirements.txt`. The tools also need ffmpeg and ffprobe on PATH.

Set `BLENDER` and `FONT_DIR` on a machine with other paths. `tools/studio_paths.py` holds the defaults. Each `film.py` can name fonts of its own, so check these paths in older films.

## Film folder

| Path | Contents |
|---|---|
| `brief.json` | Prompts, lyrics, take, window, hit, year, timed lines |
| `film.py` | Scenes and motion code. It exposes `make(ctx)` |
| `occluders.json` | Traced shapes, base rows and ground footprints |
| `review.json` | Scene list and check moments for the canvas |
| `plates/` | Raw plates, prompts, snapped plates |
| `hero/` | Concept, model, `motions/`, `jobs.json`, `sprites/` |
| `music/` | Takes, receipts, analysis, word timings |
| `occlusion/` | Label maps and previews, built by the tool |
| `review/notes.json` | Notes from the owner, written by the canvas |
| `build/music_map.json` | Shuffled take order, lyric matches and times for the ear check |
| `build/screening.json`, `build/staging.mp4` | Review cues and a silent pass at the grid size |

Each film delivers into its own folder.

| Path | Contents |
|---|---|
| `output/<id>/<Romanized title>.mp4` | The full film. This is the delivery. Its name is the full romanized title from `romanized` in `brief.json`, such as `Mou Ichimai.mp4`. A film without `romanized` writes `<id>_mv.mp4` |
| `output/<id>/<id>_test.mp4` | The test window. It is a working file |

## Step 1: Write the brief

Write one idea that nobody could use for another film. Plan the scenes against the song structure.

Put these fields in `brief.json`: `id`, `title`, `grid`, `fps`, `paper`, `year`, `take`, `plate`, `test`, `full`, `hit`, `lines`, `takes` and `lyrics`.

### Lyric review gate

The owner checks the lyrics before Lyria composes the song. A wrong word can cost a full take.

The gate applies when the owner can review the sung language. For any other language, go straight to the ear check.

1. Write the draft into `mvs/<id>/lyrics_draft.json`: the title, the language, the story, the style, and sections of lines. Give each line an id, the text, a plain gloss and a short note on word choice. Put a `flag` on each line with a word that you are not sure of, such as a regional form or an uncommon register. A chorus repeat names its first line in `same_as`.
2. Send the owner the review page: `http://localhost:5350/tools/review/lyrics.html?film=<id>`. The review works by exception. A line that the owner leaves alone keeps the draft. An edited line is a change, and a word diff shows it. Change with no edit and a comment asks you for a new version. A repeat follows its first line. The page saves to `mvs/<id>/review/lyrics.json`.
3. Read the review with `python tools/lyrics_gate.py status mvs/<id>`.
4. Wait for the owner to approve the lyrics on the page.
5. Run `python tools/lyrics_gate.py apply mvs/<id>`. It writes the approved lyrics into `brief.json` and lists each change. Then make the song.

Do not run `lyria.py` before the owner approves the lyrics.

## Step 2: Make the song

Run this command. It skips a complete take. A complete take has audio and a receipt. The receipt holds the SHA-256 of the audio.

```bash
python tools/lyria.py mvs/<id>
```

Each run sends one paid request for each missing take, at most. The tool does not retry. These rules protect the spend:

- An approved film never generates. The tool only reports its takes. To make a new take after approval, the owner must remove `approved` from the brief.
- If a local step fails after a paid response, the tool keeps the response in `music/.pending/<take>/`. The take shows `PENDING`. Fix the cause. Then run `python tools/lyria.py mvs/<id> --recover`. `--recover` never sends a request.
- Audio without a receipt shows `ORPHAN`. The tool does not replace it. `--recover` keeps the audio and writes a receipt. That receipt marks the request as unknown. Delete the audio only if you want a new paid take.
- Each take holds `music/<take>.lock` during a run. A second run on the same take shows `BUSY`. If no run is active, delete the lock.
- A receipt with a different SHA-256 shows `MISMATCH`. The tool does not replace the take.
- A timeout is ambiguous. The service can finish the take and charge for it. Run again only if you accept a second charge.
- `tests/test_lyria.py` checks these rules offline. Run `python -m unittest tests.test_lyria` after a change to `lyria.py`.

- Ask for a complete song of about 1:30. It must feel finished, with a real ending.
- Name each section in the prompt: short intro, verse, pre-chorus, chorus, short bridge, final chorus and outro.
- Write enough lyrics for that length, and no more.
- Generate 2 takes.
- Describe the style in musical terms. Do not name an artist in the prompt.
- Describe music only. Lyria blocks prompts that name massacres, war or violence.
- `lyria.py` fails if a take is outside `min_seconds` and `max_seconds`. The defaults are 75 and 110. A brief can override them if the owner asks.

Earlier evidence: a request for 60 seconds gave 67 seconds. A request for about 3:20 gave 2:56. So the length follows the request, but not exactly.

The owner found Noroshi good but a little short at 1:09. Each scene costs plates, clips and review time, so a shorter song keeps a film tight.

## Step 3: Check and time the song

```bash
python tools/analyse.py mvs/<id>/music/take_a.mp3
```

```bash
python tools/transcribe.py mvs/<id>/music/take_a.mp3
```

- Check transcript differences against the recording. A transcript can mishear a word.
- Do not trust `rise_at` alone. It can mark the end of an intro.
- Check the beat, the onset and the first sung syllable of each chorus.
- Set `hit` to the beat of the first chorus by default. Document a later choice in the scene description.
- Time each line from the word timings.
- Write the Indonesian as a lyric of its own. It must carry the image and the feeling of the sung line. Prefer poetic wording to a literal translation.
- Give the Indonesian the same care as the sung line, and keep it legible in the bar.
- Use the words that the singer sings. If the transcript differs from the lyrics, tell the owner.
- Set scene edges on beats.

### Listen before the ear check

Use the correct language for transcription. For example, add `--lang jav` for Javanese. Repeat Step 3 for each take.

```bash
python tools/music_map.py mvs/<id> --blind
```

The tool reads the local recordings in the brief. It makes no paid requests.
It aligns the ordered lyrics with timed words. It keeps the closest beat separate from the sung onset.
It leaves a weak match blank. Missing timings still permit playback.
The tool never changes the brief, lyrics, recording or approval.

1. Listen to the numbered `build/listen-<number>.mp4` files before reading the take names. The picture is black by design.
2. If the reader limits audio length, use consecutive windows. Check that the last sample reaches the end.
3. Note the groove, vocal, first hook, bridge and ending. Name one useful moment for the film with its time.
4. Compare each section with the approved lyric. Check lost lines, repeated sections, changed words and the final line.
5. Open `http://127.0.0.1:5350/tools/review/listen.html?film=<id>` with the server from Step 11.
6. Replay uncertain lines by ear. Select **Show take names** to identify each recording.

Omit `--blind` for a text report without video copies. Each blind pass shuffles the recordings.
Repeat the blind pass after a change to the recordings or lyrics.
Use the same build for the agent and the owner. Use take names for the final choice.
If you cannot receive audio, say so. Report transcript evidence separately from anything you heard.

### Ear review gate

The owner judges the vocals and the style. Your listening notes are advice.

Stop here. Do not spend on plates, characters or motion until the owner chooses a take.

1. Send the ear check page to the owner. State any problems with each take.
2. Report the length, the tempo and the lyric differences for each take.
3. Wait for the owner to choose a take, or to ask for new takes.
4. Set `take` in `brief.json` to the chosen take.

## Step 4: Paint the plates

Stage the main action in a wide view of the floating diorama. Show the ground edge and the paper around it. Keep the 30 degree orthographic view so the audience can follow the people through the set. Use a brief close-up when a gesture or small object is hard to see. Return to the wide view after that detail.

Use `tools/paint.py` with `--image`. Pass an approved plate as image 1, so that a new plate matches. The first plate of a film uses `mvs/noroshi/plates/island-raw.png` as a style reference.

Generate each plate at `--quality medium --size 1024x1024 --no-augment`. Save the prompt as `plates/<name>.prompt.txt`.

Paint animals and other moving props as their own transparent sheet. Do not draw them in code. Paint each prop as `props/<name>-concept.png` on a flat light grey background. Then cut every prop of the film with `python tools/cut_props.py mvs/<id>/props`. Each prompt must keep out people, fire, smoke, text and borders. Code adds them. Each prompt must also leave empty space where people will stand.

Then snap the plate.

```bash
python tools/snap_plate.py mvs/<id>/plates/<name>-raw.png mvs/<id>/plates/<name>-360.png --grid 360 --colours 48
```

Run plate generation one job at a time, with a timeout. A parallel job hung once.

## Step 5: Build occlusion

Draw a grid over each plate. Zoom into each place where a person meets scenery.

```bash
python tools/plate_grid.py mvs/<id>/plates/<name>-360.png mvs/<id>/build/grid.png --crop 90,190,250,290 --zoom 7 --every 10
```

Trace each object that can hide a person in `occluders.json`.

| Field | Meaning |
|---|---|
| `poly` | The outline in grid pixels |
| `base` | The screen row where the object meets the ground |
| `refine` | True snaps the outline to the painting with GrabCut. Use it on buildings and solid masses |
| `footprint` | The ground ellipse of a solid object: centre x, centre y, radius x, radius y |

```bash
python tools/build_occlusion.py mvs/<id>
```

Read every preview in `occlusion/`.

Measure the door and one storey on each plate. Choose the `ppu` for each plate from these numbers. A person stands 2.14 units tall. Write the values in `brief.json` as `scale`, such as `{"yard": 17, "room": 32}`.

- Trace thin parts such as posts as separate shapes. Do not refine them.
- A flat terrace is not an occluder.
- Occlusion decides draw order only. It does not stop a person from walking through an object. Footprints do that.
- In `film.py`, check each path and each position against the footprints, and stop the render on a failure. See `clearance` in the reference film.

## Step 6: Build the character

Run `python tools/catalog.py`, then read `docs/CATALOG.md`. It lists every model and motion clip in your films, with a contact sheet. Reuse a model or a clip when it fits. Build a new one only when nothing fits. After each approved film, add the look line of each new model to `tools/catalog_looks.json`. Then run `python tools/catalog.py`.

Paint a concept with Sunburst. It must show a clean T-pose, from the front, with arms and legs clear of the body. Keep out cloaks, scarves and held items, because cloth and props come later.

```bash
python tools/tripo.py mvs/<id>/hero/concept.png mvs/<id>/hero/hero.glb --faces 30000
```

PINOC can also create characters. A PINOC character is a Gaussian splat, not a mesh. It renders only through the Viggle Splat Engine, so `hero.py`, Blender cloth and the current bake cannot use it. It suits a film that plays a character in the splat engine and needs no cloth. To use it here, add a splat bake tool first.

Check each concept for the final sprite size. Clothes must contrast with the skin. Pale cream reads as bare skin. A small detail that matters, such as glasses, needs a 3D prop from the start. Painted detail does not survive at small sizes.

Generate a new concept with the approved `mvs/noroshi/hero/concept.png` as image 1. It keeps the T-pose, so the `JOINTS` table fits. Keep long hair and long skirts out of the concept. The rig adds them as cloth.

Read the model from all sides. Check which way it faces. The rig faces -Y. The reference model faces +X, so `hero.py` turns it by -90 degrees. Set this turn and the `JOINTS` table for each new model.

## Step 7: Get the motion

This step uses the PINOC connector (https://viggle.ai/pinoc/app). Any GLB with a Mixamo rig also works. The rig needs `hero/motions/idle.glb`. The reference film leaves out its clips and its model, so a new film must get its own.

1. Call `list_motion_library`. Library clips are free.
2. Clip names repeat, so take them by asset ID.
3. Call `generate_motion` only for moments that the library lacks. Each generation gives 4 samples.
4. Call `get_assets`. Download the `mixamo-glb` format to `hero/motions/<clip>.glb`. Signed URLs expire.
5. Compare the samples.

```bash
python tools/motion_sheet.py mvs/<id>/hero mvs/<id>/build/motions.png climb_1:135 climb_4:135 --per 7
```

Generate dance clips for each film. Name the tempo and the style of the song in the motion prompt. Plan at least 2 dances, so that a crowd does not move as one. Noroshi used stock cheer and wave clips, and a future film must do better.

Sync each dance to the song. Set the clip speed so that its steps land on beats. Start each person on a beat, and stagger the starts. A dancer may lift by 1 pixel on the beat.

Generated clips may ignore part of the prompt. A clip may climb on the spot or keep the hands at the sides. Read the root travel, then read the sheet.

## Step 8: Rig and bake

```bash
blender --background --python tools/hero.py -- rig mvs/<id>/hero
```

Check that the log shows 0 unweighted vertices.

### Sprite proof gate

Do not start a batch bake before this gate. A contact sheet at a large scale on a plain background does not prove that a sprite reads.

```bash
python tools/proof.py mvs/<id> hero:room:32:150:250 hero_boy:yard:14:148:272:0.74,0.86,1.02
```

The tool bakes one idle frame per character at the final scale. It places the frame on the real plate, under the grade of that scene. Read `build/proof.png` at phone size, and read the close crop.

- Does the person read against the plate?
- Do the clothes read as clothes? Does any part look like bare skin?
- Does each detail that the owner asked for show?
- Does the person fit the door?

If a check fails, change the outfit, the prop or the scale. Then run the proof again. Use `--job` to test job fields, such as `spots`.

### Bake in two stages

1. Bake only the sprites of one scene. Render that scene, and read it.
2. Bake the other jobs after that scene passes.

Write one job per clip and view in `hero/jobs.json`.

| Field | Meaning |
|---|---|
| `clip` | The file name in `motions/` |
| `azimuth` | The camera angle around the person. See the table below |
| `ppu` | Pixels per unit. The person stands 2.14 units tall. Match the scale of the plate |
| `travel` | True for a clip with root motion |
| `cloth`, `outfit`, `torch` | Turn parts on or off |
| `wind`, `gust` | World wind. Keep it the same across views of one action |
| `ik`, `ik_ramp` | Pins a hand to a point relative to the chest. Example: `{"Right": [-0.55, 0, 0.12]}`. `ik_ramp` eases it in between 2 frames |
| `frames`, `canvas`, `tint` | Range, canvas units, colour multiplier |

The person walks along -Y. The azimuth sets the direction on screen.

| Azimuth | The person moves toward |
|---|---|
| 45 | Down and left |
| 315 | Down and right |
| 135 | Up and left, back view |
| 225 | Up and right, back view |
| 180 | Straight up, back view |
| 74 | Left, at a shallow downward angle |

```bash
python tools/bake_sprites.py mvs/<id>/hero
```

Pass job names to bake only those jobs.

## Step 9: Write the film

`film.py` imports from `tools/pixkit.py`. Do not copy the kit into a film.

- `Sprite.draw` handles occlusion, grades and light.
- `Occlusion.blocks(y)` marks every object nearer than row y.
- `contact_shadow` grounds the feet. Pass `occ`.
- `Fire` and `small_flame` draw fire. Pass the occlusion mask to `Fire.draw`.
- `Captions` draws the subtitle bar. Pass `mid_font` to add the Simplified Chinese row from each line's `zh`.
- `Sprite.speed` gives the pace of a travel clip in grid pixels per second. Walk a path at that pace with `along` and `path_length`.
- `ease` gives a smooth fade from 0 to 1.
- `text_mask` draws one short label, such as a year. Draw it in ink.

Motion rules:

- Follow the recorded root path. If you fit a path to scenery, spread the clip across it, so that feet slide as little as possible.
- Work back from a sync point. The reference film starts at the hit, then fits the pivot, the walk and the climb before it.
- To turn a person, switch between baked views of the same clip at the same frame. Cloth stays close, because the world wind is the same.
- Keep a clip between about 1 and 2 times its speed.
- Use the same palette grade for sprites and plates.
- Do not add a hard rim outline. It reads as neon.
- Do not move the plate. The world stays still. A plate that lifts on the beat reads as an unstable picture. A short shake on one big hit is the limit.
- A heroic gesture beats a literal clip. If a clip aims the wrong way, use `ik` with `ik_ramp`. A shot must read well and stay coherent with the pose.
- A hero must read against each plate. Check the silhouette at full frame. A close crop is not enough. Do not stand a hero against an object of the same colour.
- Stage each scene as a sequence. The hero walks to a place, does the action on the lyric, then moves on. A scene of more than 4 s needs at least two actions.
- Keep the plate alive. Use subjects, water, birds or lights. The plate itself stays still.
- A person must never freeze. Do not hold the last frame of a clip. When a clip ends, switch to an idle clip, or use `pingpong`. `render.py` reports any sprite that holds one frame for more than 0.4 seconds, and you must fix each report.
- Aim a shot from the clip itself. Use the line between the hands, so that an arrow leaves along the bow.
- Do not draw the end card in a film.

Test a short window, then render the song. Add `--strict` to a scripted render, so that frozen people stop the script with an error. The mp4 is still written.

```bash
python tools/render.py mvs/<id>
```

```bash
python tools/render.py mvs/<id> --full
```

### Analog mode

Analog mode is optional for each film. It treats each finished frame at the delivery size, like a tape played on an old television. `tools/analog.py` does the work. `render.py` calls it.

Turn it on in `brief.json`. Each switch works alone.

```json
"analog": {"tape": true, "crt": true, "scanlines": true, "bw": false, "amount": 1.0}
```

| Switch | Effect |
|---|---|
| `tape` | Shadow, wash, luma smear and ghost, chroma bleed to the right, light noise, random tracking tears, dropouts, creases and head-switch shear |
| `crt` | A curved tube with rounded corners, a feathered edge into a dark bezel, a phosphor mask, highlight bloom and a faint glass glare |
| `scanlines` | A fine dark line on every third row. Bright areas fill the gap |
| `bw` | Black and white, with a gentle contrast curve, like a 1950s print or television |
| `amount` | The mix with the clean frame, from 0 to 1 |

The owner chooses the switches for each film. Without the block, the film renders clean.

To change the look during the film, add `eras`. Each era starts at a song time and overrides the base switches. An era with every switch off renders clean.

```json
"analog": {"tape": true, "crt": true, "scanlines": true, "eras": [{"from": 0}, {"from": 56.0, "crt": false}, {"from": 74.6, "tape": false, "crt": false, "scanlines": false}]}
```

Put each era start on a scene cut. A change inside a scene looks like a fault.

To try a look without a change to the brief, pass `--analog` to `render.py`. For example, `--analog '{"crt": true}'` adds the tube. `--analog off` turns the mode off.

Tape noise makes the file larger, so analog mode encodes at CRF 18. Read the strips with the mode on. The tube edge can come close to the subtitle bar.

### Radio mode

Radio mode is optional for each film. It makes the song sound like it comes through an old radio. `tools/radio.py` does the work. `render.py` runs it on the take before the mastering, so the film still lands at -14 LUFS.

Turn it on in `brief.json`.

```json
"radio": true
```

`true` gives the studio default: AM, intensity 0.6, full mix, the tuning intro and seed 1. To change part of it, give an object with only those fields, such as `{"mode": "sw"}`.

| Field | Effect |
|---|---|
| `mode` | `am` is a broadcast band of 200 to 4500 Hz. `sw` is shortwave: a narrower band, deeper fading, more crackle and more drive |
| `intensity` | Hiss, crackle and fade depth, from 0 to 1. At 0 the radio keeps its tone and loses its noise |
| `mix` | The mix with the clean take, from 0 to 1. Use about 0.7 for a light touch |
| `tune` | The film opens on static and a sliding whistle. The station locks in after 2 seconds |
| `seed` | The noise pattern. A fixed seed gives the same sound on each render |

The output is mono, because a real AM or shortwave station is mono. The pass is zero-phase, so beats and word times do not move.

To try a sound without a change to the brief, pass `--radio` to `render.py`. For example, `--radio '{"mode": "sw"}'`. `--radio off` turns the mode off.

Check the treated sound if you can hear it. Send the owner a short sample before the full render.

### Prologue

The prologue is optional for each film. Before the song, a typewriter types the background of the story on the paper. `tools/prologue.py` draws it. `render.py` plays it.

Turn it on in `brief.json`.

```json
"prologue": {"text": ["First paragraph.", "Second paragraph."]}
```

| Field | Effect |
|---|---|
| `text` | The paragraphs. The owner writes them, or approves a draft. They are user copy, so they follow the ASD-STE100 register |
| `cps` | Characters per second. The default is 22 |
| `hold` | Seconds the full page stays after the last character. The default is 2.0 |
| `size` | The font size in grid pixels. The default is 13 |
| `clicks` | `false` turns off the key strikes and the line bell |

- A full render plays the prologue. A test render plays it with `--prologue on`. `--prologue off` turns it off.
- The song starts after the prologue. The page gives way to the film through a Bayer dissolve.
- Analog mode treats the prologue like the rest of the film. The radio pass touches only the song.
- A full render writes `prologue.json` with the length. The review canvas reads it and moves every song time later.
- `--stills` counts from the start of the prologue when the prologue plays.
- Keep the text to about 250 characters. That runs about 20 seconds.

## Step 10: Check the frames yourself

After the full render, run the screening pass. Repeat it when the film changes.

```bash
python tools/screen.py mvs/<id>
```

The pass uses the song window and the original frame rate. It leaves the master intact.
It writes a silent staging clip and a report under `build/`. Use the review canvas from Step 11.

1. **Staging only** — Watch without music or lyric bars. Describe the action before you read the script.
   Keep the wide, 30 degree orthographic diorama as the main view. Use close views briefly for hard details.
   Check the hand, prop and sight line at each important gesture. A caption can hide a missing action.
2. **Back to master** — Listen with the picture. Use **Screening** and **Music cues** to replay the approach to each chorus.
   Check what changes on the chosen beat. Leave time for the character to respond.
3. **Phone size** — Check the finished master at 360 pixels. Include the opening location, small props and all caption rows.
   Check the actual tape, radio or other treatment. A clear raw plate can lose detail in the master.

Use **Picture** for possible problems. The tool reports a clip after 0.4 seconds with no visible pixel changes.
It groups copies by clip. It checks the original drawing surface before any later crop or scale.
A later layer can cover a sprite. A change of colour can also trigger a warning.
The pass skips fully faded sprites. Check custom drawing, partial cover and the final composition by eye.
For standard titles it samples ink contrast at two seconds. Custom titles can remain in the silent pass.
Fast caption warnings estimate reading time for each row. They do not establish the words that the singer used.
Verify each warning with the finished film. Use a time, an observation and a suggested change for each finding.

Read runs of consecutive frames at each place where a person meets scenery. Each spec is `name:start:step:count:x:y:w:h`.

```bash
python tools/strip.py output/<id>/<id>_mv.mp4 mvs/<id>/build/qa.png --zoom 4 walk:13.2:0.35:8:130:185:85:60
```

Ask these questions at each place:

- Does the person pass through a solid object?
- Is the person in the right depth order?
- Do the feet stay on the ground?
- Does the shadow fall only on the ground?
- Does the person jump to a new place?
- Does a held item stay in the hand?
- Does anyone freeze? Read the `Frozen people` line that `render.py` prints.

Correct draw order does not prove a correct path. Compare the feet with the footprint.

Then compare the file with a simulated re-upload.

```bash
python tools/qa.py output/<id>/<id>_mv.mp4 --times 17,31.5,46,54 --crop 240,240,600,600
```

## Step 11: Human review

Write `review.json` for the film.

```json
{
  "scenes": [{ "name": "Ash town", "from": 0, "to": 22.84, "plate": "town", "night": true }],
  "checks": [{ "t": 15.05, "x": 170, "y": 210, "text": "The hero walks behind the well.", "slow": 0.5 }]
}
```

A film with several heroes adds `"heroes": ["hero", "hero_rong"]`, so the Motion tab shows all of them. Each scene covers a part of the song. Each check is a risky moment. `x` and `y` aim the zoom lens, in grid pixels. Write a check for each place in Step 10.

Start the canvas.

```bash
python tools/review_server.py 5350
```

In the desktop app, `.claude/launch.json` has a `review` config for `preview_start`. Open http://127.0.0.1:5350/. The page lists the films. Add `?film=<id>` to open one.

| Tab | Use |
|---|---|
| Film | Plays the film with frame steps, slow motion, zoom, occlusion overlay, footprints, pixel grid and phone size |
| Motion | Loops each baked clip at true pixels on 3 backgrounds |
| Subtitles | Lists each line. A click plays that line in the film |

Add `&screen=1` after `?film=<id>` to open the screening report.
The timeline uses film time. The music map uses song time. The canvas accounts for the prologue.
Notes keep their film times when you switch between the master and the staging pass.

Keys: Space plays. The arrow keys step 1 frame. Shift with an arrow steps 10 frames. O shows occlusion. G shows the grid. P shows phone size. N opens a note.

The canvas saves notes to `mvs/<id>/review/notes.json`. Read this file when the owner reports notes. A note can arrive while you work, so read the file again before you report.

Treat each render as a draft until the owner approves it. Fix each note, then render again. Reload the canvas.
Report the listening windows and picture checks you completed. State what you could not verify.

## Step 12: Finalise

Do this step only after the owner approves the film.

1. Read `review/notes.json` again. A late note can stop the approval.
2. Decode the file with ffmpeg. Check for errors.
3. Check that the file has the moov box before the mdat box.
4. Check that the loudness is near -14 LUFS.
5. Set `approved` in `brief.json` to the date. Add the film to the table in `README.md`.
6. Clean up the film. See the cleanup rule below.
7. Deliver the mp4 file.
8. Commit only if the owner asks.

### Cleanup rule

Clean up each film after the owner approves it. A film folder must hold only what the final film uses, plus what a re-render needs.

Delete these items:

- `build/`, including QA sheets, frame strips and contact sheets
- The test file and any QA sheet in `output/<id>/`
- Takes that the film does not use, with their receipts, analysis and word timings
- Motion clips and samples that no job in `jobs.json` uses
- Plate drafts and snapped plates that the film does not use
- Baked sprites that the film does not load, with their jobs
- Blender backups and other tool leftovers

Keep these items:

- `brief.json`, `film.py`, `occluders.json`, `review.json` and `review/notes.json`
- The chosen take, with its receipt, analysis and word timings
- The clips, plates, prompts, models, concepts and sprites that the film uses
- `occlusion/`, `hero.blend` and the final mp4

Before you delete, confirm each item from the code. Read which plates and sprites `film.py` loads. Read which clips `jobs.json` names. Then render a short window, so that the film still builds. List what you deleted in your report.

## Known traps

| Trap | Fix |
|---|---|
| A character waves behind a solid shelter for the whole gesture | Check the sprite in the staging pass. Place the wave on clear ground. Let the vehicle cover the exit. |
| A close view moves a character to a new screen position | Check the original drawing surface before the crop. Check the final framing by eye. |
| A repeated lyric points to the wrong entrance | Compare the lead-in to each chorus. Keep the sung time, nearest beat and director's cue separate. |
| The prologue shifts a check twice | Write song seconds in the brief and review files. The canvas adds the prologue to its display. |
| Printing Japanese fails on this console | Set `PYTHONUTF8=1`, or call `sys.stdout.reconfigure(encoding="utf-8")` |
| `urllib` fails certificate checks on the fal CDN | Download with `requests`. Do not turn off certificate checks |
| A fal job finished, but the download failed | Fetch the result by request ID. Do not submit again |
| Bone heat fails on a generated mesh | `hero.py` solves on a voxel copy, then transfers the weights |
| The mesh flips or the arms stay in T-pose | Do not parent the mesh to the rig. The rig object holds a 90 degree turn |
| A long rod or a flap follows the person | Unweighted vertices or weight bleed. `clean_weights` applies anatomy rules |
| A person floats | The clip does not touch z = 0. The bake measures the real contact height |
| Feet slide | Scale root travel by leg length, then follow the recorded path |
| A thin item vanishes at small sizes | One-pixel sampling drops it. Make it at least 1 pixel wide at the smallest `ppu` |
| Colours flicker in a sprite | `bake_sprites.py` shares one palette across the clip |
| Blender 5 action data | Use slots and channel bags. See `fcurves_of` and `load_clip` |
| Parallel shell calls change the folder | Use absolute paths, or `cd` in the same command |
| Whisper can hang on long music | Use Scribe |
| A transcript has no spaces or wrong words | `transcribe.py` reads Japanese by default. Pass `--lang`, such as `--lang ind`. Delete the old `.words.json` first, because the tool reuses it |
| A song prompt names an odd meter, but the recording may use another | Tempo and generated text do not prove meter. Compare recurring accents and get a listening check before visual production |
| Blender rejects render paths in sandbox temp folders | Set `TEMP` and `TMP` to a film-local `build/` folder for Blender subprocesses |
| A large Chinese caption is cut off | Check glyph height as well as width. Give both subtitle lines enough vertical space |
| Lyria rushes the lyrics and leaves a long instrumental end | A fast tempo crams the words. Ask for one lyric line every 2 bars. Compare the last sung word with the song length |
| Lyria blocks a harmless style prompt and names no word | The block can be random. `lyria.py` does not retry. Run it once more. If it fails again, reword the style text |
| Cloth floats up over the head in still air | Set `wind_z` to 0 in the job. The default lift beats gravity at low wind |
| Cloth pins sit beside the body | Bone points are in rig space. Use `rig.matrix_world` to put each pin in world space before binding the cloth |
| A generated concept has a dark or glowing background | Check the concept before Tripo. The Serment townsperson came back on black with a glow. The model was still clean. Read it from all sides before you repaint |
| A caption is too wide | At 16 pixels, a Latin line holds about 43 characters. Split a long line at a breath in the singing. `Captions` stops on a line that does not fit |
| A sprite looks grey or washed out | One large colour takes most of a small palette. `bake_sprites.py` now keeps 28 to 40 colours. Check skin and hair after each new outfit |
| A hero vanishes against the plate | Do not tint the whole body, because skin turns grey. Recolour pale cloth in the texture with `recolour` in `outfit.json`. Read the hero against each plate |
| A gown flies up or collapses | Do not pin cloth at the hips alone. Bind the tube softly to the hips and legs, with a soft goal at the hem. See the `skirt` part of `hero.py` |
| Long hair reads as a cape | Use several tapered ribbons in different shades, with light wind. See the `hair` part of `hero.py` |
| A motion sample ignores the key gesture | The oath samples only bowed. Use `idle` with `ik` and `ik_ramp` for a raised hand. Then keep it moving with a loop that skips the ramp |
| A clip looks wrong on the hero | The curtsey samples dived forward. Choose a different clip that keeps the meaning of the line. A hand on the heart served better |
| Gold motes look like insects | Keep particles few. Read them at full size. One mote every few frames is enough |
| A walk does not follow the road | Set `azimuth` from the slope on screen. The down ratio over the side ratio equals 0.5 times the cotangent of the azimuth |
| A scene feels stand-still | A breathing idle is not enough. The owner flagged this on three plates of Serment. Give each scene more than one action. Keep subjects walking in from the first frame |
| A square looks empty at the start of a scene | Do not fade dancers in one by one. Walk them in from doors and edges, so they arrive on the beat. Keep wavers and strollers in the back rows |
| Hair lies flat on a side walk | Air drag pushes light ribbons flat. Set `hair_drag` to 0.1 in the job. Bake a lead-in, then start the walk at about frame 40 |
| A side walk ends too soon | Height on screen is half the true distance. A walk across the screen covers twice the pixels of a walk up the screen. Read `path` for the true time |
| A crowd walker changes colour on arrival | Bake walks without a tint. Pass the tint of the dancer as `grade` at draw time |
| Bone heat gives 0 weights on a model | `hero.py` now retries other voxel sizes. If each size fails, replace the model. Tinted copies of other bodies can fill a crowd |
| Bone heat gives 0 weights on a model with a wide hat | A flat hat brim stopped bone heat at every voxel size. Set `solver_cap` in `outfit.json` to a fraction of the height below the brim, such as 0.87. The solver drops the hat. The hat takes the weights of the head. See `examples/film_code/memedi_hero_outfit.json` |
| A hat brim stretches to the shoulders or an arm | Set `head_lock` in `outfit.json`, such as 0.81. Each part above that fraction of the height, inside the shoulders, follows the head alone |
| An arm swings as one stiff plank | Bone heat left the forearm and the hand with no weights. Set `arm_split` to true in `outfit.json`. The rig weights each arm by its place along the T-pose. Read the weight groups if an arm looks wrong |
| A hat brim floats as a ring around the head | The generated model holds the brim as a loose ring. Set `drop_rings` to true in `outfit.json`. The rig removes each loose part above the shoulders that does not reach the middle of the head. See `examples/film_code/memedi_hero_tani_outfit.json` |
| A tint does not change a saturated colour | A multiplier cannot move mustard to blue, because mustard holds almost no blue. Move the hue of those pixels when the film loads the sprite. See `rehue` in `examples/film_code/wasuregasa.py` |
| A crowd woman looks like the heroine | Keep the colour of a hero unique. Check the crowd against each hero at full frame |
| A run clip travels too little | Library `Running` runs for 53 frames and starts from slow. Find 2 matching frames, loop between them, and add the root travel on each lap. See `run_at` in `examples/film_code/wasuregasa.py` |
| A walker starts off the island | A path can pass the footprint check and still leave the island. Bring crowds in from the back rows and sides. Read the first frames of the scene |
| A person walks over a canopy | A person under a roof needs the front of that roof as an occluder, with its base at the front posts |
| A hero prop must stay in the hand | Draw the prop at `Sprite.point(i, "right", x, y)`. Use `ik` to raise the arm in the walk clip |
| The wrist target touches a load but the visible hand misses it | Check which bones move the palm and forearm. Fix the mesh weights. For a shoulder load, bind the sack and wrist targets to the chest and bake them together. Check the fingers in both the wide shot and the close-up. |
| A train must pass behind people and props | Draw it after the plate, and mask it with `Occlusion.blocks` at the row of the rails. Draw people after it |
| The owner asks for subtitles in another language | The owner can replace the Indonesian line for one film. Put that language in the `id` field of each line. Set `sub_label` in `brief.json`, so that the canvas names the column |
| A prompt asks for a Javanese song | Lyria sings Javanese. Use `transcribe.py --lang jav` |
| A rising flood reads as a wipe | Give each pixel the flood progress at which water reaches it. Low ground goes first, shallow water is a dithered mirror, and foam marks the moving edge. See `flood_map` in `examples/film_code/damar.py` |
| One person in a hug vanishes | A hug clip steps forward into the embrace. Two people placed close together end up on the same spot. The nearer one then hides the other. Start them about 40 pixels apart at 18 `ppu`. Zoom on the frame |
| A returning walker or dancer reads as frozen | The frozen check remembers the last frame at each screen spot. It can count separate visits as one hold. Keep a spot's history only when that spot appears in both the current film frame and the preceding frame. A continuous hold must still fail the check |
| A second cast member's motion is missing from the catalog | Scan `mvs/*/*/motions/*.glb`, so that the catalog includes clips from every cast folder |
| Lines drawn on the ground do not follow the painted edges | The plate is in perspective. Its edges slant. Measure the four corners on the plate. Draw each line between two corners |
| A film subclass of `Captions` stops on a caption that its own fonts fit | `Captions.__init__` checks the width with its default fonts. A subclass with its own rows must not call it |
| A prop or a person follows a road line that is not on the plate | Measure the road edges on each plate before you set the road line. A guessed slope puts a car on the curb or the cliff |
| A Chinese title shows empty boxes | MS Gothic lacks many simplified characters, such as 垄 and 风. `title_mask` falls back to Microsoft YaHei through `glyph_font`. Use YaHei for a simplified Chinese subtitle row |
| A person on a truck bed or a boat seat stays hidden | `Sprite.draw` uses `lift` only to shift the occlusion test. It does not raise the body. Draw the person at `y - lift`. A truck sprite seen from above covers its own bed, so draw the riders after the truck and cut them off at the top of the near wall |
| Extra sprite metadata vanishes on a new bake | Put playback choices in `film.py` or `jobs.json`. Do not keep them only in the generated sprite JSON |
| A seated person reads as standing | A sit clip that faces the camera points the thighs at the lens. The legs then look straight. Bake the sit from a side angle, such as azimuth 300. Put the person on the seat. Read the bench in a strip |
| A vehicle reads as a flat cut-out | A painted vehicle that slides along a road looks pasted on. Build it with Tripo, and bake it with the camera, sun and `ppu` of the people. Bake drive, brake and idle frames. Draw people behind it before it. Draw people in front of it after it. See `examples/film_code/ngenteni_bake_bus.py` |
| A walk ends too early after the song | `beat()` snaps a time to the nearest beat. The beats stop when the music stops. A time in the outro then snaps back to the last beat. Use a set time after the last beat. See `T_QUAY` in `examples/film_code/hitomose.py` |
| A climber walks behind a building | Do not read stair points off a grid by eye. Draw the path on the plate at 3 times scale, and check that each point sits on a step. Then read the climb in a strip |
| A light source sits beside its lamp | Zoom on the lamp at 14 times. Use the brightest lamp pixel as the beam origin |
| A mirror shows the backs of the dancers | Dancers face the mirror, so the camera sees their backs. Bake each dance twice: from behind for the room and from the front for the mirror. Draw the front view flipped left to right. Set its feet at twice the mirror floor row minus the feet row. Clip it to the glass, and draw it before the bodies. See `reflect` in `examples/film_code/geoul.py` |
| A formation reads as a flat line | The 30 degree view halves depth. Give a V at least 25 rows from the point to the wings, and read it in a strip |
| A walker appears out of a wall | A lane that turns behind a building is the place to enter. Trace the occluder to the true edge of the building, and start the walker behind it. The building then reveals him. Do not fade a walker in at the end of a lane. See `CORNER` in `examples/film_code/geoul.py` |
| A drawn icon crashes the render at the frame edge | Code that draws pixel by pixel fails when an icon flies past the edge. Draw the icon on a padded canvas, then crop the canvas back to the frame. Skip the icon when it is fully outside. See `bubble` in `examples/film_code/sugeng_enjing.py` |
| The captions drift from the song | The brief still names an earlier take. A retry run sets `take` in `brief.json`, and the owner then picks another take. Set `take` the moment the owner chooses. Before the first render, print the words of that take inside each line window, and check that every line matches |
| The rig stops with "Please select a file" | `hero.py rig` loads `motions/idle.glb` first. Copy the clips into `motions/` before you rig |
| A horse cart has no rig | Turn the long axis to Y and put the horse at -Y. Swing each leg about its hip below the belly. Split the front pair and the hind pair at the widest gap in x. A trot moves the diagonal pairs together. See `mvs/andhong/props/bake_andhong.py` |
| A tint turns the paper orange | The snapped plate paper is 251,249,245. The brief paper is 245,240,228. A mask of `plate != paper` then covers the whole frame. Read the paper from the plate corner, `p[0, 0]`. Check a corner pixel of a tinted still |
| People vanish where they gather | A loose box around an object also covers the ground behind it. Each person who stands in that box disappears. Trace the outline tight to the object, and turn off `refine` if it stays loose. Read the strip where the people stop |
| A person stands on a table | A painted table can touch the wall behind it with no floor between them. A spot at that wall puts the feet above the table top. Check that free floor shows between the object and the wall. If no floor shows, move the code prop to a place where the person can stand |
| A pushed prop vanishes at phone size | At true scale a hand cart is a few pixels on a wide plate. Bake the prop about 1.5 times its true size. Darken its outline. See `examples/film_code/zaizou_bake_cart.py` |
| A small story beat does not read | A phone or a letter is a few pixels in a wide shot. Cut to a close-up plate for the beat, and draw the change in code. See `close_up` in `examples/film_code/zaizou.py` |
| A child model has smeared wings for arms | The `JOINTS` table in `hero.py` fits adult proportions. A child has a larger head and lower shoulders. Measure the joints on the concept as fractions of the height. Put them in `joints` in the `outfit.json` of the model. Run `hero.py rig` again. Bake a child at about 0.85 times the `ppu` of an adult |
| A reused old model fails to bake | An old `hero.blend` can lack the props that the current bake expects, such as the staff and the bow. Run `hero.py rig` again on the copy in the new film. The rig rebuilds from `hero.glb`. The home film does not change |
| People look tiny next to the props | Do not guess `ppu`. Measure a prop of known height on each plate: a door is 2 m, a desk is 0.75 m, a phone box is about 2 m. A person is about 1.7 m. Run the proof against that prop. Close-up rooms show this most, because their furniture is painted large. Several earlier films have people that are too small in close rooms. Outdoor dioramas show it too. Sisi B baked people at 16 `ppu`. Its door needed 22. Pangkalan baked people at 13 `ppu` on its street. Its bench and shelter needed 17 |
| Blinking bulbs also catch windows and roof tiles | A colour test alone finds lit windows and tile highlights. Keep only small isolated lights inside the band where the strings hang. Pulse their brightness, and keep their colour. See `bulbs` in `examples/film_code/kirimsalam.py` |
| Bright snow turns into paper | The usual paper test also catches bright pixels inside the island. Count pale pixels as paper only where they connect to the frame edge. See `plate` in `examples/film_code/haojiao.py` |
| A warm grade turns snow into paper | Warm light on white snow lands on the paper colour, and the island loses its edge. Tint snow cool, such as rose or blue |
| The trudge clip walks sideways | Library `Injured Walk` turns about 90 degrees from `walking`. Trudge at 315 goes up and right. Trudge at 225 goes up and left. Read the net `path` after each bake |
| A walker moves backwards | The library carry clip walks the opposite way to the walking clip. Bake carry clips 180 degrees around. Compare the net `path` of each travel sprite with its direction on screen before a render |
| A person vanishes behind a thin pole | GrabCut `refine` can make a thin pole twice as wide as the painting. Trace a thin pole by hand without `refine`. Read a strip where a person passes behind it |
| A person behind a coarse polygon loses the legs | A traced polygon around a cart also covers the empty ground between its handles. Stand the person outside the polygon. If the person must stand in a gap, trace the gap |
| A vehicle leaves through a fence | A cut-out vehicle slides along its facing. Occlusion hides it behind a rail, so it reads as a drive through the rail. Read the plate edge before you set the exit path. Send the vehicle out along the road, through a gap in the rail. Dissolve it at the plate edge |
| A walker crosses a bench | A straight walk from a door to a seat can pass over the seat. A plate with no occluder does not stop it. Draw the path past the front of the prop with a waypoint. Read a strip of the walk. A close shot after the walk must still hold the new end spot |
| A chair clip floats at a low desk | A desk clip from a chair film keeps the hips at chair height. At a low floor desk the person floats, or the desk hides the whole body. Generate a kneeling clip for floor work. Put the person in front of the desk, with the back to the camera. Read a still at the desk |
| Fog reads as a checker lattice | A dither threshold over a large area makes a grid. Blend a slow cloud field into the plate. Draw most of the fog before the people, and only a light veil after. See `fog` in `examples/film_code/hyeong.py` |
| A crowd walks through a person who stands still | A footprint guard checks solid objects only. Route walkers around each standing person, and read the crossing in a strip |
| A Korean caption shows empty boxes | Use `malgun.ttf`. `studio_paths.py` has fallbacks for other machines |
| A spreading fire reads as a ring of lava | Keep the front band thin and ragged, under 1 second. Few embers follow it. See `burning` in `examples/film_code/zhebahuo.py` |
| Carried props turn a night crowd into pale ghosts | Scale a carried prop to the sprite, and give it the night grade of the scene |
| A torch flame floats beside the hand | Draw a handle from the `right` point to the `tip` point. The baked handle is too dark to read |
| A fire scene doubles the file size | Flames and embers change each frame. Slow the ember shimmer, and expect about 1.2 MB per second in fire scenes |
| A prop comes back on a black glow | Flat magenta can fail. Pass `--background transparent` to `tools/paint.py` |
| Amber light turns grey after snapping | Blue night plates take the palette. Copy the warm pixels back from the raw plate. See `examples/film_code/damar_fix_lit.py` |
| Walkers slide on a long path | Pick the frame from the distance walked. See `walk_between` in `examples/film_code/damar.py` |
| A test window fades to paper at its end | The film fade runs at the end of the window. Do not read the last 1.2 seconds of a window as a fault |
| Scribe rejects `--lang cmn` | Use `--lang zho` for Mandarin. The transcript of sung Mandarin has many wrong words, so trust its timing more than its text. Ask the owner to judge the words |
| A take runs past `max_seconds` | Read the loudness tail first. A song can stop on its last word, then hold silence and a stray sound. End the film at the last word with `full.end` |
| A generated sample ignores the hands again | The crying samples never reached the face. Pick the sample with the right body, and put the hand there with `ik` |
| A PINOC generation runs for a long time | It can time out, and PINOC refunds the credits. Do not wait with a batch. Bake a stand-in clip, and replace it later. A shorter, plainer prompt worked on the retry |
| A prop sheet has a painted background | Ask for flat magenta, then key it out. Read the cell borders, because a wide prop can cross the middle of the sheet |
| A seated person vanishes at a bench | The bench base row is below the feet. Set the base row at the seat, then raise the person onto the seat |
| A gown reads as a bell | The default skirt is wide. Set `skirt_shape` in `outfit.json` for a narrow wrap. An example is `[0.17, 0.08]` |
| A first-stage film needs sprites that do not exist yet | Let `film.py` use a stand-in for an unbaked sprite during the test. Remove the stand-in before the full render |
| A vehicle must pass quickly | The walk clip at speed slides. Put the person on the vehicle with `lift`, and play the walk on the spot to turn the pedals |
| People float over a road or walk into a shop | Footprints guard solid objects only. Measure the walkable area on each busy plate, and stop the render if a path leaves it. See `on_walkway` in `examples/film_code/layangan_zh.py` |
| The same place must age across scenes | Paint the first plate. Then `edit` it with a prompt that keeps every edge and changes the age and the light. Trace the occlusion of each plate on its own |
| An aged plate comes back on a colour wash | Key the pale wash back to paper from the image border. Then read the corners of the snapped plate for a stray blob |
| A model comes back grey | Read the mean colour of a sprite. A small glb file is a warning. Generate the model again |
| A generated clip barely moves the hand | Bake `idle` with `ik` and a short `ik_ramp`. Then pick the frame from the time since the beat. The arm lands on each beat |
| A thin prop keeps a magenta fringe | Thin parts blend with the key when they shrink. Drop pixels that are still magenta after you scale the prop |
| A hero vanishes in a night scene | Pass `light` to `Sprite.draw`, and aim it at the hero. A small lit pool also helps a hero in a crowd |
| A clip must clip to a surface | Draw the sprite on a copy of the frame. Then copy back only the pixels inside the surface mask. See `cast` in `examples/film_code/urip_maneh.py` |
| A scene change needs a big gesture | Render both scenes in the window and split them at one moving edge. Stamp the large prop on that edge. See `WIPES` in `examples/film_code/urip_maneh.py` |
| A walk freezes under a wipe | Start the walk when the wipe starts. The new scene is on screen before its cut time |
| Wind dashes cross a plate | Draw them over paper only |
| Captions show empty boxes | The font lacks those glyphs. Use `simsun.ttc` for simplified Chinese and `msgothic.ttc` for Japanese. `Captions` stops on a missing glyph |
| A code-drawn animal looks crude | Paint a flap or walk cycle with Sunburst, with `--background transparent`. Fix the head as the anchor of each frame |
| A clip ignores the hands that a scene needs | Add `ik` to the job. It needs no new clip |
| A long heredoc fails in this shell | Heredocs above about 10 KB truncate. Write a file with the Write tool, then run it |
| Pale cream clothes read as bare skin | Recolour the cloth with `recolour`. A warm cream needs `recolour_band` with a wider colour spread. Read the sprite at room scale |
| Glasses or spots vanish in a small sprite | Painted detail does not survive at 14 pixels per unit. Set `glasses` in `outfit.json` for a 3D prop with pale lenses. Set `spots` in the job, and raise `colours` to 64 so that the red stays in the palette |
| A person vanishes before a door | The base row of the house is below the feet at the door. Set the base row above the door approach, and read the walk in a strip |
| A small white shape reads as a censor bar | Do not draw a bandage across the body. Keep a prop small, and put it in a hand |
| The canvas shows a directory listing | The root path with `?film=<id>` does not redirect. Open `/tools/review/index.html?film=<id>` |
| The desktop player stays black while the zoom shows the film | Draw decoded video frames on the main canvas. Check the picture during playback and after a seek. |
| A job path fails with no error | On Windows with Git Bash, a `/c/...` path renders to the wrong place. Pass `C:/...` to Blender |
| Blender saves a render outside the film | Blender resolves a relative output path in its own way. Pass an absolute path to a bake script |
| An occluder covers a walkable street | A refined terrace outline can spread over the road between two rows. Read the walkers in a strip. End the path before the occluder, or trace the outline tighter |
| A person stands behind a loom in a mid shot | A spot that reads in the wide shot can sit inside an occluder. Read the mid shot itself. Move the spot onto open floor |
| A crowd copy competes with a hero | A tint keeps a saturated colour, such as a red headscarf. Give the crowd copies the colour of another cast member |
| A clip holds frame 0 at the start of a scene | `loop` with a start time after the scene start holds frame 0 until that time. Start the clip early, so that it already moves when the scene opens |
| A vehicle costs too much to build | `tools/hunyuan.py` builds a prop or vehicle on fal at a lower cost than Tripo. Bake it with `examples/film_code/meemaw_bake_vehicle.py` |
| One sprite bake runs for hours | `bake_sprites.py` bakes one job at a time. Run two bakes in parallel on separate cast folders |
| A new vehicle repeats an old one | The catalog lists people and clips. It does not list props. Before you build a vehicle, list `mvs/*/props/` in your films |
| A coach buries a small plate | A real coach at the people's scale fills half a diorama. Pick a smaller vehicle, such as a minibus. Set its length in units: a person stands 2.14 units tall |
| A hand tool vanishes | A real handle is thinner than one pixel at 15 `ppu`. `hero.py` bakes the `hoe` with a thick handle. Read the tool in a strip at the final scale |
| A still is missing from a window render | `--stills` counts seconds from the start of the window. It does not count song time |
| A person looks shirtless | A pale pink or beige top has the colour of skin at sprite scale. Choose a top colour far from the skin, such as sky blue or white. Read the proof before Tripo builds a second time |
| A Korean title shows boxes | MS Gothic and YaHei have no Hangul. `glyph_font` in `pixkit.py` falls back to Malgun Gothic. Use Malgun Gothic for a sung Korean row too |
| A person behind a counter floats on top of it | The back edge of the counter top is not the floor. Put the feet one counter height lower on screen, about 21 pixels at 19 `ppu` for a 1 m counter. The counter occluder then hides the body below the chest |
| A person walks through the shelves | A straight path across a shop crosses the aisle fronts. The shelf occluders then hide half the body. Route walks along the floor strip in front of the shelves. Fade the person out before a pot or other object on the path |
| Stacked boxes on a counter do not hide a person | The counter occluder ends at the counter top. Trace anything that stands higher, such as boxes, as its own occluder with the counter base |
| Floor glints show on a person | Draw floor effects before the people |
| The review canvas says the source image cannot be decoded | The canvas loads `occlusion/<plate>.png` for each plate. Run `build_occlusion.py` even if every occluder list is empty |
| A person who holds something walks out of the frame | The catalog clip `carry` walks with root motion. For a standing hold, take the free PINOC library clip Carry Object Idle |
| A vehicle does not fit a narrow lane | A real car at the scale of the people can hang over the island edge. Keep the car off the island. Show its headlights on the ground in code |
| A held object is missing from a clip | Each baked frame records the hand positions. Draw a small object, such as a watering can, at `Sprite.point(i, "right", x, y)` |
| A long sung line is too wide for the caption bar | French and other long lines can pass 356 pixels at 15. Step the sung row down to 14, 13 or 12 for that line. See the `Lyrics` class in `examples/film_code/longwy.py` |
| A drawn prop looks like a placeholder | A rectangle in code reads as a box. Build the prop in 3D. Bind a load to the chest bone in a rig copy, or bake a vehicle with `bake_vehicle.py`. See `examples/film_code/gendhong_load_rig.py` |
| A child on a back floats like a chair | Two sprites cannot overlap in depth. Pose the child's model in Blender, bake the pose into a still mesh, scale it to the child's size and bind it to the carrier's chest bone. See `examples/film_code/gendhong_carry_rig.py` |
| A pusher flickers on a path | A clip with no root motion, such as `push`, has no stride. Step its frames by time. Step a walk with root motion by distance |
| A child stands as tall as an adult | Catalog models stand 2.14 units tall, a child too. Bake a child at a lower `ppu`, about 0.75 of the adult value for a child of 6 |
| A vehicle bakes end-on | A model from Hunyuan3D can lie along a different axis. Check one frame. Bake at a heading 90 degrees away if the side does not face the camera |
| People on a wide sea plate are specks | Boats and barges at true scale put people near 6 `ppu`. A 3x mid shot does not save them. Paint a close plate of one deck or one boat, and bake the action there near 20 `ppu` |
| The painter adds a prop you asked it to keep out | A close plate can come back with a boat or a cart. If it fits the story, stage people in it and drop the separate prop. Check the scale with a proof first |
| The rig finds no hero.blend | `hero.py rig` needs `motions/idle.glb` in the hero folder. Copy the clips before you rig |
| A scene near the end never plays | The beat grid of a take can stop before the song ends. Then `beat()` snaps a late time back to the last beat. Check the last value in `beats`. Use raw times after it |
| A still moment needs to read as a photograph | Freeze the frame at the flash, crop the subject, tone it black and white with a white border and hold it on the paper. See `make_print` in `examples/film_code/foto_studio.py` |
| A person holds the first frame at the start of a scene | `stand()` counts the clip from `t0`. If `t0` is later than the scene start, the first frame holds until `t0`. Start the clip at the scene start |
| A person stands away from the prop | Do not guess a spot from a still. Read `plate_grid.py` over the plate. Take the spot and the mid shot box from the grid |
| A seated skirt swells into a blob | Cloth on a sit clip spreads the skirt over the seat and the floor. Bake seated clips without cloth. Keep one costume across the film. Turn cloth off for every clip of that person |
| A hand-work clip reads as flailing arms from behind | `sew` and `draw` read only from the front. For work at a wall, such as a switchboard, use `paste` from the back |
| A small object does not read at the scale of the people | Draw it in code as an insert on the paper, as with the card in `examples/film_code/linha_direta.py` and the prints in `examples/film_code/foto_studio.py` |
| A vehicle on a diagonal track looks skewed | Read the slope of the track on screen. The ground angle from the screen horizontal has a tangent of twice that slope. Bake the vehicle at the heading that matches. A slope of 0.46 gives about 43 degrees. A train that runs up and left then takes heading 225. See `examples/film_code/lori.py` |
| Javanese lyrics sing with the wrong vowels | Lyria sings the written vowels. Write each word as it is sung, such as ono, podho and teko. Keep the lines short |
| A flat puppet or prop must dance | Paint it as a flat cut-out on plain grey. Cut it out by colour distance from the background. Move, tilt, flip and scale it in code. It needs no rig. For a shadow play, draw its shadow from the same cut-out on the lit cloth. See `examples/film_code/punakawan.py` |
| The painter puts a cut-out on black with a glow | A word such as shadow or lamp can pull the painting dark. Repaint with a finished sibling on grey as image 1, and ask for its exact background |
| Lyria blocks a music prompt | Instrument slang can trip the filter. Words such as punchy, slap bass and drop failed together. Name the instruments in plain words, and change only the instrument line |
| Small cut-outs read as specks on a close plate | Snacks on a tray filled only part of a wide close plate. Frame the plate in a 2x mid shot for the singing. Keep the wide view for the moments when the space matters, such as one snack alone. See `MID_TRAY` in `examples/film_code/jajan_pasar.py` |
| A walker freezes while fading out | A fade that ends after the walk ends holds the last frame. End the fade at the arrival time, while the feet still move |
| Lyria takes vanish after a paid run | `lyria.py` checks each take with ffprobe. A cleanup of `AppData\Local` deleted the FFmpeg folder from winget, so each check failed and the audio was thrown away. `lyria.py` now runs `ffprobe -version` first, and stops if it fails. A paid response that fails its check stays in `music/.pending/`. Reinstall with `winget install --id Gyan.FFmpeg --force`, and point PATH at the new `bin` folder |
| A vehicle drives off the plate onto the paper | Add the paper mask of the plate to the occlusion block of the vehicle. Dissolve it before its nose reaches the rim. See `kerb` in `examples/film_code/ojakgyo.py` |
| A walker freezes while fading out at the end of a path | A frame index tied to path progress stops at the end. Run the frame from the clock, so the legs keep moving through the fade |
| A person with a phase offset freezes at the start of a scene | `Sprite.index` holds frame 0 while the time is negative. Wrap the time by the clip length, or keep a late walker on its idle clip until its start |
| A Blender bake writes no frames, but prints success | Blender reads a relative output path from the blend folder. Pass absolute paths to the bake scripts |
| Gamelan players float on a chair clip | Library sit clips keep the hips at chair height. Generate a cross-legged floor clip for musicians, and bake it from behind at their instruments. See `play_2` in `mvs/menara_wesi/karta` |
| A gold cloth does not move with a hue shift | Gold batik and skin share a hue near 28 degrees. Gold is more saturated. Recolour only saturated pixels below the waist of each frame. See `recolour_batik` in `examples/film_code/menara_wesi.py` |
| A walker shows over a seated person in front of him | People draw in code order, so occlusion between two sprites does not exist. Draw people from the back row to the front row. Read a strip where the walker passes |
| A rider on a wall looks like a man lying on a floor | A painted barrel or pit can come back shallow, with its floor in view. Repaint the inside as deep with the floor hidden. Then bake the rider around the wall with the walls as a holdout. Match the camera angle to the ratio of the opening ellipse. See `props/bake_wall.py` in `mvs/tong_setan` |
| A whole scene freezes in a dissolve | A dissolve that draws the old scene at one fixed time holds each of its sprites. Draw the old scene at the current time |
| A pillion passenger hides behind the rider | A ride baked at the road heading can show the far side, so the father covers the child. Bake the mirror heading, 180 minus the road heading, and flip the frames in code. Flip the anchor too. See `props/bake_rides.py` in `mvs/boncengan` |
| A passenger must get off a ride | Two sprites cannot overlap in depth. Bake the rider and the passenger as one model, and a second model with the rider alone. At the stop, swap the two through a 0.3 second Bayer dissolve, and dissolve the passenger in as a person sprite beside the seat |
| A wall along a road blocks the road | One footprint ellipse around a slanted wall covers the road beside it. Give each wall slice a thin footprint on the wall foot. Measure the road centre on a grid at 10 times zoom first. A centre line read by eye was 10 pixels too high |
| A small passenger does not read in a close-up | A 2 times crop of a ride at 11 `ppu` keeps a child to a few pixels. Bake the close-up ride at 3 times the scale, crop a third of the frame, and draw the ride over the tripled crop |
| A generated clip holds no paper | PINOC has no props. Four samples of "reads a sheet of paper" kept the hands at the sides. Show a notice with a catalog clip, such as `paste`, and draw the paper on the scenery |
| The catalog `standup` clip gets up from the floor | It starts lying down. For a pupil who rises from a bench, generate a sit-to-stand clip. See `stand` in `mvs/qili` |
| A Gemini key that starts with `AQ.` fails with `ACCESS_TOKEN_TYPE_UNSUPPORTED` | Google refused that key. Another `AQ.` key worked. Test a new key on the free model list before a paid take |
| A person on a rim walkway seems to stand inside a pit | A near railing hides the legs, so the body reads against the far inner wall. Stage people on the far walkway, facing the camera, or on the ground outside |
| A seated player vanishes behind a gamelan instrument | A bonang or gender stands taller than a seated player, so occlusion hides the whole body. Seat the players in front of the instruments. Bake them from behind, at azimuth 210. See `PLAYERS` in `examples/film_code/megatruh.py` |
| A person who has died trips strict mode | A still body holds one frame, and `render.py` reports a frozen person. Draw the body once into a copy of the plate at that moment. Then draw the copy as the room. See `still` in `examples/film_code/megatruh.py` |
| A person leaves the sprite in the middle of a room | The clip has root travel. It was baked in place, so the feet move out of the canvas. Read `left` and `right` in the sprite meta over the frames. If the feet drift, bake the clip with `travel` |
| A travel clip walks the wrong way | Some clips move backwards in their own frame. The carry clip walks left at azimuth 290. Bake one test, then read its direction in a strip. Flip the azimuth if it is wrong |
| A walker stands at the door before the walk | Strict mode reports a frozen person. The walk draws frame 0 before its start time. Draw nothing before the start time |
| Two people in a hug do not touch | Two separate sprites cannot hold each other. Seat the two people side by side |
| A seated person vanishes behind a painted chair back | The occlusion takes the feet line as the depth. A sitter's feet are in front of the chair. The body is above the seat. Pass `lift` with the seat height in pixels to `Sprite.draw`. Trim the chair-back polygon to the back itself. See `person` in `examples/film_code/ringin.py` |
| A dancer who waits for the next beat freezes | A start on the next beat gives negative time, so the dancer holds frame 0. Start each dancer from the last beat before the scene. Use a phase offset in seconds for each dancer. See `beat_at` in `examples/film_code/ringin.py` |
| The title is hard to read over a canopy | Dark leaves sit behind dark ink. Draw a paper halo first. Dilate the title mask by 1 pixel. Then draw the ink |
| An indoor plate comes back with a ceiling | The ceiling hides the room from the 30 degree view. Ask for a doll house with no ceiling |
| A small light colour is gone from the snapped plate | Snapping to 48 colours can drop a small green or red light. Trace the light as a shape in `film.py`. Do not search the plate for its colour |
| A coloured lamp turns people neon | A strong light multiplier saturates the sprites. Keep each channel of the `light` warmth near 0.4 to 0.6 in a dark grade |
| A stage-one render fails on a sprite of another scene | `film.py` loads every sprite at start. Load each sprite on first use. See `Lazy` in `examples/film_code/gogaeknim.py` |
| A floating object in a flood shows dry ground at its ends | A traced outline holds ground at its corners. Keep only the pixels that differ from the common ground colours. Keep a pale end grain by position. See `log` in `examples/film_code/rawa_pening.py` |
| A drowned plate takes over the village too suddenly | If the flood plate edits the dry plate, use it as the deep water of the flood map. The village drowns where the water reaches. See `flood` in `examples/film_code/rawa_pening.py` |
| A walker starts inside a painted cart | A strip at the end of a walk misses the start. Read a 4 times strip of the first second of each walk path. If the path crosses scenery, hold the person in place. See `YUAN_B` in `examples/film_code/maja_pait.py` |
| A take without the fidelity lines drops the bridge | Take A of Kinyo skipped all three bridge lines. It also sang the first chorus line in place of the changed final chorus line. Read the transcript against each section before the ear check. Report each lost line to the owner |
| A desk worker has no catalog clip | The `sew` clip holds the arms out wide. Generate a seated typing clip and a head-down rest clip. Bake them at azimuth 225, so the back of the person faces the camera at the desk. See `k_type` and `k_rest` in `mvs/kinyo/kenji` |
| The title crosses a tall prop | The place line of Awu ran across the relief slab and the volcano. Keep the place line short. Pass `y=6` to `title_mask`. Paint a one-pixel paper edge around the letters before the ink. See `halo` in `examples/film_code/awu.py` |
| A plate greyed in code still reads green | A mix of 65 percent grey left the Awu candi green under the ash. Use about 88 percent grey. Lift the grey a little. Read the scene at full frame |
| A cleanup edit changes the approved film | Removing an unused sprite can shift a phase. Render the window before and after the edit. Compare the frames with `ffmpeg -f framemd5`. Every frame must match |
| A plate comes back with painted people | Sunburst can paint workers into a busy yard. Open the KEEP block with a line that bans people, figures and silhouettes. Then say that every yard, field and room is empty. Read each plate for people before you snap it |
| A carry walk moves backward on the plate | The library `carry` clip walks along +Y in the rig, so azimuth 135 moved the person down and right. Read the first and last `path` of each travel sprite after the bake. If the sign is wrong, bake the opposite azimuth, such as 315 for up and left |
| White steam does not show on the paper | A white puff over the sky is the colour of the paper. Draw each puff as a grey body with a smaller white core. See `whistle` in `examples/film_code/pabrik_gulo.py` |
| A dusk grade hides a small person in the ground | A sprite under the dark plate grade sinks into the dusk ground at 24 pixels tall. Give the people a lighter grade than the plate. Read the person at full frame |
| A bake started with `&` stops with no output | A background job that a shell command starts with `&` ends when the shell closes. Start each bake with the background option of the tool |
| The plate paper is not the brief paper | The plates carry the paper colour (251, 249, 245). A mask that compares a plate with the brief paper takes the whole background. Compare each plate with its own corner pixel |
| A mask on woven cloth leaves holes | The cloth texture breaks a brightness mask into dots. Close the mask by one pixel. Light the cloth by scaling the plate pixels. Do not paint one flat colour |
| A prop occluder hides the person who works the prop | The projector shape covered the whole deck. The operator did not show. Trace only the machine. Read the operator at full frame |
| A dark jacket disappears against a dark machine | A person in dark clothes beside a dark box does not show at 25 pixels tall. Put a dark-clothed person against a light ground |
| A clip that starts on the next beat freezes | If the scene switches at `t` and the clip starts at `beat(t)`, the clip clock is negative until the beat. Switch the clip at `beat(t)` |
| A new model bakes with a cloak and a scarf | `hero.py` shows its own cloak, scarves and outfit parts if a job does not turn them off. The prince baked in a navy cloak and a red scarf. Set `cloth`, `outfit`, `cloak` and `scarf` to false in each job of a model without those parts. Read the first frame of each sprite before a render |
| A follower bake stops with "Please select a file" | The job names a clip that is not in `motions/`. The rig step needs `motions/idle.glb` too. List each job clip in the setup script of the cast |
| A horse model along X bakes at the wrong size | The old cart baker turned the mesh, then read the stale object bounding box. Use `tools/bake_horse.py`. It measures the turned vertices. Read `SIZE` in the log. The long axis must equal the length you set |
| A kneeling person stands up again | The `sad_2` clip starts standing. A kneel followed by `sad_2` stands the person up. Rock the person inside the kneeling end of the kneel clip. See `tail` in `examples/film_code/riyoyo_magelang.py` |
| A led horse hides the person who leads it | A horse behind the walker is nearer the camera on a path that goes up the screen. Put the horse on the far side of the walker |
| Walkers move along the back edge of a painted road | A painted road bends toward the camera. A straight line from end to end leaves the road. Add a downward offset that shrinks to zero at the far end. Strip the walk at each end |
| A person vanishes and leaves a shadow | Some library clips, such as `look_back`, walk out of the canvas after about 50 frames. The later frames are empty. Keep the frames before the first empty frame or the first frame that touches the canvas edge. Play them with `pingpong` |
| A dancer freezes before the first beat | `Sprite.index` clamps a negative time to frame 0. A clip synced to a later beat then holds still. Wrap the time into one cycle of the clip |
| A walker who faded out counts as frozen | `Sprite.draw` records the frame even at zero reveal. Do not draw a person whose reveal is 0 |
| A straight-down run never reaches the gate | A run toward the camera covers few screen pixels. At 11 `ppu` it moves about 11 pixels a second. Time the run with the clip `speed`. Start the run earlier, or play it at up to 2 times |
| A bicycle bakes as a grey ghost | Thin tubes give faint alpha at 9 `ppu`. Make each pixel above a quarter alpha solid, and darken it. See `Prop` in `examples/film_code/solotigo.py` |
| A vehicle faces the wrong way | Each generated model has its own forward axis. Bake a `sheet` first. Find the tail light or the handlebars in each view. Then choose the heading |
| `render.py` stops on the test window | `test` in `brief.json` is an object with `start` and `end`. A list stops the tool |
| A small coloured detail turns grey after snapping | The palette has 48 colours. A small green plant gets no green slot. Copy its pixels back from the raw plate inside a box. See `plates/keep_green.py` in `mvs/banyu` |
| A child and an adult in a hug make a tangle | The hug clip does not fit two people of different size. Kneel the adult beside the child. Let the child look up. See the rain scene in `examples/film_code/banyu.py` |
| A led animal walks through a painted fence | A path across the plate can cross a rail. Trace the open ground first. Bake the animal and the leader in the heading of that ground |
| A walker stands frozen before the walk | `Sprite.index` holds frame 0 before the start time. Give the person an idle clip before the walk. If the person enters later, do not draw the person before the start |

## Work in parallel

Several agents can make films in this checkout at the same time. Follow these rules.

- Keep each film inside its own folder and its own output folder.
- Do not switch branches in this checkout. A switch moves the other agents too.
- Make each change to a shared tool opt-in. A job key or an outfit key turns it on, and other films stay the same.
- Commit a shared tool change at once, as a small commit.
- Stage files by name. Read `git diff` first. If a file holds the work of another agent, stage only your hunks with `git apply --cached`.
- After a change to `pixkit.py`, render a short window of another film before you commit. Use `--window` and `--out`.
- `bake_sprites.py` copies `hero.py` when a batch starts. One batch uses one version of the tool.
- Run plate generation one job at a time across all agents. Check for another image job before you start one.
- Two bakes share the GPU and run slower. Include this in a time estimate.
- Check `get_credit_balance` before a large motion job. All agents share the PINOC credits.

## Add a feature

Add shared drawing to `tools/pixkit.py`. Add a new fact or a new trap to this file in the same change. A cold agent reads only this file and the code.
