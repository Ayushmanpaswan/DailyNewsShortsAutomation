"""Cinematic, source-photo-led explainer renderer (portrait)."""
import bisect
import math
from functools import lru_cache
import re

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from poster_generator import draw_line, fit_text, measure

W,H=1080,1920
WHITE="#f8f5ef"
GOLD="#ffcb65"
MID="#d3d9e3"
DIM="#91a1b2"
RED="#dc2e43"
DARK="#060e1b"


def eased(t):
    t=max(0,min(1,t))
    return t*t*(3-2*t)


def text_block(draw,text,box,size,color=WHITE,align="left",bold=True,shadow=True):
    x0,y0,x1,y1=box
    size,lh,groups,used=fit_text([text],size,22,bold,x1-x0,y1-y0)
    y=y0+(y1-y0-used)/2+size
    for line in groups[0]:
        x=x0 if align=="left" else (x0+x1-measure(line,size,bold))/2
        draw_line(draw,line,x,y,size,bold,color,shadow)
        y+=lh


def shorten(value,limit):
    value=" ".join(str(value).split())
    if len(value)<=limit:
        return value
    prefix=value[:limit-1]
    return (prefix.rsplit(" ",1)[0] if " " in prefix else prefix)+"…"


def fit_hero(photo,size,scene):
    # Use a close-up only for the landing objective; otherwise preserve wider
    # context. The source remains credited even when the camera crops in.
    width,height=photo.size
    if scene==2 and width/height>.75:
        # The historical lander picture has the lander in the upper-left.
        # This is a framing choice for this exact demo, not an AI reconstruction.
        photo=photo.crop((int(width*.08),int(height*.11),int(width*.80),int(height*.83)))
    rgb=photo.convert("RGB")
    return ImageOps.fit(rgb,size,method=Image.Resampling.LANCZOS,centering=(.43,.37))


class CinematicRenderer:
    def __init__(self,script,timing,photos,demo,scenes,caption_groups):
        self.script,self.timing,self.demo=script,timing,demo
        self.scenes=scenes; self.scene_starts=[s[0] for s in scenes]
        self.groups=caption_groups;self.group_starts=[g[0]["start"] for g in self.groups]
        self.duration=timing["duration_seconds"]
        self.photos={}
        self.is_graphic=not photos
        for key,path in photos.items():
            with Image.open(path) as original:
                self.photos[key]=ImageOps.exif_transpose(original).convert("RGBA")
        self.hero_height=1390
        self.fade=Image.new("L",(W,self.hero_height))
        # A full-bleed archival photo softly dissolves into the editorial canvas.
        rows=[]
        for y in range(self.hero_height):
            a=round(255*eased(y/180)*(1-eased((y-725)/665)))
            rows.extend([a]*W)
        self.fade.putdata(rows)
        self.rover=self.photos.get("rover")
        self.rover_base=ImageOps.contain(self.rover,(1000,880),method=Image.Resampling.LANCZOS) if self.rover is not None else None

    @lru_cache(maxsize=10)
    def hero(self,index):
        _,_,key=self.scenes[index]
        # Retain real photographic color/monochrome, only a restrained cool grade.
        src=fit_hero(self.photos[key],(W+240,self.hero_height+260),index if self.demo else -1)
        src=ImageEnhance.Contrast(src).enhance(1.08)
        return Image.blend(src,Image.new("RGB",src.size,"#102238"),.10)

    @lru_cache(maxsize=10)
    def base(self,index):
        _,_,key=self.scenes[index]
        frame=Image.new("RGB",(W,H),DARK)
        # An angular blue studio glow is original graphic design, not fabricated imagery.
        d=ImageDraw.Draw(frame)
        for y in range(H):
            u=y/H
            color=(round(7+8*math.sin(math.pi*u)),round(14+20*math.sin(math.pi*u)),round(27+28*math.sin(math.pi*u)))
            d.line((0,y,W,y),fill=color)
        if key=="rover":
            # Tech-like fine grid, restrained radial rings behind the actual illustration.
            for x in range(45,W,80):
                d.line((x,225,x,1200),fill="#152b43",width=1)
            for y in range(225,1200,80):
                d.line((0,y,W,y),fill="#152b43",width=1)
            d.ellipse((130,320,970,1160),outline="#203d5b",width=2)
            d.ellipse((210,400,890,1080),outline="#1c3047",width=2)
            d.arc((135,325,965,1155),12,94,fill="#9f7135",width=3)
        # Bottom treatment avoids another enclosed subtitle card.
        d.polygon([(0,1738),(1080,1652),(1080,1920),(0,1920)],fill="#0c1727")
        d.polygon([(0,1800),(1080,1714),(1080,1725),(0,1811)],fill="#8a2034")
        d.polygon([(0,1800),(430,1766),(430,1773),(0,1807)],fill="#d3a44b")
        return frame

    @lru_cache(maxsize=10)
    def header(self,index):
        img=Image.new("RGBA",(W,240),(0,0,0,0))
        d=ImageDraw.Draw(img)
        d.polygon([(0,0),(350,0),(192,33),(0,33)],fill=RED)
        # Brand is compact and legible; historical identifier prevents presenting old news as current.
        d.rounded_rectangle((55,58,123,126),15,fill="#b71930",outline="#f1a562",width=2)
        text_block(d,"NA",(58,61,120,119),30,WHITE,"center",True,False)
        draw_line(d,"NEWS & AWARENESS",144,91,36,True,WHITE,True)
        draw_line(d,"EXPLAINER",146,123,20,True,GOLD)
        date="2023  /  ARCHIVE" if self.demo or self.script["story"].get("category") == "ऐतिहासिक विज्ञान" else "NEWS UPDATE"
        draw_line(d,date,1024-measure(date,24,True),91,24,True,WHITE)
        d.line((56,159,1024,159),fill="#bda474",width=2)
        return img

    @lru_cache(maxsize=10)
    def title_overlay(self,index):
        _,title,key=self.scenes[index]
        img=Image.new("RGBA",(W,420),(0,0,0,0))
        d=ImageDraw.Draw(img)
        # Small editorial kicker above the oversized headline.
        if self.demo:
            labels=[
                ("चंद्रयान-3","आखिर क्यों?",None),
                ("सिर्फ लैंडिंग नहीं","तीन बड़े लक्ष्य",None),
                ("पहला लक्ष्य","सुरक्षित लैंडिंग",1),
                ("दूसरा लक्ष्य","चाँद पर रोवर",2),
                ("तीसरा लक्ष्य","वैज्ञानिक प्रयोग",3),
                ("चंद्रयान-3","आपकी क्या राय है?",None),
            ]
            kicker,headline,step=labels[index]
        else:
            kicker = {0:self.script["story"].get("category") or "देश-दुनिया", 1:"मुख्य खबर",
                      2:f"स्रोत: {self.script['story']['publisher']}", 3:"आगे क्या?"}.get(index,"खबर")
            kicker = shorten(kicker, 40)
            headline,step=shorten(title, 120),None
        # An accent line and compact kicker give the scene a documentary chapter feel.
        d.rectangle((57,32,67,101),fill=RED)
        text_block(d,kicker,(86,28,1024,105),44,GOLD,"left",True)
        text_block(d,headline,(55,109,1024,276),98 if index==0 else 85,WHITE,"left",True)
        d.line((60,287,1016,287), fill="#627080",width=2)
        d.line((60,287,234 if step is None else 60+int(956*step/3),287),fill="#e4ad50",width=5)
        if self.demo and index in (1,2,3,4):
            for idx,label in enumerate(("लैंडिंग","रोवर","विज्ञान"),1):
                x=60+(idx-1)*322
                selected=step==idx
                col=GOLD if selected else MID
                d.ellipse((x,321,x+11,332),fill=col)
                draw_line(d,label,x+23,344,32,True,col)
        elif self.demo and index==0:
            draw_line(d,"चाँद तक पहुँचने की कहानी",60,344,32,False,MID)
        return img

    @lru_cache(maxsize=220)
    def caption(self,index,active):
        group=self.groups[index]
        img=Image.new("RGBA",(W,250),(0,0,0,0))
        d=ImageDraw.Draw(img)
        for size in range(70,39,-1):
            lines=[[]]
            for k,w in enumerate(group):
                trial=" ".join([x[1] for x in lines[-1]]+[w["text"]])
                if lines[-1] and measure(trial,size,True)>875:
                    lines.append([])
                lines[-1].append((k,w["text"]))
            if len(lines)<=2 and all(measure(" ".join(w for _,w in line),size,True)<=875 for line in lines):
                break
        lh=round(size*1.46)
        y=(250-lh*len(lines))/2+size
        for line in lines:
            # No frame: only the spoken word gets an amber marker.
            space=measure(" ",size,True)+5
            length=sum(measure(w,size,True) for _,w in line)+space*(len(line)-1)
            x=(W-length)/2
            for k,text in line:
                width=measure(text,size,True)
                if k==active:
                    d.rounded_rectangle((int(x-9),int(y-size*.88),int(x+width+9),int(y+size*.23)),
                                        radius=12,fill="#ffca63")
                    draw_line(d,text,x,y,size,True,"#101826",False)
                else:
                    draw_line(d,text,x,y,size,True,WHITE,True)
                x+=width+space
            y+=lh
        return img

    @lru_cache(maxsize=10)
    def footer(self,index):
        _,_,key=self.scenes[index]
        img=Image.new("RGBA",(W,180),(0,0,0,0))
        d=ImageDraw.Draw(img)
        if self.demo:
            description="ISRO / GODL-India • प्रज्ञान रोवर का चित्र" if key=="rover" else "ISRO / GODL-India • विक्रम लैंडर की ऐतिहासिक फोटो"
        elif self.is_graphic:
            description="मूल व्याख्यात्मक ग्राफिक • घटना की फोटो नहीं"
        else:
            story=self.script["story"]
            # Long Commons license URLs belong in the accompanying attribution
            # report and video description, not an unreadably tiny footer.
            author=shorten(story.get("image_author") or "मूल लाइसेंस धारक", 38)
            license_name=shorten(story.get("image_license") or "लाइसेंस देखें", 30)
            description=f"संदर्भ फोटो: {author} • {license_name}"
        text_block(d,description,(56,0,1024,65),26,MID,"center",False,False)
        text_block(d,"@news_and_awareness",(56,68,1024,132),35,WHITE,"center",True,False)
        return img

    @lru_cache(maxsize=10)
    def graphic(self,index):
        """A designed, source-derived editorial scene, never a substitute photo."""
        img=Image.new("RGBA",(W,960),(0,0,0,0))
        d=ImageDraw.Draw(img)
        for x in range(60,1040,80):
            d.line((x,20,x,890),fill="#203248",width=1)
        for y in range(20,890,80):
            d.line((60,y,1020,y),fill="#203248",width=1)
        d.rounded_rectangle((60,55,1020,842),radius=40,fill="#101e30",outline="#4c637a",width=2)
        d.rectangle((60,110,70,780),fill=RED)
        story=self.script["story"]
        role=("hook","reveal","explanation","ending")[min(index,3)]
        sections={x["role"]:x["text"] for x in self.script["sections"]}
        headline=story["headline"]
        is_road=bool(re.search(r"एक्सप्रेसवे|हाईवे|सड़क|राजमार्ग",headline))
        is_rail=bool(re.search(r"बुलेट ट्रेन|रेलवे|मेट्रो|रेलमार्ग",headline))
        if is_road or is_rail:
            # Each scene has its own source-aligned visual. Any number or
            # location displayed must occur explicitly in the selected source.
            for y in range(280,680,35):
                d.line((110,y,970,y),fill="#1d3046",width=1)
            length=re.search(r"(\d{2,4})\s*(?:KM|किमी|किलोमीटर)\s*(?:हिस्सा|कुल|भाग)?\s*(?:खुला|चालू)",headline,re.I)
            year=re.search(r"(?<!\d)(20\d{2})(?!\d)", headline)
            fact=sections["explanation"]
            has_pair=is_road and "गुजरात" in fact and "मध्य प्रदेश" in fact and "कनेक्टिविटी" in fact
            if index==1 and length:
                text_block(d,length.group(1)+" किमी",(100,195,980,475),160,WHITE,"center",True)
                text_block(d,"रिपोर्ट में चालू हिस्सा",(100,485,980,615),62,GOLD,"center",True)
                label="आंकड़ा स्रोत की रिपोर्ट से"
            elif index==2 and has_pair:
                for label_text,x0,x1 in (("गुजरात",110,510),("मध्य प्रदेश",570,970)):
                    d.rounded_rectangle((x0,285,x1,525),radius=24,fill="#20394e",outline="#7891aa",width=3)
                    text_block(d,label_text,(x0+16,300,x1-16,510),55,WHITE,"center",True)
                d.line((515,405,565,405),fill=GOLD,width=7)
                text_block(d,"संपर्क बेहतर होने की उम्मीद",(110,550,970,650),56,GOLD,"center",True)
                label="संबंध का चित्रण • भौगोलिक मानचित्र नहीं"
            elif index==3 and year:
                text_block(d,year.group(1),(100,185,980,465),175,WHITE,"center",True)
                text_block(d,"रिपोर्ट में संभावित समय",(110,490,970,610),56,GOLD,"center",True)
                label="समय की पुष्टि आधिकारिक स्रोत से करें"
            else:
                if is_road:
                    d.polygon([(440,275),(640,275),(940,680),(140,680)],fill="#26374a",outline="#8095ad",width=3)
                    for cx in (505,575):
                        for y in range(315,680,64):
                            k=(y-275)/405
                            dx=(cx-540)*(1+k*2)
                            d.line((540+dx,y,540+dx*1.12,y+35),fill="#f8d170",width=5)
                else:
                    for x in (400,680):
                        d.line((540+(x-540)*.30,275,x,680),fill="#a0b1c3",width=8)
                    for y in range(300,680,37):
                        k=(y-275)/405
                        d.line((540-150*k,y,540+150*k,y),fill="#576e81",width=6)
                topic="सड़क संपर्क" if is_road else "रेल संपर्क"
                text_block(d,topic,(110,115,970,240),88,WHITE,"center",True)
                label="प्रतीकात्मक ग्राफिक • वास्तविक मार्ग नहीं"
            text_block(d,label,(110,688,970,735),27,GOLD,"center",False)
        else:
            # Show a source-topic highlight rather than copying the headline
            # into both the hero panel and headline overlay on the same screen.
            context=sections[role] if index==2 else headline
            if index==2:
                context=context.split("।")[0]+"।"
            text_block(d,shorten(context,140),(105,220,965,695),78,WHITE,"left",True)
            text_block(d,"स्रोत पर आधारित",(105,110,970,205),42,GOLD,"left",True)
        d.line((108,740,970,740),fill="#607287",width=2)
        text_block(d,"स्रोत: "+story["publisher"],(108,750,970,826),32,MID,"left",False)
        return img

    def frame(self,t):
        index=max(0,bisect.bisect_right(self.scene_starts,t)-1)
        start,title,key=self.scenes[index]
        end=self.scenes[index+1][0] if index+1<len(self.scenes) else self.duration
        p=eased((t-start)/max(.1,end-start))
        elapsed=t-start
        frame=self.base(index).copy()
        if self.is_graphic:
            panel=self.graphic(index)
            offset=round((1-eased(elapsed/.45))*30)
            frame.paste(panel,(0,185+offset),panel)
        elif key=="rover" and self.rover_base is not None:
            # Pan a genuine technical diagram as a floating visual on a studio background.
            z=.94+.09*p
            size=(int(self.rover_base.width*z),int(self.rover_base.height*z))
            pic=self.rover_base.resize(size,Image.Resampling.BICUBIC)
            x=(W-size[0])//2+int((p-.5)*30)
            y=254+(840-size[1])//2+int((.5-p)*24)
            frame.paste(pic,(x,y),pic)
        else:
            src=self.hero(index)
            # Smooth controlled camera motion; hook begins with a short punch-in.
            z=1+.075*p+.025*eased(elapsed/.6) if index==0 else 1+.075*p
            cw,ch=W/z,self.hero_height/z
            cx=src.width/2+(-1 if index%2 else 1)*(p-.5)*74
            cy=src.height/2-(p-.5)*28
            pic=src.transform((W,self.hero_height),Image.Transform.EXTENT,
                             (cx-cw/2,cy-ch/2,cx+cw/2,cy+ch/2),
                             resample=Image.Resampling.BILINEAR)
            frame.paste(pic,(0,0),self.fade)
        # Seamless headers, source credits and typography; title eases upward on scene changes.
        hd=self.header(index)
        frame.paste(hd,(0,0),hd)
        title_img=self.title_overlay(index)
        shift=round(48*(1-eased(elapsed/.35)))
        frame.paste(title_img,(0,987+shift),title_img)
        groupidx=max(0,bisect.bisect_right(self.group_starts,t)-1)
        group=self.groups[groupidx]
        active=-1
        for i,word in enumerate(group):
            if word["start"]<=t<word["end"]+.04:
                active=i
        caption=self.caption(groupidx,active)
        frame.paste(caption,(0,1350),caption)
        footer=self.footer(index)
        frame.paste(footer,(0,1600),footer)
        d=ImageDraw.Draw(frame)
        # Timeline is part of the channel visual identity, not a bulky player control.
        d.line((56,1762,1024,1762),fill="#324153",width=3)
        d.line((56,1762,max(57,56+int(968*t/self.duration)),1762),fill="#efb04d",width=5)
        for marker in self.scene_starts[1:]:
            x=56+round(968*marker/self.duration)
            d.line((x,1756,x,1768),fill="#c3bcc0",width=2)
        # A narrow transition accent sweeps across the header at a new spoken scene.
        if elapsed<.28:
            sweep=round(970*eased(elapsed/.28))
            d.line((55,159,55+sweep,159),fill="#ffd77c",width=5)
        return frame

