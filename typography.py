"""Conservative character-range formatting from scan geometry / source PDF.

Ranges refer to the exact OCR paragraph text, not the visual or source order.
Unknown formatting is left ordinary rather than fabricated.
"""
import re, statistics
from PIL import ImageOps

def _location(block, token, cursor):
    if not token:return None
    at=block.find(token,cursor)
    if at<0 or at-cursor>100:return None
    return at,at+len(token)

def _runs(positions, flags, text):
    """Merge neighboring styled words, requiring a group for estimated fonts."""
    groups=[]
    for pos,style in zip(positions,flags):
        if not pos or not style:continue
        a,b=pos
        if groups and groups[-1][1]==style and a-groups[-1][0]['end']<=3 and not text[groups[-1][0]['end']:a].strip():
            groups[-1][0]['end']=b;groups[-1][2]+=1
        else:groups.append([{'start':a,'end':b,**style},style,1])
    return [g[0] for g in groups if g[2]>=2]

def _weight(im,v):
    if v.w<5 or v.h<6:return 0
    crop=im.crop((v.x,v.y,v.x+v.w,v.bottom)).convert("L")
    hist=crop.histogram()
    return sum(hist[:145])/max(1,crop.width*crop.height)

def _underlined(im,v):
    if v.h<8 or v.w<v.h*.9:return False
    # A thin nearly continuous line just below a word, not a descender.
    x0,x1=max(0,v.x+1),min(im.width,v.x+v.w-1)
    if x1-x0<6:return False
    px=im.load(); counts=[]
    for y in range(max(0,v.bottom-1),min(im.height,v.bottom+max(2,int(v.h*.20)))):
        counts.append(sum(px[x,y]<145 for x in range(x0,x1))/(x1-x0))
    return bool(counts and max(counts)>.78 and sum(x>.78 for x in counts)<=max(2,int(v.h*.10)))

def _slant(im,v):
    values=[]
    for glyph,x0,y0,x1,y1 in v.chars:
        # Stem-dominated glyphs only. Need a repeated slant, not the
        # natural shape of a single non-vertical letter.
        if glyph not in "IlHhklıi" or y1-y0<10 or x1-x0<3:continue
        if not(0<=x0<x1<=im.width and 0<=y0<y1<=im.height):continue
        a=im.crop((x0,y0,x1,y1));pix=a.load();w,h=a.size
        def centroid(start,end):
            xs=[x for y in range(start,end) for x in range(w) if pix[x,y]<145]
            return statistics.mean(xs) if xs else None
        top=centroid(int(h*.18),max(int(h*.18)+1,int(h*.38)));bottom=centroid(int(h*.62),max(int(h*.62)+1,int(h*.82)))
        if top is not None and bottom is not None:values.append((top-bottom)/max(1,h*.44))
    return values

def scan_styles(im,lines,blocks):
    im=im.convert("L")
    words=[v for l in lines for v in l.words if v.conf>=70 and len(re.findall(r"[^\W\d_]",v.text))>=3 and v.h>=8]
    if len(words)<12:return
    median_h=statistics.median(v.h for v in words)
    sample=[_weight(im,v) for v in words if .72*median_h<=v.h<=1.4*median_h]
    if len(sample)<10:return
    typical=statistics.median(sample)
    if typical<.06:return
    for b in blocks:
        if b.get("style") not in ("normal","quote","list","verse","heading","subheading"):continue
        a,y,d,e=b["rect"];text=b["text"];pos=[];flags=[];cursor=0
        for l in lines:
            if not y-.005<=(l.y+l.bottom)/2/im.height<=e+.005:continue
            for v in l.words:
                if not a-.01<=(v.x+v.w/2)/im.width<=d+.01:continue
                match=_location(text,v.text,cursor)
                if not match:continue
                cursor=match[1];style={}
                if v.conf>=70 and sum(ch.isalpha() for ch in v.text)>=3:
                    if .72*median_h<=v.h<=1.4*median_h and _weight(im,v)>max(typical*1.29,typical+.055):style["bold"]=True
                    slopes=_slant(im,v)
                    if len(slopes)>=2 and min(slopes)>.12 and statistics.median(slopes)>.20:style["italic"]=True
                    if _underlined(im,v):style["underline"]=True
                pos.append(match);flags.append(style)
        ranges=_runs(pos,flags,text)
        if ranges:b["runs"]=ranges;b["format_estimated"]=True
        # Continuous horizontal ink beneath a single short heading. Use the
        # whole line (including gaps between words), not individual glyphs.
        if b.get("style") not in ("list","verse") and 3<=len(text.split())<=16 and len(text)<145 and e-y<.065:
            x0,x1=max(0,int(a*im.width)),min(im.width,int(d*im.width))
            if x1-x0>max(20,median_h*4):
                px=im.load(); rows=[]
                for yy in range(max(0,int(e*im.height)-max(2,int(median_h*.10))),min(im.height,int(e*im.height)+max(3,int(median_h*.42)))):
                    rows.append(sum(px[x,yy]<145 for x in range(x0,x1))/(x1-x0))
                strong=sum(q>.78 for q in rows)
                if 0<strong<=max(3,int(median_h*.20)):
                    b["underline"]=True;b["format_estimated"]=True
                    if b.get("style") in ("normal","quote") and (b.get("align")=="center" or any(r.get("bold") for r in ranges)):
                        b["style"]="subheading";b["align"]="center" if b.get("align")=="center" else b.get("align","left")

def native_styles(blocks, spans):
    """Prefer exact source span text and reliable PDF font flags over estimates."""
    for b in blocks:
        if b["style"]=="object":continue
        a,y,d,e=b["rect"];t=b["text"];cursor=0;matched=0;ranges=[]
        for x,v,flags,text in spans:
            if not (a-.015<=x<=d+.015 and y-.015<=v<=e+.015):continue
            text=text.strip()
            pos=_location(t,text,cursor)
            if not pos:continue
            matched+=len(text);cursor=pos[1]
            style={"bold":bool(flags&16),"italic":bool(flags&2)}
            if any(style.values()):ranges.append({"start":pos[0],"end":pos[1],**{k:v for k,v in style.items() if v}})
        if matched>=max(4,len(t)*.7):
            b.pop("bold_estimated",None);b.pop("format_estimated",None);b.pop("bold",None);b.pop("italic",None)
            if ranges:b["runs"]=ranges
            else:b.pop("runs",None)
