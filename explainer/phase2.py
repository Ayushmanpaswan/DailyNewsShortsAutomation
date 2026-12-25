"""Create a historical or source-backed explainer preview. Never publishes."""
import argparse
import bisect
import json
import math
import random
import re
import subprocess
import tempfile
import urllib.request
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from poster_generator import draw_line, fit_text, measure, rounded_gradient, gradient

ROOT = Path(__file__).resolve().parents[1]
W, H, FPS = 1080, 1920, 30
HERO = (60, 332, 1020, 1150)
GOLD, WHITE, MUTED = "#ffdd75", "#f5f5f5", "#abc0d7"
DEMO_SOURCES = {
    "lander": {
        "urls": ["https://upload.wikimedia.org/wikipedia/commons/f/fd/Chandrayaan3-landed.jpg",
                 "https://upload.wikimedia.org/wikipedia/commons/6/63/Chandrayaan_3_lander.jpg"],
        "pages": ["https://commons.wikimedia.org/wiki/File:Chandrayaan3-landed.jpg",
                  "https://commons.wikimedia.org/wiki/File:Chandrayaan_3_lander.jpg"],
        "credit": "ISRO / GODL-India • 30 Aug 2023",
    },
    "rover": {
        "urls": ["https://upload.wikimedia.org/wikipedia/commons/5/5f/Chandrayaan-3_Pragyan_rover.png",
                 "https://www.isro.gov.in/media_isro/image/index/Chandrayaan3/Picture11.jpg.webp"],
        "pages": ["https://commons.wikimedia.org/wiki/File:Chandrayaan-3_Pragyan_rover.png",
                  "https://www.isro.gov.in/media_isro/image/index/Chandrayaan3/Picture11.jpg.webp"],
        "credit": "ISRO / GODL-India • रोवर का चित्र",
    },
}


def download_demo_photos(output):
    paths, sources = {}, []
    for key, spec in DEMO_SOURCES.items():
        for url, page in zip(spec["urls"], spec["pages"]):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "NewsAndAwarenessExplainer/1.0 (educational historical preview; github.com/Ayushmanpaswan/DailyNewsShortsAutomation)"})
                with urllib.request.urlopen(request, timeout=20) as response:
                    raw = response.read(10_000_001)
                if len(raw) > 10_000_000:
                    raise ValueError("Image exceeded safe size")
                path = output / f"{key}.image"
                path.write_bytes(raw)
                with Image.open(path) as image:
                    image.verify()
                with Image.open(path) as image:
                    if image.width < 300 or image.height < 240:
                        raise ValueError("Image dimensions too small")
                paths[key] = path
                sources.append({"image": key, "author": "Indian Space Research Organisation",
                                "license": "Government Open Data License - India (GODL-India)",
                                "source_url": page, "download_url": url,
                                "notes": "Historical photo/illustration; Commons licensing marked unreviewed; review before publication."})
                break
            except Exception as exc:
                print(f"Image attempt failed for {key}: {type(exc).__name__}: {exc}")
        if key not in paths:
            if key == "lander":
                raise RuntimeError("No valid historical lander image; do not substitute unrelated imagery.")
            # If the rover image is unavailable, keep the actual lander photo but
            # do not claim that it depicts the rover.
            print("Rover illustration unavailable; reusing the credited lander photograph.")
    return paths, sources


def normalize(word):
    return re.sub(r"[^\w\u0900-\u097f]", "", word).strip("।").casefold()


def word_at(words, keyword, default):
    for word in words:
        if normalize(word["text"]) == keyword:
            return word["start"]
    return default


def scenes_for(script, timing, has_rover):
    sections = {x["role"]: x for x in timing["sections"]}
    if script["mode"] != "editorial_natural_voice_demo":
        spoken = {s["role"]: s["text"] for s in script["sections"]}
        title = script["story"]["headline"]
        return [
            (sections["hook"]["start"], spoken["hook"], "lander"),
            (sections["reveal"]["start"], title, "lander"),
            (sections["explanation"]["start"], "अब तक की जानकारी", "lander"),
            (sections["ending"]["start"], "आधिकारिक जानकारी देखें" if script.get("sensitive") else "आपकी क्या राय है?", "lander"),
        ]
    words = timing["words"]
    return sorted([
        (0, "चंद्रयान-3 क्यों भेजा?", "lander"),
        (sections["reveal"]["start"], "मिशन के तीन लक्ष्य", "lander"),
        (word_at(words, "पहला", sections["explanation"]["start"]), "01  सुरक्षित लैंडिंग", "lander"),
        (word_at(words, "दूसरा", sections["explanation"]["start"] + 6), "02  चाँद पर रोवर", "rover" if has_rover else "lander"),
        (word_at(words, "तीसरा", sections["explanation"]["start"] + 12), "03  वैज्ञानिक प्रयोग", "rover" if has_rover else "lander"),
        (sections["ending"]["start"], "आप और क्या जानना चाहेंगे?", "lander"),
    ])


def caption_groups(words):
    groups, group = [], []
    for item in words:
        trial = " ".join(w["text"] for w in group + [item])
        if group and (len(group) >= 5 or len(trial) > 42 or item["role"] != group[-1]["role"]
                      or item["start"] - group[-1]["end"] > .5 or item["end"] - group[0]["start"] > 2.8):
            groups.append(group)
            group = []
        group.append(item)
    if group:
        groups.append(group)
    return groups


def centered(draw, text, box, size, fill=WHITE, bold=True):
    x0, y0, x1, y1 = box
    size, lh, groups, used = fit_text([text], size, 24, bold, x1-x0, y1-y0)
    y = y0 + (y1-y0-used)/2 + size
    for line in groups[0]:
        draw_line(draw, line, (x0+x1-measure(line,size,bold))/2, y, size, bold, fill, shadow=True)
        y += lh


def photo_canvas(path):
    with Image.open(path) as original:
        photo = ImageOps.exif_transpose(original).convert("RGBA")
    pw, ph = HERO[2]-HERO[0], HERO[3]-HERO[1]
    size = (pw+180, ph+180)
    # Preserve the whole central photo; mildly enlarged blurred backdrop for
    # nonmatching aspect ratios. A transparent source sits on a navy plate.
    flat = Image.new("RGB", photo.size, "#162944")
    flat.paste(photo, (0,0), photo.getchannel("A"))
    background = ImageOps.fit(flat, size, method=Image.Resampling.LANCZOS)
    background = ImageEnhance.Brightness(background.filter(ImageFilter.GaussianBlur(28))).enhance(.6)
    fg = ImageOps.contain(photo, (pw+75,ph+75), method=Image.Resampling.LANCZOS)
    background.paste(fg, ((size[0]-fg.width)//2,(size[1]-fg.height)//2),fg)
    return background


class Renderer:
    def __init__(self, script, timing, photos, demo):
        self.script, self.timing, self.demo = script, timing, demo
        self.scenes = scenes_for(script,timing,"rover" in photos)
        self.scene_starts = [x[0] for x in self.scenes]
        self.photos = {key: photo_canvas(path) for key,path in photos.items()}
        self.groups = caption_groups(timing["words"])
        self.group_starts = [g[0]["start"] for g in self.groups]
        self.duration = timing["duration_seconds"]
        self.pw, self.ph = HERO[2]-HERO[0], HERO[3]-HERO[1]
        self.mask = Image.new("L", (self.pw,self.ph))
        ImageDraw.Draw(self.mask).rounded_rectangle((0,0,self.pw-1,self.ph-1),26,fill=255)

    @lru_cache(maxsize=12)
    def plate(self, index):
        _, title, photo = self.scenes[index]
        frame = gradient((W,H), "#10233b", "#030914")
        d = ImageDraw.Draw(frame)
        # Restrained broadcast texture and gold signal accent.
        for y in range(120,1750,36):
            for x in range(10,W,36):
                if x<65 or x>1000:
                    d.ellipse((x,y,x+3,y+3), fill="#27415b")
        d.polygon([(0,0),(1080,0),(1080,115),(0,190)], fill="#830d20")
        d.polygon([(0,180),(1080,105),(1080,114),(0,189)], fill="#d9a337")
        d.ellipse((60,58,136,134),fill="#f3cd6d",outline="#ffecb0",width=3)
        centered(d,"NA",(64,62,132,130),33,"#501022")
        draw_line(d,"NEWS & AWARENESS",155,108,38,True,WHITE)
        centered(d,"2023 • EXPLAINER" if self.demo else "NEWS EXPLAINER",(715,50,1020,125),25,GOLD)
        d.rounded_rectangle((55,170,1025,305),radius=22,fill="#061729",outline="#b68a38",width=2)
        centered(d,title,(84,183,996,290),62,GOLD if index==0 else WHITE)
        rounded_gradient(frame,(53,325,1027,1157),"#ffe088","#9c641e",30,0)
        d=ImageDraw.Draw(frame)
        credit = ("ISRO / GODL-India • प्रज्ञान रोवर का चित्र" if photo=="rover"
                  else "ISRO / GODL-India • विक्रम लैंडर की ऐतिहासिक फोटो") if self.demo else "फोटो: मूल लाइसेंस धारक"
        centered(d,credit,(60,1162,1020,1220),27,MUTED,False)
        rounded_gradient(frame,(52,1230,1028,1560),"#152b48","#071321",30,3)
        d=ImageDraw.Draw(frame)
        d.rectangle((85,1260,145,1265),fill="#ffcf58")
        d.rectangle((85,1525,995,1528),fill="#284563")
        # Attribution is short and close to the imagery; full URL accompanies the asset.
        centered(d,"स्रोत: इसरो • ऐतिहासिक डेमो" if self.demo else f"स्रोत: {self.script['story']['publisher']}",
                 (65,1585,1015,1650),32,MUTED)
        centered(d,"@news_and_awareness",(85,1672,995,1726),36,WHITE)
        d.rounded_rectangle((80,1755,1000,1764),4,fill="#29344a")
        d.polygon([(0,1830),(1080,1768),(1080,1920),(0,1920)],fill="#5b0a18")
        d.polygon([(0,1830),(1080,1768),(1080,1780),(0,1842)],fill="#b77b29")
        return frame

    @lru_cache(maxsize=128)
    def caption_overlay(self, group_index, active):
        group=self.groups[group_index]
        img=Image.new("RGBA",(W,330),(0,0,0,0))
        draw=ImageDraw.Draw(img)
        # Wrap and center individual tokens with the active word in gold.
        for size in range(68,39,-1):
            lines=[[]]
            for k,w in enumerate(group):
                trial=" ".join([x[1] for x in lines[-1]]+[w["text"]])
                if lines[-1] and measure(trial,size,True)>860:
                    lines.append([])
                lines[-1].append((k,w["text"]))
            if len(lines)<=2 and all(measure(" ".join(w for _,w in line),size,True)<=860 for line in lines):
                break
        lh=round(size*1.38)
        y=(330-lh*len(lines))/2+size
        for line in lines:
            width=measure(" ".join(w for _,w in line),size,True)
            x=(W-width)/2
            for k,text in line:
                draw_line(draw,text,x,y,size,True,GOLD if k==active else WHITE,True)
                x+=measure(text+" ",size,True)
            y+=lh
        return img

    def frame(self,t):
        s=max(0,bisect.bisect_right(self.scene_starts,t)-1)
        start,title,key=self.scenes[s]
        end=self.scenes[s+1][0] if s+1<len(self.scenes) else self.duration
        p=max(0,min(1,(t-start)/max(.1,end-start)))
        frame=self.plate(s).copy()
        photo=self.photos[key]
        # Slow eased zoom/pan; every scene switches at the spoken transition.
        z=1+.07*(.5-.5*math.cos(math.pi*p))
        cw,ch=self.pw/z,self.ph/z
        cx=photo.width/2+(-1 if s%2 else 1)*(p-.5)*24
        cy=photo.height/2+(p-.5)*12
        pic=photo.transform((self.pw,self.ph),Image.Transform.EXTENT,(cx-cw/2,cy-ch/2,cx+cw/2,cy+ch/2),resample=Image.Resampling.BICUBIC)
        frame.paste(pic,HERO[:2],self.mask)
        # Quick opening/scene-change flash, kept subtle.
        if t-start<.18:
            flash=Image.new("RGB",pic.size,"#cdddf0")
            blended=Image.blend(pic,flash,max(0,.24*(1-(t-start)/.18)))
            frame.paste(blended,HERO[:2],self.mask)
        idx=max(0,bisect.bisect_right(self.group_starts,t)-1)
        group=self.groups[idx]
        active=-1
        for k,word in enumerate(group):
            if word["start"]<=t<word["end"]+.04:
                active=k
        overlay=self.caption_overlay(idx,active)
        frame.paste(overlay,(0,1230),overlay)
        d=ImageDraw.Draw(frame)
        d.rounded_rectangle((80,1755,max(84,80+round(920*t/self.duration)),1764),4,fill="#ffd36b")
        return frame


def make_bed(path, duration, starts):
    # Original synthesized, non-melodic ambient bed and soft transition cues.
    rate=24000
    t=np.arange(math.ceil(duration*rate),dtype=np.float64)/rate
    pad=.012*np.sin(2*np.pi*110*t)+.009*np.sin(2*np.pi*164.81*t+.5)+.006*np.sin(2*np.pi*220*t)
    pad*=.78+.22*np.sin(2*np.pi*.22*t)
    for start in starts:
        u=t-start
        active=(u>=0)&(u<.45)
        z=u[active]
        pad[active]+=.035*np.sin(2*np.pi*(120*z-35*z*z))*np.exp(-10*z)
    pad*=np.minimum(1,t/.25)*np.minimum(1,(duration-t).clip(0)/.8)
    pcm=(np.clip(pad,-1,1)*32767).astype("<i2")
    with wave.open(str(path),"wb") as out:
        out.setparams((1,2,rate,0,"NONE","not compressed"))
        out.writeframes(pcm.tobytes())


def render_video(renderer, narration, output, limit=None):
    duration=min(renderer.duration,limit) if limit else renderer.duration
    frames=math.ceil(duration*FPS)
    with tempfile.TemporaryDirectory(prefix="explainer-video-") as tmp:
        bed=Path(tmp)/"ambient.wav"
        make_bed(bed,duration,[s[0] for s in renderer.scenes])
        audio_mix=(
            "[1:a]aresample=48000,asplit=2[voice][sc];"
            "[2:a]aresample=48000,volume=0.30[bed];"
            "[bed][sc]sidechaincompress=threshold=0.03:ratio=4:attack=15:release=250[ducked];"
            "[voice][ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:latency=1[a]"
        )
        cmd=["ffmpeg","-hide_banner","-loglevel","error","-y",
             "-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","pipe:0",
             "-i",str(narration),"-i",str(bed),
             "-filter_complex",audio_mix,
             "-map","0:v","-map","[a]","-t",str(duration),"-c:v","libx264","-preset","veryfast","-crf","22",
             "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(output)]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
        try:
            for i in range(frames):
                proc.stdin.write(renderer.frame(i/FPS).tobytes())
            proc.stdin.close()
            code=proc.wait()
            if code:
                raise RuntimeError(f"FFmpeg exited {code}")
        except BaseException:
            proc.kill()
            proc.wait()
            output.unlink(missing_ok=True)
            raise
    print(f"Created {output} • {W}x{H} • {duration:.2f}s • {frames} frames")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,default=ROOT/"output"/"explainer_preview")
    p.add_argument("--output",type=Path,default=ROOT/"output"/"explainer_video_preview")
    p.add_argument("--demo",action="store_true")
    p.add_argument("--photo",type=Path)
    p.add_argument("--rover",type=Path)
    p.add_argument("--attribution-file",type=Path,help="Source attribution JSON for supplied local photographs")
    p.add_argument("--stills-only",action="store_true")
    p.add_argument("--style", choices=("cinematic","classic"), default="cinematic")
    p.add_argument("--limit-seconds",type=float)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    script=json.loads((args.input/"script.json").read_text(encoding="utf-8"))
    timing=json.loads((args.input/"word_timings.json").read_text(encoding="utf-8"))
    if args.demo and script["mode"]!="editorial_natural_voice_demo":
        p.error("Demo requires the reviewed natural voice script")
    sources=[]
    if args.photo:
        photos={"lander":args.photo}
        if args.rover:
            photos["rover"]=args.rover
    elif args.demo:
        photos,sources=download_demo_photos(args.output)
    else:
        p.error("Supply a verified, licensed source photo using --photo")
    if args.attribution_file:
        sources=json.loads(args.attribution_file.read_text(encoding="utf-8"))["photo_sources"]
    if args.style == "cinematic":
        from explainer.cinematic import CinematicRenderer
        renderer = CinematicRenderer(script, timing, photos, args.demo,
                                     scenes_for(script,timing,"rover" in photos), caption_groups(timing["words"]))
    else:
        renderer=Renderer(script,timing,photos,args.demo)
    for i,(start,_,_) in enumerate(renderer.scenes):
        renderer.frame(min(renderer.duration-.1,start+.7)).save(args.output/f"scene_{i+1:02}.jpg",quality=92)
    report={"preview_only":True,"story_source":script["story"]["source_url"],"photo_sources":sources,
            "music":"Original synthesized preview ambience and impact cues","resolution":[W,H],"fps":FPS,
            "scenes":renderer.scenes,"style":args.style}
    (args.output/"attribution.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    if not args.stills_only:
        render_video(renderer,args.input/"narration.mp3",args.output/"explainer_preview.mp4",args.limit_seconds)


if __name__=="__main__":
    main()
