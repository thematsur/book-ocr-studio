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

def script_stats(l):
    letters=[ch for ch in l.text if ch.isalpha()]
    n=len(letters)
    return n,sum(bool(ARABIC.match(ch)) for ch in letters)/max(1,n),quality.confidence(l)

def latin_row(l,minimum=72):
    """Recognized Latin evidence, not a language guess based on OCR confidence alone."""
    n,frac,conf=script_stats(l)
    return (n>=7 and frac<.04 and conf>=minimum and
            not quality.CYR.search(l.text) and
            sum(bool(quality.LAT.search(w.text)) and w.conf>=minimum-10 for w in l.words)>=2)

def exact_word_rect(words,size,pad_x=.002,pad_y=.001):
    w,h=size
    return [max(0,min(q.x for q in words)/w-pad_x),
            max(0,min(q.y for q in words)/h-pad_y),
            min(1,max(q.x+q.w for q in words)/w+pad_x),
            min(1,max(q.bottom for q in words)/h+pad_y)]

def arabic_zones(lines,size):
    """One physical row at a time. Never absorb the next weak Latin row."""
    out=[]
    for l in sorted(lines,key=lambda l:(l.y,l.x)):
        n,frac,conf=script_stats(l)
        if n<2 or frac<.18:continue
        if frac<.60 and conf>=55:
            # Mixed prose still gets an Arabic region if its Arabic words
            # are individually identifiable. Do not turn the whole line into an image.
            words=[v for v in l.words if script_stats(c.Line([v]))[1]>=.72]
        elif frac>=.72:
            words=[v for v in l.words if ARABIC.search(v.text) or (v.conf<65 and not quality.LAT.search(v.text))]
        else:
            words=[v for v in l.words if ARABIC.search(v.text)]
        if not words:continue
        # Multiple Arabic runs on the same row may have intervening Latin words.
        groups=[]
        for v in sorted(words,key=lambda q:q.x):
            if groups and v.x-(groups[-1][-1].x+groups[-1][-1].w)<=max(l.h*1.3,2):
                groups[-1].append(v)
            else:groups.append([v])
        for g in groups:
            if not any(ARABIC.search(v.text) for v in g):continue
            r=exact_word_rect(g,size)
            if r[2]-r[0]>=.003 and r[3]-r[1]>=.003:
                out.append(zone("arabic",r,"arabic_candidate"))
    return out

def arabic_regions(primary,independent,size,latin=None):
    """Locate Arabic with mixed and Arabic-only evidence, protect independent Latin rows.

    The region must remain on the physical Arabic row. Adjacent Latin words,
    even weak ones, must not be used to expand an Arabic rectangle. Explicit
    Arabic and Latin pieces of the same print row are handled separately.
    """
    w,h=size; latin=list(primary if latin is None else latin)
    def band(l):return exact_word_rect(l.words,size)
    def vo(a,b):return max(0,min(a[3],b[3])-max(a[1],b[1]))/max(.0001,min(a[3]-a[1],b[3]-b[1]))
    def ho(a,b):return max(0,min(a[2],b[2])-max(a[0],b[0]))/max(.0001,min(a[2]-a[0],b[2]-b[0]))
    def same(a,b):
        return vo(a,b)>.52 and ho(a,b)>.18 and abs((a[1]+a[3]-b[1]-b[3])/2)<max(a[3]-a[1],b[3]-b[1])*.65
    candidates=arabic_zones(primary,size)
    for l in independent:
        n,frac,conf=script_stats(l)
        if n<4 or frac<.90 or conf<43:continue
        r=band(l)
        evidence=any(same(z["rect"],r) for z in candidates)
        matching=[q for q in primary if same(band(q),r)]
        # Pure Arabic OCR may produce plausible Arabic over genuine Latin print.
        # The independent Latin pass must veto this unless the mixed pass also
        # identifies Arabic glyphs at the very same location.
        if not evidence and any(latin_row(q,75) and same(band(q),r) and
                                ho(band(q),r)>.65 for q in latin):continue
        if not evidence and conf<58 and not any(script_stats(q)[1]>.1 for q in matching):continue
        candidates.append(zone("arabic",r,"arabic_independent"))
    out=[]
    for z in sorted(candidates,key=lambda a:(a["rect"][1],a["rect"][0])):
        r=list(z["rect"]); center=(r[1]+r[3])/2
        # Clip vertical padding to the physical neighbouring Latin ink.
        # Weak Latin does not lose its protection merely because OCR failed.
        for q in latin:
            qr=band(q);n,frac,conf=script_stats(q)
            if n<4 or frac>.08 or not quality.LAT.search(q.text) or ho(qr,r)<.15:continue
            qc=(qr[1]+qr[3])/2
            near=(abs(qc-center)>min(r[3]-r[1],qr[3]-qr[1])*.55)
            if near and qc<center and qr[3]>r[1] and qr[3]<center:
                r[1]=qr[3]
            elif near and qc>center and qr[1]<r[3] and qr[1]>center:
                r[3]=qr[1]
            elif not near and latin_row(q,75):
                # Same-row Latin on either side of a real Arabic run.
                # Never extend horizontally to swallow it.
                for word in q.words:
                    if word.conf<78 or not quality.LAT.search(word.text):continue
                    wr=exact_word_rect([word],size,0,0)
                    if vo(wr,r)<.3 or ho(wr,r)<.1:continue
                    mid=(wr[0]+wr[2])/2;rc=(r[0]+r[2])/2
                    if mid<r[0]+(r[2]-r[0])*.26 and wr[2]<rc:r[0]=max(r[0],wr[2])
                    elif mid>r[2]-(r[2]-r[0])*.26 and wr[0]>rc:r[2]=min(r[2],wr[0])
        if r[2]-r[0]<.003 or r[3]-r[1]<.003:continue
        # Consolidate only duplicate overlapping *same-row* candidates.
        # Do not construct a bounding box over two rows and the intervening text.
        hit=next((q for q in out if same(q["rect"],r) and
                  vo(q["rect"],r)>.70 and ho(q["rect"],r)>.70),None)
        if hit:
            # Arabic-only OCR supplies precise row geometry; do not union
            # the wider mixed OCR rectangle with the independent region.
            if z["reason"]=="arabic_independent":hit.update(rect=r,reason=z["reason"])
        else:out.append(zone("arabic",r,z["reason"]))
    # Merge fragmented Arabic glyph runs into the same physical printed row,
    # including unrecognized gaps, but never cross reliable Latin ink. The
    # conservative guards are word-based: a mixed OCR line can contain both
    # the last word of a Latin sentence and a neighboring Arabic quote.
    guards=[]
    for l in latin:
        for v in l.words:
            if v.conf>=85 and sum(ch.isalpha() for ch in v.text)>=3 and quality.LAT.search(v.text) and not (ARABIC.search(v.text) or quality.CYR.search(v.text)):
                guards.append(exact_word_rect([v],size,0,0))
    def blocked(r):
        return any(vo(r,g)>.45 and ho(r,g)>.20 for g in guards)
    merged=[]
    for z in sorted(out,key=lambda q:((q["rect"][1]+q["rect"][3])/2,q["rect"][0])):
        r=z["rect"]
        match=None
        for q in reversed(merged):
            t=q["rect"]
            dy=abs((t[1]+t[3]-r[1]-r[3])/2)
            v=max(t[3]-t[1],r[3]-r[1])
            gap=max(0,max(t[0],r[0])-min(t[2],r[2]))
            between=[min(t[0],r[0]),max(t[1],r[1]),max(t[2],r[2]),min(t[3],r[3])]
            if vo(t,r)>.55 and dy<v*.45 and gap<max(.10,2*v*h/w) and not blocked(between):
                match=q;break
        if match:
            t=match["rect"];match["rect"]=[min(t[0],r[0]),min(t[1],r[1]),max(t[2],r[2]),max(t[3],r[3])]
        else:merged.append(dict(z,rect=list(r)))
    result=[]
    for z in merged:
        r=list(z["rect"]);cy=(r[1]+r[3])/2
        # Use the geometry of weak neighboring glyphs on this row to expand
        # horizontally only. A strong Latin word is an absolute barrier.
        row=[]
        for l in latin:
            for v in l.words:
                t=exact_word_rect([v],size,0,0)
                if v.conf<70 and vo(r,t)>.52 and abs((t[1]+t[3])/2-cy)<(r[3]-r[1])*.6:
                    row.append(t)
        for _ in range(3):
            for t in row:
                gap=max(0,max(r[0],t[0])-min(r[2],t[2]))
                if gap>max(.038,(r[3]-r[1])*h/w*1.5):continue
                proposal=[min(t[0],r[0]),r[1],max(t[2],r[2]),r[3]]
                if not blocked(proposal):r=proposal
        # Clip just the part of the region overlapping reliably recognized
        # Latin words, even when the rest of the source line is low-confidence.
        for g in guards:
            if vo(r,g)<.22 or ho(r,g)<.10:continue
            gc=(g[1]+g[3])/2
            if gc<cy and g[3]<cy:r[1]=max(r[1],g[3])
            elif gc>cy and g[1]>cy:r[3]=min(r[3],g[1])
            elif g[2]<(r[0]+r[2])/2:r[0]=max(r[0],g[2])
            elif g[0]>(r[0]+r[2])/2:r[2]=min(r[2],g[0])
        if r[2]-r[0]>=.003 and r[3]-r[1]>=.003:result.append(zone("arabic",r,z["reason"]))
    # Expansion can make previously separate candidates overlap. Prefer the
    # larger same-row region so the same source glyph is not exported twice.
    unique=[]
    for z in sorted(result,key=lambda z:(z["rect"][2]-z["rect"][0])*(z["rect"][3]-z["rect"][1]),reverse=True):
        r=z["rect"]
        if not any(vo(q["rect"],r)>.75 and ho(q["rect"],r)>.85 and
                   abs((q["rect"][1]+q["rect"][3]-r[1]-r[3])/2)<(r[3]-r[1])*.45
                   for q in unique):unique.append(z)
    return sorted(unique,key=lambda z:(z["rect"][1],z["rect"][0]))

def rescue_latin_rows(initial,final,size,zones):
    """Restore reliable first-pass words lost by a mask/segmentation pass.

    Only geometric matches or gaps are used. A word inside an explicit Arabic,
    image, footnote or exclusion rectangle is never copied into the body.
    """
    kept=list(final); restored=[]
    def insert(l):
        rx=max(v.x+v.w for v in l.words)
        same_col=[(i,q) for i,q in enumerate(kept)
                  if min(rx,max(v.x+v.w for v in q.words))-max(l.x,q.x)>min(rx-l.x,max(v.x+v.w for v in q.words)-q.x)*.15]
        following=[(i,q) for i,q in same_col if q.y>=l.y]
        if following:idx=min(following,key=lambda iq:iq[1].y-l.y)[0]
        elif same_col:idx=max(same_col,key=lambda iq:iq[1].y)[0]+1
        else:idx=next((i for i,q in enumerate(kept) if q.y>=l.y),len(kept))
        kept.insert(idx,l)
    def safe(w):
        r=exact_word_rect([w],size,0,0)
        return not any(quality.overlap(z["rect"],r)>.20 for z in zones)
    def same_row(a,b):
        return abs((a.y+a.bottom-b.y-b.bottom)/2)<=max(2,min(a.h,b.h)*.58)
    for l in initial:
        if not latin_row(l,75):continue
        words=[v for v in l.words if safe(v) and v.conf>=72 and quality.LAT.search(v.text)]
        if not words:continue
        neighbors=[q for q in kept if same_row(l,q)]
        # A real Arabic region creates a barrier; never join words across columns.
        lrect=exact_word_rect(l.words,size,0,0)
        candidates=[q for q in neighbors if quality.overlap(exact_word_rect(q.words,size,0,0),lrect)>.1 or
                    max(q.x,l.x)-min(max(v.x+v.w for v in q.words),max(v.x+v.w for v in l.words))<l.h]
        existing=[v for q in neighbors for v in q.words]
        missing=[v for v in words if not any(quality.overlap(exact_word_rect([q],size,0,0),exact_word_rect([v],size,0,0))>.25
                                             or (abs(q.x-v.x)<max(2,v.h*.25) and q.text==v.text)
                                             for q in existing)]
        if not missing:continue
        if not candidates and len(missing)<2 and sum(len(v.text) for v in missing)<8:continue
        if candidates:
            # Reinsert into the closest line only if no protected region lies
            # between the two sets of words.
            q=min(candidates,key=lambda a:abs(a.x-l.x))
            rr=exact_word_rect(q.words,size,0,0)
            safe_to_join=not any(z["kind"]=="arabic" and
                min(rr[2],lrect[2])<z["rect"][2] and max(rr[0],lrect[0])>z["rect"][0] and
                max(rr[1],z["rect"][1])<min(rr[3],z["rect"][3]) for z in zones)
            if safe_to_join:
                for v in missing:v.line=q.words[0].line
                q.words=sorted(q.words+missing,key=lambda v:v.x)
            else:insert(c.Line(missing))
        else:insert(c.Line(missing))
        restored.extend(v.text for v in missing)
    # Only reorder when recovery actually occurs; preserve ordinary multi-column ordering.
    return kept,restored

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
    requested=language.split("+");base=requested[0]
    # Never send Azerbaijani Latin to the Russian recognizer merely because
    # a low-confidence OCR result looks Cyrillic. Russian remains selectable.
    russian_available=base in ("aze","tur","eng") and "rus" in requested[1:] and "rus" in available
    want_arabic=base!="ara" and ("ara" in requested[1:] or (base in ("aze","tur") and "ara" in available))
    # All normal body and note OCR must use the selected primary script.
    # Mixed recognition is evidence for localization only, never body text.
    language=base
    mixed_lines=[]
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
        if want_arabic:
            # Three independent roles: Latin body, mixed script localization,
            # Arabic-only localization. A failed pass never removes base text.
            try:
                mixed_lines,_=read(clean,psm,False,base+"+ara")
                independent,_=read(clean,psm,False,"ara")
            except c.Cancelled:raise
            except (RuntimeError,OSError):independent=[];independent_failed=True
            special+=arabic_regions(mixed_lines,independent,im.size,latin=lines)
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
    if not manual and want_arabic:
        for l in mixed_lines:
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
                    if manual:
                        ls,angle=read(crop,6,True,"ara")
                    else:
                        padded=ImageOps.expand(crop,border=12,fill=255)
                        ls,angle=read(padded,7,False,"ara")
                    text,good=arabic_result(ls)
                    if not manual and not good:
                        alt,_=read(padded,6,False,"ara")
                        other,accepted=arabic_result(alt)
                        if accepted or (other and not text):text,good=other,accepted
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
    if not manual and want_arabic and any(z["kind"]=="arabic" for z in excluded):
        first=copy.deepcopy(initial_lines)
        if body_angle:original_line_geometry(first,im.size,-body_angle)
        masks=[dict(z,rect=rotated_rect(z["rect"],im.size,body_angle)) for z in excluded]
        lines,restored=rescue_latin_rows(first,lines,im.size,masks)
        if restored:warnings.append("adjacent_latin_restored")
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
    if not manual and base in ("aze","tur","eng"):
        source=masked.rotate(body_angle,resample=Image.Resampling.BICUBIC,fillcolor=255) if body_angle else masked
        retry_budget=8
        repaired=[]
        for l in lines:
            if retry_budget and quality.CYR.search(l.text) and not ARABIC.search(l.text):
                retry_budget-=1
                r=quality.bounds(l,source.size,pad=.002)
                box=pixel_rect(r,source.size); crop=source.crop(box)
                if crop.height<90:crop=crop.resize((max(1,round(crop.width*90/crop.height)),90),Image.Resampling.LANCZOS)
                try:ls,_=read(crop,7,False,base)
                except c.Cancelled:raise
                except (RuntimeError,OSError):ls=[]
                alt=" ".join(q.text for q in ls)
                if ls and not quality.CYR.search(alt) and quality.LAT.search(alt) and .75<=len(alt)/max(1,len(l.text))<=1.3 and statistics.mean(quality.confidence(q) for q in ls)>=max(78,quality.confidence(l)+4):
                    ox,oy,x1,y1=box
                    for ln in ls:
                        for word in ln.words:
                            sx=(x1-ox)/crop.width;sy=(y1-oy)/crop.height
                            word.x=round(ox+word.x*sx);word.y=round(oy+word.y*sy)
                            word.w=max(1,round(word.w*sx));word.h=max(1,round(word.h*sy))
                            word.line=l.words[0].line;word.chars=[]
                    l=c.Line([word for ln in ls for word in ln.words])
            repaired.append(l)
        lines=repaired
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

