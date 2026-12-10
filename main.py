import os, json, subprocess, asyncio, datetime, textwrap, re
import anthropic, edge_tts
from PIL import Image, ImageDraw, ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

W, H = 1920, 1080
VOICE = "hi-IN-MadhurNeural"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
OUT = "out"; os.makedirs(OUT, exist_ok=True)

def pick_topic():
    topics = [t.strip() for t in open("topics.txt", encoding="utf-8") if t.strip()]
    slot = int(os.environ.get("SLOT", "0"))
    n = datetime.date.today().toordinal() * 2 + slot
    return topics[n % len(topics)]

def make_script(topic):
    c = anthropic.Anthropic()
    prompt = f"""Tum CivilBillingAcademy YouTube channel ke teacher ho. Topic: "{topic}".
Hinglish (Roman script, Hindi+English mix) me 8-10 minute ki educational video script likho
(kul lagbhag 1300-1500 words narration). Civil engineering/billing me sahi, practical, Indian
standards (IS codes, CPWD/PWD practice) ke hisaab se. Agar koi number/rate pakka nahi pata to
"site/SOR ke hisaab se" bolo, galat figure mat banao. Ek solved example zaroor do.
Sirf valid JSON return karo, is format me:
{{"title": "catchy YouTube title (max 90 chars)", "description": "3-4 line description + hashtags",
"tags": ["..."], "slides": [{{"heading": "short heading", "bullets": ["max 4 short points"], "narration": "is slide ka bolne wala text (100-150 words)"}}] }}
10 se 12 slides rakho: intro, concept, steps, formula, solved example, common mistakes, summary, outro
(outro me subscribe karne ko bolo)."""
    r = c.messages.create(model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6"),
                          max_tokens=8000, messages=[{"role": "user", "content": prompt}])
    txt = r.content[0].text
    txt = txt[txt.index("{"): txt.rindex("}") + 1]
    return json.loads(txt)

def draw_slide(i, heading, bullets, path):
    img = Image.new("RGB", (W, H), (16, 42, 67))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=(255, 179, 0))
    d.text((80, 50), "CivilBillingAcademy", font=ImageFont.truetype(FONT_B, 40), fill=(255, 179, 0))
    hf = ImageFont.truetype(FONT_B, 76)
    y = 170
    for line in textwrap.wrap(heading, 32):
        d.text((80, y), line, font=hf, fill="white"); y += 95
    y += 40
    bf = ImageFont.truetype(FONT_R, 52)
    for b in bullets[:4]:
        for j, line in enumerate(textwrap.wrap(b, 52)):
            d.text((120 if j == 0 else 160, y), ("• " if j == 0 else "") + line, font=bf, fill=(220, 230, 240)); y += 68
        y += 22
    img.save(path)

async def tts(text, path):
    await edge_tts.Communicate(text, VOICE, rate="-5%").save(path)

def dur(path):
    o = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "default=nw=1:nk=1", path])
    return float(o)

def build_video(slides):
    segs = []
    for i, s in enumerate(slides):
        png, mp3, seg = f"{OUT}/s{i}.png", f"{OUT}/s{i}.mp3", f"{OUT}/s{i}.mp4"
        draw_slide(i, s["heading"], s["bullets"], png)
        asyncio.run(tts(s["narration"], mp3))
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-i", mp3,
            "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "24",
            "-c:a", "aac", "-b:a", "160k", "-shortest", seg])
        segs.append(seg)
    with open(f"{OUT}/list.txt", "w") as f:
        for s in segs: f.write(f"file '{os.path.basename(s)}'\n")
    final = f"{OUT}/final.mp4"
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                           "-i", f"{OUT}/list.txt", "-c", "copy", final])
    return final

def upload(path, meta):
    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token")
    yt = build("youtube", "v3", credentials=creds)
    body = {"snippet": {"title": meta["title"][:100], "description": meta["description"],
                        "tags": meta.get("tags", [])[:15], "categoryId": "27",
                        "defaultLanguage": "hi"},
            "status": {"privacyStatus": os.environ.get("PRIVACY", "private"),
                       "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    print("Uploaded:", resp["id"])

if __name__ == "__main__":
    topic = pick_topic(); print("Topic:", topic)
    meta = make_script(topic)
    print("Title:", meta["title"])
    video = build_video(meta["slides"])
    print("Duration (min):", round(dur(video) / 60, 1))
    upload(video, meta)
