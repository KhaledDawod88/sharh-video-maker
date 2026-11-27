#!/usr/bin/env python3
"""Sharh Video Maker: English source text -> Arabic narrated 1080p video ready for YouTube.
By Khaled Dawod. Free tools only, no API keys. Nothing is invented: every line comes from your
own script, a web article, or a Wikipedia article, and is only translated."""
import argparse, asyncio, html, json, os, re, shutil, subprocess, sys, urllib.parse, urllib.request, datetime
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "sharh-video-maker/1.0 (by Khaled Dawod)"}
W, H = 1920, 1080
BYLINE = "Khaled Dawod"

def log(*a): print(*a, flush=True)

def http(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40)

# ---------------------------------------------------------------- sources
def split_sentences(text):
    text = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", text)
    return [p.strip() for p in parts if len(p.strip()) > 3]

def from_wikipedia(topic, max_scenes):
    q = urllib.parse.urlencode({"action": "query", "prop": "extracts|info", "explaintext": 1, "inprop": "url",
        "exsectionformat": "wiki", "titles": topic, "format": "json", "redirects": 1})
    url = "https://en.wikipedia.org/w/api.php?" + q
    d = json.load(http(url))
    page = list(d["query"]["pages"].values())[0]
    if "extract" not in page: sys.exit(f"No English Wikipedia article for '{topic}'.")
    title, text, pageurl = page["title"], page["extract"], page["fullurl"]
    skip = {"references", "external links", "see also", "further reading", "notes", "sources", "bibliography", "citations"}
    chunks, cur, head = [], [], title
    for line in text.split("\n"):
        m = re.match(r"^=+\s*(.+?)\s*=+$", line)
        if m:
            if cur: chunks.append((head, " ".join(cur)))
            head, cur = m.group(1), []
            if head.lower() in skip: head = None
            continue
        if head and line.strip(): cur.append(line.strip())
    if cur and head: chunks.append((head, " ".join(cur)))
    scenes = []
    for h, t in chunks:
        sents = split_sentences(t)[:4]
        if sents: scenes.append({"heading": h, "sentences": sents})
    return title, scenes[:max_scenes], [pageurl]

def from_file(path):
    raw = open(path, encoding="utf-8").read().strip()
    lines = raw.split("\n")
    title = os.path.splitext(os.path.basename(path))[0]
    if lines[0].startswith("# "): title = lines[0][2:].strip(); raw = "\n".join(lines[1:])
    scenes = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        block = block.strip()
        if not block: continue
        head = None
        bl = block.split("\n")
        if bl[0].startswith("## "): head = bl[0][3:].strip(); block = " ".join(bl[1:])
        s = split_sentences(block)
        if s: scenes.append({"heading": head or f"Part {len(scenes)+1}", "sentences": s})
    return title, scenes, ["your own script: " + os.path.basename(path)]

class TextGrab(HTMLParser):
    def __init__(s): super().__init__(); s.skip = 0; s.out = []; s.title = ""; s.intitle = False; s.cur = None
    def handle_starttag(s, t, a):
        if t in ("script", "style", "nav", "footer", "header", "aside", "form"): s.skip += 1
        if t == "title": s.intitle = True
        if t in ("p", "h2", "h3") and not s.skip: s.cur = [t, []]
    def handle_endtag(s, t):
        if t in ("script", "style", "nav", "footer", "header", "aside", "form"): s.skip = max(0, s.skip - 1)
        if t == "title": s.intitle = False
        if t in ("p", "h2", "h3") and s.cur: s.out.append((s.cur[0], "".join(s.cur[1]).strip())); s.cur = None
    def handle_data(s, d):
        if s.intitle: s.title += d
        if s.cur is not None and not s.skip: s.cur[1].append(d)

def from_url(url, max_scenes):
    raw = http(url).read().decode("utf-8", "ignore")
    g = TextGrab(); g.feed(raw)
    title = html.unescape(g.title).strip() or url
    scenes, head, buf = [], title, []
    for t, x in g.out:
        x = html.unescape(re.sub(r"\s+", " ", x))
        if t in ("h2", "h3"):
            if buf: scenes.append({"heading": head, "sentences": buf[:4]}); buf = []
            head = x
        elif len(x) > 60: buf += split_sentences(x)
    if buf: scenes.append({"heading": head, "sentences": buf[:4]})
    return title, scenes[:max_scenes], [url]

# ---------------------------------------------------------------- translation
def load_glossary():
    g = {}
    p = os.path.join(ROOT, "glossary", "en-ar.tsv")
    if os.path.exists(p):
        for l in open(p, encoding="utf-8"):
            if l.strip() and not l.startswith("#") and "\t" in l:
                a, b = l.rstrip("\n").split("\t", 1); g[a.strip()] = b.strip()
    return g

def translate_all(texts, glossary):
    import argostranslate.package as pk, argostranslate.translate as tr
    if not any(l.code == "en" for l in tr.get_installed_languages()) or \
       not any(l.code == "ar" for l in tr.get_installed_languages()):
        log("Downloading the free offline English->Arabic model (one time, ~100 MB)...")
        pk.update_package_index()
        pkg = next(p for p in pk.get_available_packages() if p.from_code == "en" and p.to_code == "ar")
        pk.install_from_path(pkg.download())
    out = []
    fixes = list(glossary.items())  # wrong Arabic phrase -> right Arabic phrase (post-fix)
    for t in texts:
        s = re.sub(r"\s*\(AI\)", "", t); s = re.sub(r"\bAI\b", "artificial intelligence", s)   # the model reads "AI" as an organisation
        a = tr.translate(s, "en", "ar")
        if len(re.findall(r"[A-Za-z]", a)) > 0.5 * max(1, len(a)):   # model sometimes returns English untouched
            for alt in (re.sub(r"^In ", "In the field of ", s), s[0].lower() + s[1:]):
                a2 = tr.translate(alt, "en", "ar")
                if len(re.findall(r"[A-Za-z]", a2)) < 0.3 * max(1, len(a2)): a = a2; break
        for wrong, right in fixes: a = a.replace(wrong, right)
        for wrong, right in fixes: a = a.replace(wrong, right)
        out.append(re.sub(r"\s+", " ", a).strip())
    return out


# ---------------------------------------------------------------- review (flags suspicious translations)
STOP = set("the a an of in on to and or is are was were be been it its that this these those for with as by at from which who has have had not but also can may such their his her they them than then into more most other some any".split())
def words(t): return {re.sub(r"(ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z]{3,}", t.lower())} - STOP

def back_translate(ars):
    import argostranslate.package as pk, argostranslate.translate as tr
    if not any(l.code == "ar" and any(t.to_lang.code == "en" for t in l.translations_from) for l in tr.get_installed_languages()):
        pk.update_package_index()
        pkg = next(p for p in pk.get_available_packages() if p.from_code == "ar" and p.to_code == "en")
        pk.install_from_path(pkg.download())
    return [tr.translate(a, "ar", "en") for a in ars]

def write_review(out, ens, ars):
    try: backs = back_translate(ars)
    except Exception as e: log("back-translation unavailable:", e); backs = [""] * len(ars)
    rows, flagged = [], 0
    for i, (en, ar, bk) in enumerate(zip(ens, ars, backs), 1):
        why = []
        lat = len(re.findall(r"[A-Za-z]", ar)); 
        if lat > 0.25 * max(1, len(ar)): why.append("Arabic still contains much English")
        r = len(ar) / max(1, len(en))
        if r < 0.45 or r > 1.6: why.append("length very different from English (cut or added text?)")
        ard = re.findall(r"\d+", ar.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
        end = re.findall(r"\d+", en)
        if ard and sorted(ard) != sorted(end): why.append("numbers differ from the English")
        if bk:
            we, wb = words(en), words(bk)
            if we:
                ov = len(we & wb) / len(we)
                if ov < 0.45: why.append(f"meaning may drift (back-translation keeps {int(ov*100)}% of the English words)")
        if why: flagged += 1
        rows.append((i, en, ar, bk, why))
    md = [f"# Translation review\n\n{flagged} of {len(rows)} lines flagged. Fix lines in script.ar.json, then run the same command again.\n"]
    h = ["<meta charset=utf-8><style>body{font-family:Arial;max-width:1000px;margin:20px auto}td{vertical-align:top;padding:6px;border-bottom:1px solid #ccc}.f{background:#fff0e0}.ar{direction:rtl;font-size:20px}</style><h2>Translation review: %d of %d lines flagged</h2><table>" % (flagged, len(rows))]
    for i, en, ar, bk, why in rows:
        if why: md.append(f"## Line {i} FLAGGED: {'; '.join(why)}\n- EN: {en}\n- AR: {ar}\n- Back to English: {bk}\n")
        h.append(f"<tr class={'f' if why else ''}><td>{i}</td><td>{html.escape(en)}</td><td class=ar>{html.escape(ar)}</td><td>{html.escape(bk)}</td><td>{html.escape('; '.join(why))}</td></tr>")
    open(os.path.join(out, "review.md"), "w", encoding="utf-8").write("\n".join(md))
    open(os.path.join(out, "review.html"), "w", encoding="utf-8").write("\n".join(h) + "</table>")
    log(f"Review: {flagged} of {len(rows)} lines flagged -> output/review.md and review.html")

# ---------------------------------------------------------------- audio
async def _tts(text, voice, path, rate):
    if os.path.exists(path): return  # resumable: reuse audio from an interrupted run
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(path)

def dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


# ---------------------------------------------------------------- free images (the article's own Wikimedia Commons pictures)
FREE = ("cc by", "cc0", "public domain", "pd", "cc-by")
def article_images(title, work, limit=8):
    q = urllib.parse.urlencode({"action": "query", "generator": "images", "gimlimit": 50, "titles": title, "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 900, "format": "json", "redirects": 1})
    try: pages = json.load(http("https://en.wikipedia.org/w/api.php?" + q))["query"]["pages"].values()
    except Exception as e: log("images skipped:", e); return []
    res = []
    for p in pages:
        i = (p.get("imageinfo") or [{}])[0]; m = i.get("extmetadata", {})
        lic = (m.get("LicenseShortName", {}).get("value") or "").lower()
        if i.get("mime") not in ("image/jpeg", "image/png", "image/gif") or i.get("width", 0) < 300 or not lic.startswith(FREE): continue
        if "logo" in p["title"].lower() or "icon" in p["title"].lower(): continue
        artist = re.sub(r"<[^>]+>", "", m.get("Artist", {}).get("value", "unknown")).strip()[:60]
        path = os.path.join(work, f"img{len(res)}" + os.path.splitext(i["thumburl"])[1].lower())
        try: open(path, "wb").write(http(i["thumburl"]).read())
        except Exception: continue
        res.append({"path": path, "credit": f"{artist}, {m['LicenseShortName']['value']}, via Wikimedia Commons", "page": i.get("descriptionurl", "")})
        if len(res) >= limit: break
    return res

# ---------------------------------------------------------------- frames
def find_browser():
    for c in ["google-chrome", "chromium", "chromium-browser", "chrome", "msedge",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]:
        p = shutil.which(c) or (c if os.path.exists(c) else None)
        if p: return p
    sys.exit("Chrome or Edge is needed to draw the frames. Install Chrome (free) and run again.")

FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/tajawal/Tajawal-{}.ttf"
def ensure_fonts():
    d = os.path.join(ROOT, "fonts"); os.makedirs(d, exist_ok=True)
    for w in ("Regular", "Bold", "ExtraBold"):
        p = os.path.join(d, f"Tajawal-{w}.ttf")
        if not os.path.exists(p):
            try: open(p, "wb").write(http(FONT_URL.format(w)).read())
            except Exception as e: log("font download skipped:", e)
    return d

CSS = """
@font-face{font-family:TJ;font-weight:400;src:url('FONTDIR/Tajawal-Regular.ttf')}
@font-face{font-family:TJ;font-weight:700;src:url('FONTDIR/Tajawal-Bold.ttf')}
@font-face{font-family:TJ;font-weight:800;src:url('FONTDIR/Tajawal-ExtraBold.ttf')}
*{box-sizing:border-box;margin:0}
html{background:#173a5e}body{width:1920px;height:1080px;font-family:TJ,'Noto Sans Arabic','Segoe UI',Tahoma,Arial,sans-serif;
 background:linear-gradient(135deg,#0f2742,#173a5e 60%,#1d4e73);color:#fff;position:relative;overflow:hidden}
.board{position:absolute;inset:60px;border:3px solid rgba(255,255,255,.18);border-radius:28px;background:rgba(255,255,255,.04)}
.tag{position:absolute;top:96px;right:120px;background:#ff8a3d;color:#1b1b1b;font-weight:800;font-size:44px;padding:8px 34px;border-radius:40px}
.tagen{position:absolute;top:104px;left:120px;font-size:34px;color:#9fc4e6;direction:ltr;max-width:900px}
.ar{position:absolute;left:150px;right:150px;top:240px;bottom:260px;display:flex;align-items:center;justify-content:center;
 text-align:center;direction:rtl;font-weight:800;line-height:1.6}
.en{position:absolute;left:150px;right:150px;bottom:140px;text-align:center;direction:ltr;font-size:34px;color:#b9d3ec;line-height:1.35;font-family:Arial,sans-serif}
.bar{position:absolute;left:120px;right:120px;bottom:96px;height:10px;background:rgba(255,255,255,.15);border-radius:6px;direction:ltr}
.bar i{display:block;height:100%;background:#ff8a3d;border-radius:6px}
.by{position:absolute;bottom:62px;left:0;right:0;text-align:center;font-size:22px;color:#6f93b5;direction:ltr;display:none}
.pic{position:absolute;left:130px;top:230px;width:640px;height:520px;border-radius:18px;background:#0b1c30 center/contain no-repeat;border:2px solid rgba(255,255,255,.25)}.cr{position:absolute;left:130px;top:760px;width:640px;font-size:20px;color:#8fb0cf;direction:ltr;font-family:Arial,sans-serif}.ar.w{left:830px}.big{font-size:104px;font-weight:800;direction:rtl;text-align:center;line-height:1.5}
.sub{font-size:40px;color:#9fc4e6;direction:ltr;text-align:center;margin-top:24px;font-family:Arial,sans-serif}
.card{position:absolute;inset:60px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:0 160px}
.src{font-size:30px;color:#cfe3f7;direction:ltr;text-align:left;margin-top:16px;word-break:break-all;font-family:Arial,sans-serif}
"""

def page(body, fontdir):
    return f"<!doctype html><meta charset=utf-8><style>{CSS.replace('FONTDIR', fontdir.replace(os.sep,'/'))}</style><body>{body}"

def scene_html(heading_ar, heading_en, ar, en, pct, n, pic=None):
    size = 84 if len(ar) < 70 else 68 if len(ar) < 130 else 56 if len(ar) < 220 else 46
    ens = html.escape(en if len(en) < 260 else en[:257] + "...")
    return (f"<div class=board></div><div class=tag>{html.escape(heading_ar)}</div>"
            f"<div class=tagen>{html.escape(heading_en)}</div>"
            + (f"<div class=pic style=\"background-image:url('{__import__('pathlib').Path(pic['path']).as_uri()}')\"></div><div class=cr>{html.escape(pic['credit'])}</div>" if pic else "") +
            f"<div class='ar{' w' if pic else ''}' style='font-size:{int(size*0.8) if pic else size}px'><div>{html.escape(ar)}</div></div>"
            f"<div class=en>{ens}</div><div class=bar><i style='width:{pct:.1f}%'></i></div>")

def shot(browser, html_text, out, tmp):
    if os.path.exists(out): return
    hp = os.path.join(tmp, "f.html"); open(hp, "w", encoding="utf-8").write(html_text)
    cmd = [browser, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
           "--force-device-scale-factor=1", f"--window-size={W},{H+140}", "--virtual-time-budget=3000",
           f"--screenshot={out}", "file:///" + hp.replace(os.sep, "/").lstrip("/")]
    subprocess.run(cmd, capture_output=True, timeout=90)
    if not os.path.exists(out): sys.exit("Frame rendering failed (browser produced no image).")

def clip(png, mp3, out, d):
    if os.path.exists(out): return
    fr = int(d * 25) + 1
    vf = (f"crop={W}:{H}:0:0,scale=2400:-2,zoompan=z='min(zoom+0.00035,1.07)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s={W}x{H}:fps=25,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-i", mp3, "-vf", vf,
        "-af", "apad=pad_dur=0.4", "-t", f"{d:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", out], check=True)

def srt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--topic", help="English Wikipedia article title")
    g.add_argument("--input", help="your own English script (.txt)")
    g.add_argument("--url", help="web article URL")
    ap.add_argument("--out", default="output")
    ap.add_argument("--voice", default="ar-EG-SalmaNeural", help="ar-EG-ShakirNeural, ar-SA-HamedNeural, ar-SA-ZariyahNeural")
    ap.add_argument("--rate", default="-5%", help="speech speed, e.g. -10%% or +5%%")
    ap.add_argument("--max-scenes", type=int, default=8)
    ap.add_argument("--images", action="store_true", help="show the Wikipedia article's own free-licensed pictures, credited (needs --topic)")
    ap.add_argument("--no-video", action="store_true", help="stop after translation (edit script.ar.json, run again)")
    a = ap.parse_args()

    out = os.path.join(ROOT, a.out); work = os.path.join(out, "work"); os.makedirs(work, exist_ok=True)
    if a.topic: title, scenes, sources = from_wikipedia(a.topic, a.max_scenes); kind = "Wikipedia (CC BY-SA 4.0)"
    elif a.input: title, scenes, sources = from_file(a.input); kind = "own script"
    else: title, scenes, sources = from_url(a.url, a.max_scenes); kind = "web article"
    if not scenes: sys.exit("No usable text found.")
    sents = [(i, s) for i, sc in enumerate(scenes) for s in sc["sentences"]]
    log(f"{title}: {len(scenes)} scenes, {len(sents)} sentences")

    # translation, editable: output/script.ar.json is reused if it exists, so you can fix any line by hand
    tpath = os.path.join(out, "script.ar.json")
    if os.path.exists(tpath):
        log("Using your edited", tpath); tr = json.load(open(tpath, encoding="utf-8"))
    else:
        gl = load_glossary()
        heads = translate_all([sc["heading"] for sc in scenes], gl)
        body = translate_all([s for _, s in sents], gl)
        tr = {"title_ar": translate_all([title], gl)[0], "headings": heads, "sentences": body}
        json.dump(tr, open(tpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if not os.path.exists(os.path.join(out, "review.md")) or not os.path.exists(tpath + ".reviewed"):
        write_review(out, [x for _, x in sents], tr["sentences"]); open(tpath + ".reviewed", "w").write("1")
    if a.no_video: log("Translation saved to", tpath, "- review it, then run again."); return

    browser = find_browser(); fontdir = ensure_fonts()
    pics = article_images(title, work) if (a.images and a.topic) else []
    if a.images: log(f'{len(pics)} free images found')
    used = {}
    total = len(sents); clips = []; t = 0.0; srt_ar = []; srt_en = []; chapters = []; last_scene = -1
    for n, (si, en) in enumerate(sents):
        ar = tr["sentences"][n]; mp3 = os.path.join(work, f"a{n:03}.mp3")
        asyncio.run(_tts(ar, a.voice, mp3, a.rate))
        d = dur(mp3) + 0.4
        png = os.path.join(work, f"f{n:03}.png")
        shot(browser, page(scene_html(tr["headings"][si], scenes[si]["heading"], ar, en, 100 * n / total, n, (pics[si % len(pics)] if pics else None)), fontdir), png, work)
        mp4 = os.path.join(work, f"c{n:03}.mp4"); clip(png, mp3, mp4, d)
        clips.append(mp4)
        srt_ar.append(f"{n+1}\n{srt_time(t)} --> {srt_time(t+d-0.1)}\n{ar}\n")
        srt_en.append(f"{n+1}\n{srt_time(t)} --> {srt_time(t+d-0.1)}\n{en}\n")
        if si != last_scene: chapters.append((t, tr["headings"][si])); last_scene = si
        t += d; log(f"  {n+1}/{total} {d:.1f}s")

    # intro + outro cards (spoken so the video is self-contained)
    today = datetime.date.today().isoformat()
    intro_t = f"{tr['title_ar']}"; outro_t = "المصدر والترجمة"
    cards = []
    for name, body, speech in [
        ("intro", f"<div class=card><div class=big>{html.escape(intro_t)}</div><div class=sub>{html.escape(title)}</div><div class=sub>{BYLINE}</div></div>", tr["title_ar"]),
        ("outro", "<div class=card><div class=big>" + outro_t + "</div>" + "".join(f"<div class=src>{html.escape(s)}</div>" for s in sources) +
                  f"<div class=src>Source type: {html.escape(kind)}. Machine translation to Arabic. Checked {today}.</div><div class=sub>{BYLINE}</div></div>", "المصدر مكتوب على الشاشة. الترجمة آلية.")]:
        mp3 = os.path.join(work, f"{name}.mp3"); asyncio.run(_tts(speech, a.voice, mp3, a.rate))
        d = dur(mp3) + 1.2; png = os.path.join(work, f"{name}.png")
        shot(browser, page("<div class=board></div>" + body, fontdir), png, work)
        mp4 = os.path.join(work, f"{name}.mp4"); clip(png, mp3, mp4, d); cards.append((mp4, d))
    intro, outro = cards
    # shift subtitles by intro length
    off = intro[1]
    def shift(blocks):
        res = []
        for b in blocks:
            i, tt, *txt = b.strip().split("\n")
            x, y = tt.split(" --> ")
            def p(z): h, m, rest = z.split(":"); s, ms = rest.split(","); return int(h)*3600+int(m)*60+int(s)+int(ms)/1000
            res.append(f"{i}\n{srt_time(p(x)+off)} --> {srt_time(p(y)+off)}\n" + "\n".join(txt) + "\n")
        return res
    open(os.path.join(out, "subtitles.ar.srt"), "w", encoding="utf-8").write("\n".join(shift(srt_ar)))
    open(os.path.join(out, "subtitles.en.srt"), "w", encoding="utf-8").write("\n".join(shift(srt_en)))

    lst = os.path.join(work, "list.txt")
    open(lst, "w").write("".join(f"file '{os.path.basename(c)}'\n" for c in [intro[0]] + clips + [outro[0]]))
    final = os.path.join(out, "video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    "-movflags", "+faststart", final], check=True, cwd=work)
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",os.path.join(work,"intro.png"),"-vf",f"crop={W}:{H}:0:0",os.path.join(out,"thumbnail.png")],check=True)

    def ts(x):
        x = int(x + off); return f"{x//60}:{x%60:02}"
    desc = [tr["title_ar"], "", "فيديو تعليمي مترجم إلى العربية.", "", "الفصول:", "0:00 المقدمة"]
    desc += [f"{ts(c)} {h}" for c, h in chapters]
    if pics: desc += ["", "Images:"] + sorted({p["credit"] + " " + p["page"] for si in range(len(scenes)) for p in [pics[si % len(pics)]]})
    desc += ["", "المصدر:"] + sources + [f"نوع المصدر: {kind}", "الترجمة آلية وقد تحتوي على أخطاء.", f"إعداد: {BYLINE}"]
    open(os.path.join(out, "youtube_description.txt"), "w", encoding="utf-8").write("\n".join(desc))
    open(os.path.join(out, "youtube_title.txt"), "w", encoding="utf-8").write(tr["title_ar"] + "\n")
    log("Done:", final, f"({(t+off+outro[1])/60:.1f} min)")

if __name__ == "__main__": main()
