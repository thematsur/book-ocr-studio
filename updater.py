"""Explicit, checksummed release updates. Never touches project data."""
import hashlib, json, os, plistlib, re, shutil, stat, subprocess, sys, tempfile, time, urllib.request, urllib.parse, zipfile
from pathlib import Path, PurePosixPath

REPO="thematsur/book-ocr-studio"
API="https://api.github.com/repos/"+REPO+"/releases/latest"
BUNDLE_ID="com.thematsur.bookocrstudio"
MAX_ARCHIVE=100*1024*1024

def version_tuple(v):
    if not re.fullmatch(r"v?\d+\.\d+\.\d+",v):raise ValueError("Invalid release version")
    return tuple(map(int,v.lstrip("v").split(".")))

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Book-OCR-Studio-Updater","Accept":"application/json" if url==API else "application/octet-stream"}),timeout=20)

def check(current):
    with request(API) as response:
        if urllib.parse.urlsplit(response.geturl()).hostname!="api.github.com":raise ValueError("Unexpected release API host")
        release=json.loads(response.read(2*1024*1024))
    tag=release["tag_name"];version=tag.lstrip("v")
    if release.get("draft") or release.get("prerelease") or version_tuple(tag)<=version_tuple(current):return None
    name=f"Book-OCR-Studio-{version}-Mac.zip"
    url=f"https://github.com/{REPO}/releases/download/{tag}/{name}"
    asset=next((a for a in release.get("assets",[]) if a.get("name")==name and a.get("browser_download_url")==url),None)
    if not asset:raise ValueError("Release archive not found")
    digest=asset.get("digest") or ""
    if not re.fullmatch("sha256:[0-9a-f]{64}",digest):raise ValueError("Verified SHA-256 unavailable; use manual installation")
    return {"version":version,"url":url,"digest":digest[7:],"size":int(asset["size"]),"notes":str(release.get("body") or "")[:3000]}

def bundle_path():
    p=Path(__file__).resolve()
    return next((a for a in p.parents if a.name=="Book OCR Studio.app"),None)

def validate_bundle(path,version):
    with (path/"Contents/Info.plist").open("rb") as f:info=plistlib.load(f)
    if info.get("CFBundleIdentifier")!=BUNDLE_ID or info.get("CFBundleShortVersionString")!=version:raise ValueError("Incorrect app bundle")
    for r in ("MacOS/BookOCRStudio","Resources/app.py","Resources/ocr_core.py","Resources/updater.py"):
        if not (path/"Contents"/r).is_file():raise ValueError("Incomplete app bundle")
    if not os.access(path/"Contents/MacOS/BookOCRStudio",os.X_OK):raise ValueError("Launcher is not executable")

def extract_verified(archive,folder,version):
    folder=Path(folder); prefix=f"Book OCR Studio {version}/Book OCR Studio.app/"
    out=folder/"Book OCR Studio.app"
    with zipfile.ZipFile(archive) as z:
        if sum(i.file_size for i in z.infolist())>MAX_ARCHIVE*3:raise ValueError("Archive too large")
        seen=set()
        for i in z.infolist():
            name=i.filename; parts=PurePosixPath(name).parts
            mode=i.external_attr>>16
            if not parts or name.startswith("/") or ".." in parts or "\\" in name or stat.S_ISLNK(mode):raise ValueError("Unsafe ZIP entry")
            if not name.startswith(prefix):continue
            rel=name[len(prefix):]
            if not rel:continue
            p=out.joinpath(*PurePosixPath(rel).parts)
            if p in seen:raise ValueError("Duplicate ZIP entry")
            seen.add(p)
            if i.is_dir():p.mkdir(parents=True,exist_ok=True)
            else:
                p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as src,p.open("xb") as dst:shutil.copyfileobj(src,dst)
                p.chmod(0o755 if rel=="Contents/MacOS/BookOCRStudio" else 0o644)
    validate_bundle(out,version)
    return out

def stage_update(release, stop=lambda:False):
    from ocr_core import Cancelled
    current=bundle_path()
    if sys.platform!="darwin" or current is None:raise RuntimeError("Automatic installation requires the macOS app bundle")
    if not os.access(current.parent,os.W_OK):raise PermissionError("App directory is not writable. Download and install manually.")
    stage=Path(tempfile.mkdtemp(prefix=".bookocr-update-",dir=current.parent))
    try:
        archive=stage/"release.zip"; h=hashlib.sha256();n=0
        if not 0<release["size"]<=MAX_ARCHIVE:raise ValueError("Unexpected archive size")
        with request(release["url"]) as response, archive.open("wb") as f:
            host=urllib.parse.urlsplit(response.geturl())
            if host.scheme!="https" or not (host.hostname=="github.com" or (host.hostname or "").endswith(".githubusercontent.com")):raise ValueError("Unexpected asset host")
            while True:
                if stop():raise Cancelled()
                chunk=response.read(256*1024)
                if not chunk:break
                n+=len(chunk)
                if n>release["size"]:raise ValueError("Archive exceeds reported length")
                h.update(chunk);f.write(chunk)
        if n!=release["size"] or h.hexdigest()!=release["digest"]:raise ValueError("Release checksum mismatch")
        fresh=extract_verified(archive,stage,release["version"]);archive.unlink()
        # Keep the locally built install method on subsequent updates.
        # A failed build aborts before the running application is touched.
        helper=fresh/"Contents/Resources/local_install.py"
        if helper.is_file():
            if stop():raise Cancelled()
            subprocess.run([sys.executable,str(helper),"--stage",str(fresh)],check=True,timeout=180)
            validate_bundle(fresh,release["version"])
        shutil.copy2(__file__,stage/"install.py")
        return stage
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True);raise

def mark_ready(marker):
    # A successful app startup acknowledges only a marker in its own staging directory.
    current=bundle_path();marker=Path(marker).resolve()
    if current and marker.name=="ready" and marker.parent.parent==current.parent and marker.parent.name.startswith(".bookocr-update-"):
        marker.write_text(str(os.getpid()),encoding="ascii")

def launch_installer(stage,version):
    current=bundle_path()
    if current is None:raise RuntimeError("App bundle not found")
    subprocess.Popen([sys.executable,str(stage/"install.py"),"--install",str(os.getpid()),str(current),str(stage),version],start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def install(pid,current,stage,version):
    current=Path(current);stage=Path(stage);fresh=stage/"Book OCR Studio.app";backup=stage/"Previous.app"
    if current.name!="Book OCR Studio.app" or stage.parent!=current.parent or not stage.name.startswith(".bookocr-update-"):raise ValueError("Unexpected staging location")
    for _ in range(120):
        try:os.kill(pid,0)
        except ProcessLookupError:break
        time.sleep(.5)
    else:raise RuntimeError("Application did not close")
    validate_bundle(fresh,version)
    os.rename(current,backup)
    try:
        os.rename(fresh,current)
        marker=stage/"ready"
        subprocess.run(["/usr/bin/open","-n",str(current),"--args","--update-ready",str(marker)],timeout=20,check=True)
        for _ in range(120):
            if marker.is_file():break
            time.sleep(.5)
        else:raise RuntimeError("New app did not confirm startup; restored previous version")
    except BaseException:
        if current.exists():os.rename(current,fresh)
        os.rename(backup,current)
        subprocess.run(["/usr/bin/open",str(current)],timeout=20)
        raise
    # Keep previous bundle for manual rollback; log where it is.
    (stage/"ROLLBACK.txt").write_text("Previous.app is the prior version. Quit Book OCR Studio before restoring.\n",encoding="utf-8")

if __name__=="__main__" and len(sys.argv)==6 and sys.argv[1]=="--install":
    try:install(int(sys.argv[2]),sys.argv[3],sys.argv[4],sys.argv[5])
    except Exception as e:
        Path(sys.argv[4],"error.txt").write_text(str(e),encoding="utf-8")
