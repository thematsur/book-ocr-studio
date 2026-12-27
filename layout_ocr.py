"""Region-based offline recognition. All regions use original leaf coordinates."""
from __future__ import annotations
import re, statistics, math, copy
from collections import defaultdict
from PIL import Image, ImageOps, ImageDraw
import fitz
import ocr_core as c
from book_layout import note_label,DATE,decoration,clean_text,group_lines,residual_regions,ARABIC,rtl
import quality_ocr as quality
from typography import scan_styles, native_styles

KINDS=("text","note","image","table","arabic","ignore")
FULL=[0.,0.,1.,1.]
NOTE_RE=re.compile(r"^\s*(?:\[(\d{1,3})\]|\((\d{1,3})\)|(\d{1,3})[.)]?|([⁰¹²³⁴⁵⁶⁷⁸⁹]+))\s*(?=[^\W\d_])(.+)$")
def zone(kind,rect,reason="manual"):
    a,b,d,e=map(float,rect)
    a,b,d,e=max(0,min(a,d)),max(0,min(b,e)),min(1,max(a,d)),min(1,max(b,e))
    if kind not in KINDS or d-a<.003 or e-b<.003: raise ValueError("Invalid region")
    return {"kind":kind,"rect":[round(x,5) for x in (a,b,d,e)],"reason":reason}

def pixel_rect(rect,size):
    w,h=size; a,b,d,e=rect
    return (max(0,int(a*w)),max(0,int(b*h)),min(w,int(d*w+.999)),min(h,int(e*h+.999)))

def render_region(pdf,leaf,rect,dpi=500,max_side=3200,gray=True):
    with fitz.open(pdf) as doc:
        page=doc[leaf.page]; orig=c.clip_rect(page,leaf.side)
        a,b,d,e=rect
        r=fitz.Rect(orig.x0+orig.width*a,orig.y0+orig.height*b,orig.x0+orig.width*d,orig.y0+orig.height*e)
        scale=min(dpi/72,max_side/max(r.width,r.height))
        pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=r,colorspace=fitz.csGRAY if gray else fitz.csRGB,alpha=False)
        return Image.frombytes("L" if gray else "RGB",(pix.width,pix.height),pix.samples)

def contains(rect,line,size):
    w,h=size; a,b,d,e=rect
    x=(line.x+max(wd.x+wd.w for wd in line.words))/2/w; y=(line.y+line.bottom)/2/h
    return a<=x<=d and b<=y<=e

def line_rect(l,size,pad=.005):
    w,h=size
    return [max(0,l.x/w-pad),max(0,l.y/h-pad),min(1,max(x.x+x.w for x in l.words)/w+pad),min(1,l.bottom/h+pad)]

def border_zones(im):
    """Only nearly continuous, marginal vertical/horizontal rules; never crop the page."""
    thumb=im.copy(); thumb.thumbnail((700,700))
    black=ImageOps.autocontrast(thumb).point(lambda x:255 if x<125 else 0)
    w,h=black.size; px=black.load(); out=[]
    for vertical in (True,False):
        n,m=(w,h) if vertical else (h,w)
        candidates=[]
        for i in range(n):
            if .11*n<i<.89*n: continue
            density=sum(px[i,j] if vertical else px[j,i] for j in range(int(m*.08),int(m*.92)))/(255*max(1,int(m*.92)-int(m*.08)))
            if density>.78:candidates.append(i)
        groups=[]
        for i in candidates:
            if groups and i-groups[-1][-1]<=2:groups[-1].append(i)
            else:groups.append([i])
        for g in groups:
            if len(g)>.055*n:continue
            a=max(0,(g[0]-2)/n); b=min(1,(g[-1]+3)/n)
            out.append(zone("ignore",[a,0,b,1] if vertical else [0,a,1,b],"frame"))
    return out

def mask(im,zones):
    if not zones:return im
    out=im.copy(); d=ImageDraw.Draw(out)
    for z in zones:d.rectangle(pixel_rect(z["rect"],im.size),fill=255)
    return out

def photo_zones(im,lines):
    """Find continuous-tone texture even when OCR hallucinates words over a photo."""
    from PIL import ImageStat,ImageFilter
    t=im.copy();t.thumbnail((640,640));t=t.convert("L")
    w,h=t.size;cols,rows=22,28; dense=set()
    for y in range(1,rows-1):
        for x in range(1,cols-1):
            tile=t.crop((int(x*w/cols),int(y*h/rows),int((x+1)*w/cols),int((y+1)*h/rows)))
            hist=tile.histogram();total=max(1,sum(hist))
            mid=sum(hist[35:220])/total; dark=sum(hist[:155])/total; sd=ImageStat.Stat(tile).stddev[0]
            if (mid>.44 and dark>.13 and sd>19) or (dark>.48 and sd>34):dense.add((x,y))
    out=[]
    while dense:
        stack=[dense.pop()]; comp=[]
        while stack:
            x,y=stack.pop();comp.append((x,y))
            for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if q in dense:dense.remove(q);stack.append(q)
        a,b=min(x for x,y in comp),min(y for x,y in comp);d,e=max(x for x,y in comp)+1,max(y for x,y in comp)+1
        if len(comp)<14 or d-a<3 or e-b<3 or len(comp)/((d-a)*(e-b))<.67:continue
        rect=[a/cols,b/rows,d/cols,e/rows]
        # Reliable text overlapping the region is strong evidence against extraction.
        words=[v for l in lines for v in l.words if rect[0]<(v.x+v.w/2)/im.width<rect[2] and rect[1]<(v.y+v.h/2)/im.height<rect[3]]
        reliable=[v for v in words if v.conf>=85 and len(v.text)>=3 and v.text.isalpha()]
        if len(reliable)>=5 and len(reliable)>=len(words)*.4:continue
        out.append(zone("image",rect,"photo_candidate"))
    return out

def arabic_zones(lines,size):
    """Separate suspect Arabic lines from Latin flow before the note classifier.
    A single embedded Arabic word in an otherwise confident Latin line is left alone."""
    ordered=sorted(lines,key=lambda l:(l.y,l.x));out=[]
    for l in ordered:
        letters=[x for x in l.text if x.isalpha()]
        count=sum(bool(ARABIC.match(x)) for x in letters)
        mean=statistics.mean(w.conf for w in l.words)
        if count and (count>=max(2,len(letters)*.60) or (mean<55 and count>=max(2,len(letters)*.18))):
            out.append(zone("arabic",line_rect(l,size,pad=.009),"arabic_candidate"))
    # Adjacent lines of one Arabic quotation: preserve their relative order.
    merged=[]
    for z in out:
        r=z["rect"]
        if merged:
            old=merged[-1]["rect"]
            if r[1]-old[3]<.015 and r[1]>=old[1] and min(r[2],old[2])-max(r[0],old[0])>.08:
                merged[-1]["rect"]=[min(old[0],r[0]),old[1],max(old[2],r[2]),max(old[3],r[3])]
                continue
        merged.append(z)
    for z in merged:
        r=z["rect"]
        for l in ordered:
            lr=line_rect(l,size,pad=.006)
            if lr[1]<r[1] or lr[1]>r[3]+.008 or lr[3]<=r[3]:continue
            if min(lr[2],r[2])-max(lr[0],r[0])<.06:continue
            if statistics.mean(w.conf for w in l.words)<42 and len(l.words)<=8:
                z["rect"]=r=[min(r[0],lr[0]),r[1],max(r[2],lr[2]),lr[3]]
    return merged

def arabic_regions(primary, independent, size):
    """Compare one Arabic-only pass with mixed OCR, favor original Arabic geometry.
    Strong Latin lines veto new Arabic candidates; do not expand beyond the line.
    """
    w,h=size
    def band(l):
        return line_rect(l,size,pad=.003)
    def overlap(a,b):
        return max(0,min(a[3],b[3])-max(a[1],b[1]))/max(.0001,min(a[3]-a[1],b[3]-b[1]))
    def stats(l):
        letters=[ch for ch in l.text if ch.isalpha()]
        fraction=sum(bool(ARABIC.match(ch)) for ch in letters)/max(1,len(letters))
        conf=statistics.mean([v.conf for v in l.words if v.conf>=0] or [0])
        return len(letters),fraction,conf
    candidates=arabic_zones(primary,size)
    for l in independent:
        n,frac,conf=stats(l)
        if n<4 or frac<.90 or conf<43:continue
        r=band(l)
        matching=[q for q in primary if overlap(band(q),r)>.52 and min(band(q)[2],r[2])-max(band(q)[0],r[0])>.015]
        known=any(z["kind"]=="arabic" and overlap(z["rect"],r)>.5 and min(z["rect"][2],r[2])-max(z["rect"][0],r[0])>.015 for z in candidates)
        # An independently recognized Arabic line may have been hallucinated as
        # Latin / Cyrillic. Strong clean Latin is a reason not to replace it.
        strong_latin=any(stats(q)[0]>=8 and stats(q)[1]<.08 and stats(q)[2]>=78
                        and not re.search(r"[\u0400-\u04ff]",q.text)
                        and sum(ch.isdigit() for ch in q.text)<3 for q in matching)
        if strong_latin and not known:continue
        if not known and conf<58 and not any(stats(q)[1]>.1 for q in matching):continue
        # Expand horizontally to include fragments from the same physical row,
        # but keep the Arabic-only vertical extent (no adjacent Latin lines).
        for q in matching:
            qr=band(q)
            if overlap(qr,r)>.65 and stats(q)[2]<80:
                r=[min(r[0],qr[0]),r[1],max(r[2],qr[2]),r[3]]
        candidates.append(zone("arabic",r,"arabic_independent"))
    # Consolidate overlapping or closely adjacent lines only if there is
    # no intervening confidently recognized non-Arabic line.
    merged=[]
    for z in sorted(candidates,key=lambda a:(a["rect"][1],a["rect"][0])):
        r=z["rect"]
        if merged:
            a=merged[-1]["rect"]
            between=any(a[3]<(q.y+q.bottom)/2/h<r[1] and stats(q)[1]<.1 and stats(q)[2]>=65 for q in primary)
            if not between and r[1]-a[3]<.016 and min(a[2],r[2])-max(a[0],r[0])>.015:
                merged[-1]["rect"]=[min(a[0],r[0]),min(a[1],r[1]),max(a[2],r[2]),max(a[3],r[3])]
                continue
        merged.append(z)
    return merged

def rotated_rect(rect,size,angle):
    """Map a normalized rectangle through a PIL rotation (expand=False)."""
    if not angle:return list(rect)
    w,h=size; a,b,d,e=rect; rad=math.radians(angle)
    cs,sn=math.cos(rad),math.sin(rad)
    pts=[]
    for x,y in ((a,b),(a,e),(d,b),(d,e)):
        u=x*w-w/2;v=y*h-h/2
        pts.append(((cs*u+sn*v+w/2)/w,(-sn*u+cs*v+h/2)/h))
    return [max(0,min(1,min(x for x,y in pts))),max(0,min(1,min(y for x,y in pts))),
            max(0,min(1,max(x for x,y in pts))),max(0,min(1,max(y for x,y in pts)))]

def original_line_geometry(lines,size,angle,offset=(0,0)):
    """Restore crop / deskew coordinates for manually selected text."""
    w,h=size;ox,oy=offset
    def back(x,y,d,e):
        a,b,u,v=rotated_rect([x/w,y/h,d/w,e/h],size,-angle)
        return (round(a*w)+ox,round(b*h)+oy,round(u*w)+ox,round(v*h)+oy)
    for l in lines:
        for v in l.words:
            a,b,d,e=back(v.x,v.y,v.x+v.w,v.y+v.h)
            v.x,v.y,v.w,v.h=a,b,max(1,d-a),max(1,e-b)
            v.chars=[(ch,*back(x,y,u,v)) for ch,x,y,u,v in v.chars]

def insert_source_block(blocks,record):
    """Insert within the matching column at original page coordinates."""
    r=record["rect"];cy=(r[1]+r[3])/2
    hits=[(i,b) for i,b in enumerate(blocks) if min(b["rect"][2],r[2])-max(b["rect"][0],r[0])>.015]
    # Prefer following block in the same column; otherwise after preceding.
    after=[(i,b) for i,b in hits if (b["rect"][1]+b["rect"][3])/2>=cy]
    if after:index=min(after,key=lambda v:abs(v[1]["rect"][1]-cy))[0]
    elif hits:index=max(hits,key=lambda v:v[1]["rect"][3])[0]+1
    else:index=next((i for i,b in enumerate(blocks) if b["rect"][1]>=cy),len(blocks))
    blocks.insert(index,record)

def arabic_result(lines):
    texts=[l.text.strip() for l in lines if l.text.strip()]
    t="\n".join(texts);letters=[x for x in t if x.isalpha()]
    confs=[v.conf for l in lines for v in l.words if v.conf>=0]
    return t, bool(len(letters)>=3 and sum(bool(ARABIC.match(x)) for x in letters)/len(letters)>=.92 and confs and statistics.mean(confs)>=60 and not re.search(r"[A-Za-z\u0400-\u04ff]",t))

def embedded_images(pdf,leaf):
    """Use PDF image objects only when they are individual illustrations, not page scans."""
    out=[]
    try:
        with fitz.open(pdf) as doc:
            p=doc[leaf.page];r=c.clip_rect(p,leaf.side)
            for item in p.get_image_info():
                q=fitz.Rect(item["bbox"]) & r
                if q.is_empty or not .025<=q.get_area()/r.get_area()<=.55:continue
                if q.width<r.width*.12 or q.height<r.height*.08:continue
                out.append(zone("image",[(q.x0-r.x0)/r.width,(q.y0-r.y0)/r.height,(q.x1-r.x0)/r.width,(q.y1-r.y0)/r.height],"embedded_image"))
    except (ValueError,RuntimeError):pass
    return out
def note_start(l):return note_label(l.text)
def detect(im,lines,frames,extra=()):
    w,h=im.size; zs=list(frames)+list(extra)
    if not lines:return zs+photo_zones(im,lines)
    main=statistics.median([l.h for l in lines if .16*h<l.y<.65*h and len(l.words)>=3] or [l.h for l in lines])
    ordered=sorted(lines,key=lambda l:(l.y,l.x))
    # Only marginal isolated page numbers; running title with dotted leaders.
    for k,l in enumerate(ordered):
        txt=l.text.strip()
        if any(contains(z["rect"],l,im.size) for z in zs):continue
        if (l.y>.82*h or l.y<.08*h) and quality.stamp_label(txt):
            zs.append(zone("ignore",line_rect(l,im.size),"library_stamp"))
        elif (l.y<.095*h or l.bottom>.92*h or (k==len(ordered)-1 and l.y>.70*h and k>0 and l.y-ordered[k-1].bottom>main*2.5)) and re.fullmatch(r"[-—–.\s]*\d{1,4}[-—–.\s]*",txt):
            zs.append(zone("ignore",line_rect(l,im.size),"page_number"))
        elif l.y>.90*h and decoration(txt):
            zs.append(zone("ignore",line_rect(l,im.size),"footer_rule"))
        elif l.y>.94*h and not DATE.match(txt) and not note_start(l) and len(l.words)<=5 and (k==0 or l.y-ordered[k-1].bottom>main*.8):
            zs.append(zone("ignore",line_rect(l,im.size),"footer_candidate"))
        elif l.y<.10*h and decoration(txt):
            zs.append(zone("ignore",line_rect(l,im.size),"running_header"))
    rest=[l for l in ordered if not any(contains(z["rect"],l,im.size) for z in zs)]
    # A short horizontal rule above a smaller numbered note is supporting evidence.
    thumb=im.copy();thumb.thumbnail((650,650)); bw=thumb.point(lambda x:255 if x<145 else 0)
    tw,th=bw.size; px=bw.load(); rules=[]
    for y in range(int(.58*th),int(.94*th)):
        best=run=0
        for x in range(int(.04*tw),int(.96*tw)):
            run=run+1 if px[x,y] else 0; best=max(best,run)
        if .14*tw<=best<=.75*tw:rules.append(y/th)
    for j,l in enumerate(rest):
        if l.y<.59*h or l.h>main*.79 or DATE.match(l.text) or ARABIC.search(l.text):continue
        labeled=note_start(l)
        if labeled and labeled[0] in ('"','“','”','„','’','‘',"'"):
            mark=l.words[0]
            if mark.h>main*.60 or len(mark.text)>1:
                labeled=None
        if not labeled and not any(0<l.y/h-r<.075 for r in rules):continue
        if quality.stamp_label(l.text) or len(re.findall(r"[^\W\d_]",l.text))<5:continue
        if decoration(l.text):continue
        prev=rest[j-1] if j else None
        separated=prev is None or l.y-prev.bottom>main*.55 or l.words[0].line[0]!=prev.words[0].line[0]
        has_rule=any(0<l.y/h-r<.075 for r in rules)
        tail=[]
        for q in rest[j:]:
            if DATE.match(q.text) or decoration(q.text) or ARABIC.search(q.text):break
            if q.h>main*.86:break
            if tail and q.y-tail[-1].bottom>main*1.4:break
            tail.append(q)
        # A rule alone (e.g. a library stamp) must not turn the last
        # prose line into a footnote. Require a clearly separated, small,
        # plausible unlabeled region, or a genuine printed label.
        isolated=prev is None or l.y-prev.bottom>main*.90
        # A baseline list number at body-text size is not a footnote.
        # Require a smaller region with separation, not merely a different OCR block.
        gap=l.y-prev.bottom if prev else main*2
        strong_separation=has_rule or gap>main*.82 or (l.h<=main*.68 and separated)
        if strong_separation and tail and (labeled or (has_rule and isolated and len(tail)>=2 and l.h<=main*.76)):
            a=max(0,min(q.x for q in tail)/w-.012); d=min(1,max(max(v.x+v.w for v in q.words) for q in tail)/w+.012)
            b=max(0,l.y/h-.006); e=min(1,max(q.bottom for q in tail)/h+.01)
            zs.append(zone("note",[a,b,d,e],"bottom_note"));break
    zs += [z for z in photo_zones(im,lines) if not any(intersection(a["rect"],z["rect"])>.30 for a in zs if a["kind"] in ("image","arabic"))]
    table=grid_structure(im)
    if table and not any(z["kind"]=="image" and intersection(z["rect"],table[0])>.3 for z in zs):
        zs.append(zone("table",table[0],"ruled_table"))
    return zs

def apply_scan_bold(im,lines,blocks):
    """Conservative relative ink-weight estimate, only within similarly sized words."""
    samples=[]
    for line in lines:
        words=[v for v in line.words if v.conf>=70 and sum(ch.isalpha() for ch in v.text)>=3]
        if len(words)<3:continue
        weights=[]
        for v in words:
            crop=im.crop((v.x,v.y,v.x+v.w,v.y+v.h));hist=crop.histogram()
            if crop.width and crop.height:
                weights.append(sum(hist[:135])/(crop.width*crop.height))
        if len(weights)>=3:samples.append((line,statistics.median(weights)))
    if len(samples)<7:return
    typical=statistics.median(v for _,v in samples)
    if typical<.055:return
    for b in blocks:
        if b.get("style") not in ("normal","quote","list"):continue
        a,y,d,e=b["rect"]
        own=[weight for line,weight in samples if y-.006<=(line.y+line.bottom)/2/im.height<=e+.006 and a-.01<=line.x/im.width<=d]
        if len(own)>=2 and min(own)>typical*1.23 and statistics.median(own)>typical*1.35:
            b["bold"]=True;b["bold_estimated"]=True

def recognize(pdf,leaf,language,dpi,stop,enhance=True,psm=3,data=None,zones=None,margin_templates=()):
    if stop():raise c.Cancelled()
    im=c.render(pdf,leaf,dpi)
    if enhance:im=ImageOps.autocontrast(im,cutoff=.5)
    frames=border_zones(im) if enhance else []
    # Match before OCR regardless of OCR text variation. Manual zones take precedence.
    if zones is None and margin_templates:
        from marginal_ink import zones_for
        frames+=zones_for(im,margin_templates)
    clean=mask(im,frames)
    def read(img,mode,align=False,lang=None):
        if stop():raise c.Cancelled()
        angle=0
        if align and enhance:img,angle=c.deskew(img)
        t,b=c.run_ocr(img,lang or language,stop,mode,data)
        return c.parse_tsv(t,b,img.height),angle
    manual=zones is not None; arabic_probes={}; independent_failed=False
    table_candidate=None; cover=None
    if not manual and leaf.side=="S":
        with fitz.open(pdf) as d:
            if leaf.page in (0,len(d)-1):cover=quality.cover_bounds(im)
    graphic=not manual and not cover and quality.graphic_page(im)
    if cover or graphic:
        if graphic:cover=FULL[:]
        # Books often have a single cover centered on a landscape scan.
        # Preserve the illustration and all cover lettering exactly as scanned.
        try:
            crop=render_region(pdf,leaf,cover,dpi=max(dpi,400),max_side=3000)
            ls,_=read(crop,11)
            cover_text="\n".join(l.text for l in sorted(ls,key=lambda q:(q.y,q.x)))
            if graphic and len(re.findall(r"[^\W\d_]{3,}",cover_text))<3:cover_text=""
        except c.Cancelled:raise
        except (RuntimeError,OSError):cover_text=""
        cover_review=[{"kind":"graphic_text_review" if graphic else "cover_text_review","text":cover_text}] if cover_text.strip() else []
        return {"body":"[img:1]","notes":[],"warnings":["graphic_page_preserved" if graphic else "cover_preserved"]+(["recovery_appendix"] if cover_review else []),"confidence":0,
                "low_words":0,"word_count":0,"uncertain":[],"zones":[zone("image",cover,"graphic_page" if graphic else "book_cover")],
                "text_preview":[],"ignored_text":[],"images":[cover],"tables":[],
                "styles":[{"text":"[img:1]","style":"object","align":"center","rect":cover}],
                "recovery":cover_review,"dehyphenated":[],"angle":0,"key":leaf.key,"page":leaf.page+1,"side":leaf.side,"edited":False}
    # Check available language models once per leaf; never require additional downloads.
    try: available=c.installed_languages(data)
    except (RuntimeError,OSError,ValueError):available=[]
    russian_available=language.split("+")[0] in ("aze","tur","eng") and "rus" in available
    # Azerbaijani/Turkish books frequently contain Arabic quotations. Auto-enable
    # the installed model, without downloading anything or blocking if absent.
    if language in ("aze","tur") and "ara" in available and not manual:
        language += "+ara"
    def retry_russian(l,source,limit):
        if not russian_available or not limit[0] or not quality.cyrillic_candidate(l.text):return None
        limit[0]-=1
        r=quality.bounds(l,source.size,pad=.006)
        box=pixel_rect(r,source.size)
        crop=source.crop(box)
        if crop.height<100:crop=crop.resize((min(3200,max(1,round(crop.width*100/crop.height))),100),Image.Resampling.LANCZOS)
        try:ls,_=read(crop,7,False,"rus")
        except c.Cancelled:raise
        except (RuntimeError,OSError):return None
        if not quality.russian_result(l,ls):return None
        # Retain the source line geometry so reading order and note layout do not change.
        ox,oy,x1,y1=box
        for ln in ls:
            for word in ln.words:
                sx=(x1-ox)/crop.width;sy=(y1-oy)/crop.height
                word.x=round(ox+word.x*sx);word.y=round(oy+word.y*sy)
                word.w=max(1,round(word.w*sx));word.h=max(1,round(word.h*sy))
                word.line=l.words[0].line;word.chars=[]
        return c.Line([word for ln in ls for word in ln.words])
    if manual:
        selected=[zone(z["kind"],z["rect"],z.get("reason","manual")) for z in zones]
        selected=selected
        clean=mask(im,[z for z in selected if z.get("reason")=="frame"])
        lines=[]
    else:
        lines,_=read(clean,psm)
        special=embedded_images(pdf,leaf)
        if "ara" in language.split("+") and language!="ara":
            # Independent full-page pass catches Arabic rows even where mixed
            # recognition reports confident-looking gibberish or no words.
            try:
                independent,_=read(clean,psm,False,"ara")
            except c.Cancelled:raise
            except (RuntimeError,FileNotFoundError):independent=[];independent_failed=True
            special+=arabic_regions(lines,independent,im.size)
            # Probe at most six poorly recognized isolated lines with no Arabic glyphs.
            # A confident Arabic-only result is required before switching the region.
            suspect=[l for l in lines if not ARABIC.search(l.text) and 1<=len(l.words)<=12 and statistics.mean(w.conf for w in l.words)<46 and not any(contains(z["rect"],l,im.size) for z in special)]
            for l in sorted(suspect,key=lambda l:statistics.mean(w.conf for w in l.words))[:6]:
                rect=line_rect(l,im.size,pad=.012); crop=render_region(pdf,leaf,rect,dpi=max(dpi,500),max_side=2800)
                try:
                    ls,_=read(crop,7,True,"ara");text,good=arabic_result(ls)
                    if good:
                        z=zone("arabic",rect,"arabic_probe");special.append(z);arabic_probes[tuple(z["rect"])]=(text,good)
                except c.Cancelled:raise
                except (RuntimeError,FileNotFoundError):break
        selected=detect(clean,lines,frames,special)
        table_candidate=quality.numeric_table(lines,im.size)
        if table_candidate and not any(z["kind"] in ("image","table","arabic","note") and intersection(z["rect"],table_candidate["rect"])>.18 for z in selected):
            selected.append(zone("table",table_candidate["rect"],"aligned_numbered_table"))
        else:table_candidate=None
        selected=[z for z in selected if not(z["kind"]=="arabic" and any(k["kind"]=="image" and intersection(k["rect"],z["rect"])>.65 for k in selected))]
    auto_text=[]
    if not manual:
        by_block=defaultdict(list)
        for l in lines:
            if not any(contains(z["rect"],l,im.size) for z in selected):by_block[l.words[0].line[0]].append(l)
        for ls in by_block.values():
            rs=[line_rect(l,im.size) for l in ls]
            try:auto_text.append(zone("text",[min(x[0] for x in rs),min(x[1] for x in rs),max(x[2] for x in rs),max(x[3] for x in rs)],"detected_text"))
            except ValueError:pass
    ignored_text=[{"reason":z["reason"],"rect":z["rect"],"text":" ".join(l.text for l in lines if contains(z["rect"],l,im.size))} for z in selected if z["kind"]=="ignore"]
    warnings=["arabic_pass_failed"] if independent_failed else [];notes=[]; extras=[]; images=[]; tables=[]; angles=[];symbols={}; arabic_blocks=[]
    recovery=[{"kind":"footer_candidate","text":z["text"],"rect":z["rect"]} for z in ignored_text if z["reason"] in ("footer_candidate","running_header") and z["text"]]
    if not manual:recovery.extend(residual_regions(clean,lines,selected))
    initial_lines=copy.deepcopy(lines)
    if not manual and "ara" in language.split("+"):
        for l in initial_lines:
            if ARABIC.search(l.text) and not any(z["kind"]=="arabic" and contains(z["rect"],l,im.size) for z in selected):
                recovery.append({"kind":"mixed_script_original","rect":line_rect(l,im.size),"text":l.text})
    excluded=[z for z in selected if z["kind"]!="text"]
    for z in selected:
        if z["kind"]=="arabic":
            crop=render_region(pdf,leaf,z["rect"],dpi=max(500,dpi),max_side=3400)
            if enhance:crop=ImageOps.autocontrast(crop,cutoff=.5)
            try:
                if tuple(z["rect"]) in arabic_probes:text,good=arabic_probes[tuple(z["rect"])]
                else:
                    ls,angle=read(crop,6,True,"ara")
                    text,good=arabic_result(ls)
            except c.Cancelled:raise
            except (RuntimeError,FileNotFoundError):text,good="",False
            if good:
                arabic_blocks.append({"text":text,"style":"quote","align":"right","rtl":True,"rect":z["rect"]})
                recovery.append({"kind":"arabic_original","rect":z["rect"]})
            else:
                images.append(z["rect"])
                raw="\n".join(l.text for l in initial_lines if contains(z["rect"],l,im.size))
                recovery.append({"kind":"arabic_review","rect":z["rect"],"text":text or raw,**({"retry_text":raw} if raw and text and raw!=text else {})})
                warnings.append("arabic_kept_as_image")
            continue
        if z["kind"]=="image":
            images.append(z["rect"])
            if z["reason"]!="manual":warnings.append("image_region_review")
        if z["kind"]=="table":
            crop=render_region(pdf,leaf,z["rect"],dpi=max(dpi,350),max_side=3200)
            result=table_candidate["rows"] if z.get("reason")=="aligned_numbered_table" and table_candidate else read_table(crop,read)
            if result:
                tables.append({"rect":z["rect"],"rows":result})
                recovery.append({"kind":"table_original","rect":z["rect"]})
            else:
                images.append(z["rect"])
                warnings.append("table_kept_as_image")
            continue
        if z["kind"]!="note":continue
        note_im=render_region(pdf,leaf,z["rect"],dpi=max(500,dpi),max_side=3400)
        if enhance:note_im=ImageOps.autocontrast(note_im,cutoff=.5)
        nlines,angle=read(note_im,6,True);angles.append(angle)
        nlines=sorted(nlines,key=lambda l:(l.y,l.x)); current=None
        note_original=note_im.rotate(angle,resample=Image.Resampling.BICUBIC,fillcolor=255) if angle else note_im
        note_retry_budget=[6]
        if russian_available:
            changed=[]
            for l in nlines:
                alt=retry_russian(l,note_original,note_retry_budget)
                if alt:
                    recovery.append({"kind":"alternate_note_ocr","text":l.text,"rect":z["rect"]})
                    changed.append(alt)
                else:changed.append(l)
            nlines=changed
        # Re-read an isolated quote-like marker as a glyph before parsing notes.
        # Digits must actually be seen at good confidence; unknown labels remain unlinked.
        try:eng_available="eng" in c.installed_languages(data)
        except (RuntimeError,OSError,ValueError):eng_available=False
        for l in nlines[:12]:
            if not eng_available:break
            first=l.words[0]; head=first.text
            if not head or head[0] not in ('"', "“", "”", "’", "'", "„", "*", "?"):continue
            if len(head)==1:
                if len(l.words)<2 or first.h>l.h*.9:continue
                box=(max(0,first.x-2),max(0,first.y-3),min(note_original.width,first.x+first.w+3),min(note_original.height,first.bottom+3))
            else:
                # A tiny mark may be attached to the next word. Only retry
                # the actual first character if the OCR boxes agree and
                # the mark is clearly smaller than its neighboring letters.
                chars=first.chars
                if len(chars)<3 or "".join(q[0] for q in chars)!=head:continue
                glyph=chars[0];normal=chars[1:]
                h0=statistics.median(q[4]-q[2] for q in normal)
                if h0<=0 or glyph[4]-glyph[2]>h0*.90:continue
                x0,y0,x1,y1=glyph[1:]
                box=(max(0,x0-2),max(0,y0-2),min(note_original.width,x1+2),min(note_original.height,y1+2))
            crop=note_original.crop(box);crop.thumbnail((200,200))
            if crop.width<2 or crop.height<2:continue
            crop=ImageOps.expand(crop.resize((max(16,crop.width*3),max(24,crop.height*3))),border=12,fill=255)
            try:ls,_=read(crop,10,False,"eng")
            except c.Cancelled:raise
            except (RuntimeError,OSError):continue
            glyph="".join(v.text for v in ls)
            if re.fullmatch(r"[1-9]",glyph) and ls and min(quality.confidence(v) for v in ls)>=70:
                recovery.append({"kind":"alternate_note_ocr","text":l.text,"rect":z["rect"]})
                first.text=glyph+head[1:]
        if not nlines:
            warnings.append("note_region_empty")
            # In automatic mode, keep the initial OCR text if the higher-resolution pass failed.
            extras.extend(l.text for l in lines if contains(z["rect"],l,im.size))
            recovery.append({"kind":"unread_note","rect":z["rect"]})
            continue
        initial=[l.text for l in lines if contains(z["rect"],l,im.size)]
        if initial and sum(len(l.text) for l in nlines)<.55*sum(map(len,initial)):
            warnings.append("note_pass_short_initial_text_preserved")
            extras.extend(initial)
            recovery.append({"kind":"unread_note","rect":z["rect"]})
            continue
        # A note crop can include page number / decorative rule; do not attach them.
        reserved={note_label(l.text)[0] for l in nlines if note_label(l.text) and note_label(l.text)[0].isdigit()}
        for l in nlines:
            if decoration(l.text):continue
            if DATE.match(l.text):
                extras.append(l.text);current=None;continue
            m=note_start(l)
            if m:
                raw,nt=m
                if raw.isdigit():n=raw
                else:
                    n=next(str(x) for x in range(1,1000) if str(x) not in reserved and str(x) not in {q["number"] for q in notes})
                    if raw[0] in "*†‡":symbols[raw]=n
                if any(x["number"]==n for x in notes):
                    extras.append(l.text);current=None;warnings.append("duplicate_note:"+n)
                else:
                    current={"number":n,"text":clean_text(nt,language),"source_label":raw,"rect":z["rect"]};notes.append(current)
            elif current and not re.match(r"^\s*[?*†‡|:;]{1,3}\s*",l.text):
                from book_layout import joins
                current["text"]=joins(current["text"],clean_text(l.text,language))[0]
            else:
                extras.append(l.text);current=None
        # Keep original note region when markers are ambiguous, lines may have
        # merged, or the crop was read with weak confidence.
        own=[n for n in notes if n.get("source_label") not in ("*", "†", "‡") and not str(n.get("source_label","")).isdigit()]
        if own or extras or any(quality.confidence(l)<65 for l in nlines):
            recovery.append({"kind":"note_source_review","rect":z["rect"]})
    if extras:warnings.append("unparsed_note_text_preserved")
    all_ids={n["number"] for n in notes}
    # Quote-like labels are not numbers: never silently link them to a
    # fabricated matching reference. They remain in the manual-review appendix.
    ids={n["number"] for n in notes if str(n.get("source_label","")).isdigit() or str(n.get("source_label","")) in symbols}
    text_regions=[z for z in selected if z["kind"]=="text"]
    masked=mask(clean,[z for z in excluded if z["reason"]!="frame"])
    # Use automatic reading order; if a region was excluded, rerun only after masking
    # when skew or manual text regions require it. Keep original line geometry otherwise.
    body_angle=0
    if text_regions:
        lines=[]
        for region_index,z in enumerate(text_regions):
            crop=masked.crop(pixel_rect(z["rect"],masked.size))
            ls,angle=read(crop,6 if psm==6 else 3,True);angles.append(angle)
            ox,oy,_,_=pixel_rect(z["rect"],masked.size)
            original_line_geometry(ls,crop.size,angle,(ox,oy))
            # unique paragraph identity per manually ordered rectangle
            for l in ls:
                for word in l.words:
                    word.line=(word.line[0]+region_index*10000,*word.line[1:])
            lines.extend(ls)
    else:
        skewed,angle=c.deskew(masked) if enhance else (masked,0)
        angles.append(angle);body_angle=angle
        if manual or angle or any(z["kind"] in ("image","arabic","table") for z in excluded):lines,_=read(skewed,psm,lang=language)
        else:lines=[l for l in lines if not any(contains(z["rect"],l,im.size) for z in excluded)]
    if ids and not manual:
        # Re-read actual raised glyphs only when their source geometry shows
        # a superscript. The engine may mistake a tiny 1 or 2 for a quote.
        try:eng_available="eng" in c.installed_languages(data)
        except (RuntimeError,OSError,ValueError):eng_available=False
        budget=6
        if eng_available:
            source=masked.rotate(body_angle,resample=Image.Resampling.BICUBIC,fillcolor=255) if body_angle else masked
            superdigits=str.maketrans("0123456789","⁰¹²³⁴⁵⁶⁷⁸⁹")
            for l in lines:
                if not budget:break
                for i,word in enumerate(l.words):
                    if not budget:break
                    if not word.text or word.text[-1] not in "\"'”’“?*":continue
                    chars=word.chars;box=None
                    if len(word.text)>1 and len(chars)>=2 and "".join(q[0] for q in chars)==word.text:
                        glyph=chars[-1];normal=chars[:-1];hh=statistics.median(q[4]-q[2] for q in normal);baseline=statistics.median(q[4] for q in normal)
                        if hh>0 and glyph[4]-glyph[2]<=hh*.85 and glyph[4]<baseline-hh*.16:box=glyph[1:]
                    elif len(word.text)==1 and i:
                        prev=l.words[i-1]
                        if word.h<=prev.h*.8 and word.bottom<prev.bottom-prev.h*.16 and word.x-prev.x-prev.w<prev.h*.7:
                            box=(word.x,word.y,word.x+word.w,word.bottom)
                    if not box:continue
                    a,b,d,e=box;crop=source.crop((max(0,a-2),max(0,b-2),min(source.width,d+2),min(source.height,e+2)))
                    if crop.width<2 or crop.height<2:continue
                    budget-=1
                    crop=ImageOps.expand(crop.resize((max(24,crop.width*4),max(28,crop.height*4))),border=12,fill=255)
                    try:ls,_=read(crop,10,False,"eng")
                    except c.Cancelled:raise
                    except (RuntimeError,OSError):continue
                    digit="".join(q.text for q in ls)
                    if digit in ids and ls and min(quality.confidence(q) for q in ls)>=70:
                        word.text=word.text[:-1]+digit.translate(superdigits)
    if russian_available and not manual:
        retry_budget=[6]; adjusted=[]
        body_source=masked.rotate(body_angle,resample=Image.Resampling.BICUBIC,fillcolor=255) if body_angle else masked
        for l in lines:
            alt=retry_russian(l,body_source,retry_budget)
            if alt:
                r=quality.bounds(l,im.size)
                recovery.append({"kind":"alternate_script_ocr","text":l.text,"rect":rotated_rect(r,im.size,-body_angle) if body_angle else r})
                adjusted.append(alt)
            else:adjusted.append(l)
        lines=adjusted
    if not manual:
        retained=[]
        for l in lines:
            if l.y>im.height*.91 and quality.graphic_rule(l.text):
                r=quality.bounds(l,im.size)
                ignored_text.append({"reason":"footer_rule","text":l.text,"rect":rotated_rect(r,im.size,-body_angle) if body_angle else r})
            else:retained.append(l)
        lines=retained
    barriers=[rotated_rect(z["rect"],im.size,body_angle) for z in excluded if z["kind"] in ("arabic","image","table")]
    if not manual and quality.normalize_toc(lines):
        blocks=[];changes=[];low_regions=[];seen=set()
        for l in sorted(lines,key=lambda q:(q.y,q.x)):
            raw=l.text;t=quality.toc_line(raw);r=quality.bounds(l,im.size)
            if raw!=t:low_regions.append({"kind":"toc_original","text":raw,"rect":r})
            blocks.append({"text":t,"rect":r,"style":"heading" if quality.TOC_TITLE.fullmatch(t) else "toc","align":"center" if quality.TOC_TITLE.fullmatch(t) else "left","rtl":False})
    else:
        blocks,changes,low_regions,seen=group_lines(lines,*im.size,language,ids,symbols,barriers=barriers)
    # Geometry is in the deskewed frame; infer text runs before mapping
    # coordinates back to the original scan, including skewed pages.
    scan_styles(masked.rotate(body_angle,resample=Image.Resampling.BICUBIC,fillcolor=255) if body_angle else masked,lines,blocks)
    # Restore the original coordinate frame before combining independently
    # recognized Arabic, image and table regions with the main text.
    if body_angle:
        for record in blocks+low_regions:record["rect"]=rotated_rect(record["rect"],im.size,-body_angle)
    if not manual:
        final_geometry=copy.deepcopy(lines)
        if body_angle:original_line_geometry(final_geometry,im.size,body_angle)
        # Compare both OCR passes and search for line-sized ink not covered
        # by either the final word geometry or explicit source object regions.
        missing=quality.original_omissions(initial_lines,final_geometry,im.size,excluded)
        rows=quality.missing_ink_rows(clean,final_geometry,excluded)
        for r in rows:
            if not any(quality.overlap(m["rect"],r)>.35 for m in missing):
                missing.append({"kind":"unread_line","rect":r})
        if len(missing)>12:
            recovery.append({"kind":"coverage_review_page","rect":[0,0,1,1]})
            missing=missing[:12]
        for i,m in enumerate(missing):
            if stop():raise c.Cancelled()
            r=m["rect"]
            # A separate cropped retry may rescue a missed line. Never replace
            # existing paragraphs or invent a location when geometry overlaps.
            if i<4:
                crop=render_region(pdf,leaf,r,dpi=max(500,dpi),max_side=3000)
                lang="rus" if russian_available and quality.cyrillic_candidate(m.get("text","")) else language
                try:
                    ls,_=read(ImageOps.autocontrast(crop),7,False,lang)
                    tx=" ".join(l.text for l in ls).strip()
                except c.Cancelled:raise
                except (RuntimeError,OSError):ls=[];tx=""
                if tx:m["retry_text"]=tx
                # Keep source crop even for readable retry. Source ordering is
                # not guessed inside an existing paragraph or multi-column page.
                if tx and not m.get("text"):m["text"]=tx
            recovery.append(m)
        if missing:warnings.append("source_coverage_review")
    for record in sorted(arabic_blocks,key=lambda b:b["rect"][1]):
        insert_source_block(blocks,record)
    if arabic_blocks:warnings.append("arabic_text_review")
    # Preserve doubtful material separately rather than guessing its reading position.
    if extras:
        note_rects=[z["rect"] for z in selected if z["kind"]=="note"]
        recovery.append({"kind":"unplaced_note_text","text":"\n".join(extras),**({"rect":note_rects[0]} if len(note_rects)==1 else {})})
    recovery.extend(low_regions if len(low_regions)<=12 else [{"kind":"low_confidence_scan","rect":[0,0,1,1],"text":"\n".join(v.get("text","") for v in low_regions)}])
    # Selectable PDFs supply per-span font flags. Match source text
    # exactly before applying those flags to the recognized paragraph.
    if not any(angles):
        try:
            with fitz.open(pdf) as document:
                page=document[leaf.page];bounds=c.clip_rect(page,leaf.side)
                spans=[]
                for blk in page.get_text("dict",clip=bounds,flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
                    for ln in blk.get("lines",[]):
                        for sp in ln["spans"]:
                            x0,y0,x1,y1=sp["bbox"]
                            spans.append(((x0+x1-2*bounds.x0)/(2*bounds.width),(y0+y1-2*bounds.y0)/(2*bounds.height),sp.get("flags",0),sp.get("text","")))
                native_styles(blocks,spans)
        except (RuntimeError,ValueError,AttributeError):pass
    # Recognized automatic line-wrap joins are recorded for later review.
    if changes:warnings.append("line_wraps_joined_review")
    # Interleave illustrations/tables only when their source position is clear.
    for key,values in (("img",images),("table",[t["rect"] for t in tables])):
        for i,r in enumerate(values):
            insert_source_block(blocks,{"text":f"[{key}:{i+1}]","style":"object","align":"center","rect":r})
    if not blocks and not notes and not images and not tables:
        hist=im.histogram()
        if sum(hist[:160])/max(1,sum(hist))>.007:recovery.append({"kind":"unread_page","rect":[0,0,1,1]})
    body="\n\n".join(b["text"] for b in blocks)
    recovery=quality.compact_recovery(recovery,body,images)
    if recovery:warnings.append("recovery_appendix")
    for n in sorted(all_ids-seen,key=int):
        warnings.append("unlinked_note:"+n)
        note=next((q for q in notes if q["number"]==n),None)
        if note and note.get("rect") and not any(q.get("kind")=="note_source_review" and q.get("rect")==note["rect"] for q in recovery):
            recovery.append({"kind":"note_source_review","rect":note["rect"]})
    if recovery and "recovery_appendix" not in warnings:warnings.append("recovery_appendix")
    words=[word for l in lines for word in l.words]; confs=[x.conf for x in words if x.conf>=0]
    mean=round(sum(confs)/len(confs),1) if confs else 0; low=sum(q<65 for q in confs)
    if not body and not notes:
        if any(q["kind"] in ("unread_page","unread_region") for q in recovery):warnings.append("no_text")
        else:warnings.append("blank_candidate")
    if confs and (mean<80 or low/len(confs)>.14):warnings.append("low_confidence")
    if re.search(r"[\u0590-\u08ff]",body):warnings.append("rtl_script_review")
    if language.split("+")[0] in ("aze","tur","eng") and re.search(r"[\u0400-\u04ff]",body+" "+" ".join(n["text"] for n in notes)):warnings.append("mixed_script_review")
    # Auto zones use only actual exclusions; whole-page text is implicit.
    return {"body":body,"notes":notes,"warnings":list(dict.fromkeys(warnings)),"confidence":mean,"low_words":low,"word_count":len(words),"uncertain":[{"text":x.text,"conf":x.conf} for x in words if 0<=x.conf<65][:200],"zones":selected,"text_preview":auto_text,"ignored_text":ignored_text,"images":images,"tables":tables,"styles":blocks,"recovery":recovery,"dehyphenated":changes,"angle":max(angles,key=abs) if angles else 0,"key":leaf.key,"page":leaf.page+1,"side":leaf.side,"edited":False}

def intersection(a,b):
    ix=max(0,min(a[2],b[2])-max(a[0],b[0])); iy=max(0,min(a[3],b[3])-max(a[1],b[1]))
    return ix*iy/max(.0001,(b[2]-b[0])*(b[3]-b[1]))

def grid_structure(im):
    """Detect a clean, fully ruled grid. For less certain grids keep source image."""
    g=im.copy();g.thumbnail((650,650));g=ImageOps.autocontrast(g.convert("L"));w,h=g.size;px=g.load()
    def runs(vertical):
        n,m=(w,h) if vertical else (h,w); hits=[]
        for i in range(2,n-2):
            best=0; begin=0; start=0; stop=0
            for j in range(m):
                if (px[i,j] if vertical else px[j,i])<130:
                    if j-begin+1>best:best=j-begin+1;start=begin;stop=j+1
                else:begin=j+1
            if best>=m*(.12 if vertical else .24):hits.append((i,start,stop))
        groups=[]
        for hit in hits:
            if groups and hit[0]-groups[-1][-1][0]<=2:groups[-1].append(hit)
            else:groups.append([hit])
        return [max(a,key=lambda t:t[2]-t[1]) for a in groups]
    xs=runs(True);ys=runs(False)
    if len(xs)<3 or len(ys)<3:return None
    # Find a set of at least three horizontal lines with common left/right edges.
    for y,x0,x1 in ys:
        hs=[t for t in ys if abs(t[1]-x0)<w*.025 and abs(t[2]-x1)<w*.025]
        if len(hs)<3:continue
        y0,y1=hs[0][0],hs[-1][0]
        vs=[t for t in xs if x0-w*.025<=t[0]<=x1+w*.025 and t[1]<=y0+h*.025 and t[2]>=y1-h*.025]
        if len(vs)<3 or len(vs)>18 or len(hs)>45:continue
        xr=[t[0]/w for t in vs];yr=[t[0]/h for t in hs]
        if min(b-a for a,b in zip(xr,xr[1:]))<.012 or min(b-a for a,b in zip(yr,yr[1:]))<.012:continue
        return [max(0,xr[0]-.003),max(0,yr[0]-.003),min(1,xr[-1]+.003),min(1,yr[-1]+.003)],xr,yr
    return None

def read_table(im,read):
    grid=grid_structure(im)
    if not grid:return None
    _,xs,ys=grid
    # Mask rules so OCR doesn't mistake them for characters.
    draw=ImageDraw.Draw(im);pad=max(2,int(max(im.size)*.002))
    for x in xs:draw.rectangle((x*im.width-pad,0,x*im.width+pad,im.height),fill=255)
    for y in ys:draw.rectangle((0,y*im.height-pad,im.width,y*im.height+pad),fill=255)
    lines,_=read(im,6)
    rows=[[[] for _ in range(len(xs)-1)] for _ in range(len(ys)-1)]
    for l in lines:
        for word in l.words:
            x=(word.x+word.w/2)/im.width;y=(word.y+word.h/2)/im.height
            col=next((i for i in range(len(xs)-1) if xs[i]<=x<xs[i+1]),None)
            row=next((i for i in range(len(ys)-1) if ys[i]<=y<ys[i+1]),None)
            if row is not None and col is not None:rows[row][col].append(word.text)
    result=[[" ".join(cell) for cell in row] for row in rows]
    return result if any(t.strip() for row in result for t in row) else None
