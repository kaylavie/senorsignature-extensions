# Señor Signature for LibreOffice Writer

Create, refine, manage and insert personal signatures directly into
LibreOffice Writer.

Señor Signature is a local-first signature creation and management
extension. No account or subscription is required.

## Features

### Handwritten Signatures

- Freehand signature drawing.
- Ballpoint rendering with smooth strokes.
- Adjustable thickness.
- Stroke smoothing, streamlining and thinning.
- Simulated writing pressure.
- Custom ink colour.
- Adjustable slant, rotation and opacity.

### Typed Signatures and Initials

- Twelve handwriting font styles.
- Typed signature generation.
- Initials generation.
- Adjustable size, spacing and colour.
- Slant, rotation, opacity and underline controls.

### Signature Restoration

- Import scanned signatures and photographs.
- Remove paper backgrounds.
- Adjust contrast and background cutoff.
- Crop and rotate imported images.
- Recolour signature ink.
- Generate transparent signature images.

### Signature Library

- Save and reuse personal signatures.
- Rename and delete saved signatures.
- Edit supported signature types.
- Persistent local storage.
- Import and export individual signatures (.ssig).
- Import and export complete libraries (.sslib).
- Duplicate detection during portable imports.

### Document Integration

- Insert signatures directly into Writer.
- Transparent signature backgrounds.
- Floating image placement.
- Move and resize inserted signatures.
- Insert menu and toolbar integration.

## System Requirements

- Linux.
- LibreOffice Writer 6.4 or later.
- Python 3.
- PyUNO.
- Pillow for raster image validation and restoration.

Development and installation have been tested on Ubuntu
with LibreOffice 6.4.7.2.

Compatibility with Windows, macOS and newer LibreOffice
versions has not yet been verified.

### Ubuntu and Debian Dependencies

```bash
sudo apt install python3-uno python3-pil
```

Verify the dependencies:

```bash
/usr/bin/python3 -c "import uno; import PIL; print(PIL.__version__)"
```

## Installation

Download the latest .oxt package from:

https://github.com/kaylavie/senorsignature-extensions/releases

### Graphical Installation

1. Open LibreOffice.
2. Navigate to Tools > Extension Manager.
3. Select Add.
4. Choose the downloaded .oxt package.
5. Complete the installation.
6. Restart LibreOffice Writer.

### Command-Line Installation

Close all running LibreOffice applications.

```bash
unopkg add senorsignature-1.0.1.oxt
```

To upgrade an existing installation:

```bash
unopkg add --force senorsignature-1.0.1.oxt
```

Verify the installation:

```bash
unopkg list
```

The extension identifier is:

com.senorsignature.libreoffice

## Usage

Open LibreOffice Writer and navigate to:

Insert > Señor Signature

Open the signature manager to create a new signature,
restore an existing signature image or select a saved
signature from your library.

Select Insert signature to place the selected signature
into your document.

Inserted signatures can be moved and resized using
LibreOffice's standard image controls.

## Portable Signatures

Señor Signature supports two portable file formats:

| Format | Description |
|--------|-------------|
| .ssig | Individual signature |
| .sslib | Complete signature library |

These formats allow users to back up and transfer their
signature data between compatible installations.

Portable files are not encrypted. Store them securely
and share them only with trusted recipients.

## Privacy and Security

Signature processing and library storage take place
locally on the user's device.

The extension does not require a centralized signature
storage service.

The Linux implementation includes:

- Restricted filesystem permissions.
- Atomic library index updates.
- Concurrent modification protection.
- Stale library write detection.
- Raster image validation.
- Portable import validation.
- Library filename validation.

Local signature files are not encrypted by the extension.

Users should secure their operating system accounts,
storage devices and exported backups.

See PRIVACY.md for additional information.

## Troubleshooting

### Installation Failure

Close all LibreOffice applications before installing
or upgrading the extension.

Check for remaining LibreOffice processes:

```bash
pgrep -a soffice
```

### Signature Restoration Unavailable

Verify that Pillow is installed in the Python environment
used by LibreOffice.

On Ubuntu or Debian:

```bash
sudo apt install python3-pil
```

### Border Around an Inserted Signature

LibreOffice may display non-printing object boundaries
around transparent images.

To disable these boundaries, navigate to:

Tools > Options > LibreOffice > Application Colors

Uncheck Object boundaries.

This is a LibreOffice-wide display preference.

### Missing Signatures

Maintain regular portable library backups using the
.ss​​lib export feature.

Do not manually modify the signature library index
or remove its associated image files.

## Building from Source

Clone the repository:

```bash
git clone https://github.com/kaylavie/senorsignature-extensions.git
cd senorsignature
```

Build the LibreOffice extension:

```bash
chmod +x libreoffice/build.sh
./libreoffice/build.sh
```

The generated package will be available at:

```text
libreoffice/dist/senorsignature-1.0.1.oxt
```

### Regenerating Font Assets

The repository contains pre-generated glyph outline
assets required by the typed signature editor.

To regenerate these assets:

```bash
npm ci
node libreoffice/generate-typed-fonts.cjs
```

Rebuild the extension after regenerating the assets.

Font assets are subject to their respective licenses.

## Project Structure

```text
libreoffice/
├── Addons.xcu
├── ProtocolHandler.xcu
├── description.xml
├── build.sh
├── generate-typed-fonts.cjs
├── META-INF/
│   └── manifest.xml
├── python/
│   └── signature_handler.py
├── dialogs/
│   ├── typed-fonts.json
│   └── font-licenses/
├── icons/
└── dist/
```

## Third-Party Components

Señor Signature uses LibreOffice UNO, PyUNO, Pillow
and generated handwriting font assets.

OpenType.js is used to generate font assets at build time.

See THIRD-PARTY-NOTICES.md and the bundled font license
notices for attribution and licensing information.

## Software License

The software license has not yet been finalized.

Third-party components remain subject to their
respective license terms.

## Important Disclaimer

Señor Signature creates visual representations of
signatures for insertion into documents.

It does not provide cryptographic digital signatures,
identity verification, certificate management or
tamper-evident document signing.

## Project Links

- Website: https://senorsignature.vercel.app/
- Source: https://github.com/kaylavie/senorsignature-extensions
- Releases: https://github.com/kaylavie/senorsignature-extensions/releases
- Issues: https://github.com/kaylavie/senorsignature-extensions/issues

