#!/usr/bin/env bash

set -euo pipefail

# ========================================
# 1. Build configuration
# ========================================

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$ROOT_DIR")"
DIST_DIR="$ROOT_DIR/dist"

EXTENSION_NAME="senorsignature"

VERSION=$(/usr/bin/python3 - "$ROOT_DIR/description.xml" <<'PY'
import sys
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()

ns = {
    "ext": "http://openoffice.org/extensions/description/2006"
}

version = root.find("ext:version", ns)

if version is None:
    raise RuntimeError("Extension version not found.")

print(version.attrib["value"])
PY
)

PACKAGE="$DIST_DIR/$EXTENSION_NAME-$VERSION.oxt"

echo "Building Señor Signature v$VERSION"

# ========================================
# 2. Validate required files
# ========================================

REQUIRED_FILES=(
    "description.xml"
    "META-INF/manifest.xml"
    "Addons.xcu"
    "ProtocolHandler.xcu"
    "python/signature_handler.py"
    "dialogs/typed-fonts.json"
    "README.md"
    "THIRD-PARTY-NOTICES.md"
    "icons/signature-small.png"
    "icons/signature-large.png"
    "icons/signature.png"
)

for FILE in "${REQUIRED_FILES[@]}"; do

    if [[ ! -s "$ROOT_DIR/$FILE" ]]; then
        echo "Missing or empty file: $FILE"
        exit 1
    fi

    echo "Found: $FILE"

done

if [[ ! -s "$REPO_DIR/LICENSE" ]]; then
    echo "Missing repository LICENSE file."
    exit 1
fi

echo "Found: LICENSE"

# ========================================
# 3. Validate source and assets
# ========================================

/usr/bin/python3 - "$ROOT_DIR" <<'PY'
import sys
import ast
import json
import xml.etree.ElementTree as ET
from pathlib import Path

root = Path(sys.argv[1])

xml_files = [
    "description.xml",
    "META-INF/manifest.xml",
    "Addons.xcu",
    "ProtocolHandler.xcu",
]

for filename in xml_files:
    ET.parse(root / filename)
    print("Valid XML:", filename)

ns = {
    "ext": "http://openoffice.org/extensions/description/2006"
}

version = ET.parse(
    root / "description.xml"
).getroot().find("ext:version", ns).attrib["value"]

handler = root / "python/signature_handler.py"

tree = ast.parse(
    handler.read_text(encoding="utf-8")
)

versions = [
    ast.literal_eval(node.value)
    for node in tree.body
    if isinstance(node, ast.Assign)
    and any(
        isinstance(target, ast.Name)
        and target.id == "VERSION"
        for target in node.targets
    )
]

if versions != [version]:
    raise ValueError(
        "Version mismatch: Python={}, XML={}".format(
            versions, version
        )
    )

print("Verified extension version:", version)

fonts = json.loads(
    (root / "dialogs/typed-fonts.json").read_text(
        encoding="utf-8"
    )
)

if (
    not isinstance(fonts, list)
    or len(fonts) != 12
    or len({font["name"] for font in fonts}) != 12
    or not all(font.get("glyphs") for font in fonts)
):
    raise ValueError("Invalid typed font assets")

print("Verified 12 signature font assets")

license_dir = root / "dialogs/font-licenses"

expected_licenses = [
    "alexbrush-OFL.txt",
    "allura-OFL.txt",
    "caveat-OFL.txt",
    "cedarvillecursive-OFL.txt",
    "dancingscript-OFL.txt",
    "greatvibes-OFL.txt",
    "marckscript-OFL.txt",
    "mrdafoe-OFL.txt",
    "parisienne-OFL.txt",
    "pinyonscript-OFL.txt",
    "sacramento-OFL.txt",
    "yellowtail-LICENSE.txt",
]

for filename in expected_licenses:
    matches = list(license_dir.rglob(filename))

    if not any(
        path.is_file() and path.stat().st_size > 0
        for path in matches
    ):
        raise RuntimeError(
            "Missing font license: " + filename
        )

print("Verified 12 font license notices")

for filename in (root / "python").rglob("*.py"):
    ast.parse(filename.read_text(encoding="utf-8"))
    print("Valid Python:", filename.name)
PY

# ========================================
# 4. Create output directory
# ========================================

mkdir -p "$DIST_DIR"

# ========================================
# 5. Package extension
# ========================================

/usr/bin/python3 - "$ROOT_DIR" "$PACKAGE" <<'PY'
import sys
import zipfile
import os
import tempfile
from pathlib import Path

root = Path(sys.argv[1])
package = Path(sys.argv[2])

files = {
    "description.xml": root / "description.xml",
    "Addons.xcu": root / "Addons.xcu",
    "ProtocolHandler.xcu": root / "ProtocolHandler.xcu",
    "README.md": root / "README.md",
    "THIRD-PARTY-NOTICES.md": (
        root / "THIRD-PARTY-NOTICES.md"
    ),
    "LICENSE": root.parent / "LICENSE",
}

excluded_names = {
    "CHANGELOG.md",
    "PRIVACY.md",
    "RELEASE.md",
    "AGENTS.md",
}

excluded_suffixes = {
    ".pyc",
    ".pyo",
    ".swp",
    ".swo",
    ".bak",
    ".tmp",
    ".log",
    ".ssig",
    ".sslib",
    ".oxt",
    ".pem",
    ".key",
}

excluded_directories = {
    "__pycache__",
    "node_modules",
    "dist",
    ".git",
}

for directory in [
    "META-INF",
    "python",
    "dialogs",
    "icons",
]:

    for path in (root / directory).rglob("*"):

        if not path.is_file():
            continue

        if path.is_symlink():
            raise RuntimeError(
                "Unexpected symbolic link: " + str(path)
            )

        relative = path.relative_to(root)

        if any(
            part in excluded_directories
            for part in relative.parts
        ):
            continue

        if any(
            part.startswith(".")
            for part in relative.parts
        ):
            continue

        if path.name in excluded_names:
            continue

        if path.suffix.lower() in excluded_suffixes:
            continue

        if path.name.endswith("~"):
            continue

        files[relative.as_posix()] = path

for name, path in files.items():

    if path.is_symlink():
        raise RuntimeError(
            "Unexpected symbolic link: " + str(path)
        )

    if not path.is_file():
        raise RuntimeError(
            "Missing package file: " + str(path)
        )

fd, temporary_name = tempfile.mkstemp(
    prefix="senorsignature-",
    suffix=".tmp",
    dir=str(package.parent),
)

os.close(fd)

temporary = Path(temporary_name)

try:

    with zipfile.ZipFile(
        temporary,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:

        for name, path in sorted(files.items()):

            archive.write(path, name)

            print("Packaged:", name)

    with zipfile.ZipFile(temporary, "r") as archive:

        invalid = archive.testzip()

        if invalid:
            raise RuntimeError(
                "Invalid archive member: " + invalid
            )

        names = set(archive.namelist())

        required_members = {
            "description.xml",
            "META-INF/manifest.xml",
            "Addons.xcu",
            "ProtocolHandler.xcu",
            "python/signature_handler.py",
            "dialogs/typed-fonts.json",
            "LICENSE",
        }

        missing = required_members - names

        if missing:
            raise RuntimeError(
                "Missing archive members: "
                + ", ".join(sorted(missing))
            )

        for name in names:
            if Path(name).name in excluded_names:
                raise RuntimeError(
                    "Private file included: " + name
                )

    os.chmod(temporary, 0o644)
    os.replace(str(temporary), str(package))

finally:

    if temporary.exists():
        temporary.unlink()

print("Archive integrity verified.")
print("Software license included.")
print("Private documentation excluded.")
PY

# ========================================
# 6. Generate SHA-256 checksum
# ========================================

(
    cd "$DIST_DIR"

    sha256sum "$(basename "$PACKAGE")" \
        > "$(basename "$PACKAGE").sha256"
)

# ========================================
# 7. Build summary
# ========================================

echo ""
echo "Build successful."
echo "Package: $PACKAGE"
echo "Checksum: $PACKAGE.sha256"
echo ""

ls -lh "$PACKAGE" "$PACKAGE.sha256"
