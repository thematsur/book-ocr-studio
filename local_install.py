"""Build a native, locally ad-hoc signed macOS launcher from release resources.
No quarantine changes, security settings, network access or administrator privileges.
"""
import os, plistlib, shutil, subprocess, sys, tempfile, time
from pathlib import Path

APP_NAME="Book OCR Studio.app"
BUNDLE_ID="com.thematsur.bookocrstudio"

def validate_source(source):
    info=plistlib.loads((source/"Contents/Info.plist").read_bytes())
    if info.get("CFBundleIdentifier")!=BUNDLE_ID:
        raise ValueError("Unexpected app identifier")
    for file in ("app.py","ocr_core.py","updater.py","launcher.c","launch.sh"):
        if not (source/"Contents/Resources"/file).is_file():raise ValueError("Missing resource: "+file)
    return info

def run(*args):
    subprocess.run([str(a) for a in args],check=True)

def local_build(source,dest):
    if sys.platform!="darwin":raise RuntimeError("Local build requires macOS")
    source,dest=Path(source),Path(dest)
    validate_source(source)
    if dest.exists():raise FileExistsError(dest)
    contents=dest/"Contents"; resources=contents/"Resources"; executable=contents/"MacOS"/"BookOCRStudio"
    executable.parent.mkdir(parents=True)
    # Copy source files into a new local bundle; do not copy any downloaded
    # executable or modify quarantine / system security preferences.
    shutil.copytree(source/"Contents/Resources",resources,copy_function=shutil.copyfile)
    shutil.copyfile(source/"Contents/Info.plist",contents/"Info.plist")
    run("/usr/bin/xcrun","clang","-mmacosx-version-min=11.0",resources/"launcher.c","-o",executable)
    executable.chmod(0o755)
    run("/usr/bin/codesign","--force","--sign","-","--timestamp=none",dest)
    run("/usr/bin/codesign","--verify","--deep","--strict",dest)
    return dest

def localize_stage(source):
    source=Path(source)
    with tempfile.TemporaryDirectory(prefix=".local-build-",dir=source.parent) as temp:
        dest=Path(temp)/APP_NAME
        local_build(source,dest)
        original=Path(temp)/"Downloaded.app"
        os.rename(source,original)
        try:os.rename(dest,source)
        except BaseException:os.rename(original,source);raise

def install(source):
    source=Path(source).resolve()
    validate_source(source)
    if subprocess.run(["/usr/bin/pgrep","-f",r"Book OCR Studio\.app/Contents/Resources/app\.py"],stdout=subprocess.DEVNULL).returncode==0:
        raise RuntimeError("Quit Book OCR Studio before installing.")
    system=Path("/Applications")
    user=Path.home()/"Applications"
    # Prefer replacing the previously installed writable bundle.
    if (system/APP_NAME).exists() and os.access(system,os.W_OK):parent=system
    elif (user/APP_NAME).exists():parent=user
    else:parent=system if os.access(system,os.W_OK) else user
    parent.mkdir(parents=True,exist_ok=True)
    current=parent/APP_NAME
    if current.exists():validate_existing(current)
    stage=Path(tempfile.mkdtemp(prefix=".bookocr-install-",dir=parent))
    backup=stage/"Previous.app"; fresh=stage/APP_NAME
    try:
        local_build(source,fresh)
        if current.exists():os.rename(current,backup)
        try:os.rename(fresh,current)
        except BaseException:
            if backup.exists():os.rename(backup,current)
            raise
    except BaseException:
        if not backup.exists():shutil.rmtree(stage,ignore_errors=True)
        raise
    if backup.exists():
        (stage/"ROLLBACK.txt").write_text("Previous.app is your previous Book OCR Studio. Quit before restoring.\n")
    else:stage.rmdir()
    print("Installed:",current)
    run("/usr/bin/open",current)

def validate_existing(path):
    if path.is_symlink():raise ValueError("Existing app is a symbolic link. Choose a normal installation.")
    info=plistlib.loads((path/"Contents/Info.plist").read_bytes())
    if info.get("CFBundleIdentifier")!=BUNDLE_ID:raise ValueError("Existing path is not Book OCR Studio")

if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[1] not in ("--install","--stage"):raise SystemExit("Usage: local_install.py --install|--stage APP")
    try:
        (install if sys.argv[1]=="--install" else localize_stage)(Path(sys.argv[2]))
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as exc:
        print("Installation failed:",exc,file=sys.stderr);raise SystemExit(1)
