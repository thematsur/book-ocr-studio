"""Bounded, local coverage checks and independent script recognition.
No generative text, internet, or API. Every rejected alternative retains a source crop.
"""
from __future__ import annotations
import re, statistics
from PIL import ImageOps, ImageDraw
from book_layout import ARABIC, clean_text

CYR=re.compile(r"[\u0400-\u052f]")
LAT=re.compile(r"[A-Za-zƏəİıŞşÇçĞğÖöÜü]")
DIGIT=re.compile(r"^\s*\d{1,4}[.)]?\s*$")
TOC_TITLE=re.compile(r"^\s*(?:mündəricat|m[uü]nd[eə]ricat|içindekiler|contents|table of contents|оглавление|содержание)\s*$",re.I)
LEADERS=re.compile(r"[.…·_]{3,}")
LEADER_END=re.compile(r"(?P<body>.*?)(?P<lead>[.…·_]{3,})(?P<tail>.*?)\s*(?P<num>\d{1,4})\s*$")

def bounds(line,size,pad=.003):
    w,h=size
    return [max(0,line.x/w-pad),max(0,line.y/h-pad),
            min(1,max(q.x+q.w for q in line.words)/w+pad),min(1,line.bottom/h+pad)]

def overlap(a,b):
    ix=max(0,min(a[2],b[2])-max(a[0],b[0]))
    iy=max(0,min(a[3],b[3])-max(a[1],b[1]))
    return ix*iy/max(1e-7,(b[2]-b[0])*(b[3]-b[1]))

def confidence(line):
    vals=[w.conf for w in line.words if w.conf>=0]
    return statistics.mean(vals) if vals else 0

def cyrillic_candidate(text):
    chars=[a for a in text if a.isalpha()]
    n=sum(bool(CYR.fullmatch(a)) for a in chars)
    return n>=4 and n>=len(chars)*.25

def russian_result(old,new):
    """Switch only when new OCR is convincingly Russian and improves fidelity.
    Preserve the original in recovery elsewhere. Do not transliterate genuine Russian."""
    if not new or not cyrillic_candidate(old.text):return False
    phrase=" ".join(l.text for l in new)
    letters=[a for a in phrase if a.isalpha()]
    if not letters or sum(bool(CYR.fullmatch(a)) for a in letters)/len(letters)<.72:return False
    conf=statistics.mean(confidence(l) for l in new)
    ratio=len(phrase)/max(1,len(old.text))
    return .65<=ratio<=1.65 and conf>=65 and conf>=confidence(old)+5

def normalize_toc(lines):
    """Keep each contents item a separate line, preserving numbers.
    Original text and source strip are retained when punctuation is simplified."""
    count=sum(bool(LEADER_END.fullmatch(l.text)) for l in lines)
    return count>=3 or (count>=1 and any(TOC_TITLE.fullmatch(l.text) for l in lines))

def toc_line(text):
    m=LEADER_END.fullmatch(text)
    if not m:return text
    if LEADERS.search(m.group("tail")) or re.search(r"\d+\s+\d+\.",m.group("tail")):return text
    # Uncertain characters between a genuine leader and the final number are
    # not silently accepted as text. The exact OCR and scan remain in appendix.
    return m.group("body").rstrip()+"\t"+m.group("num")

def cover_bounds(im):
    """Continuous dark cover on a pale scanning bed; not a prose page."""
    t=im.copy().convert("L");t.thumbnail((420,420))
    w,h=t.size;px=t.load()
    cols=[sum(px[x,y]<150 for y in range(h))/h for x in range(w)]
    rows=[sum(px[x,y]<150 for x in range(w))/w for y in range(h)]
    xs=[i for i,v in enumerate(cols) if v>.18];ys=[i for i,v in enumerate(rows) if v>.12]
    if not xs or not ys:return None
    a,b,c,d=min(xs),min(ys),max(xs)+1,max(ys)+1
    if (c-a)/w<.30 or (d-b)/h<.48:return None
    hist=t.crop((a,b,c,d)).histogram()
    if sum(hist[:135])/max(1,sum(hist))<.26:return None
    return [max(0,a/w-.012),max(0,b/h-.012),min(1,c/w+.012),min(1,d/h+.012)]

def missing_ink_rows(im,lines,zones):
    """Find line-sized unaccounted ink on original scan after final OCR.
    Unlike a coarse tile detector, one omitted printed line is sufficient.
    A suspected region is never deleted based on this heuristic."""
    t=ImageOps.autocontrast(im.convert("L"),cutoff=.5);t.thumbnail((900,900))
    # Binary ink then mask words using exact source positions.
    ink=t.point(lambda x:255 if x<145 else 0)
    w,h=ink.size; draw=ImageDraw.Draw(ink)
    for l in lines:
        for q in l.words:
            draw.rectangle((max(0,int(q.x/im.width*w)-1),max(0,int(q.y/im.height*h)-1),
                            min(w,int((q.x+q.w)/im.width*w)+1),min(h,int(q.bottom/im.height*h)+1)),fill=0)
    for z in zones:
        a,b,c,d=z["rect"]
        draw.rectangle((int(a*w),int(b*h),int(c*w),int(d*h)),fill=0)
    px=ink.load()
    # Remove long edge rules, without wiping neighboring text.
    for x in range(w):
        if sum(bool(px[x,y]) for y in range(h))>h*.58:draw.line((x,0,x,h),fill=0)
    lo,hi=int(w*.035),int(w*.965)
    counts=[sum(bool(px[x,y]) for x in range(lo,hi)) for y in range(h)]
    active=[y for y,n in enumerate(counts) if max(5,int(w*.013))<=n<=w*.70]
    bands=[]
    for y in active:
        if bands and y-bands[-1][-1]<=max(2,int(h*.003)):bands[-1].append(y)
        else:bands.append([y])
    out=[]
    for band in bands:
        b,d=band[0],band[-1]+1
        if d-b<max(3,int(h*.003)) or d-b>h*.055:continue
        xs=[x for x in range(lo,hi) if any(px[x,y] for y in range(b,d))]
        if not xs or max(xs)-min(xs)<w*.07:continue
        a,c=min(xs),max(xs)+1
        # At least three separated groups of ink, to reject rules and borders.
        if 1+sum(y-x>1 for x,y in zip(xs,xs[1:]))<3:continue
        density=sum(counts[b:d])/max(1,(c-a)*(d-b))
        if density<.035 or density>.77:continue
        out.append([max(0,(a-3)/w),max(0,(b-4)/h),min(1,(c+3)/w),min(1,(d+4)/h)])
    return out

def original_omissions(initial,final,size,zones):
    """Initial lines dropped by a deskew/mask pass, even when final OCR seems confident."""
    rs=[(bounds(l,size,pad=.006),l) for l in final]
    out=[]
    for l in initial:
        r=bounds(l,size)
        if len(l.text.strip())<3 or not any(ch.isalnum() for ch in l.text):continue
        if any(overlap(z["rect"],r)>.55 for z in zones):continue
        hits=[v for q,v in rs if overlap(q,r)>.25]
        if hits and sum(len(v.text) for v in hits)>=.63*len(l.text):continue
        out.append({"kind":"initial_ocr_omission","text":l.text,"rect":r})
    return out

def numeric_table(lines,size):
    """Conservative borderless tables: 4+ successive numbered rows and
    aligned fields separated by large whitespace, never ordinary numbered prose."""
    w,h=size
    ordered=sorted(lines,key=lambda l:(l.y,l.x))
    candidates=[]
    for l in ordered:
        vs=sorted(l.words,key=lambda q:q.x)
        if len(vs)<3 or not re.fullmatch(r"\d{1,4}[.)]?",vs[0].text):continue
        gaps=[i for i,(a,b) in enumerate(zip(vs,vs[1:]),1) if b.x-(a.x+a.w)>max(w*.035,l.h*1.6)]
        if not gaps:continue
        starts=[0]+gaps;ends=gaps+[len(vs)]
        values=[" ".join(q.text for q in vs[a:b]) for a,b in zip(starts,ends)]
        if len(values)<3 or len(values)>8:continue
        candidates.append((l,int(re.match(r"\d+",vs[0].text).group()),[vs[i].x/w for i in starts],values))
    groups=[]
    for item in candidates:
        if groups:
            prev=groups[-1][-1]
            if item[1]==prev[1]+1 and len(item[2])==len(prev[2]) and max(abs(a-b) for a,b in zip(item[2],prev[2]))<.035 and item[0].y-prev[0].bottom<.09*h:
                groups[-1].append(item);continue
        groups.append([item])
    for g in groups:
        if len(g)<4:continue
        rs=[bounds(q[0],size,pad=.008) for q in g]
        return {"rect":[min(r[0] for r in rs),min(r[1] for r in rs),max(r[2] for r in rs),max(r[3] for r in rs)],"rows":[q[3] for q in g]}
    return None

def graphic_page(im):
    """A dark graphic/reversed-text leaf, not ordinary black-on-white prose.

    Retain the complete source as an image, plus separately review any OCR.
    A threshold alone never authorizes deleting text.
    """
    t=im.convert("L");t.thumbnail((400,400));w,h=t.size
    def density(a,b,c,d):
        hist=t.crop((int(w*a),int(h*b),int(w*c),int(h*d))).histogram()
        return sum(hist[:135])/max(1,sum(hist))
    return density(0,0,1,1)>.35 and density(.05,.1,.15,.9)>.24 and density(.85,.1,.95,.9)>.24

def stamp_label(text):
    """Only near-exact standalone institutional names; never infer hidden words."""
    s=" ".join(re.findall(r"[^\W\d_]+",text.casefold()))
    return bool(re.fullmatch(r"(?:m\s+f\s+axundov adına )?(?:azərbaycan milli(?: kitabxanası)?|milli kitabxana(?:sı)?|kitabxanası)|(?:national library(?: of azerbaijan)?|национальная библиотека(?: азербайджана)?)",s))

def graphic_rule(text):
    return bool(re.fullmatch(r"[\s—–_.|=\-·]{3,}",text) and not any(ch.isalnum() for ch in text))

def compact_recovery(items,body="",images=()):
    """Deduplicate image-only crops and exact text already present in prose.
    Keep genuine uncertain material, note evidence and different alternatives.
    """
    norm=lambda t:" ".join(re.findall(r"[^\W\d_]+|\d+",str(t).casefold()))
    main=norm(body); out=[]
    for item in items:
        k=item.get("kind","review"); r=item.get("rect"); t=item.get("text",""); retry=item.get("retry_text","")
        # A crop entirely included in a saved graphic need not appear twice.
        if r and any(overlap(g,r)>.985 for g in images) and not t and not retry and k in ("unread_page","unread_region","unread_line"):continue
        if k in ("unread_line","initial_ocr_omission") and norm(t) and len(norm(t).split())>=4 and norm(t) in main and (not retry or norm(retry)==norm(t)):continue
        if k=="footer_candidate" and not norm(t):continue
        if k=="text_review" and graphic_rule(t):continue
        if any(k==q.get("kind") and t==q.get("text","") and retry==q.get("retry_text","") and r==q.get("rect") for q in out):continue
        if not t and not retry and r and k in ("unread_region","unread_page","unread_line"):
            if any(q.get("kind") in ("unread_region","unread_page","unread_line") and not q.get("text") and not q.get("retry_text") and q.get("rect") and overlap(q["rect"],r)>.96 for q in out):continue
            out=[q for q in out if not(q.get("kind") in ("unread_region","unread_page","unread_line") and not q.get("text") and not q.get("retry_text") and q.get("rect") and overlap(r,q["rect"])>.96)]
        out.append(item)
    return out
