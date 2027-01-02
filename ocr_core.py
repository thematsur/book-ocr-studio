"""Offline book OCR engine. No network calls. One leaf in memory at a time."""
from __future__ import annotations
import csv, hashlib, io, json, os, re, shutil, statistics, subprocess, tempfile, time
from dataclasses import dataclass, asdict, field
from pathlib import Path
from collections import defaultdict
from typing import Callable
import fitz
from PIL import Image, ImageOps

VERSION = "1.0.4"
LANGUAGES = ("aze", "aze_cyrl", "tur", "eng", "rus", "ara")
CACHE_VERSION = 9
SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
MARKER = re.compile(r"\[fn:(\d{1,3})\]")
NOTE_START = re.compile(r"^\s*(?:\[(\d{1,3})\]|\((\d{1,3})\)|(\d{1,3})[.)]?|([⁰¹²³⁴⁵⁶⁷⁸⁹]+))\s+(.+)$")

class Cancelled(Exception): pass

@dataclass(frozen=True)
class Leaf:
    page: int
    side: str = "S"
    @property
    def key(self): return f"p{self.page+1:05d}_{self.side}"

@dataclass
class Word:
    text: str
    x: int
    y: int
    w: int
    h: int
    conf: float
    line: tuple
    chars: list = field(default_factory=list)
    @property
    def bottom(self): return self.y + self.h

@dataclass
class Line:
    words: list
    @property
    def text(self): return " ".join(w.text for w in self.words)
    @property
    def x(self): return min(w.x for w in self.words)
    @property
    def y(self): return min(w.y for w in self.words)
    @property
    def bottom(self): return max(w.bottom for w in self.words)
    @property
    def h(self): return statistics.median(w.h for w in self.words if w.h > 0)

def plan(pdf, mode="auto"):
    if mode not in ("auto", "single", "spread"): raise ValueError("Invalid layout")
    leaves = []
    with fitz.open(pdf) as doc:
        if doc.needs_pass: raise ValueError("Password-protected PDF is not supported")
        for i, page in enumerate(doc):
            r = page.rect
            from book_layout import split_candidate
            split = mode == "spread" or (mode == "auto" and split_candidate(page))
            leaves.extend([Leaf(i, "L"), Leaf(i, "R")] if split else [Leaf(i)])
    return leaves

def needs_review(result):
    if not result:return False
    informational={"line_wraps_joined_review","recovery_appendix","blank_candidate","cover_preserved"}
    return (any(w not in informational for w in result.get("warnings",[]))
            or any(r.get("kind") not in ("arabic_original","table_original") for r in result.get("recovery",[])))

def progress_estimate(total,finished,elapsed):
    """Elapsed time and estimated remainder for the current run, not cached pages."""
    if finished>=total:return 0
    if finished<2 or elapsed<=0:return None
    return max(0,(total-finished)*elapsed/finished)

def closest_leaf(leaves,previous):
    if previous is None:return None
    return next((l for l in leaves if l.key==previous.key),next((l for l in leaves if l.page==previous.page),None))

def clip_rect(page, side):
    r = page.rect
    if side == "S": return r
    # Slight shared gutter prevents cutting characters touching the fold.
    from book_layout import spread_geometry
    mid = r.x0+r.width*spread_geometry(page)[1]
    overlap = min(r.width*.006, 4)
    return fitz.Rect(r.x0,r.y0,mid+overlap,r.y1) if side=="L" else fitz.Rect(mid-overlap,r.y0,r.x1,r.y1)

def render(pdf, leaf, dpi=300, max_side=4200, gray=True):
    with fitz.open(pdf) as doc:
        p=doc[leaf.page]; r=clip_rect(p,leaf.side)
        scale=min(dpi/72, max_side/max(r.width,r.height))
        pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=r,
                         colorspace=fitz.csGRAY if gray else fitz.csRGB,alpha=False)
        return Image.frombytes("L" if gray else "RGB",(pix.width,pix.height),pix.samples)

def deskew(im):
    # Small-angle projection test on a miniature, avoiding large arrays/extra dependencies.
    thumb=im.copy(); thumb.thumbnail((650,650))
    thumb=ImageOps.autocontrast(thumb.convert("L"))
    def score(angle):
        b=thumb.rotate(angle,resample=Image.Resampling.BILINEAR,fillcolor=255).point(lambda x:255 if x<155 else 0)
        hist=b.resize((1,b.height),Image.Resampling.BOX)
        v=list(hist.getdata())
        return sum((v[i]-v[i-1])**2 for i in range(1,len(v)))
    base=score(0)
    if base<=0: return im,0
    best=max((score(a),a) for a in (-5,-4,-3,-2,-1,-.5,0,.5,1,2,3,4,5))
    if best[0] < base*1.12 or best[1]==0: return im,0
    return im.rotate(best[1],resample=Image.Resampling.BICUBIC,fillcolor=255),best[1]

def tesseract_path():
    for p in (shutil.which("tesseract"),"/opt/local/bin/tesseract","/usr/local/bin/tesseract","/opt/homebrew/bin/tesseract"):
        if p and os.path.isfile(p) and os.access(p,os.X_OK): return p
    raise RuntimeError("Tesseract not found. Install via Install-dependencies.command / MacPorts.")

def tess_args(data=None):
    return ["--tessdata-dir",str(data)] if data else []

def installed_languages(data=None):
    out=subprocess.run([tesseract_path(),*tess_args(data),"--list-langs"],capture_output=True,text=True,timeout=15,check=True)
    return set(out.stdout.splitlines()) & set(LANGUAGES)

def run_ocr(im,language,stop:Callable[[],bool],psm=3,data=None):
    env=os.environ.copy()
    env["OMP_THREAD_LIMIT"]="1"
    with tempfile.TemporaryDirectory(prefix="bookocr-") as folder:
        p=Path(folder)/"page.png"; im.save(p,dpi=(300,300))
        base=Path(folder)/"result"
        args=[tesseract_path(),str(p),str(base),*tess_args(data),"-l",language,"--oem","1","--psm",str(psm),"tsv","makebox"]
        # Use files for output to avoid pipe deadlocks on large pages.
        with open(Path(folder)/"out.tsv","w+b") as out,open(Path(folder)/"error.txt","w+b") as err:
            proc=subprocess.Popen(args,stdout=out,stderr=err,env=env)
            start=time.monotonic()
            try:
                while proc.poll() is None:
                    if stop(): raise Cancelled()
                    if time.monotonic()-start>240: raise RuntimeError("OCR timed out (240 seconds)")
                    time.sleep(.13)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=3)
                    except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            if proc.returncode:
                err.seek(0); raise RuntimeError(err.read().decode("utf-8","replace")[-2000:])
            return (base.with_suffix(".tsv").read_text(encoding="utf-8",errors="replace"),base.with_suffix(".box").read_text(encoding="utf-8",errors="replace"))

def parse_tsv(tsv,boxes="",page_height=0):
    groups={}
    for r in csv.DictReader(io.StringIO(tsv),delimiter="\t",quoting=csv.QUOTE_NONE):
        if r.get("level")!="5" or not (r.get("text") or "").strip(): continue
        try:
            key=tuple(int(r[k]) for k in ("block_num","par_num","line_num"))
            w=Word(r["text"].strip(),*(int(r[k]) for k in ("left","top","width","height")),float(r["conf"]),key)
            if w.h>0 and w.w>0: groups.setdefault(key,[]).append(w)
        except (ValueError,KeyError,TypeError): continue
    # Character geometry makes trailing ASCII superscripts detectable even
    # when Tesseract puts the number in the same word.
    grid=defaultdict(list)
    if page_height:
        for row in boxes.splitlines():
            try:
                char,x,y,xx,yy,_=row.rsplit(" ",5)
                x,y,xx,yy=map(int,(x,y,xx,yy))
                top,bottom=page_height-yy,page_height-y
                cx,cy=(x+xx)//2,(top+bottom)//2
                grid[(cx//64,cy//64)].append((char,x,top,xx,bottom,cx,cy))
            except ValueError: continue
        for ws in groups.values():
            for w in ws:
                for gx in range(w.x//64,(w.x+w.w)//64+1):
                    for gy in range(w.y//64,(w.y+w.h)//64+1):
                        w.chars.extend(c[:5] for c in grid.get((gx,gy),[]) if w.x<=c[5]<=w.x+w.w and w.y<=c[6]<=w.y+w.h)
                w.chars.sort(key=lambda c:c[1])
    return [Line(ws) for ws in groups.values()]

def _marker(line, note_ids, symbols=None):
    """Convert only explicit or high-confidence raised numeric references."""
    result=[]; used=set(); words=line.words; symbols=symbols or {}
    med=statistics.median(w.h for w in words)
    for i,w in enumerate(words):
        t=w.text; prev=words[i-1] if i else None
        # Unambiguous printed star/dagger reference only; quote-like marks are not guessed.
        sm=re.search(r"([*†‡]{1,3})(?=[.,;:!?»”)]*$)",t)
        if sm and (n:=symbols.get(sm.group(1))) in note_ids and n not in used:
            result.append(t[:sm.start()]+f"[fn:{n}]"+t[sm.end():]);used.add(n);continue
        # Attached raised numeric reference followed by punctuation.
        pm=re.fullmatch(r"(.+?)([0-9]{1,3})([.,;:!?»”\x22)]+)",t)
        if pm and (n:=str(int(pm.group(2)))) in note_ids and n not in used and w.conf>=40:
            chars=w.chars; cut=len(pm.group(1)); stop=cut+len(pm.group(2))
            if "".join(q[0] for q in chars)==t:
                normal=chars[:cut]; raised=chars[cut:stop]
                h=statistics.median(q[4]-q[2] for q in normal); baseline=statistics.median(q[4] for q in normal)
                if h>0 and all(q[4]-q[2]<=h*.85 and q[4]<=baseline-h*.16 for q in raised):
                    result.append(pm.group(1)+f"[fn:{n}]"+pm.group(3));used.add(n);continue
        # Unicode superscript, including a trailing reference attached to a word.
        m=re.search(r"([⁰¹²³⁴⁵⁶⁷⁸⁹]+)(?=[.,;:!?»”\x22)]*$)",t)
        if m and (n:=str(int(m.group(1).translate(SUPERSCRIPTS)))) in note_ids and n not in used:
            result.append(t[:m.start()]+f"[fn:{n}]"+t[m.end():]); used.add(n); continue
        # Attached ASCII digit(s) must have character-box evidence that
        # they really are raised, not a regular number in a word.
        m=re.fullmatch(r"(.+?)([0-9]{1,3})",t)
        if m and (n:=str(int(m.group(2)))) in note_ids and n not in used and w.conf>=40:
            chars=w.chars
            if "".join(c[0] for c in chars)==t and len(chars)>len(m.group(2)):
                cut=len(chars)-len(m.group(2)); normal=chars[:cut]; raised=chars[cut:]
                h=statistics.median(c[4]-c[2] for c in normal); baseline=statistics.median(c[4] for c in normal)
                if h>0 and all(c[4]-c[2]<=h*.83 and c[4]<=baseline-h*.20 for c in raised):
                    result.append(m.group(1)+f"[fn:{n}]"); used.add(n); continue
        m=re.fullmatch(r"\[(\d{1,3})\]",t)
        if m and (n:=str(int(m.group(1)))) in note_ids and n not in used:
            result.append(f"[fn:{n}]"); used.add(n); continue
        if prev and t.isdecimal() and len(t)<=3:
            n=str(int(t))
            if n in note_ids and n not in used and w.conf>=40 and prev.h>=med*.83 and w.h<=prev.h*.78 and w.bottom<=prev.bottom-prev.h*.20 and -prev.w*.1 <= w.x-(prev.x+prev.w) <= max(12,prev.h*.65):
                result.append(f"[fn:{n}]"); used.add(n); continue
        result.append(t)
    return re.sub(r" +(?=\[fn:\d+\])","", " ".join(result)),used

def extract_layout(lines,width,height):
    """Conservative bottom-note detection, preserving unlinked text and warnings.
    Never infer a link from a bare body number without geometric evidence.
    """
    if not lines: return {"body":"","notes":[],"warnings":["no_text"],"confidence":0,"low_words":0,"word_count":0}
    allw=[w for l in lines for w in l.words]
    body_sizes=[l.h for l in lines if height*.14 <= l.y < height*.62 and len(l.words)>=3]
    main=statistics.median(body_sizes or [l.h for l in lines])
    # Start in bottom half, only where smaller numbered text is separated
    # from body or in a separate Tesseract block.
    visual=sorted(enumerate(lines),key=lambda x:(x[1].y,x[1].x))
    start=None
    for k,(idx,l) in enumerate(visual):
        m=NOTE_START.match(l.text)
        if not m or l.y<height*.60 or l.h>main*.89: continue
        previous=visual[k-1][1] if k else None
        gap=l.y-previous.bottom if previous else 999
        block=l.words[0].line[0]
        if gap>=main*.55 or (previous and previous.words[0].line[0]!=block):
            start=k; break
    notes=[]; removed=set(); warnings=[]
    if start is not None:
        for idx,l in visual[start:]:
            # Don't consume normal-sized body, running page numbers, or large headings.
            if l.h>main*1.10 or re.fullmatch(r"\s*\d{1,4}\s*",l.text): continue
            m=NOTE_START.match(l.text)
            if m:
                raw=next(g for g in m.groups()[:4] if g is not None)
                n=str(int(raw.translate(SUPERSCRIPTS)))
                if any(x["number"]==n for x in notes):
                    warnings.append("duplicate_note:"+n); continue
                notes.append({"number":n,"text":m.group(5)}); removed.add(idx)
            elif notes and l.h<=main*.97:
                notes[-1]["text"]+=" "+l.text; removed.add(idx)
    ids={n["number"] for n in notes}
    # Body order is Tesseract's reading order, not naive y-order across columns.
    parts=[]; seen=set(); prev=None
    for idx,l in enumerate(lines):
        if idx in removed: continue
        t,used=_marker(l,ids-seen)
        seen|=used
        key=l.words[0].line[:2]
        # Separate paragraphs on a layout gap or different OCR paragraph.
        if prev is not None and (key!=prev.words[0].line[:2] or l.y-prev.bottom>main*.95):
            parts.append("\n\n")
        elif prev is not None: parts.append(" ")
        parts.append(t)
        prev=l
    for n in sorted(ids-seen,key=int): warnings.append("unlinked_note:"+n)
    confs=[w.conf for w in allw if w.conf>=0]
    mean=round(sum(confs)/len(confs),1) if confs else 0
    low=sum(c<65 for c in confs)
    if mean<80 or (confs and low/len(confs)>.14): warnings.append("low_confidence")
    # Preserve actual Arabic quotations, flag mixed script for human review.
    if re.search(r"[\u0590-\u08ff]", "".join(parts)): warnings.append("rtl_script_review")
    return {"body":"".join(parts),"notes":notes,"warnings":warnings,"confidence":mean,"low_words":low,"word_count":len(allw),"uncertain":[{"text":w.text,"conf":w.conf} for w in allw if 0<=w.conf<65][:200]}

def recognize(pdf,leaf,language,dpi,stop,enhance=True,psm=3,data=None,zones=None,margin_templates=()):
    from layout_ocr import recognize as advanced
    return advanced(pdf,leaf,language,dpi,stop,enhance,psm,data,zones,margin_templates)

def fingerprint(pdf):
    h=hashlib.sha256()
    with open(pdf,"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def atomic_json(path,obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False,indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

class Project:
    def __init__(self,pdf,language="aze",mode="auto",dpi=300,enhance=True,psm=3,data=None,root=None):
        self.pdf=Path(pdf).resolve(); self.leaves=plan(pdf,mode); self._margin_templates=None
        self.options=dict(language=language,mode=mode,dpi=int(dpi),enhance=bool(enhance),psm=int(psm),data=str(data) if data else "")
        key=hashlib.sha256(json.dumps([CACHE_VERSION,fingerprint(pdf),self.options],sort_keys=True).encode()).hexdigest()[:24]
        root=Path(root) if root else Path.home()/"Library"/"Application Support"/"Book OCR Studio"/"Projects"
        self.path=root/key; self.path.mkdir(parents=True,exist_ok=True)
        atomic_json(self.path/"project.json",{"pdf":str(self.pdf),"options":self.options,"leaves":[asdict(l) for l in self.leaves],"version":VERSION})
    def path_for(self,leaf): return self.path/(leaf.key+".json")
    def get(self,leaf):
        p=self.path_for(leaf)
        if not p.is_file(): return None
        with p.open(encoding="utf-8") as f: return json.load(f)
    def put(self,leaf,r): atomic_json(self.path_for(leaf),r)
    def completed(self): return sum(self.path_for(l).is_file() for l in self.leaves)
    def get_zones(self,leaf):
        p=self.path/(leaf.key+".zones.json")
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    def put_zones(self,leaf,zones):
        p=self.path/(leaf.key+".zones.json")
        if zones is None:p.unlink(missing_ok=True)
        else:atomic_json(p,zones)
    def process(self,leaf,stop):
        started=time.monotonic()
        if self._margin_templates is None:
            from marginal_ink import learn
            self._margin_templates=learn(self.pdf,self.leaves,stop)
        r=recognize(self.pdf,leaf,stop=stop,zones=self.get_zones(leaf),margin_templates=self._margin_templates.get(leaf.side,()),**{k:v for k,v in self.options.items() if k!="mode"})
        r["ocr_seconds"]=round(time.monotonic()-started,2); self.put(leaf,r)
        from header_review import confirm_headers
        self.header_updates=confirm_headers(self,leaf)
        return self.get(leaf)

