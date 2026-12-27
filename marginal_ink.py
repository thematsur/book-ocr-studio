"""Conservative visual matching of recurring marginal ink before OCR.
Templates are kept in memory; only matches on the current leaf are excluded.
No text is guessed from the repeated pixels; the original PDF stays intact.
"""
from PIL import Image, ImageChops, ImageFilter, ImageOps
W,H=480,680

def ink(im):
    return ImageOps.autocontrast(im.convert("L"),cutoff=.5).resize((W,H),Image.Resampling.LANCZOS).point(lambda x:255 if x<165 else 0)

def count(im):
    return im.histogram()[255]

def similarity(a,b):
    if a.size!=b.size:return 0
    union=count(ImageChops.lighter(a,b))
    return count(ImageChops.darker(a,b))/union if union else 0

def bands(im):
    # At least two visible lines/words, not a blank strip or the entire page.
    out=[]
    for lo,hi in ((int(.015*H),int(.125*H)),(int(.87*H),int(.985*H))):
        rows=[i for i in range(lo,hi) if count(im.crop((0,i,W,i+1)))>=4]
        groups=[]
        for y in rows:
            if groups and y-groups[-1][-1]<=3:groups[-1].append(y)
            else:groups.append([y])
        for g in groups:
            if len(g)<4 or len(g)>H*.085 or g[0]<=lo+1 and g[-1]>=hi-1:continue
            y0,y1=g[0]-1,g[-1]+2
            patch=im.crop((0,y0,W,y1)); x0,_,x1,_=patch.getbbox()
            if x1-x0<W*.13 or count(patch)<100:continue
            # Only remove the horizontal span actually occupied by the template.
            out.append((max(0,x0-2),y0,min(W,x1+2),y1))
    return out

def match(im,box,reference):
    # Exact placement with a 1px tolerance for source/render sampling differences.
    x,y,u,v=box
    candidates=[]
    for dx,dy in ((0,0),(0,-1),(0,1),(-1,0),(1,0)):
        b=(x+dx,y+dy,u+dx,v+dy)
        if b[0]<0 or b[1]<0 or b[2]>W or b[3]>H:continue
        score=similarity(reference,im.crop(b));candidates.append((score,b))
    return max(candidates,default=(0,box))

def train(images):
    """Require recurrence across >=4 distinct source pages and most samples."""
    ims=[ink(im) for im in images]
    if len(ims)<4:return []
    threshold=max(4,(len(ims)*7+9)//10)
    selected=[]
    for im in ims[:min(4,len(ims))]:
        for box in bands(im):
            ref=im.crop(box)
            if sum(match(q,box,ref)[0]>=.76 for q in ims)<threshold:continue
            if any(abs(box[1]-b[1])<=3 and abs(box[3]-b[3])<=3 for b,_ in selected):continue
            selected.append((box,ref))
    return selected

def zones_for(im,templates):
    binary=ink(im);out=[]
    for box,ref in templates:
        score,b=match(binary,box,ref)
        # Strict local verification. Reject if the current marginal text differs.
        if score>=.84:
            patch=binary.crop(b)
            # Do not erase a new line or a significant amount of new ink in
            # an otherwise recurring area (e.g. an extra heading or note).
            extra=ImageChops.subtract(patch,ref.filter(ImageFilter.MaxFilter(3)))
            if count(extra)>max(12,count(ref)*.14):continue
            if any(count(extra.crop((0,i,extra.width,i+1)))>=8 and not count(ref.crop((0,max(0,i-1),ref.width,min(ref.height,i+2)))) for i in range(extra.height)):continue
            x,y,u,v=b
            out.append({"kind":"ignore","reason":"repeated_margin_visual","rect":[x/W,y/H,u/W,v/H]})
    return out

def learn(pdf,leaves,stop):
    import ocr_core as c
    result={}
    for side in ('S','L','R'):
        eligible=[l for l in leaves if l.side==side and l.page>0 and l!=leaves[-1]]
        if len(eligible)<4:continue
        sample=[eligible[round(i*(len(eligible)-1)/(min(10,len(eligible))-1))] for i in range(min(10,len(eligible)))]
        imgs=[]
        for l in sample:
            if stop():raise c.Cancelled()
            imgs.append(c.render(pdf,l,100,max_side=850))
        result[side]=train(imgs)
    return result
