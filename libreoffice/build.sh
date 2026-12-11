#!/usr/bin/env bash

set -euo pipefail

# ========================================
# 1. Build configuration
# ========================================

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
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
    "PRIVACY.md"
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

# ========================================
# 3. Validate XML and Python
# ========================================

/usr/bin/python3 - "$ROOT_DIR" <<'PY'
import sys
import ast
import json
import xml.etree.ElementTree as ET
from pathlib import Path

root = Path(sys.argv[1])

for filename in [
    "description.xml",
    "META-INF/manifest.xml",
    "Addons.xcu",
    "ProtocolHandler.xcu",
]:
    ET.parse(root / filename)
    print("Valid XML:", filename)

ns = {
    "ext": "http://openoffice.org/extensions/description/2006"
}

version = ET.parse(
    root / "description.xml"
).getroot().find("ext:version", ns).attrib["value"]

tree = ast.parse(
    (root / "python/signature_handler.py").read_text(
        encoding="utf-8"
    )
)

versions = [
    ast.literal_eval(n.value)
    for n in tree.body
    if isinstance(n, ast.Assign)
    and any(
        isinstance(t, ast.Name) and t.id == "VERSION"
        for t in n.targets
    )
]

if versions != [version]:
    raise ValueError("Python/XML version mismatch")

fonts = json.loads(
    (root / "dialogs/typed-fonts.json").read_text(
        encoding="utf-8"
    )
)

if (
    not isinstance(fonts, list)
    or len(fonts) != 12
    or len({f["name"] for f in fonts}) != 12
    or not all(f.get("glyphs") for f in fonts)
):
    raise ValueError("Invalid typed font assets")

print("Verified version and 12 font assets")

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
from pathlib import Path

root = Path(sys.argv[1])
package = Path(sys.argv[2])

files = [
    root / "description.xml",
    root / "Addons.xcu",
    root / "ProtocolHandler.xcu",
    root / "README.md",
    root / "PRIVACY.md",
    root / "THIRD-PARTY-NOTICES.md",
]

for directory in [
    "META-INF",
    "python",
    "dialogs",
    "icons",
]:
    for path in (root / directory).rglob("*"):

        if not path.is_file():
            continue

        relative = path.relative_to(root)

        if "__pycache__" in relative.parts:
            continue

        if any(part.startswith(".") for part in relative.parts):
            continue

        if path.suffix in {
            ".pyc",
            ".pyo",
            ".swp",
            ".swo",
            ".bak",
            ".tmp",
        }:
            continue

        if path.name.endswith("~"):
            continue

        files.append(path)

with zipfile.ZipFile(
    package,
    "w",
    compression=zipfile.ZIP_DEFLATED,
) as archive:

    for path in sorted(files):

        relative = path.relative_to(root)

        archive.write(path, relative.as_posix())

        print("Packaged:", relative)

with zipfile.ZipFile(package, "r") as archive:

    invalid = archive.testzip()

    if invalid:
        raise RuntimeError(
            "Invalid archive member: " + invalid
        )

print("Archive integrity verified.")
PY

# ========================================
# 6. Build summary
# ========================================

echo ""
echo "Build successful."
echo "Package: $PACKAGE"

ls -lh "$PACKAGE"
