"""Conservative layout reconstruction; preserve uncertain source material separately."""
from __future__ import annotations
import re, statistics, unicodedata
from collections import defaultdict
from PIL import ImageOps, ImageDraw
import ocr_core as c

ARABIC=re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]")
DATE=re.compile(r"^\s*[^\w]*\d{1,2}\s+(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avqust|sentyabr|oktyabr|noyabr|dekabr|ocak|şubat|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık|january|february|march|april|june|july|august|september|october|november|december|января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\b",re.I)
NOTE=re.compile(r"^\s*(?:\[(\d{1,3})\]|\((\d{1,3})\)|(\d{1,3})[.)]?|([⁰¹²³⁴⁵⁶⁷⁸⁹]+)|([*†‡]{1,3})|([\x22“”„'’‘]{1,3}))\s*(?=[^\W\d_])(.+)$")
CYR_CONFUSABLE=str.maketrans("АВСЕНКМОРТХаеорсухіј","ABCEHKMOPT Xaeopcyxij".replace(" ",""))
# NB only visibly identical letters inside words containing identifiable Latin script.
def clean_text(t,language):
    base=language.split("+")[0]
    if base not in ("aze","tur","eng"):return t
    # Russian quotations/bibliography must not be converted to Latin.
    letters=[ch for ch in t if ch.isalpha()]
    if letters and sum("\u0400"<=ch<="\u052f" for ch in letters)>=max(4,len(letters)*.40):return t
    def word(m):
        s=m.group()
        return s.translate(CYR_CONFUSABLE) if re.search(r"[A-Za-zƏəİıŞşÇçĞğÖöÜü]",s) and re.search(r"[\u0400-\u04ff]",s) else s
    t=re.sub(r"[^\W\d_]+",word,t)
    # c/€ preceding a capital at a word boundary is common OCR damage to an opening guillemet.
    # Do not change ambiguous lower-case endings or question marks.
    if base in ("aze","tur"):t=re.sub(r"(?<!\w)[c€](?=[A-ZƏİŞÇĞÖÜ][a-zəışçğöü])","«",t)
    t=re.sub(r"(?<=\d)\s+с\.(?=\s|$)"," c.",t)
    t=re.sub(r"^\s*\$\s*(?=\d+\.\d+)","§ ",t)
    if len(t)<70 and base in ("aze","tur"):
        t=re.sub(r"^IL\.(?=\s+[A-ZƏİŞÇĞÖÜ])","II.",t)
        t=re.sub(r"^[ПІ][ТІ]\.(?=\s+[A-ZƏİŞÇĞÖÜ])","III.",t)
    return t

def note_label(t):
    if DATE.match(t):return None
    m=NOTE.match(t)
    if not m:return None
    values=m.groups(); raw=next((x for x in values[:6] if x is not None),"")
    if raw.translate(c.SUPERSCRIPTS).isdecimal():
        raw=str(int(raw.translate(c.SUPERSCRIPTS)))
    return raw,values[-1]

def decoration(t):
    t=t.strip()
    return bool(t and not re.search(r"[^\W\d_]",t) and (len(t)>4 or re.fullmatch(r"[\s—–_.-]*\d{1,4}[\s—–_.-]*",t)))

def joins(a,b):
    """Join only line-boundary hyphens; preserve capitals, digits and repetition.
    Returns (combined, removed_hyphen)."""
    m=re.search(r"([^\W\d_]+)[-\u00ad]$",a); n=re.match(r"([^\W\d_]+)",b)
    if not m or not n:return a+" "+b,False
    left,right=m.group(1),n.group(1)
    def scripts(t):
        return {next((k for k in ("LATIN","CYRILLIC","GREEK") if k in unicodedata.name(ch,"")),"OTHER") for ch in t if ch.isalpha()}
    if ARABIC.search(left+right) or len(scripts(left)|scripts(right))!=1:return a+" "+b,False
    # Capitalized right-hand part / acronym / duplicate: real compound, keep dash.
    if right[0].isupper() or left.isupper() or left.casefold()==right.casefold() or left.casefold() in {"qeyri","anti","vitse","eks","super","vice","ex","self","well","non","pre","post"}:
        return a+b,False
    if not right[0].islower() or len(left)<2 or len(right)<2:return a+" "+b,False
    return a[:-1]+b,True

def right(l):return max(w.x+w.w for w in l.words)
def rect(l,w,h):
    return [max(0,l.x/w-.006),max(0,l.y/h-.006),min(1,right(l)/w+.006),min(1,l.bottom/h+.006)]
def rtl(t):
    letters=[x for x in t if x.isalpha()]
    return bool(letters and sum(bool(ARABIC.match(x)) for x in letters)/len(letters)>.82)

def group_lines(lines,width,height,language,note_ids,symbols=None,barriers=()):
    if not lines:return [],[],[],set()
    symbols=symbols or {}; seen=set(); groups=[]; current=[]; main=statistics.median(l.h for l in lines)
    # OCR can split a list's marker into a separate block on the same row.
    # Reunite only the short marker and immediately adjacent right-hand text.
    combined=[]
    for l in lines:
        if combined:
            q=combined[-1]
            if re.fullmatch(r"\d{1,3}[.)]?",q.text.strip()) and abs(l.y-q.y)<main*.55 and 0<=l.x-right(q)<main*3:
                combined[-1]=c.Line(q.words+l.words);continue
        combined.append(l)
    lines=combined
    list_re=re.compile(r"^\s*(?:\d{1,3}[.)]|[•●▪‣])\s+")
    lesson_re=re.compile(r"^\s*(?:\d{1,3}\s*[-–]?\s*(?:ci|cı|cü|cu|inci|ıncı|üncü|uncu)\s*DƏRS(?:İN\s+SUALLARI)?|(?:DƏRS|LESSON|УРОК|DERS)\s*\d{1,3})\s*$",re.I)
    # Typical text margins come from longer lines (not decorative text).
    broad=[l for l in lines if len(l.words)>=5]
    left=statistics.median_low(sorted([l.x for l in broad],reverse=True)[len(broad)//2:]) if broad else min(l.x for l in lines)
    end=statistics.median_high(sorted([right(l) for l in broad])[len(broad)//2:]) if broad else max(right(l) for l in lines)
    span=max(end-left,width*.35); center=(left+end)/2
    def separated(a,b):
        return any(a[3]-.01<=(r[1]+r[3])/2<=b[1]+.01 and min(a[2],b[2],r[2])-max(a[0],b[0],r[0])>.015 for r in barriers)
    for l in lines:
        prev=current[-1] if current else None
        gap=l.y-prev.bottom if prev else 0
        block_change=prev and l.words[0].line[:2]!=prev.words[0].line[:2]
        # A title frequently shares an OCR block with the first stanza.
        isolated_title=prev and len(prev.words)<=10 and (prev.h>main*1.22 or (len(current)==1 and prev.text.isupper() and abs((prev.x+right(prev))/2-center)<span*.15)) and (prev.y<height*.35 or abs((prev.x+right(prev))/2-center)<span*.12)
        prev_short=prev and right(prev)-prev.x<span*.78
        roman=re.match(r"^\s*(?:[IVXLCDM]+|IL|ПТ|ІІІ)[.)]\s+",l.text)
        cite=re.match(r"^\s*\([^)]{3,90}[:;,]\s*\d+[^)]*\)\s*$",l.text)
        previous_cite=prev and re.match(r"^\s*\([^)]{3,90}[:;,]\s*\d+[^)]*\)\s*$",prev.text)
        caps_cont=prev and prev.text.isupper() and l.text.isupper() and gap>=-main*.3 and gap<main*.8 and abs((prev.x+right(prev)-l.x-right(l))/2)<span*.15 and not roman
        if caps_cont:isolated_title=False
        # A genuinely indented next line indicates a new paragraph even when
        # the OCR engine groups it into the same block.
        new=prev and (gap>main*1.02 or gap<-main*.7 or isolated_title or (block_change and (gap>main*.40 or prev_short or abs(l.x-prev.x)>main*.7)) or (gap>main*.22 and l.x-prev.x>main*1.1 and prev_short))
        if prev and prev_short and l.x>left+main*.9 and l.x>prev.x+main*.7 and right(l)>end-span*.16 and len(l.words)>=4:new=True
        if caps_cont and not (cite or previous_cite):new=False
        if prev and (roman or list_re.match(l.text) or cite or previous_cite or rtl(prev.text)!=rtl(l.text) or separated(rect(prev,width,height),rect(l,width,height))):new=True
        if new:groups.append(current);current=[]
        current.append(l)
    if current:groups.append(current)
    # Repeated 2–6-line blocks with similar line lengths and vertical gaps tend to be verse.
    candidates=[g for g in groups if 2<=len(g)<=6 and all(len(l.words)<=18 for l in g) and statistics.median(right(l)-l.x for l in g)<span*.99 and max(l.x for l in g)-min(l.x for l in g)<span*.18 and not list_re.match(g[0].text) and not DATE.match(g[0].text) and g[0].y>height*.10 and g[-1].bottom<height*.91]
    verse_page=len(candidates)>=3 and sum(map(len,candidates))>=max(6,len(lines)*.44)
    records=[];changes=[];recovery=[]
    for idx,g in enumerate(groups):
        gl=min(l.x for l in g); gr=max(right(l) for l in g); gh=statistics.median(l.h for l in g)
        centered=abs((gl+gr)/2-center)<span*.085 and gl-left>span*.075 and end-gr>span*.075
        right_aligned=gl-left>span*.24 and abs(gr-end)<span*.12
        tx=[]
        for l in g:
            t,found=c._marker(l,note_ids-seen,symbols);seen|=found
            t=clean_text(t,language);tx.append(t)
            conf=[w.conf for w in l.words if w.conf>=0]
            if conf and (statistics.mean(conf)<46 or sum(v<35 for v in conf)>len(conf)*.58):
                recovery.append({"kind":"text_review","text":t,"rect":rect(l,width,height)})
        raw=" ".join(tx); date=bool(DATE.match(raw)); short=len(raw)<155 and len(g)<=3
        big=gh>main*1.22
        heading=short and sum(ch.isalpha() for ch in raw)>=4 and not date and not c.MARKER.search(raw) and (bool(lesson_re.fullmatch(raw)) or bool(re.match(r"^\s*[IVXLCDM]+[.)]\s+",raw)) or (big and (centered or idx==0 or raw.isupper())) or (raw.isupper() and len(raw)>3 and (centered or idx==0)))
        if ARABIC.search(raw) and language.split("+")[0]!="ara":heading=False
        if language.split("+")[0] in ("aze","tur","eng") and re.search(r"[\u0400-\u052f]",raw):heading=False
        verse=verse_page and g in candidates and not heading and not date and not list_re.match(raw)
        # Preserve similarly short centered multi-line quotations without collapsing lines.
        quote=not heading and not verse and not list_re.match(raw) and short and (centered or right_aligned) and (idx<3 or len(g)>1)
        style="heading" if heading and (gh>main*1.48 or idx==0) else "subheading" if heading else "verse" if verse else "quote" if quote else "normal"
        alignment="right" if right_aligned or date or rtl(raw) else "center" if centered else "justify" if len(g)>1 and right(g[0])-g[0].x>span*.73 else "left"
        if re.match(r"^\s*\([^)]{3,90}[:;,]\s*\d+[^)]*\)\s*$",raw):alignment="right"
        if heading and (centered or (raw.isupper() and abs((gl+gr)/2-center)<span*.14)):alignment="center"
        if verse:alignment="center" if centered else "left"
        if style=="verse" or heading:
            # Preserve verse / epigraph line breaks, including intentional hyphens.
            text="\n".join(tx)
        elif style=="quote":
            text=tx[0]
            for t in tx[1:]:
                merged,removed=joins(text,t)
                if removed:changes.append(text.rsplit(" ",1)[-1]+" "+t.split(" ",1)[0]);text=merged
                else:text+="\n"+t
        else:
            text=tx[0]
            for t in tx[1:]:
                before=text.rsplit(" ",1)[-1]
                text,removed=joins(text,t)
                if removed:changes.append(before+" "+t.split(" ",1)[0])
        is_list=bool(re.match(r"^\s*(?:\d{1,3}[.)]|[•●▪‣])\s",text))
        if is_list and style not in ("heading","subheading"):style="list"; alignment="left" if len(g)==1 else "justify"
        records.append({"text":text,"style":style,"align":alignment,"rtl":rtl(raw),"indent":bool(style=="normal" and len(g)>1 and g[0].x-min(l.x for l in g[1:])>main*.6),"rect":[max(0,gl/width),max(0,g[0].y/height),min(1,gr/width),min(1,max(l.bottom for l in g)/height)]})
    merged=[]
    for b in records:
        if merged:
            a=merged[-1]; ra,rb=a["rect"],b["rect"]
            if a["style"] in ("normal","list") and b["style"]=="normal" and not a["rtl"] and not b["rtl"] and -.01<=rb[1]-ra[3]<=main/height*2.0 and abs(ra[0]-rb[0])<span/width*.18 and not b["indent"] and not separated(ra,rb):
                at=a["text"].rstrip(); bt=b["text"].lstrip()
                # A lowercase continuation with no punctuation, normal line
                # spacing and similar left margin is strong prose evidence.
                continuation=rb[1]-ra[3]<=main/height*1.2 and bt and bt[0].islower() and not re.search(r'[.!?…:;»”)]$',at) and ra[2]>=(end-span*.14)/width
                joined,removed=joins(at,bt)
                if removed or continuation:
                    if removed:changes.append(at.rsplit(" ",1)[-1]+" "+bt.split(" ",1)[0])
                    a["text"]=joined;a["rect"]=[min(ra[0],rb[0]),min(ra[1],rb[1]),max(ra[2],rb[2]),max(ra[3],rb[3])]
                    a["align"]="justify"
                    continue
        merged.append(b)
    return merged, changes, recovery, seen

_GUTTER_CACHE={}
def spread_geometry(page):
    """Return (is_spread, fold_fraction) using ink geometry, not aspect ratio alone.
    Cache only file-backed documents; never reuse coordinates across changed PDFs.
    """
    from pathlib import Path
    from PIL import Image
    r=page.rect; ratio=r.width/r.height
    if ratio<1.05:return False,.5
    key=None
    try:
        path=Path(page.parent.name); st=path.stat()
        key=(str(path.resolve()),st.st_size,st.st_mtime_ns,page.number,page.rotation)
        if key in _GUTTER_CACHE:return _GUTTER_CACHE[key]
    except (TypeError,ValueError,OSError,AttributeError):pass
    scale=600/max(r.width,r.height)
    pix=page.get_pixmap(matrix=c.fitz.Matrix(scale,scale),colorspace=c.fitz.csGRAY,alpha=False)
    im=ImageOps.autocontrast(Image.frombytes("L",(pix.width,pix.height),pix.samples),cutoff=.5)
    w,h=im.size; px=im.load(); y0,y1=int(h*.08),int(h*.92)
    d=[sum(px[x,y]<165 for y in range(y0,y1))/max(1,y1-y0) for x in range(w)]
    def avg(a,b):return statistics.mean(d[max(0,int(w*a)):min(w,max(int(w*a)+1,int(w*b)))])
    left,right=avg(.12,.43),avg(.57,.88)
    # A single portrait cover on a landscape scanning bed has continuous
    # dense ink across the centre. Do not split it even on wide PDF pages.
    cover=avg(.42,.58)>.26 and min(avg(.30,.46),avg(.54,.70))>.21
    candidates=[]
    radius=max(2,int(w*.008))
    for x in range(int(w*.34),int(w*.66)):
        band=d[x-radius:x+radius+1]
        # The white edges of a narrow dark book fold are usable seams too.
        score=statistics.mean(band)+.14*abs(x/w-.5)
        candidates.append((score,x))
    _,x=min(candidates)
    seam=statistics.mean(d[x-radius:x+radius+1])
    # A dark, narrow vertical seam may be surrounded by white paper.
    # Both sides must carry content or it is safer to retain a single scan.
    both=min(left,right)>.009 and max(left,right)>.025
    threshold=max(.016,min(.065,min(left,right)*.60))
    clear=seam<threshold
    result=(bool(not cover and both and clear),x/w if clear else .5)
    # Wide scans that have text across their centre with no confident fold are
    # intentionally kept whole, to avoid irreversible clipping.
    if key is not None:
        if len(_GUTTER_CACHE)>=4096:_GUTTER_CACHE.clear()
        _GUTTER_CACHE[key]=result
    return result

def split_candidate(page):
    return spread_geometry(page)[0]

def residual_regions(im,lines,zones):
    """Save sizable ink areas without OCR coverage for review. Bounded thumbnail grid."""
    thumb=im.copy();thumb.thumbnail((400,400))
    w,h=thumb.size; draw=ImageDraw.Draw(thumb)
    for l in lines:
        for v in l.words:
            x0=max(0,int(v.x/im.width*w)-2);y0=max(0,int(v.y/im.height*h)-2)
            x1=min(w,int((v.x+v.w)/im.width*w)+2);y1=min(h,int(v.bottom/im.height*h)+2)
            draw.rectangle((x0,y0,x1,y1),fill=255)
    for z in zones:
        a,b,d,e=z["rect"];draw.rectangle((a*w,b*h,d*w,e*h),fill=255)
    nx,ny=16,24;active=set()
    for y in range(1,ny-1):
        for x in range(1,nx-1):
            tile=thumb.crop((int(x*w/nx),int(y*h/ny),int((x+1)*w/nx),int((y+1)*h/ny)))
            hist=tile.histogram()
            if sum(hist[:145])/max(1,sum(hist))>.13:active.add((x,y))
    out=[]
    while active:
        stack=[active.pop()]; points=[]
        while stack:
            x,y=stack.pop();points.append((x,y))
            for n in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if n in active:active.remove(n);stack.append(n)
        if len(points)<4:continue
        out.append({"kind":"unread_region","rect":[max(0,(min(x for x,y in points)-.3)/nx),max(0,(min(y for x,y in points)-.3)/ny),min(1,(max(x for x,y in points)+1.3)/nx),min(1,(max(y for x,y in points)+1.3)/ny)]})
    return out if len(out)<=10 else [{"kind":"unread_region","rect":[0,0,1,1]}]

