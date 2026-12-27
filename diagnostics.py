"""Local, opt-in diagnostic bundle: images + machine-readable OCR results."""
import io, json, os, platform, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from PIL import ImageDraw, Image
from ocr_core import VERSION, render, Cancelled, installed_languages, tesseract_path

def export_diagnostic(project, destination, leaves, stop=lambda:False, progress=lambda n,t:None):
    destination=Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(suffix=".zip",dir=destination.parent);os.close(fd)
    start=time.monotonic()
    def write_json(z,name,value):z.writestr(name,json.dumps(value,ensure_ascii=False,indent=2))
    try:
        try:
            langs=sorted(installed_languages(project.options.get("data") or None))
            version=subprocess.run([tesseract_path(),"--version"],capture_output=True,text=True,timeout=10).stdout.splitlines()[0]
        except Exception:langs=[];version="unknown"
        manifest={"app_version":VERSION,"pdf_name":project.pdf.name,
                  "settings":{k:v for k,v in project.options.items() if k!="data"},
                  "platform":platform.system()+" "+platform.release(),"python":platform.python_version(),
                  "tesseract":version,"languages":langs,"pages":[]}
        with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for i,leaf in enumerate(leaves,1):
                if stop():raise Cancelled()
                progress(i,len(leaves))
                r=project.get(leaf); prefix="pages/"+leaf.key+"/"
                image=render(project.pdf,leaf,dpi=180,max_side=2400,gray=False)
                b=io.BytesIO();image.save(b,format="JPEG",quality=88);z.writestr(prefix+"original.jpg",b.getvalue())
                if r:
                    result={k:v for k,v in r.items()}
                    write_json(z,prefix+"ocr.json",result)
                    z.writestr(prefix+"text.txt",r.get("body","")+"\n\nNOTES\n"+"\n".join(str(n["number"])+" | "+n["text"] for n in r.get("notes",[])))
                    annotated=image.copy();d=ImageDraw.Draw(annotated)
                    colors={"text":"#268440","note":"#3377dd","image":"#e88a20","ignore":"#bb2233","table":"#833cc5","arabic":"#0098a8"}
                    for a in (r.get("text_preview",[])+r.get("zones",[])):
                        x,y,u,v=a["rect"];d.rectangle((x*image.width,y*image.height,u*image.width,v*image.height),outline=colors.get(a["kind"],"#555555"),width=3)
                    b=io.BytesIO();annotated.save(b,format="JPEG",quality=83);z.writestr(prefix+"regions.jpg",b.getvalue())
                zones=project.get_zones(leaf)
                if zones is not None:write_json(z,prefix+"manual_zones.json",zones)
                manifest["pages"].append({"key":leaf.key,"recognized":r is not None,"warnings":r.get("warnings",[]) if r else [],"ocr_seconds":r.get("ocr_seconds") if r else None})
            manifest["export_seconds"]=round(time.monotonic()-start,2)
            write_json(z,"manifest.json",manifest)
        with zipfile.ZipFile(tmp) as z:
            if z.testzip():raise ValueError("Diagnostic archive is damaged")
        os.replace(tmp,destination)
        return len(leaves)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
