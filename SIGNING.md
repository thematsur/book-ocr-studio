# Official macOS signing and notarization

The ordinary ZIP contains a Python launcher and a one-time local installer for macOS 11+ (Intel and Apple silicon). Install.command builds a native executable locally, signs it ad-hoc and verifies its signature. The installer requires Command Line Tools, but no Apple Developer membership. It cannot guarantee that Gatekeeper allows a new download by double click. Do not disable Gatekeeper or remove quarantine flags automatically.

For public distribution without the unidentified-developer warning, use an Apple Developer ID Application certificate and Apple notarization. A Mac with Xcode command-line tools and an active Apple Developer membership are required.

On an authorized Mac with the certificate and its private key already installed in Keychain:

1. Check the installed signing identities with `security find-identity -v -p codesigning`.
2. Configure a notarytool keychain profile locally using Apple's instructions. Keep all credentials and private keys out of this repository and chat.
3. Run:
   ```sh
   python3 build_release.py --sign-identity "Developer ID Application: YOUR NAME (TEAMID)" --notary-profile "BookOCR"
   ```
4. The builder compiles a universal native launcher (macOS 11+), signs it, submits the app for notarization, staples and checks the ticket, assesses Gatekeeper, and only then packages a distributable ZIP. Test the downloaded ZIP on a clean Mac before release.

The signed path is prepared but has not been run without the required Mac/certificate. The separately installed Python/Tesseract dependencies are unchanged. For a signed release, rebuild and upload the exact ZIP produced on that Mac.

Apple: https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution/
