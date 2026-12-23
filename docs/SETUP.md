# Build and run Skyfall 1.0

Use an Apple silicon Mac running macOS 14 or later. The combined build targets arm64. You need Swift 6, Xcode command line tools, Python 3.13, Git, OpenSSL, network access and space for a Python runtime, wheels, WebRTC and speech models.

## Get the source

```sh
git clone --branch v1.0.0 https://github.com/samvidh75/Skyfall.git
cd Skyfall
xcode-select -p
swift --version
python3.13 --version
openssl version
```

To contribute on the latest branch, clone without the branch option.

## Sign and build

The [local signing helper](../Native/scripts/local-signing.sh) creates a persistent development identity in a separate local keychain. Review it first. Run the following command once on a new development Mac. Skip it if you already have a Skyfall signing identity.

```sh
bash Native/scripts/local-signing.sh init
```

From the repository root, run the [combined build](../build-fusion.sh). It downloads and checks pinned dependencies, compiles the Swift components, bundles the Python planner and signs the local app.

```sh
PY=python3.13 bash build-fusion.sh
codesign --verify --deep --strict .fusion/Skyfall.app
```

The output is a local development build. The script does not install or notarize it. Keep the signing identity private and reuse it for updates.

## Replace an older copy

This builds the checkout, asks once, moves every other Skyfall to the Trash and installs the new one in Applications. Your key and memory stay. The setup page is shown again and macOS asks for permissions again.

```sh
bash scripts/install_mac.sh
```

## First launch

1. Quit any older instance. In Finder, use **Go → Go to Folder** to open the checkout’s hidden `.fusion` directory. Copy Skyfall.app into Applications and open it.
2. Review the disclosure. Start with the practice task or Dry-run and a screen containing only test material.
3. In **Settings → Models**, select a planner and configure your own provider access. Read the [credential storage details](../SECURITY.md) before saving a Gemini key.
4. Select local speech recognition and finish any model download. Check the microphone input in macOS.
5. Review permissions and the three independent quit choices. Leave any option off if you want confirmation. Restart if macOS requests it.
6. Open the menu bar panel and type “Calculate 37 times 8.” Expect **296**. This checks the local calculation route. Use the [acceptance checks](TESTING.md) to test the provider and speech separately.

## Upgrade or remove

Turn off Live and quit the running copy before replacing it. Keep a copy of the previous app until the new build starts. Avoid launching multiple checkouts with the same bundle identifier.

To remove Skyfall, quit it and move the app to the Trash. Local configuration, model files, credentials and project outputs can remain under `~/Library/Application Support/Skyfall`. Review them before deleting anything. Remove provider credentials using the relevant settings or Keychain Access, and revoke unused keys at the provider. Keep project files you need. Deleting the local signing identity can affect future updates.
