"""Remove only confirmed repeated marginal text; retain its source metadata."""
import re
from collections import defaultdict
from book_layout import DATE

def signature(text):
    t=" ".join(text.casefold().split())
    t=re.sub(r"[^\w ]+","",t)
    if len(t)<7 or len(t)>110 or DATE.match(t):return None
    return t

def marginal_candidates(r):
    if not r or r.get("edited") or r.get("angle"):return []
    out=[]
    for i,b in enumerate(r.get("styles",[])):
        rect=b.get("rect",[])
        if len(rect)!=4 or b.get("style") in ("verse","object") or b.get("rtl"):continue
        # at most one thin line in top/bottom margin; genuine chapter title may be
        # there once, but will not match the 3-distinct-page rule.
        if (rect[3]<.115 or rect[1]>.925) and rect[3]-rect[1]<.035 and "\n" not in b.get("text",""):
            sig=signature(b.get("text",""))
            if sig:out.append(("block",i,sig,rect[3]<.115))
    for i,b in enumerate(r.get("ignored_text",[])):
        if b.get("reason") not in ("running_header","footer_candidate","repeated_header"):continue
        sig=signature(b.get("text",""))
        if sig:out.append(("ignored",i,sig,b["rect"][3]<.115))
    return out

def confirm_headers(project,leaf):
    # Bounded local window includes alternating left/right running headers.
    nearby=[l for l in project.leaves if abs(l.page-leaf.page)<=10]
    records={l:project.get(l) for l in nearby};groups=defaultdict(list)
    for l,r in records.items():
        for typ,i,sig,top in marginal_candidates(r):groups[sig,top].append((l,typ,i))
    for sig,matches in groups.items():
        if len({l.page for l,_,_ in matches})<3:continue
        for l,typ,i in matches:
            r=records[l]
            if typ=="block":
                # collect confirmed candidate texts first, not fragile indices
                b=r["styles"][i]; r.setdefault("_confirmed_headers",[]).append(b["text"])
            else:
                b=r["ignored_text"][i]
                if b.get("reason")!="repeated_header":
                    b["reason"]="repeated_header"
                    r.setdefault("_confirmed_headers",[]).append(b["text"])
    changed=[]
    for l,r in records.items():
        if not r:continue
        confirmed=set(r.pop("_confirmed_headers",[]))
        if not confirmed:continue
        if not r.get("edited"):
            new=[]
            for b in r.get("styles",[]):
                if b.get("text") in confirmed and (b.get("rect",[0,0,0,1])[3]<.115 or b.get("rect",[0,0,0,1])[1]>.925):
                    r.setdefault("ignored_text",[]).append({"text":b["text"],"rect":b["rect"],"reason":"repeated_header"})
                    r.setdefault("zones",[]).append({"kind":"ignore","rect":b["rect"],"reason":"repeated_header"})
                else:new.append(b)
            r["styles"]=new;r["body"]="\n\n".join(b["text"] for b in new)
            r["recovery"]=[q for q in r.get("recovery",[]) if not(q.get("kind")=="footer_candidate" and q.get("text") in confirmed)]
            if not r["recovery"]:r["warnings"]=[w for w in r.get("warnings",[]) if w!="recovery_appendix"]
            project.put(l,r);changed.append(l)
    return changed
