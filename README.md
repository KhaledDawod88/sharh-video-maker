# Sharh Video Maker (شرح)

Turns English text into an Arabic narrated explainer video, 1920x1080 MP4, ready to upload to YouTube.
Everything is free. No API keys, no accounts, no paid tools.

Input: a Wikipedia topic, a web article link, or your own English script.
Output (in `output/`): `video.mp4`, `thumbnail.png`, Arabic and English `.srt` subtitles, `youtube_title.txt`, `youtube_description.txt` (with chapters and source), and `script.ar.json` (the Arabic text, editable).

Nothing is invented. Every line comes from the source you give it and is only translated. The source link is shown in the last card and in the description.

## Run (Windows, Mac, Linux)
1. Install Python 3.10+ (tick "Add to PATH"), Google Chrome or Edge, and ffmpeg.
2. `pip install -r requirements.txt`
3. Run one of:
```
python make_video.py --topic "Expert system"
python make_video.py --url https://example.com/some-article
python make_video.py --input my_script.txt
```
The first run downloads a free offline translation model (~100 MB) and the Tajawal font (OFL).

## Your own script format
```
# Video title
## Scene heading
First paragraph. Each sentence becomes one screen.

## Next scene
Another paragraph.
```

## Fix the Arabic before you upload (recommended)
Machine translation makes mistakes. Do this:
```
python make_video.py --topic "Expert system" --no-video
```
Open `output/script.ar.json`, fix any line, then run the same command without `--no-video`. Your edited file is reused. Wrong terms you see often can be added to `glossary/en-ar.tsv` (wrong phrase, tab, right phrase).

## Review step (automatic)
Every run writes `output/review.md` and `review.html`: each English line, its Arabic, and the Arabic translated back to English, so you can skim for mistakes. Lines that look wrong (English left in the Arabic, numbers changed, meaning drifting) are flagged. It catches the worst cases, not all of them, so skim the back-translations too.

## Pictures (optional)
`--images` (with `--topic`) shows the Wikipedia article's own free-licensed pictures (public domain or CC BY / CC BY-SA from Wikimedia Commons) next to the text, with the credit on screen and in the description. Articles with few pictures get few or none.

## Options
`--voice ar-EG-ShakirNeural` (also ar-SA-HamedNeural, ar-SA-ZariyahNeural), `--rate -10%`, `--max-scenes 8`, `--out folder`.
Delete `output/work` to start clean. A stopped run resumes where it stopped.

## Limits
- Voice uses Microsoft Edge online voices through the free `edge-tts` package. It needs internet, no key.
- Translation is automatic and can be wrong or stiff. Review before publishing.
- Wikipedia text is CC BY-SA 4.0. Keep the source line in the description. For web articles, use only text you are allowed to reuse.
- Visuals are text cards with a slow zoom. No footage, no music.
- Rendering takes about 15 seconds per sentence on a normal PC.

By Khaled Dawod. MIT license. See SOURCES.md.
