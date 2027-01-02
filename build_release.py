"""Build a macOS app ZIP; optional Developer ID signing/notarization on macOS."""
import shutil, tempfile, zipfile, plistlib, subprocess, sys, argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VERSION="1.0.4"
def build(dest, identity=None, notary_profile=None):
    if bool(identity)!=bool(notary_profile):
        raise ValueError("Both Developer ID identity and notary keychain profile are required")
    if identity and sys.platform!="darwin":raise RuntimeError("Signing/notarization requires macOS with Xcode command-line tools")
    def run(*cmd):subprocess.run([str(x) for x in cmd],check=True)

    dest=Path(dest).resolve(); dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bookocr-build-") as temp:
        top=Path(temp)/("Book OCR Studio "+VERSION); top.mkdir()
        contents=top/"Book OCR Studio.app"/"Contents"
        resources=contents/"Resources"; macos=contents/"MacOS"
        resources.mkdir(parents=True); macos.mkdir()
        for name in ("app.py","ocr_core.py","layout_ocr.py","book_layout.py","export_docx.py","diagnostics.py","updater.py","header_review.py","quality_ocr.py","typography.py","marginal_ink.py","local_install.py"):
            shutil.copy2(ROOT/name,resources/name)
        shutil.copytree(ROOT/"assets",resources/"assets")
        shutil.copy2(ROOT/"assets"/"AppIcon.icns",resources/"AppIcon.icns")
        shutil.copy2(ROOT/"macos"/"Info.plist",contents/"Info.plist")
        shutil.copy2(ROOT/"macos"/"launcher",resources/"launch.sh")
        shutil.copy2(ROOT/"macos"/"launcher.c",resources/"launcher.c")
        if identity:
            run("xcrun","clang","-arch","x86_64","-arch","arm64","-mmacosx-version-min=11.0",ROOT/"macos"/"launcher.c","-o",macos/"BookOCRStudio")
        else:shutil.copy2(ROOT/"macos"/"launcher",macos/"BookOCRStudio")
        (macos/"BookOCRStudio").chmod(0o755)
        for name in ("Install.command","Install-dependencies.command","Install-Arabic.command","README-RU.txt","README.md","CHANGELOG.md","LICENSE","THIRD_PARTY_NOTICES.md","PRIVACY.md","DISCLAIMER.md","SECURITY.md"):
            shutil.copy2(ROOT/name,top/name)
            if name in ("LICENSE","THIRD_PARTY_NOTICES.md","PRIVACY.md","DISCLAIMER.md","SECURITY.md"):
                shutil.copy2(ROOT/name,resources/name)
        (top/"Install-dependencies.command").chmod(0o755); (top/"Install-Arabic.command").chmod(0o755)
        if identity:
            app=contents.parent
            run("codesign","--force","--options","runtime","--timestamp","--sign",identity,app)
            run("codesign","--verify","--deep","--strict",app)
            submission=Path(temp)/"notary.zip"
            run("ditto","-c","-k","--keepParent",app,submission)
            # The notary tool exits nonzero on a rejected or failed notarization.
            run("xcrun","notarytool","submit",submission,"--keychain-profile",notary_profile,"--wait")
            run("xcrun","stapler","staple",app)
            run("xcrun","stapler","validate",app)
            run("spctl","--assess","--type","execute",app)
            run("ditto","-c","-k","--sequesterRsrc","--keepParent",top,dest)
        else:
            with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED,compresslevel=7) as z:
                for p in sorted(top.rglob("*")):
                    z.write(p,p.relative_to(top.parent))
        with zipfile.ZipFile(dest) as z:
            assert z.testzip() is None
            b=f"Book OCR Studio {VERSION}/Book OCR Studio.app/Contents"
            info=plistlib.loads(z.read(b+"/Info.plist"))
            assert info["CFBundleShortVersionString"]==VERSION
            assert z.getinfo(b+"/MacOS/BookOCRStudio").external_attr>>16&0o111
            assert z.getinfo(f"Book OCR Studio {VERSION}/Install-dependencies.command").external_attr>>16&0o111
    print(dest)
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("dest",nargs="?",default=ROOT/"dist"/f"Book-OCR-Studio-{VERSION}-Mac.zip")
    cli.add_argument("--sign-identity")
    cli.add_argument("--notary-profile")
    args=cli.parse_args()
    build(args.dest,args.sign_identity,args.notary_profile)

