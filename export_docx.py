"""Create a DOCX with native, linked Word footnotes; keep unmatched notes visible."""
from __future__ import annotations
import json, os, re, tempfile, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from ocr_core import MARKER
from book_layout import rtl,ARABIC,joins
from quality_ocr import compact_recovery

W="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL="http://schemas.openxmlformats.org/package/2006/relationships"
CT="http://schemas.openxmlformats.org/package/2006/content-types"
XML="http://www.w3.org/XML/1998/namespace"
ET.register_namespace("w",W)

def ltr(p):
    prop=p._p.get_or_add_pPr()
    bidi=OxmlElement("w:bidi"); bidi.set(qn("w:val"),"0"); prop.append(bidi)
    return p

def elem(parent,tag,attrs=None,text=None):
    e=ET.SubElement(parent,"{"+W+"}"+tag,{"{"+W+"}"+k:str(v) for k,v in (attrs or {}).items()})
    e.text=text
    return e

def add_note(root,n,text):
    note=elem(root,"footnote",{"id":n})
    p=elem(note,"p"); pp=elem(p,"pPr")
    elem(pp,"pStyle",{"val":"FootnoteText"}); elem(pp,"bidi",{"val":"1" if rtl(text) else "0"})
    r=elem(p,"r"); rp=elem(r,"rPr"); elem(rp,"rStyle",{"val":"FootnoteReference"}); elem(rp,"vertAlign",{"val":"superscript"}); elem(r,"footnoteRef")
    for part in re.split(r"([\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]+(?: +[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]+)*)"," "+text):
        if not part:continue
        r=elem(p,"r");rp=elem(r,"rPr");elem(rp,"sz",{"val":"20"})
        if ARABIC.search(part):elem(rp,"rtl",{"val":"1"});elem(rp,"rFonts",{"cs":"Arial"})
        t=elem(r,"t",text=part);t.set("{"+XML+"}space","preserve")

def note_reference(p,n):
    run=p.add_run(); run.font.superscript=True
    ref=OxmlElement("w:footnoteReference"); ref.set(qn("w:id"),str(n)); run._r.append(ref)

def safe_output(path, writer):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.stem+".",suffix=path.suffix,dir=path.parent); os.close(fd)
    try: writer(Path(tmp)); os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def add_text(p,text,fmt=None):
    fmt=fmt or {}
    # Arabic runs are RTL, but do not reverse or change adjacent Latin runs.
    for part in re.split(r"([\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]+(?:[ \t،؛؟.]+[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]+)*)",text):
        if not part:continue
        r=p.add_run(part)
        if ARABIC.search(part):
            r.font.rtl=True
            # use complex-script font as well as the normal typeface
            r._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"),"Arial")
        for key in ("bold","italic","underline"):
            if fmt.get(key):setattr(r.font,key,True)
    return p

def add_formatted(p,text,fmt,start=0):
    """Apply exact character ranges, preserving note markers and Arabic runs."""
    ranges=fmt.get("runs",[]);end=start+len(text)
    valid=[r for r in ranges if isinstance(r.get("start"),int) and isinstance(r.get("end"),int) and r["start"]<end and r["end"]>start and r["start"]<r["end"]]
    points=sorted({start,end}|{max(start,r["start"]) for r in valid}|{min(end,r["end"]) for r in valid})
    for a,b in zip(points,points[1:]):
        flags=dict(fmt)
        for r in valid:
            if r["start"]<=a and b<=r["end"]:
                flags.update({k:r[k] for k in ("bold","italic","underline") if k in r})
        add_text(p,text[a-start:b-start],flags)

def font_style(style,font,size,bold=None):
    style.font.name=font;style.font.size=Pt(size)
    style.font.color.rgb=RGBColor(0,0,0)
    if bold is not None:style.font.bold=bold
    # Word's theme overrides explicit fonts/colors in some readers.
    rp=style._element.get_or_add_rPr();rf=rp.get_or_add_rFonts()
    for k in ("asciiTheme","hAnsiTheme","eastAsiaTheme","cstheme","csTheme"):rf.attrib.pop(qn("w:"+k),None)
    for k in ("ascii","hAnsi","eastAsia","cs"):rf.set(qn("w:"+k),font)
    color=rp.find(qn("w:color"))
    if color is not None:
        for k in ("themeColor","themeTint","themeShade"):color.attrib.pop(qn("w:"+k),None)

def page_number_footer(sec):
    p=sec.footer.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=p.add_run();r.font.size=Pt(10)
    field=OxmlElement("w:fldSimple");field.set(qn("w:instr"),"PAGE")
    inner=OxmlElement("w:r");t=OxmlElement("w:t");t.text="1";inner.append(t);field.append(inner);p._p.append(field)
    sec.different_first_page_header_footer=True # cover is unnumbered

def paragraph_style(p,fmt,block):
    if fmt.get("rtl") or rtl(block):
        p._p.get_or_add_pPr().find(qn("w:bidi")).set(qn("w:val"),"1")
    align={"left":WD_ALIGN_PARAGRAPH.LEFT,"right":WD_ALIGN_PARAGRAPH.RIGHT,"center":WD_ALIGN_PARAGRAPH.CENTER,"justify":WD_ALIGN_PARAGRAPH.JUSTIFY}
    if fmt.get("align") in align:p.alignment=align[fmt["align"]]
    elif rtl(block):p.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    if fmt.get("indent"):p.paragraph_format.first_line_indent=Mm(5)
    if fmt.get("style")=="list":
        p.paragraph_format.left_indent=Mm(5);p.paragraph_format.first_line_indent=Mm(-4)
    if fmt.get("style")=="verse":
        p.paragraph_format.space_after=Pt(8)
        p.paragraph_format.line_spacing=1.0
    if fmt.get("style")=="quote":
        p.paragraph_format.left_indent=Mm(8);p.paragraph_format.right_indent=Mm(4)

def paragraph_records(record):
    blocks=[s.strip("\n") for s in re.split(r"\n[\t ]*\n+",record.get("body","")) if s.strip()]
    previous=record.get("styles",[])
    if len(blocks)==len(previous):
        result=[]
        for i,t in enumerate(blocks):
            fmt=dict(previous[i])
            if fmt.get("text")!=t:fmt.pop("runs",None)
            result.append((t,fmt))
        return result
    # Reuse styles only on exact text when the number of paragraphs has changed.
    result=[]; lookup={}
    for b in previous:lookup.setdefault(b.get("text"),[]).append(b)
    for t in blocks:result.append((t,(lookup.get(t) or [{}]).pop(0)))
    return result

def add_image(doc,project,leaf,rect,sec,review=False):
    from layout_ocr import render_region
    from io import BytesIO
    image=render_region(project.pdf,leaf,rect,dpi=215,max_side=1600,gray=False)
    buf=BytesIO();image.save(buf,format="JPEG",quality=87,optimize=True);buf.seek(0)
    p=ltr(doc.add_paragraph());p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    available=sec.page_width-sec.left_margin-sec.right_margin
    height=sec.page_height-sec.top_margin-sec.bottom_margin
    fraction=.62 if review else .87
    p.add_run().add_picture(buf,width=min(available,int(height*image.width/image.height*fraction)))
    return p

def add_table(doc,rows):
    if not rows or not rows[0]:return
    table=doc.add_table(rows=len(rows),cols=len(rows[0]));table.style="Table Grid"
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            p=ltr(table.cell(i,j).paragraphs[0]);paragraph_style(p,{},value);add_text(p,value)

def appendix_title(language):
    return {"aze":"Yerləşdirilməmiş fraqmentlər — yoxlama","aze_cyrl":"Yerləşdirilməmiş fraqmentlər — yoxlama","rus":"Нераспределённые фрагменты — проверка","tur":"Yerleştirilemeyen parçalar — kontrol","ara":"مقاطع تحتاج إلى المراجعة"}.get(language,"Unplaced fragments — review")

def export(project,path,font="Times New Roman",size=12,heading_size=20,page_size="A5",
           page_breaks=True,allow_partial=False,page_numbers=True):
    path=Path(path)
    records=[(l,project.get(l)) for l in project.leaves]
    missing=[l.key for l,r in records if r is None]
    if missing and not allow_partial: raise ValueError("Incomplete project: "+", ".join(missing[:10]))
    doc=Document(); sec=doc.sections[0]
    sec.page_width=Mm(148 if page_size=="A5" else 210)
    sec.page_height=Mm(210 if page_size=="A5" else 297)
    sec.top_margin=sec.bottom_margin=Mm(16); sec.left_margin=sec.right_margin=Mm(17)
    normal=doc.styles["Normal"]; font_style(normal,font,size)
    normal.paragraph_format.space_after=Pt(5); normal.paragraph_format.line_spacing=1.12
    normal.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.LEFT
    heading=doc.styles["Heading 1"]; font_style(heading,font,heading_size,True)
    sub=doc.styles["Heading 2"];font_style(sub,font,max(size+2,heading_size-3),True)
    if page_numbers:page_number_footer(sec)
    for name,kind in (("Footnote Text",WD_STYLE_TYPE.PARAGRAPH),("Footnote Reference",WD_STYLE_TYPE.CHARACTER)):
        if name not in doc.styles:
            st=doc.styles.add_style(name,kind); st.font.name=font; st.font.size=Pt(10)
            if kind==WD_STYLE_TYPE.CHARACTER: st.font.superscript=True
    foot=ET.Element("{"+W+"}footnotes")
    for n,t in [(-1,"separator"),(0,"continuationSeparator")]:
        x=elem(foot,"footnote",{"id":n,"type":t}); p=elem(x,"p"); r=elem(p,"r"); elem(r,t)
    linked=0; unresolved=[]; review=[]; first=True; appendix=[]; all_changes=[]; prior_p=None;prior_text="";prior_fmt={}
    for leaf,r in records:
        if not first and page_breaks:doc.add_page_break();prior_p=None
        first=False
        if r is None:
            ltr(doc.add_paragraph("[OCR missing: "+leaf.key+"]"))
            review.append(leaf.key+" — OCR MISSING");appendix.append((leaf,{"kind":"missing_page","rect":[0,0,1,1]}));prior_p=None;continue
        notes={}
        for note in r.get("notes",[]):
            n=str(note["number"])
            if n in notes:
                unresolved.append((leaf.key,n,"duplicate"))
                appendix.append((leaf,{"kind":"duplicate_note","text":n+". "+note["text"]}))
                continue
            notes[n]=note
        done=set(); placed_images=set();placed_tables=set()
        for block_idx,(block,fmt) in enumerate(paragraph_records(r)):
            obj=re.fullmatch(r"\[(img|table):(\d+)\]",block.strip())
            if obj:
                idx=int(obj.group(2))-1;kind=obj.group(1);prior_p=None
                if kind=="img" and 0<=idx<len(r.get("images",[])):
                    add_image(doc,project,leaf,r["images"][idx],sec);placed_images.add(idx)
                elif kind=="table" and 0<=idx<len(r.get("tables",[])):
                    add_table(doc,r["tables"][idx]["rows"]);placed_tables.add(idx)
                else:appendix.append((leaf,{"kind":"unresolved_object","text":block}))
                continue
            heading_candidate=(len(block)<=95 and "\n" not in block and block.isupper() and len(re.findall(r"[^\W\d_]",block))>=5 and not MARKER.search(block))
            style=fmt.get("style","heading" if heading_candidate else "normal")
            at_page_boundary=block_idx==0
            left=prior_text.rstrip();right=block.lstrip()
            combined,removed=joins(left,right) if left and right else ("",False)
            base=(prior_p is not None and style=="normal" and prior_fmt.get("style","normal")=="normal" and not prior_fmt.get("rtl") and not fmt.get("rtl") and bool(re.match(r"[^\W\d_]",right)) and not re.search(r"[.!?…:»”)]$",left))
            prior_rect,rect=prior_fmt.get("rect"),fmt.get("rect")
            same_geometry=(prior_rect and rect and abs(prior_rect[0]-rect[0])<.09 and -.01<=rect[1]-prior_rect[3]<=.025 and prior_rect[2]>.70)
            cont=base and ((at_page_boundary and not page_breaks and (removed or (right[0].islower() and not fmt.get("indent")))) or
                           (not at_page_boundary and same_geometry and not fmt.get("indent") and (removed or right[0].islower())))
            if cont:
                p=prior_p
                if removed:
                    last=next((r for r in reversed(p.runs) if r.text),None)
                    if last is not None and last.text.endswith(("-", "\u00ad")):
                        last.text=last.text[:-1]
                        all_changes.append({"leaf":leaf.key,"cross_page" if at_page_boundary else "paragraph_join":left[-60:]+" "+right[:45]})
                    else:add_text(p," ")
                elif combined!=left+right:add_text(p," ")
            else:
                p=ltr(doc.add_paragraph(style="Heading 1" if style=="heading" else "Heading 2" if style=="subheading" else "Normal"))
                paragraph_style(p,fmt,block)
            if style=="toc":
                p.paragraph_format.tab_stops.add_tab_stop(sec.page_width-sec.left_margin-sec.right_margin,WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
                p.paragraph_format.space_after=Pt(3)
            cursor=0
            for m in MARKER.finditer(block):
                add_formatted(p,block[cursor:m.start()],fmt,cursor)
                n=m.group(1)
                if n in notes and n not in done:
                    linked+=1;done.add(n);note_reference(p,linked);add_note(foot,linked,notes[n]["text"])
                else:
                    add_text(p,"["+n+"]",fmt);unresolved.append((leaf.key,n,"missing or repeated reference"))
                cursor=m.end()
            add_formatted(p,block[cursor:],fmt,cursor)
            prior_p=p;prior_text=block;prior_fmt=fmt
        for n,note in notes.items():
            if n not in done:
                label=note.get("source_label",n)
                appendix.append((leaf,{"kind":"unlinked_note","text":str(label)+". "+note["text"]}))
                unresolved.append((leaf.key,n,"unlinked note in appendix"))
        for item in compact_recovery(r.get("recovery",[]),r.get("body",""),r.get("images",[])):
            appendix.append((leaf,item))
        # Unplaced images must not vanish when their placeholder was never positioned.
        saved_images={x.get("object_index") for x in r.get("recovery",[]) if x.get("kind")=="unplaced_img"}
        for i,rect in enumerate(r.get("images",[])):
            if i not in placed_images and i not in saved_images:appendix.append((leaf,{"kind":"unplaced_img","rect":rect}))
        for i,t in enumerate(r.get("tables",[])):
            if i not in placed_tables and not any(x.get("kind")=="unplaced_table" and x.get("object_index")==i for x in r.get("recovery",[])):
                appendix.append((leaf,{"kind":"unplaced_table","rect":t["rect"]}))
        if r.get("warnings"):review.append(leaf.key+" — "+", ".join(r["warnings"]))
        if r.get("dehyphenated"):all_changes.append({"leaf":leaf.key,"line_joins":r["dehyphenated"]})
        if not r.get("body"):prior_p=None
    if appendix:
        doc.add_page_break();h=ltr(doc.add_paragraph(appendix_title(project.options.get("language","eng").split("+")[0]),style="Heading 1"))
        labels={"aze":{"unlinked_note":"Əlaqəsiz haşiyə","unplaced_note_text":"Yerləşdirilməmiş haşiyə mətni","unread_region":"Oxunmamış sahə","unread_page":"Oxunmamış vərəq","text_review":"Mətn yoxlanışı","footer_candidate":"Kolontitul yoxlanışı","table_original":"Cədvəlin əsli","arabic_original":"Ərəb mətninin əsli","arabic_review":"Ərəb mətnini yoxla","arabic_unplaced":"Yerləşdirilməmiş ərəb mətni","mixed_script_original":"Qarışıq yazı yoxlanışı","unplaced_img":"Şəkil","unplaced_table":"Cədvəl"},
                "rus":{"unlinked_note":"Непривязанная сноска","unplaced_note_text":"Нераспределённая сноска","unread_region":"Нераспознанная область","unread_page":"Нераспознанный лист","text_review":"Проверка текста","footer_candidate":"Проверка колонтитула","table_original":"Исходная таблица","arabic_original":"Оригинал арабского текста","arabic_review":"Проверка арабского текста","arabic_unplaced":"Нераспределённый арабский текст","mixed_script_original":"Проверка смешанного письма","unplaced_img":"Изображение","unplaced_table":"Таблица"},
                "tur":{"unlinked_note":"Bağlanmamış dipnot","unread_region":"Okunmamış alan","text_review":"Metin kontrolü","unplaced_img":"Görsel","table_original":"Tablonun aslı"}}
        labels["rus"].update({"initial_ocr_omission":"Строка из первого OCR","unread_line":"Пропущенная область строки","coverage_review_page":"Проверка покрытия листа","alternate_script_ocr":"Первоначальный OCR русского текста","alternate_note_ocr":"Первоначальный OCR сноски","note_source_review":"Оригинал сносок","toc_original":"Исходная строка оглавления","cover_text_review":"Текст обложки — проверка"})
        labels["aze"].update({"initial_ocr_omission":"İlk OCR sətri","unread_line":"Oxunmamış sətir","coverage_review_page":"Vərəqin yoxlanışı","alternate_script_ocr":"İlkin OCR mətni","alternate_note_ocr":"İlkin haşiyə OCR","note_source_review":"Haşiyələrin əsli","toc_original":"Mündəricat sətrinin əsli","cover_text_review":"Üz qabığının mətni — yoxlama"})
        language=project.options.get("language","eng").split("+")[0]
        for leaf,item in appendix:
            kind=item.get("kind","review");name=labels.get(language,{}).get(kind,kind.replace("_"," ").capitalize())
            p=ltr(doc.add_paragraph());p.paragraph_format.keep_with_next=True;p.paragraph_format.space_before=Pt(5);p.add_run(f"PDF {leaf.page+1} {leaf.side if leaf.side!='S' else ''} — {name}").bold=True
            if item.get("text"):
                p=ltr(doc.add_paragraph());paragraph_style(p,{},item["text"]);add_text(p,item["text"])
            if item.get("retry_text") and item.get("retry_text")!=item.get("text"):
                p=ltr(doc.add_paragraph());add_text(p,item["retry_text"])
            if item.get("rect"):add_image(doc,project,leaf,item["rect"],sec,review=True)
    # Add footnotes with proper OOXML relationship and content type, native references.
    def write(temp):
        b=temp.with_suffix(".base.docx")
        try:
            doc.save(b)
            with zipfile.ZipFile(b) as src,zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as dst:
                for item in src.infolist():
                    data=src.read(item.filename)
                    if linked and item.filename=="word/_rels/document.xml.rels":
                        x=ET.fromstring(data); ids={e.get("Id") for e in x}
                        k=1
                        while "rId"+str(k) in ids: k+=1
                        ET.SubElement(x,"{"+REL+"}Relationship",{"Id":"rId"+str(k),"Type":"http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes","Target":"footnotes.xml"})
                        ET.register_namespace("",REL)
                        data=ET.tostring(x,encoding="utf-8",xml_declaration=True)
                    elif linked and item.filename=="[Content_Types].xml":
                        x=ET.fromstring(data)
                        ET.SubElement(x,"{"+CT+"}Override",{"PartName":"/word/footnotes.xml","ContentType":"application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"})
                        ET.register_namespace("",CT)
                        data=ET.tostring(x,encoding="utf-8",xml_declaration=True)
                    dst.writestr(item,data)
                if linked: dst.writestr("word/footnotes.xml",ET.tostring(foot,encoding="utf-8",xml_declaration=True))
            with zipfile.ZipFile(temp) as z:
                if z.testzip(): raise ValueError("DOCX ZIP validation failed")
                x=ET.fromstring(z.read("word/document.xml"))
                refs=[e.get("{"+W+"}id") for e in x.iter("{"+W+"}footnoteReference")]
                if refs!=list(map(str,range(1,linked+1))): raise ValueError("Footnote references invalid")
                if linked:
                    notes_xml=ET.fromstring(z.read("word/footnotes.xml"))
                    ids=[e.get("{"+W+"}id") for e in notes_xml if int(e.get("{"+W+"}id"))>0]
                    if ids!=refs: raise ValueError("Footnote ids invalid")
        finally:
            if b.exists(): b.unlink()
    safe_output(path,write)
    stats={"pages":len(records),"missing":missing,"linked":linked,"unresolved":unresolved,"review":review,"appendix_count":len(appendix),"hyphen_changes":all_changes}
    safe_output(path.with_suffix(".ocr-report.json"),lambda p:p.write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding="utf-8"))
    return stats

def export_txt(project,path,allow_partial=False):
    parts=[];appendix=[]
    for leaf in project.leaves:
        r=project.get(leaf)
        if r is None:
            if not allow_partial:raise ValueError("Incomplete: "+leaf.key)
            parts.append("[OCR missing: "+leaf.key+"]");continue
        body=r.get("body","");linked=set(MARKER.findall(body))
        parts.append(MARKER.sub(lambda m:"["+m.group(1)+"]",body))
        for n in r.get("notes",[]):
            entry=str(n.get("source_label",n["number"]))+". "+n["text"]
            if n["number"] in linked:parts.append(entry)
            else:appendix.append(leaf.key+" — "+entry)
        for item in r.get("recovery",[]):
            appendix.append(leaf.key+" — "+item.get("kind","review")+": "+item.get("text","[See Word / original PDF for image]")+("\n"+item["retry_text"] if item.get("retry_text") and item.get("retry_text")!=item.get("text") else ""))
    if appendix:parts.extend([appendix_title(project.options.get("language","eng").split("+")[0]),*appendix])
    safe_output(path,lambda p:p.write_text("\n\n".join(parts),encoding="utf-8"))
