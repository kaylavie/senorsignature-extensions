# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Señor Signature
import uno
import unohelper
import os
import shutil
import uuid
import json
import math
import struct
import zlib
import tempfile
import base64
import hashlib
import re
import warnings
from com.sun.star.awt import XMouseListener, XMouseMotionListener, XPaintListener

from pathlib import Path

from com.sun.star.awt import (
    XActionListener,
    XItemListener,
)

from com.sun.star.awt.MessageBoxType import QUERYBOX
from com.sun.star.awt.MessageBoxButtons import BUTTONS_YES_NO
from com.sun.star.awt.MessageBoxResults import YES

from com.sun.star.frame import (
    XDispatchProvider,
    XDispatch,
)

from com.sun.star.lang import (
    XInitialization,
    XServiceInfo,
)

from com.sun.star.awt.MessageBoxType import INFOBOX
from com.sun.star.awt.MessageBoxButtons import BUTTONS_OK


# ========================================
# 1. Component configuration
# ========================================

IMPLEMENTATION_NAME = (
    "com.senorsignature.libreoffice.SignatureHandler"
)

SERVICE_NAMES = (
    "com.sun.star.frame.ProtocolHandler",
)

PROTOCOL = "com.senorsignature:"

PRODUCT_NAME = "Señor Signature"

VERSION = "1.0.1"


# ========================================
# 2. UNO protocol handler
# ========================================

class SignatureHandler(
    unohelper.Base,
    XInitialization,
    XDispatchProvider,
    XDispatch,
    XServiceInfo,
):

    def __init__(self, context):

        self.context = context
        self.service_manager = context.ServiceManager
        self.frame = None

    # ====================================
    # 3. Component initialization
    # ====================================

    def initialize(self, arguments):

        if arguments:
            self.frame = arguments[0]

    # ====================================
    # 4. Service identification
    # ====================================

    def getImplementationName(self):

        return IMPLEMENTATION_NAME

    def supportsService(self, service_name):

        return service_name in SERVICE_NAMES

    def getSupportedServiceNames(self):

        return SERVICE_NAMES

    # ====================================
    # 5. Command discovery
    # ====================================

    def queryDispatch(
        self,
        url,
        target_frame_name,
        search_flags,
    ):

        if (
            url.Protocol == PROTOCOL
            and url.Path == "open"
        ):
            return self

        return None

    def queryDispatches(self, requests):

        return tuple(
            self.queryDispatch(
                request.FeatureURL,
                request.FrameName,
                request.SearchFlags,
            )
            for request in requests
        )

    # ====================================
    # 6. Command execution
    # ====================================

    def dispatch(self, url, arguments):

        if url.Protocol != PROTOCOL:
            return

        if url.Path == "open":
            self.open_signature_manager()

    # ====================================
    # 7. Command status
    # ====================================

    def addStatusListener(self, listener, url):

        if listener is None:
            return

        event = uno.createUnoStruct(
            "com.sun.star.frame.FeatureStateEvent"
        )

        event.Source = self
        event.FeatureURL = url
        event.IsEnabled = (
            self.get_writer_document() is not None
        )
        event.Requery = False

        listener.statusChanged(event)

    def removeStatusListener(self, listener, url):

        pass

    # ====================================
    # 8. Active Writer document
    # ====================================

    def get_writer_document(self):

        if self.frame is None:
            return None

        controller = self.frame.getController()

        if controller is None:
            return None

        document = controller.getModel()

        if document is None:
            return None

        if not document.supportsService(
            "com.sun.star.text.TextDocument"
        ):
            return None

        return document

    # ====================================
    # 9. Native message dialog
    # ====================================

    def show_message(self, title, message):

        if self.frame is None:
            return

        toolkit = (
            self.service_manager
            .createInstanceWithContext(
                "com.sun.star.awt.Toolkit",
                self.context,
            )
        )

        parent_window = (
            self.frame.getContainerWindow()
        )

        message_box = toolkit.createMessageBox(
            parent_window,
            INFOBOX,
            BUTTONS_OK,
            title,
            message,
        )

        try:
            message_box.execute()
        finally:
            message_box.dispose()

    # ====================================
    # 10. Open signature manager
    # ====================================

    def open_signature_manager(self):

        document = self.get_writer_document()

        if document is None:
            self.show_message(
                PRODUCT_NAME,
                "Open a Writer document first."
            )
            return

        try:
            manager = SignatureManager(
                self,
                document,
            )

            manager.execute()

        except Exception as error:
            self.show_message(
                PRODUCT_NAME,
                "Unable to open signature manager:\n"
                + str(error),
            )

    def select_signature_image(self):

        picker = (
            self.service_manager
            .createInstanceWithContext(
                "com.sun.star.ui.dialogs.FilePicker",
                self.context,
            )
        )

        try:
            picker.setTitle(
                "Select your signature"
            )

            picker.setMultiSelectionMode(False)

            picker.appendFilter(
                "Signature images",
                "*.png;*.jpg;*.jpeg",
            )

            picker.appendFilter(
                "PNG images",
                "*.png",
            )

            picker.appendFilter(
                "JPEG images",
                "*.jpg;*.jpeg",
            )

            picker.setCurrentFilter(
                "Signature images"
            )

            if picker.execute() != 1:
                return None

            files = picker.getFiles()

            return files[0] if files else None

        finally:
            picker.dispose()

    # ====================================
    # Embedded Writer signature
    # ====================================

    def insert_signature(
        self,
        document,
        image_url,
    ):

        provider = (
            self.service_manager
            .createInstanceWithContext(
                "com.sun.star.graphic.GraphicProvider",
                self.context,
            )
        )

        media = uno.createUnoStruct(
            "com.sun.star.beans.PropertyValue"
        )

        media.Name = "URL"
        media.Value = image_url

        graphic = provider.queryGraphic(
            (media,)
        )

        if graphic is None:
            raise RuntimeError(
                "The selected image could not be loaded."
            )

        # Determine original aspect ratio.
        ratio = None

        # SVG dimensions can be read directly.
        image_path = Path(
            uno.fileUrlToSystemPath(image_url)
        )

        if image_path.suffix.lower() == ".svg":
            import xml.etree.ElementTree as ET

            root = ET.parse(image_path).getroot()

            viewbox = root.get("viewBox", "")

            values = viewbox.replace(",", " ").split()

            if len(values) == 4:
                svg_width = float(values[2])
                svg_height = float(values[3])

                if svg_width > 0 and svg_height > 0:
                    ratio = svg_width / svg_height

        # Standard raster image dimensions.
        if ratio is None:
            descriptor = provider.queryGraphicDescriptor(
                (media,)
            )

            size = descriptor.getPropertyValue(
                "SizePixel"
            )

            if size.Width <= 0 or size.Height <= 0:
                size = descriptor.getPropertyValue(
                    "Size100thMM"
                )

            if size.Width > 0 and size.Height > 0:
                ratio = size.Width / size.Height

        if ratio is None:
            raise RuntimeError(
                "Unable to determine image dimensions."
            )

        # UNO measures dimensions in
        # hundredths of a millimetre.

        width = 4500
        height = max(
            1,
            int(width / ratio),
        )

        # Limit excessively tall signatures.

        if height > 2500:
            height = 2500
            width = max(
                1,
                int(height * ratio),
            )

        # Create an embedded graphic object.

        image = document.createInstance(
            "com.sun.star.text.TextGraphicObject"
        )

        image.setPropertyValue(
            "Graphic",
            graphic,
        )

        image.setPropertyValue(
            "AnchorType",
            uno.Enum(
                "com.sun.star.text.TextContentAnchorType",
                "AT_PARAGRAPH",
            ),
        )

        image.setPropertyValue(
            "Width",
            width,
        )

        image.setPropertyValue(
            "Height",
            height,
        )

        # Insert at the active text cursor.

        controller = document.getCurrentController()

        cursor = controller.getViewCursor()

        cursor.collapseToEnd()

        text = cursor.getText()

        # SS: Floating signature placement
        image.setPropertyValue(
            "Surround",
            uno.Enum(
                "com.sun.star.text.WrapTextMode",
                "THROUGH"
            )
        )

        # Place in front of document text.
        image.setPropertyValue("Opaque", True)

        # Permit movement and resizing.
        image.setPropertyValue("PositionProtected", False)
        image.setPropertyValue("SizeProtected", False)

        image.setPropertyValue("SurroundContour", False)
        image.setPropertyValue("SurroundAnchorOnly", False)

        # Remove surrounding layout margins.
        for side in ("Top", "Bottom", "Left", "Right"):
            image.setPropertyValue(side + "Margin", 0)

        text.insertTextContent(
            cursor,
            image,
            False,
        )

        # SS: Remove all graphic borders.
        border = uno.createUnoStruct(
            "com.sun.star.table.BorderLine2"
        )

        border.Color = 0
        border.InnerLineWidth = 0
        border.OuterLineWidth = 0
        border.LineDistance = 0
        border.LineWidth = 0
        border.LineStyle = 0

        for side in ("Top", "Bottom", "Left", "Right"):
            image.setPropertyValue(
                side + "Border", border
            )
            image.setPropertyValue(
                side + "BorderDistance", 0
            )

        image.setPropertyValue("BorderDistance", 0)
        image.setPropertyValue("BackTransparent", True)




# ========================================
# Local signature library
# ========================================

# Portable signature documents: JSON, no archive extraction or external URLs.
PORTABLE_LIMIT = 64 * 1024 * 1024
IMAGE_LIMIT = 10 * 1024 * 1024


def portable_number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError('Invalid numeric setting.')
    n = float(value)
    if not math.isfinite(n) or not low <= n <= high:
        raise ValueError('Numeric setting out of range.')
    return n


def portable_color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError('Invalid ink colour.')
    return value


def portable_image(data, ext):
    if not data or len(data) > IMAGE_LIMIT:
        raise ValueError('Image exceeds 10 MB or is empty.')
    if ext == '.png':
        if len(data) < 33 or data[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR':
            raise ValueError('Invalid PNG header.')
        w,h = struct.unpack('>II',data[16:24])
        if not w or not h or w*h > 25000000:
            raise ValueError('PNG dimensions exceed limit.')
    elif ext in ('.jpg','.jpeg'):
        # Locate a JPEG SOF marker without decoding image pixels.
        if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
            raise ValueError('Invalid JPEG header or trailer.')
        i=2; found=False
        while i+4 <= len(data):
            if data[i]!=255: break
            while i<len(data) and data[i]==255: i+=1
            if i+3>len(data): break
            marker=data[i]; i+=1
            if marker in (0xda,0xd9): break
            size=int.from_bytes(data[i:i+2],'big')
            if size<2 or i+size>len(data): break
            if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
                if size<8: break
                h,w=struct.unpack('>HH',data[i+3:i+7])
                if not w or not h or w*h>25000000: raise ValueError('JPEG dimensions exceed limit.')
                found=True; break
            i+=size
        if not found: raise ValueError('JPEG dimensions missing.')
    elif ext == '.svg':
        # Only the vector subset emitted by our typed editor; no text, href,
        # CSS, scripts, entities, external references or foreign objects.
        if len(data)>2*1024*1024 or b'<!' in data or b'<?' in data:
            raise ValueError('Unsupported SVG markup.')
        import xml.etree.ElementTree as ET
        root=ET.fromstring(data.decode('utf-8'))
        ns='{http://www.w3.org/2000/svg}'
        if root.tag!=ns+'svg': raise ValueError('Invalid SVG root.')
        allowed={'svg':{'width','height','viewBox'},'g':{'fill','opacity','transform'},'path':{'d','transform'},'rect':{'x','y','width','height'}}
        for i,node in enumerate(root.iter()):
            tag=node.tag[len(ns):] if node.tag.startswith(ns) else ''
            if i>1000 or tag not in allowed or (tag=='svg' and node is not root): raise ValueError('Unsupported SVG element.')
            if (node.text or '').strip() or (node.tail or '').strip(): raise ValueError('Unexpected SVG text.')
            for key,value in node.attrib.items():
                if key not in allowed[tag]: raise ValueError('Unsupported SVG attribute.')
                if key=='fill': portable_color(value)
                elif key=='d':
                    if not re.fullmatch(r'[MmLlHhVvCcSsQqTtAaZz0-9eE+.,\s-]+',value): raise ValueError('Invalid SVG path.')
                elif key=='transform':
                    if not re.fullmatch(r'(?:\s*(?:translate|scale|rotate|skewX)\([0-9eE+.,\s-]+\)\s*)+',value): raise ValueError('Invalid SVG transform.')
                else:
                    nums=value.replace(',',' ').split()
                    if len(nums)!=(4 if key=='viewBox' else 1): raise ValueError('Invalid SVG dimensions.')
                    for n in nums: portable_number(n,-1000000,1000000)
            if tag in ('path','rect') and len(node): raise ValueError('Unexpected SVG children.')
        box=root.get('viewBox','').split()
        if len(box)!=4 or float(box[2])<=0 or float(box[3])<=0: raise ValueError('Missing SVG viewBox.')
    else: raise ValueError('Unsupported image type.')
    if ext in ('.png', '.jpg', '.jpeg'):
        # Require the same decoder used by restoration for untrusted images.
        import io
        try:
            from PIL import Image
        except ImportError:
            raise RuntimeError('Image import requires Pillow. On Ubuntu: sudo apt install python3-pil')
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as im:
                expected = 'PNG' if ext == '.png' else 'JPEG'
                if im.format != expected or im.width * im.height > 25000000:
                    raise ValueError('Image format or dimensions are invalid.')
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                im.load()


def portable_record(record):
    if not isinstance(record,dict): raise ValueError('Invalid signature record.')
    name=record.get('name'); mode=record.get('mode'); ident=record.get('id')
    if not isinstance(name,str) or not name.strip() or len(name)>100: raise ValueError('Invalid signature name.')
    if not isinstance(ident,str) or not re.fullmatch(r'[a-fA-F0-9-]{32,36}',ident): raise ValueError('Invalid signature ID.')
    asset=record.get('image')
    if not isinstance(asset,dict): raise ValueError('Missing signature image.')
    ext=asset.get('extension'); encoded=asset.get('base64')
    if not isinstance(encoded,str) or len(encoded)>14*1024*1024: raise ValueError('Invalid image payload.')
    data=base64.b64decode(encoded,validate=True); portable_image(data,ext)
    item={'id':ident,'name':name,'type':mode}
    if mode=='drawn':
        if ext!='.png': raise ValueError('Drawn signature must contain PNG.')
        dim=record.get('dimensions',[900,300]); strokes=record.get('strokes'); settings=record.get('settings',{})
        if not isinstance(dim,list) or len(dim)!=2: raise ValueError('Invalid canvas.')
        item['dimensions']=[portable_number(x,1,4096) for x in dim]
        if not isinstance(strokes,list) or not 1<=len(strokes)<=200 or not isinstance(settings,dict): raise ValueError('Invalid strokes/settings.')
        s=dict(DEFAULT_REFINEMENT); s.update({k:v for k,v in settings.items() if k in s})
        for k,lo,hi in [('smoothing',0,1),('streamline',0,1),('thinning',0,1),('width',.5,40),('slant',-30,30),('rotation',-45,45),('opacity',.1,1)]: s[k]=portable_number(s[k],lo,hi)
        if s['pen'] not in PENS or type(s['pressure']) is not bool: raise ValueError('Invalid pen settings.')
        portable_color(s['color']); clean=[]; count=0
        for stroke in strokes:
            if not isinstance(stroke, dict) or not isinstance(stroke.get('points'), list): raise ValueError('Invalid stroke.')
            points=stroke['points']; count+=len(points)
            if not isinstance(points,list) or not 1<=len(points)<=12000 or count>50000: raise ValueError('Too many stroke points.')
            out=[]
            for p in points:
                if not isinstance(p,list) or len(p)!=2: raise ValueError('Invalid point.')
                out.append([portable_number(v,-8192,8192) for v in p])
            clean.append({'points':out,'color':portable_color(stroke.get('color',s['color'])),'width':portable_number(stroke.get('width',s['width']),.5,40)})
        item.update(strokes=clean,settings=s)
    elif mode=='typed':
        if ext!='.svg': raise ValueError('Typed signature must contain SVG.')
        raw=record.get('typed'); s=dict(TypedEditor.DEFAULTS)
        if not isinstance(raw,dict): raise ValueError('Missing typed settings.')
        for k in list(s)+['font']:
            if k in raw: s[k]=raw[k]
        for k,limit in [('text',120),('separator',3),('font',150)]:
            if not isinstance(s.get(k),str) or len(s[k])>limit: raise ValueError('Invalid typed text or font.')
        if not s['text'].strip() or not s['font'] or s['mode'] not in ('Typed','Initials') or type(s['underline']) is not bool: raise ValueError('Invalid typed mode.')
        for k,lo,hi in [('size',12,200),('spacing',-10,40),('slant',-45,45),('rotation',-180,180),('opacity',1,100)]: s[k]=portable_number(s[k],lo,hi)
        portable_color(s['color']); item['typed']=s
    elif mode=='imported':
        if ext not in ('.png','.jpg','.jpeg'): raise ValueError('Imported image must be PNG/JPEG.')
    else: raise ValueError('Unsupported signature mode.')
    return item,ext,data


def portable_export_record(library,item):
    path=library.image_path(item)
    if path.stat().st_size>IMAGE_LIMIT: raise ValueError('Image exceeds 10 MB.')
    mode='typed' if item.get('typed') else 'drawn' if item.get('strokes') else 'imported'
    record={k:item[k] for k in ('id','name','strokes','settings','dimensions','typed') if k in item}
    record.update(mode=mode,image={'extension':path.suffix.lower(),'base64':base64.b64encode(path.read_bytes()).decode('ascii')})
    return record


def portable_fingerprint(item,data):
    # Ignore local file names and IDs; preserve distinct names and edits.
    payload={k:v for k,v in item.items() if k not in ('id','file')}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()+b'\0'+data).hexdigest()


class SignatureLibrary:

    def __init__(self):

        base = Path(
            os.environ.get(
                "XDG_DATA_HOME",
                str(Path.home() / ".local/share"),
            )
        )

        self.root = (
            base / "senorsignature" / "signatures"
        )

        self.root.mkdir(
            parents=True,
            exist_ok=True,
            mode=0o700,
        )

        self.root.chmod(0o700)

        self.index = self.root / "library.json"

        self.items = []

        self.load()

    def load(self):
        if self.index.is_symlink(): raise ValueError('Library index cannot be a symbolic link.')
        self._index_snapshot = self.index.read_bytes() if self.index.exists() else None
        self.items = json.loads(self._index_snapshot.decode('utf-8')) if self._index_snapshot is not None else []
        if not isinstance(self.items, list):
            raise ValueError('Library index is invalid. Preserve library.json for recovery.')
        for item in self.items:
            if not isinstance(item, dict) or not isinstance(item.get('name'), str) or not isinstance(item.get('id'), str):
                raise ValueError('Invalid library record. Preserve library.json for recovery.')
            if not self.image_path(item).is_file():
                raise ValueError('Library image is missing. Restore the missing file before modifying the library.')

    def save(self):
        # Serialize commits on Linux and reject stale manager snapshots.
        import fcntl
        fd = os.open(str(self.root / '.library.lock'), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'r+b') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.index.is_symlink(): raise ValueError('Library index cannot be a symbolic link.')
            current = self.index.read_bytes() if self.index.exists() else None
            if current != self._index_snapshot:
                raise RuntimeError('Library changed in another window. Close and reopen the manager.')
            payload = json.dumps(self.items, indent=2, ensure_ascii=False, allow_nan=False).encode('utf-8')
            temp = None
            try:
                with tempfile.NamedTemporaryFile(dir=str(self.root), prefix='.library-', delete=False) as handle:
                    temp = Path(handle.name)
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(str(temp), str(self.index))
                self._index_snapshot = payload
            finally:
                if temp is not None: temp.unlink(missing_ok=True)

    def image_path(self, item):
        filename = item.get('file')
        if not isinstance(filename, str) or not re.fullmatch(r'[a-fA-F0-9]{32}\.(?:png|jpg|jpeg|svg)', filename):
            raise ValueError('Invalid library image filename.')
        path = self.root / filename
        if path.is_symlink(): raise ValueError('Library image cannot be a symbolic link.')
        return path

    def import_image(self, image_url, name=None):

        source = Path(
            uno.fileUrlToSystemPath(image_url)
        )

        extension = source.suffix.lower()

        if extension not in (
            ".png", ".jpg", ".jpeg"
        ):
            raise ValueError(
                "Select a PNG or JPEG image."
            )

        if source.stat().st_size > 10 * 1024 * 1024:

            raise ValueError(
                "Maximum image size is 10 MB."
            )

        identifier = uuid.uuid4().hex

        filename = identifier + extension

        destination = self.root / filename

        with source.open('rb') as handle:
            data = handle.read(IMAGE_LIMIT + 1)
        portable_image(data, extension)
        fd = os.open(str(destination), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, 'wb') as handle: handle.write(data)
        except Exception:
            destination.unlink(missing_ok=True)
            raise

        item = {
            "id": identifier,
            "name": (name or source.stem)[:100],
            "file": filename,
        }

        self.items.append(item)

        try:
            self.save()

        except Exception:
            self.items.pop()
            destination.unlink()
            raise

        return len(self.items) - 1

    def save_drawing(self, name, strokes, existing=None, settings=None, dimensions=None):
        png = render_signature_png(strokes, settings, dimensions)
        identifier = existing["id"] if existing else uuid.uuid4().hex
        filename = uuid.uuid4().hex + ".png"
        destination = self.root / filename
        fd = os.open(str(destination), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(png)
            item = {"id": identifier, "name": name, "file": filename,
                    "strokes": json.loads(json.dumps(strokes)), "type": "drawn",
                     "settings": dict(settings or DEFAULT_REFINEMENT), "dimensions": list(dimensions or (900,300))}
            index = self.items.index(existing) if existing else len(self.items)
            if existing:
                self.items[index] = item
            else:
                self.items.append(item)
            try:
                self.save()
            except Exception:
                if existing:
                    self.items[index] = existing
                else:
                    self.items.pop()
                raise
        except Exception:
            destination.unlink()
            raise
        if existing:
            try:
                self.image_path(existing).unlink()
            except OSError:
                pass
        return index

    def save_typed(self, name, settings, svg, existing=None):
        filename = uuid.uuid4().hex + '.svg'
        destination = self.root / filename
        fd = os.open(str(destination), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        item = dict(id=existing['id'] if existing else uuid.uuid4().hex, name=name, file=filename, type='typed', typed=dict(settings))
        index = self.items.index(existing) if existing else len(self.items)
        try:
            with os.fdopen(fd, 'wb') as handle: handle.write(svg)
            if existing: self.items[index] = item
            else: self.items.append(item)
            try: self.save()
            except Exception:
                if existing: self.items[index] = existing
                else: self.items.pop()
                raise
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        if existing:
            try: self.image_path(existing).unlink()
            except OSError: pass
        return index

    def export_portable(self,path,index=None):
        selected=self.items if index is None else [self.items[index]]
        if not selected: raise ValueError('No signatures to export.')
        if len(selected)>500: raise ValueError('Library exceeds 500 signatures.')
        records=[]; total=0
        for item in selected:
            record=portable_export_record(self,item)
            portable_record(record)
            total+=len(json.dumps(record,ensure_ascii=False).encode('utf-8'))
            if total>PORTABLE_LIMIT-1024: raise ValueError('Backup exceeds 64 MB.')
            records.append(record)
        envelope={'format':'senorsignature','schemaVersion':1,'type':'library' if index is None else 'signature'}
        envelope['signatures' if index is None else 'signature']=records if index is None else records[0]
        payload=json.dumps(envelope,ensure_ascii=False,allow_nan=False).encode('utf-8')
        if len(payload)>PORTABLE_LIMIT: raise ValueError('Backup exceeds 64 MB.')
        # Do not overwrite an existing file, even if a picker appended a suffix.
        fd=os.open(str(path),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,'wb') as handle: handle.write(payload)
        except Exception:
            path.unlink(missing_ok=True); raise

    def import_portable(self,path):
        with path.open('rb') as handle: raw=handle.read(PORTABLE_LIMIT+1)
        if len(raw)>PORTABLE_LIMIT: raise ValueError('Backup exceeds 64 MB.')
        document=json.loads(raw.decode('utf-8'))
        if not isinstance(document,dict) or document.get('format')!='senorsignature' or type(document.get('schemaVersion')) is not int or document['schemaVersion']!=1:
            raise ValueError('Unsupported portable format/version.')
        kind=document.get('type')
        if kind=='signature' and path.suffix.lower()=='.ssig': records=[document.get('signature')]
        elif kind=='library' and path.suffix.lower()=='.sslib': records=document.get('signatures')
        else: raise ValueError('File extension and document type do not match.')
        if not isinstance(records,list) or not 1<=len(records)<=500: raise ValueError('Invalid signature count.')
        # Validate all records before changing the local library.
        incoming=[portable_record(r) for r in records]
        seen=set(); ids={i['id'] for i in self.items}
        for old in self.items:
            try:
                normalized,_,data=portable_record(portable_export_record(self,old))
                seen.add(portable_fingerprint(normalized,data))
            except (ValueError, OSError, KeyError, TypeError): pass
        previous=list(self.items); created=[]; skipped=0; selected=0
        try:
            for item,ext,data in incoming:
                fingerprint=portable_fingerprint(item,data)
                if fingerprint in seen: skipped+=1; continue
                if item['id'] in ids: item['id']=uuid.uuid4().hex
                ids.add(item['id']); seen.add(fingerprint)
                item['file']=uuid.uuid4().hex+ext
                dest=self.root/item['file']
                fd=os.open(str(dest),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                created.append(dest)
                with os.fdopen(fd,'wb') as handle: handle.write(data)
                self.items.append(item); selected=len(self.items)-1
            if created: self.save()
        except Exception:
            self.items=previous
            for dest in created: dest.unlink(missing_ok=True)
            raise
        return len(created),skipped,selected

    def rename(self, index, name):

        name = name.strip()[:100]

        if not name:
            raise ValueError(
                "Enter a signature name."
            )

        previous = self.items[index]["name"]

        self.items[index]["name"] = name

        try:
            self.save()

        except Exception:
            self.items[index]["name"] = previous
            raise

    def delete(self, index):

        item = self.items.pop(index)

        try:
            self.save()

        except Exception:
            self.items.insert(index, item)
            raise

        image = self.image_path(item)

        if image.exists():
            try: image.unlink()
            except OSError: pass


# ========================================
# Dialog event listeners
# ========================================

class SignatureActionListener(
    unohelper.Base,
    XActionListener,
):

    def __init__(self, callback):

        self.callback = callback

    def actionPerformed(self, event):

        self.callback()

    def disposing(self, event):

        pass


class SignatureItemListener(
    unohelper.Base,
    XItemListener,
):

    def __init__(self, callback):

        self.callback = callback

    def itemStateChanged(self, event):

        self.callback()

    def disposing(self, event):

        pass


# ========================================
# Native signature manager dialog
# ========================================

class SignatureManager:

    def __init__(self, handler, document):

        self.handler = handler
        self.document = document

        self.context = handler.context

        self.sm = handler.service_manager

        self.library = SignatureLibrary()

        self.listeners = []

        self.dialog = None
        self.model = None

        self.pending_insert = None

    # ------------------------------------
    # UNO service creation
    # ------------------------------------

    def service(self, name):

        return self.sm.createInstanceWithContext(
            name,
            self.context,
        )

    # ------------------------------------
    # Dialog control creation
    # ------------------------------------

    def control(
        self,
        name,
        service,
        x,
        y,
        width,
        height,
        **properties
    ):

        model = self.model.createInstance(
            "com.sun.star.awt." + service
        )

        model.Name = name

        model.PositionX = x
        model.PositionY = y

        model.Width = width
        model.Height = height

        for key, value in properties.items():

            uno.invoke(model, "setPropertyValue", (key, value))

        self.model.insertByName(
            name,
            model,
        )

        return model

    # ------------------------------------
    # Button creation
    # ------------------------------------

    def button(
        self,
        name,
        label,
        x,
        y,
        width,
        height=17,
    ):

        return self.control(
            name,
            "UnoControlButtonModel",
            x,
            y,
            width,
            height,
            Label=label,
        )

    # ------------------------------------
    # Bind button callbacks
    # ------------------------------------

    def bind(self, name, callback):

        def safe_callback():

            try:
                callback()

            except Exception as error:
                self.handler.show_message(
                    PRODUCT_NAME,
                    str(error),
                )

        listener = SignatureActionListener(
            safe_callback
        )

        self.listeners.append(listener)

        self.dialog.getControl(
            name
        ).addActionListener(listener)

    # ------------------------------------
    # Build native dialog
    # ------------------------------------

    def build(self):

        self.model = self.service(
            "com.sun.star.awt.UnoControlDialogModel"
        )

        self.model.Width = 340
        self.model.Height = 315

        self.model.Title = (
            "Señor Signature - My Signatures"
        )

        self.control(
            "heading",
            "UnoControlFixedTextModel",
            10, 8, 320, 14,
            Label="My signature library",
        )

        self.control(
            "signatures",
            "UnoControlListBoxModel",
            10, 28, 115, 112,
            Dropdown=False,
            MultiSelection=False,
        )

        self.control(
            "preview",
            "UnoControlImageControlModel",
            135, 28, 195, 85,
            Border=1,
            BackgroundColor=0xffffff,
            ScaleImage=True,
        )

        self.control(
            "nameLabel",
            "UnoControlFixedTextModel",
            135, 120, 195, 10,
            Label="Signature name",
        )

        self.control(
            "signatureName",
            "UnoControlEditModel",
            135, 132, 195, 15,
            MaxTextLen=100,
        )

        self.button(
            "import",
            "Import image",
            10, 171, 115,
        )

        self.button("new", "Draw signature", 10, 151, 115)
        self.button("typed", "Type / Initials", 10, 191, 115)
        self.button("edit", "Edit signature", 135, 171, 195)

        self.button(
            "rename",
            "Rename",
            135, 151, 93,
        )

        self.button(
            "delete",
            "Delete",
            237, 151, 93,
        )

        self.button("restore", "Restore scan / photo", 10, 211, 155)
        self.button("importPortable", "Import signature", 175, 211, 155)
        self.button("exportOne", "Export signature", 10, 233, 155)
        self.button("exportAll", "Export library", 175, 233, 155)

        self.control(
            "status",
            "UnoControlFixedTextModel",
            10, 256, 320, 12,
            Label="Signatures are stored locally.",
        )

        self.button("insert", "Insert signature", 10, 274, 250, 27)
        self.button("close", "Close", 268, 274, 62, 27)

        self.dialog = self.service(
            "com.sun.star.awt.UnoControlDialog"
        )

        self.dialog.setModel(self.model)

        toolkit = self.service(
            "com.sun.star.awt.Toolkit"
        )

        self.dialog.createPeer(
            toolkit,
            self.handler.frame.getContainerWindow(),
        )

        self.bind("restore", self.restore_image)
        self.bind("exportOne", self.export_one)
        self.bind("exportAll", self.export_all)
        self.bind("importPortable", self.import_portable)
        self.bind("new", self.new_signature)
        self.bind("typed", self.open_typed_editor)
        self.bind("edit", self.edit_drawing)

        self.bind(
            "import",
            self.import_signature,
        )

        self.bind(
            "rename",
            self.rename_signature,
        )

        self.bind(
            "delete",
            self.delete_signature,
        )

        self.bind(
            "insert",
            self.insert_signature,
        )

        self.bind(
            "close",
            self.dialog.endExecute,
        )

        listener = SignatureItemListener(
            self.update_preview
        )

        self.listeners.append(listener)

        self.dialog.getControl(
            "signatures"
        ).addItemListener(listener)

        self.refresh()

    # ------------------------------------
    # Current signature selection
    # ------------------------------------

    def selected_index(self):

        index = self.dialog.getControl(
            "signatures"
        ).getSelectedItemPos()

        if 0 <= index < len(self.library.items):
            return index

        return -1

    # ------------------------------------
    # Refresh signature library list
    # ------------------------------------

    def refresh(self, selected=0):

        listing = self.dialog.getControl(
            "signatures"
        )

        count = listing.getItemCount()

        if count:
            listing.removeItems(0, count)

        names = tuple(
            item["name"]
            for item in self.library.items
        )

        if names:

            listing.addItems(names, 0)

            selected = max(
                0,
                min(selected, len(names) - 1),
            )

            listing.selectItemPos(
                selected,
                True,
            )

        self.update_preview()

    # ------------------------------------
    # Preview selected signature
    # ------------------------------------

    def update_preview(self):

        index = self.selected_index()

        selected = index >= 0

        preview = self.model.getByName(
            "preview"
        )

        name = self.dialog.getControl(
            "signatureName"
        )

        if selected:

            item = self.library.items[index]

            image = self.library.image_path(item)

            preview.ImageURL = (
                uno.systemPathToFileUrl(
                    str(image)
                )
            )

            name.setText(item["name"])

        else:

            preview.ImageURL = ""

            name.setText("")

        for control in [
            "rename",
            "delete",
            "insert",
            "signatureName",
        ]:

            self.model.getByName(
                control
            ).Enabled = selected

        self.model.getByName("edit").Enabled = selected and bool(self.library.items[index].get("strokes") or self.library.items[index].get("typed"))

        self.model.getByName("exportOne").Enabled = selected
        self.model.getByName("exportAll").Enabled = bool(self.library.items)
        count = len(self.library.items)

        self.model.getByName(
            "status"
        ).Label = (
            str(count) + " saved signature(s)"
            if count
            else "Create a new signature or import an image."
        )

    # ------------------------------------
    # Import signature image
    # ------------------------------------

    def portable_picker(self,save=False,extension='.ssig'):
        picker=self.service('com.sun.star.ui.dialogs.FilePicker')
        try:
            if save:
                uno.invoke(picker,'initialize',((uno.Any('short',1),),))
                picker.setTitle('Export signature' if extension=='.ssig' else 'Export signature library')
                picker.appendFilter('Señor Signature '+extension,'*'+extension)
                picker.setDefaultName('signature'+extension if extension=='.ssig' else 'signature-library'+extension)
            else:
                picker.setTitle('Import signature')
                picker.appendFilter('Señor Signature files','*.ssig;*.sslib')
                picker.setMultiSelectionMode(False)
            if picker.execute()!=1: return None
            files=picker.getFiles()
            if not files: return None
            path=Path(uno.fileUrlToSystemPath(files[0]))
            if save and path.suffix.lower()!=extension: path=Path(str(path)+extension)
            return path
        finally: picker.dispose()

    def export_one(self):
        index=self.selected_index()
        if index<0: return
        path=self.portable_picker(True,'.ssig')
        if path is not None:
            self.library.export_portable(path,index)
            self.handler.show_message(PRODUCT_NAME,'Signature exported. Keep this unencrypted file private.')

    def export_all(self):
        if not self.library.items: return
        path=self.portable_picker(True,'.sslib')
        if path is not None:
            self.library.export_portable(path)
            self.handler.show_message(PRODUCT_NAME,'Library exported. Keep this unencrypted file private.')

    def import_portable(self):
        path=self.portable_picker()
        if path is not None:
            added,skipped,index=self.library.import_portable(path)
            self.refresh(index)
            self.handler.show_message(PRODUCT_NAME,'Imported: %d\nDuplicates skipped: %d'%(added,skipped))

    def new_signature(self):
        self.open_drawing_editor()

    def edit_drawing(self):
        index = self.selected_index()
        if index >= 0:
            item = self.library.items[index]
            if item.get("typed"): self.open_typed_editor(item)
            elif item.get("strokes"): self.open_drawing_editor(item)

    def open_typed_editor(self, item=None):
        index, insert = TypedEditor(self, item).execute()
        if index is not None:
            self.refresh(index)
            if insert: self.insert_signature()

    def open_drawing_editor(self, item=None):
        index, insert = DrawingEditor(self, item).execute()
        if index is not None:
            self.refresh(index)
            if insert:
                self.insert_signature()

    def restore_image(self):
        url=self.handler.select_signature_image()
        if not url: return
        index,insert=RestorationEditor(self,Path(uno.fileUrlToSystemPath(url))).execute()
        if index is not None:
            self.refresh(index)
            if insert: self.insert_signature()

    def import_signature(self):

        image_url = (
            self.handler.select_signature_image()
        )

        if not image_url:
            return

        index = self.library.import_image(
            image_url
        )

        self.refresh(index)

    # ------------------------------------
    # Rename selected signature
    # ------------------------------------

    def rename_signature(self):

        index = self.selected_index()

        if index < 0:
            return

        name = self.dialog.getControl(
            "signatureName"
        ).getText()

        self.library.rename(
            index,
            name,
        )

        self.refresh(index)

    # ------------------------------------
    # Confirm and delete signature
    # ------------------------------------

    def delete_signature(self):

        index = self.selected_index()

        if index < 0:
            return

        toolkit = self.service(
            "com.sun.star.awt.Toolkit"
        )

        box = toolkit.createMessageBox(
            self.dialog.getPeer(),
            QUERYBOX,
            BUTTONS_YES_NO,
            PRODUCT_NAME,
            "Delete this saved signature?",
        )

        try:
            confirmed = box.execute() == YES

        finally:
            box.dispose()

        if not confirmed:
            return

        self.library.delete(index)

        self.refresh(index)

    # ------------------------------------
    # Select signature for insertion
    # ------------------------------------

    def insert_signature(self):

        index = self.selected_index()

        if index < 0:
            return

        item = self.library.items[index]

        image = self.library.image_path(item)

        self.pending_insert = (
            uno.systemPathToFileUrl(
                str(image)
            )
        )

        self.dialog.endExecute()

    # ------------------------------------
    # Execute native dialog
    # ------------------------------------

    def execute(self):

        try:

            self.build()

            self.dialog.execute()

        finally:

            if self.dialog is not None:
                self.dialog.dispose()

            self.listeners.clear()

        if self.pending_insert:

            self.handler.insert_signature(
                self.document,
                self.pending_insert,
            )


# Native drawing editor and dependency-free PNG renderer.

# Geometry engine: raw points remain unchanged.
DEFAULT_REFINEMENT = dict(smoothing=0.65, streamline=0.5, thinning=0.5,
                          pen='Ballpoint', slant=0, rotation=0, opacity=1.0,
                          pressure=True, color='#243b53', width=4)
PENS = {'Ballpoint': (1,.6,0,3), 'Fountain': (1.3,1.4,4,10),
        'Marker': (2.2,.2,0,0), 'Monoline': (1,0,0,0)}

def clamp(v, a, b):
    return max(a,min(b,v))

def distance(a,b):
    return math.hypot(b[0]-a[0],b[1]-a[1])

def mix(a,b,t):
    return (a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t)

def midpoint(a,b):
    return mix(a,b,.5)

def remove_noise(points, threshold):
    if len(points)<=2: return list(points)
    out=[points[0]]
    for p in points[1:-1]:
        if distance(out[-1],p)>=threshold: out.append(p)
    out.append(points[-1])
    return out

def resample_points(points, spacing=2):
    if len(points)<=1: return list(points)
    total=sum(distance(a,b) for a,b in zip(points,points[1:]))
    if total==0: return [points[0]]
    spacing=max(spacing,total/5998)
    out=[points[0]]; traversed=0; next_sample=spacing
    for a,b in zip(points,points[1:]):
        d=distance(a,b)
        if not d: continue
        while next_sample<=traversed+d:
            out.append(mix(a,b,clamp((next_sample-traversed)/d,0,1)))
            next_sample+=spacing
        traversed+=d
    if distance(out[-1],points[-1])>0.001: out.append(points[-1])
    else: out[-1]=points[-1]
    return out

def smooth_trajectory(points, amount):
    if len(points)<=2 or amount<=0: return list(points)
    radius=min(max(1,round(amount*10)),max(1,(len(points)-1)//2))
    sigma=max(.75,radius/2)
    weights=[math.exp(-k*k/(2*sigma*sigma)) for k in range(-radius,radius+1)]
    out=list(points)
    for _ in range(max(1,math.ceil(amount*5))):
        src=out; out=[src[0]]
        for i in range(1,len(src)-1):
            sx=sy=sw=0
            for j in range(max(0,i-radius),min(len(src),i+radius+1)):
                w=weights[j-i+radius]; sx+=src[j][0]*w; sy+=src[j][1]*w; sw+=w
            out.append(mix(src[i],(sx/sw,sy/sw),amount))
        out.append(src[-1])
    return out

def stroke_spine(stroke, settings, complete=True):
    raw=[tuple(p[:2]) for p in stroke['points']]
    if not raw: return []
    amount=settings['smoothing']*(1 if complete else .35)
    cleaned=remove_noise(raw,.25+amount*.75) if amount else raw
    # Estimate pressure from original sample spacing before resampling.
    # UNO mouse events do not provide real stylus pressure.
    speed=[distance(a,b) for a,b in zip(cleaned,cleaned[1:])]
    cumulative=[0.0]
    for d in speed: cumulative.append(cumulative[-1]+d)
    points=smooth_trajectory(resample_points(cleaned),amount)
    if settings['streamline'] and len(points)>2:
        points=smooth_trajectory(points,settings['streamline']*.25)
    size,thin,start,end=PENS['Ballpoint']
    width=settings['width']*size
    if len(points)==1 or max(distance(points[0],p) for p in points)<.5:
        x,y=points[0]; return [(x,y,width/2)]
    left=[]; right=[]; radii=[]; normals=[]; pressure=.5; travelled=0; j=0
    length=sum(distance(a,b) for a,b in zip(points,points[1:]))
    for i,p in enumerate(points):
        if i: travelled+=distance(points[i-1],p)
        a=points[max(0,i-1)]; b=points[min(len(points)-1,i+1)]
        dx=b[0]-a[0]; dy=b[1]-a[1]; norm=math.hypot(dx,dy)
        if norm<1e-6: nx,ny=normals[-1] if normals else (0,1)
        else: nx,ny=-dy/norm,dx/norm
        normals.append((nx,ny))
        if settings['pressure'] and speed:
            target=travelled/max(length,1e-6)*cumulative[-1]
            while j+1<len(speed) and cumulative[j+1]<target: j+=1
            pressure=.75*pressure+.25*clamp(1-speed[j]/18,.15,.9)
        else: pressure=.5
        r=width/2*(1+clamp(thin*settings['thinning'],0,1)*(2*pressure-1))
        if start: r*=max(.15,min(1,travelled/start))
        if end and complete: r*=max(.15,min(1,(length-travelled)/end))
        r=max(.25,r); radii.append(r)
        left.append((p[0]+nx*r,p[1]+ny*r)); right.append((p[0]-nx*r,p[1]-ny*r))
    return [(p[0],p[1],r) for p,r in zip(points,radii)]

def stroke_patches(stroke, settings, complete=True):
    spine=stroke_spine(stroke,settings,complete)
    if not spine: return []
    # Quadratic interpolation of centreline and radius. Each patch is convex;
    # union of overlapping discs and trapezoids cannot cancel at crossings.
    def avg(a,b): return tuple((x+y)/2 for x,y in zip(a,b))
    samples=[spine[0]]
    for i,p in enumerate(spine):
        a=avg(spine[i-1],p) if i else p
        c=avg(p,spine[i+1]) if i+1<len(spine) else p
        n=max(1,math.ceil((distance(a,p)+distance(p,c))/2))
        for j in range(1,n+1):
            t=j/n; u=1-t
            samples.append(tuple(u*u*x+2*u*t*y+t*t*z for x,y,z in zip(a,p,c)))
    patches=[]
    for x,y,r in samples:
        n=max(12,min(48,math.ceil(math.tau*r/2)))
        patches.append([(x+r*math.cos(i*math.tau/n),y+r*math.sin(i*math.tau/n)) for i in range(n)])
    for (x,y,r),(u,v,q) in zip(samples,samples[1:]):
        d=math.hypot(u-x,v-y)
        if d<1e-6: continue
        nx,ny=-(v-y)/d,(u-x)/d
        patches.append([(x+nx*r,y+ny*r),(u+nx*q,v+ny*q),(u-nx*q,v-ny*q),(x-nx*r,y-ny*r)])
    return patches

def bezier_segments(outline):
    if len(outline)<3: return []
    return [(midpoint(outline[i-1],p),p,midpoint(p,outline[(i+1)%len(outline)])) for i,p in enumerate(outline)]

def flatten_bezier(segments):
    out=[]
    for a,b,c in segments:
        n=max(2,min(32,math.ceil((distance(a,b)+distance(b,c))/1.5)))
        for i in range(n):
            t=i/n; u=1-t
            out.append((u*u*a[0]+2*u*t*b[0]+t*t*c[0],u*u*a[1]+2*u*t*b[1]+t*t*c[1]))
    return out

def signature_polygons(strokes, settings, dimensions, active=None):
    cx,cy=dimensions[0]/2,dimensions[1]/2
    shear=math.tan(math.radians(settings['slant'])); a=math.radians(settings['rotation'])
    co,si=math.cos(a),math.sin(a)
    def transform(p):
        x,y=p[0]-cx,p[1]-cy; x-=y*shear
        return (x*co-y*si+cx,x*si+y*co+cy)
    return [[transform(p) for p in patch] for s in strokes for patch in stroke_patches(s,settings,s is not active)]

def render_signature_png(strokes, settings=None, dimensions=None, preview_size=None):
    settings=settings or DEFAULT_REFINEMENT
    dimensions=dimensions or (900,300)
    polygons=signature_polygons(strokes,settings,dimensions)
    points=[p for poly in polygons for p in poly]
    if preview_size:
        width,height=preview_size
        scale_x,scale_y=width/dimensions[0],height/dimensions[1]
        left=top=0
    else:
        if not points: raise ValueError('Draw a signature first.')
        left=math.floor(min(p[0] for p in points))-4; top=math.floor(min(p[1] for p in points))-4
        scale_x=scale_y=3
        width=(math.ceil(max(p[0] for p in points))+4-left)*3
        height=(math.ceil(max(p[1] for p in points))+4-top)*3
    if width*height>8000000: raise ValueError('Signature is too large.')
    # Union all subpixel scanline intervals before counting coverage.
    # Overlapping ink is never erased or counted twice.
    rows={}
    for poly in polygons:
        coords=[((x-left)*scale_x,(y-top)*scale_y) for x,y in poly]
        edges={}
        for (x0,y0),(x1,y1) in zip(coords,coords[1:]+coords[:1]):
            if y0==y1: continue
            for sy in range(max(0,math.ceil(min(y0,y1)*2-.5)),min(height*2,math.ceil(max(y0,y1)*2-.5))):
                y=(sy+.5)/2; x=x0+(y-y0)*(x1-x0)/(y1-y0)
                edges.setdefault(sy,[]).append(x)
        for sy,xs in edges.items():
            xs.sort()
            for a,b in zip(xs[::2],xs[1::2]):
                lo=max(0,math.ceil(a*2-.5)); hi=min(width*2,math.ceil(b*2-.5))
                if hi>lo: rows.setdefault(sy,[]).append((lo,hi))
    mask=bytearray(width*height)
    for sy,intervals in rows.items():
        merged=[]
        for lo,hi in sorted(intervals):
            if merged and lo<=merged[-1][1]: merged[-1]=(merged[-1][0],max(hi,merged[-1][1]))
            else: merged.append((lo,hi))
        offset=(sy//2)*width
        for lo,hi in merged:
            for sx in range(lo,hi): mask[offset+sx//2]+=1
    rgb=bytes.fromhex(settings['color'][1:]); pixels=bytearray(width*height*4)
    if preview_size:
        pixels[:]=b'\xff\xff\xff\xff'*(width*height)
        baseline=int(height*.75)*width*4
        pixels[baseline:baseline+width*4]=b'\xe5\xe7\xeb\xff'*width
        for i,v in enumerate(mask):
            if v:
                alpha=min(v,4)/4*settings['opacity']
                bg=pixels[i*4:i*4+3]
                pixels[i*4:i*4+4]=bytes(round(b+(c-b)*alpha) for b,c in zip(bg,rgb))+b'\xff'
    else:
        for i,v in enumerate(mask):
            if v: pixels[i*4:i*4+4]=rgb+bytes([round(255*min(v,4)/4*settings['opacity'])])
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    stride=width*4
    raw=b''.join(b'\0'+pixels[y*stride:(y+1)*stride] for y in range(height))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')


class DrawingListener(unohelper.Base, XMouseListener, XMouseMotionListener, XPaintListener):
    def __init__(self, editor):
        self.editor = editor

    def mousePressed(self, event):
        self.editor.press(event)

    def mouseReleased(self, event):
        self.editor.release(event)

    def mouseDragged(self, event):
        self.editor.drag(event)

    def mouseExited(self, event):
        self.editor.release(event)

    def mouseEntered(self, event):
        pass

    def mouseMoved(self, event):
        pass

    def windowPaint(self, event):
        self.editor.redraw()

    def disposing(self, event):
        pass


class DrawingEditor(SignatureManager):
    OPTIONS = {
        'pen': ('Ballpoint',),
        'smoothing': (0,.2,.35,.5,.65,.7,.85,1),
        'width': tuple(i/2 for i in range(1,81)),
        'streamline': (0,.25,.5,.75,1),
        'thinning': (0,.25,.5,.75,1),
        'slant': (-30,-20,-10,0,10,20,30),
        'rotation': (-45,-30,-15,0,15,30,45),
        'opacity': (.1,.25,.5,.75,1),
        'pressure': (True,False),
    }
    def __init__(self, manager, item=None):
        self.handler=manager.handler; self.document=manager.document
        self.context=manager.context; self.sm=manager.sm; self.library=manager.library
        self.listeners=[]; self.dialog=None; self.model=None; self.canvas=None
        self.strokes=json.loads(json.dumps(item.get('strokes',[]))) if item else []
        self.settings=dict(DEFAULT_REFINEMENT)
        if item:
            self.settings.update(item.get('settings',{}))
            self.settings['pen'] = 'Ballpoint'
            if self.strokes and not item.get('settings'):
                self.settings.update(color=self.strokes[0]['color'],width=self.strokes[0]['width'])
        self.dimensions=tuple(item.get('dimensions',[])) if item else ()
        self.future=[]; self.active=None; self.item=item; self.result=None; self.insert_after=False
        self.drawing_listener=None; self.ready=False
        self.preview_dir=None; self.preview_file=None; self.live_points=[]

    def build(self):
        self.model=self.service('com.sun.star.awt.UnoControlDialogModel')
        self.model.Width=390; self.model.Height=350
        self.model.Title='Señor Signature Studio - Draw & refine'
        self.control('hint','UnoControlFixedTextModel',10,7,370,12,Label='Draw your signature. Refine the original strokes below.')
        self.control('canvas','UnoControlImageControlModel',10,22,370,116,Border=0,BackgroundColor=0xffffff,ScaleImage=True)
        for name,label,x in [('undo','Undo',10),('redo','Redo',58),('clear','Clear',106),('reset','Reset style',154)]:
            self.button(name,label,x,143,44 if name!='reset' else 75)
        self.control('colorLabel','UnoControlFixedTextModel',235,146,40,12,Label='Ink hex')
        self.control('color','UnoControlEditModel',276,143,104,17,Text=self.settings['color'],MaxTextLen=7)
        labels={'pen':'Pen style','smoothing':'Smoothing','width':'Thickness','streamline':'Streamline','thinning':'Thinning','slant':'Slant','rotation':'Rotation','opacity':'Opacity','pressure':'Simulate pressure'}
        for i,(key,values) in enumerate(self.OPTIONS.items()):
            x=10+(i%2)*185; y=170+(i//2)*23
            self.control(key+'Label','UnoControlFixedTextModel',x,y+3,75,12,Label=labels[key])
            def label(v):
                if key=='pressure': return 'On' if v else 'Off'
                if key in ('smoothing','streamline','thinning','opacity'): return str(round(v*100))+'%'
                if key in ('slant','rotation'): return str(v)+'°'
                return format(v, 'g') if key=='width' else str(v)
            self.control(key,'UnoControlListBoxModel',x+77,y,100,17,Dropdown=True,StringItemList=uno.Any('[]string',tuple(label(v) for v in values)))
        self.button('applyColor','Apply ink colour',195,262,182)
        self.control('nameLabel','UnoControlFixedTextModel',10,291,76,12,Label='Signature name')
        self.control('name','UnoControlEditModel',87,288,293,17,MaxTextLen=100,Text=self.item['name'] if self.item else 'My signature')
        self.button('save','Save to library',10,320,112)
        self.button('saveInsert','Save & Insert',130,320,112)
        self.button('cancel','Cancel',300,320,80)
        self.dialog=self.service('com.sun.star.awt.UnoControlDialog'); self.dialog.setModel(self.model)
        self.dialog.createPeer(self.service('com.sun.star.awt.Toolkit'),self.handler.frame.getContainerWindow())
        self.canvas=self.dialog.getControl('canvas')
        size=self.canvas.getPosSize()
        if not self.dimensions: self.dimensions=(max(1,size.Width),max(1,size.Height))
        self.sync_controls()
        self.drawing_listener=DrawingListener(self)
        self.canvas.addMouseListener(self.drawing_listener); self.canvas.addMouseMotionListener(self.drawing_listener); self.canvas.addPaintListener(self.drawing_listener)
        for key in self.OPTIONS:
            listener=SignatureItemListener(self.refine)
            self.listeners.append(listener); self.dialog.getControl(key).addItemListener(listener)
        for name,callback in [('undo',self.undo),('redo',self.redo),('clear',self.clear),('reset',self.reset),('applyColor',self.refine),('save',lambda:self.commit(False)),('saveInsert',lambda:self.commit(True)),('cancel',self.dialog.endExecute)]: self.bind(name,callback)
        self.ready=True; self.refresh_geometry()

    def sync_controls(self):
        for key,values in self.OPTIONS.items():
            value=self.settings[key]
            index=values.index(value) if value in values else (min(range(len(values)),key=lambda i:abs(values[i]-value)) if isinstance(value,(int,float)) else 0)
            self.dialog.getControl(key).selectItemPos(index,True)
        self.dialog.getControl('color').setText(self.settings['color'])

    def refine(self):
        if not self.ready: return
        for key,values in self.OPTIONS.items():
            i=self.dialog.getControl(key).getSelectedItemPos()
            if 0<=i<len(values): self.settings[key]=values[i]
        color=self.dialog.getControl('color').getText().strip()
        if len(color)==7 and color[0]=='#':
            try: bytes.fromhex(color[1:]); self.settings['color']=color
            except ValueError: pass
        self.refresh_geometry()

    def reset(self):
        self.ready=False; self.settings=dict(DEFAULT_REFINEMENT); self.sync_controls(); self.ready=True; self.refresh_geometry()

    def point(self,event):
        size=self.canvas.getPosSize()
        x=clamp(event.X,0,max(0,size.Width-1))*self.dimensions[0]/max(1,size.Width)
        y=clamp(event.Y,0,max(0,size.Height-1))*self.dimensions[1]/max(1,size.Height)
        cx,cy=self.dimensions[0]/2,self.dimensions[1]/2
        a=math.radians(self.settings['rotation']); co,si=math.cos(a),math.sin(a)
        x,y=x-cx,y-cy; x,y=x*co+y*si,-x*si+y*co
        return [x+y*math.tan(math.radians(self.settings['slant']))+cx,y+cy]

    def press(self,event):
        if not event.Buttons & 1 or len(self.strokes)>=200: return
        if self.active is not None: self.release(event)
        self.active={'color':self.settings['color'],'width':self.settings['width'],'points':[self.point(event)]}
        self.strokes.append(self.active); self.future.clear()
        self.live_points=[(float(event.X),float(event.Y))]
        self.paint_live(self.live_points[0],self.live_points[0])

    def drag(self,event):
        if self.active is None: return
        if not event.Buttons & 1: self.release(event); return
        p=self.point(event); points=self.active['points']
        if p!=points[-1] and len(points)<12000:
            points.append(p)
            previous=self.live_points[-1]
            factor=1-.55*self.settings['streamline']
            current=mix(previous,(float(event.X),float(event.Y)),factor)
            self.live_points.append(current)
            self.paint_live(previous,current)

    def release(self,event):
        if self.active is not None:
            self.active=None; self.live_points=[]; self.refresh_geometry()

    def paint_live(self,a,b,g=None):
        # Constant work per pointer event: two round caps and one filled quad.
        # Full pressure, taper and Bezier refinement are deferred until release.
        g=g or self.canvas.getPeer().createGraphics()
        rgb=bytes.fromhex(self.settings['color'][1:]); opacity=self.settings['opacity']
        color=int.from_bytes(bytes(round(255+(v-255)*opacity) for v in rgb),'big')
        g.setLineColor(color); g.setFillColor(color)
        size=self.canvas.getPosSize()
        r=max(.5,self.settings['width']*PENS['Ballpoint'][0]*size.Width/self.dimensions[0]/2)
        dx,dy=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dy)
        if length>0:
            nx,ny=-dy*r/length,dx*r/length
            poly=[(a[0]+nx,a[1]+ny),(b[0]+nx,b[1]+ny),(b[0]-nx,b[1]-ny),(a[0]-nx,a[1]-ny)]
            uno.invoke(g,'drawPolygon',(uno.Any('[]long',tuple(round(x) for x,y in poly)),uno.Any('[]long',tuple(round(y) for x,y in poly))))
        d=max(1,round(2*r))
        for x,y in (a,b): g.drawEllipse(round(x-r),round(y-r),d,d)

    def refresh_geometry(self):
        if not self.ready or self.canvas is None: return
        size=self.canvas.getPosSize()
        width,height=max(1,size.Width),max(1,size.Height)
        # The image control retains the completed bitmap and handles repainting.
        # Unique filenames avoid LibreOffice image URL cache collisions.
        if self.preview_dir is None: self.preview_dir=tempfile.TemporaryDirectory(prefix='senorsignature-')
        png=render_signature_png([s for s in self.strokes if s is not self.active],self.settings,self.dimensions,(width,height))
        path=Path(self.preview_dir.name)/(uuid.uuid4().hex+'.png')
        path.write_bytes(png)
        old=self.preview_file
        self.model.getByName('canvas').ImageURL=uno.systemPathToFileUrl(str(path))
        self.preview_file=path
        if old:
            try: old.unlink()
            except OSError: pass

    def redraw(self):
        # Paint events restore only the provisional stroke, not the completed bitmap.
        if not self.ready or not self.active or not self.live_points: return
        g=self.canvas.getPeer().createGraphics()
        self.paint_live(self.live_points[0],self.live_points[0],g)
        for a,b in zip(self.live_points,self.live_points[1:]): self.paint_live(a,b,g)

    def undo(self):
        self.active=None
        if self.strokes: self.future.append(self.strokes.pop())
        self.refresh_geometry()

    def redo(self):
        if self.future: self.strokes.append(self.future.pop())
        self.refresh_geometry()

    def clear(self):
        self.active=None; self.future=list(reversed(self.strokes)); self.strokes=[]; self.refresh_geometry()

    def commit(self,insert):
        name=self.dialog.getControl('name').getText().strip()[:100]
        if not name: raise ValueError('Enter a signature name.')
        self.refine()
        self.result=self.library.save_drawing(name,self.strokes,self.item,self.settings,self.dimensions)
        self.insert_after=insert; self.dialog.endExecute()

    def execute(self):
        try: self.build(); self.dialog.execute()
        finally:
            self.ready=False
            if self.dialog is not None: self.dialog.dispose()
            self.listeners.clear()
            if self.preview_dir is not None: self.preview_dir.cleanup()
        return self.result,self.insert_after


# ========================================
# 11. UNO component registration
# ========================================

# Typed signature engine (font outlines generated at build time).
from com.sun.star.awt import XTextListener

class TypedTextListener(unohelper.Base, XTextListener):
    def __init__(self, callback): self.callback = callback
    def textChanged(self, event): self.callback()
    def disposing(self, event): pass


def typed_fonts():
    path = Path(__file__).resolve().parent.parent / 'dialogs' / 'typed-fonts.json'
    return json.loads(path.read_text(encoding='utf-8'))


def typed_signature_svg(font, settings):
    import unicodedata
    text = unicodedata.normalize('NFC', settings['text']).strip()
    if settings['mode'] == 'Initials':
        text = settings['separator'].join(w[0].upper() for w in text.split() if w)
    if not text or len(text) > 120:
        raise ValueError('Enter 1 to 120 characters.')
    size = float(settings['size']); spacing = float(settings['spacing'])
    slant = float(settings['slant']); rotation = float(settings['rotation'])
    opacity = float(settings['opacity']) / 100
    if not all(math.isfinite(v) for v in (size, spacing, slant, rotation, opacity)):
        raise ValueError('Enter finite refinement values.')
    if not (12 <= size <= 200 and -10 <= spacing <= 40 and -45 <= slant <= 45 and -180 <= rotation <= 180 and .01 <= opacity <= 1):
        raise ValueError('Size 12–200; spacing −10–40; slant ±45; rotation ±180; opacity 1–100.')
    color = settings['color']
    if len(color) != 7 or color[0] != '#': raise ValueError('Use a six-digit HEX colour.')
    bytes.fromhex(color[1:])
    scale = size / 100; cursor = 0; shapes = []; bounds = []; previous = None
    for char in text:
        glyph = font['glyphs'].get(str(ord(char)))
        if glyph is None: raise ValueError('Font does not support character: ' + char)
        if previous is not None:
            cursor += font.get('kerning', {}).get(str(previous) + ',' + str(glyph['id']), 0) * scale
        if glyph['d']:
            shapes.append('<path transform="translate(%.5f 0) scale(%.5f)" d="%s"/>' % (cursor,scale,glyph['d']))
            x0,y0,x1,y1 = glyph['box']; bounds.append((cursor+x0*scale,y0*scale,cursor+x1*scale,y1*scale))
        cursor += glyph['advance']*scale + spacing
        previous = glyph['id']
    if not bounds: raise ValueError('No visible signature characters.')
    if settings['underline']:
        x0=min(b[0] for b in bounds); x1=max(b[2] for b in bounds); y=max(b[3] for b in bounds)+size*.08; h=max(1,size*.025)
        shapes.append('<rect x="%s" y="%s" width="%s" height="%s"/>' % (x0,y,x1-x0,h)); bounds.append((x0,y,x1,y+h))
    shear=-math.tan(math.radians(slant)); a=math.radians(rotation); co,si=math.cos(a),math.sin(a)
    corners=[]
    for x0,y0,x1,y1 in bounds:
        for x in (x0,x1):
            for y in (y0,y1):
                u=x+shear*y; corners.append((u*co-y*si,u*si+y*co))
    left=math.floor(min(p[0] for p in corners))-3; top=math.floor(min(p[1] for p in corners))-3
    w=math.ceil(max(p[0] for p in corners))+3-left; h=math.ceil(max(p[1] for p in corners))+3-top
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="%d %d %d %d"><g fill="%s" opacity="%.4f" transform="rotate(%.5f) skewX(%.5f)">%s</g></svg>' % (w*3,h*3,left,top,w,h,color,opacity,rotation,-slant,''.join(shapes))).encode('utf-8')


class TypedEditor(SignatureManager):
    DEFAULTS = dict(text='', mode='Typed', separator='.', size=72, spacing=0, slant=0, rotation=0, opacity=100, color='#243b53', underline=False)
    def __init__(self, manager, item=None):
        self.handler=manager.handler; self.document=manager.document; self.context=manager.context; self.sm=manager.sm; self.library=manager.library
        self.listeners=[]; self.dialog=None; self.model=None; self.item=item; self.result=None; self.insert_after=False; self.ready=False
        self.fonts=typed_fonts()
        if not self.fonts: raise ValueError('Font assets missing. Rebuild the extension.')
        self.settings=dict(self.DEFAULTS, font=self.fonts[0]['name']); self.settings.update(item.get('typed',{}) if item else {})
        if self.settings['font'] not in [f['name'] for f in self.fonts]: raise ValueError('Original font unavailable. Existing signature can still be inserted or exported.')
        self.temp=tempfile.TemporaryDirectory(prefix='ss-typed-'); self.preview_file=None
    def build(self):
        self.model=self.service('com.sun.star.awt.UnoControlDialogModel'); self.model.Width=390; self.model.Height=315; self.model.Title='Señor Signature - Type & initials'
        def label(name,text,x,y,w=78): self.control(name+'Label','UnoControlFixedTextModel',x,y+3,w,12,Label=text)
        def edit(name,text,x,y,w=105): self.control(name,'UnoControlEditModel',x,y,w,17,Text=str(text))
        def dropdown(name,values,x,y,w): self.control(name,'UnoControlListBoxModel',x,y,w,17,Dropdown=True,StringItemList=uno.Any('[]string',tuple(values)))
        label('mode','Creation mode',10,8); dropdown('mode',('Typed','Initials'),90,8,100)
        label('separator','Initial separator',200,8); edit('separator',self.settings['separator'],280,8,100)
        label('text','Name / text',10,30); edit('text',self.settings['text'],90,30,290)
        label('font','Signature font',10,52); dropdown('font',[f['name'] for f in self.fonts],90,52,290)
        self.control('preview','UnoControlImageControlModel',10,75,370,100,Border=0,BackgroundColor=0xffffff,ScaleImage=True)
        for i,(key,title) in enumerate((('size','Font size'),('spacing','Letter spacing'),('slant','Slant (°)'),('rotation','Rotation (°)'),('opacity','Opacity (%)'),('color','Ink HEX'))):
            x=10+(i%2)*185; y=181+(i//2)*22; label(key,title,x,y); edit(key,self.settings[key],x+80,y,100)
        self.control('underline','UnoControlCheckBoxModel',10,248,100,15,Label='Underline',State=int(self.settings['underline']))
        label('name','Library name',115,245); edit('name',self.item['name'] if self.item else 'My typed signature',195,245,185)
        self.control('status','UnoControlFixedTextModel',10,265,370,12,Label='Enter your name to preview.')
        self.button('save','Save to library',10,287,112); self.button('saveInsert','Save & Insert',130,287,112); self.button('cancel','Cancel',300,287,80)
        self.dialog=self.service('com.sun.star.awt.UnoControlDialog'); self.dialog.setModel(self.model)
        self.dialog.createPeer(self.service('com.sun.star.awt.Toolkit'),self.handler.frame.getContainerWindow())
        for key,values in [('mode',['Typed','Initials']),('font',[f['name'] for f in self.fonts])]:
            self.dialog.getControl(key).selectItemPos(values.index(self.settings[key]) if self.settings[key] in values else 0,True)
            listener=SignatureItemListener(self.preview); self.listeners.append(listener); self.dialog.getControl(key).addItemListener(listener)
        for key in ('text','separator','size','spacing','slant','rotation','opacity','color'):
            listener=TypedTextListener(self.preview); self.listeners.append(listener); self.dialog.getControl(key).addTextListener(listener)
        listener=SignatureItemListener(self.preview); self.listeners.append(listener); self.dialog.getControl('underline').addItemListener(listener)
        self.bind('save',lambda:self.commit(False)); self.bind('saveInsert',lambda:self.commit(True)); self.bind('cancel',self.dialog.endExecute)
        self.ready=True; self.preview()
    def read(self):
        s={key:self.dialog.getControl(key).getText().strip() for key in ('text','separator','size','spacing','slant','rotation','opacity','color')}
        if len(s['separator'])>3: raise ValueError('Use at most 3 separator characters.')
        s['mode']=('Typed','Initials')[max(0,self.dialog.getControl('mode').getSelectedItemPos())]
        font=self.fonts[max(0,self.dialog.getControl('font').getSelectedItemPos())]; s['font']=font['name']; s['underline']=bool(self.dialog.getControl('underline').getState())
        return s,typed_signature_svg(font,s)
    def preview(self):
        if not self.ready: return
        try:
            s,svg=self.read(); path=Path(self.temp.name)/(uuid.uuid4().hex+'.svg'); path.write_bytes(svg)
            self.model.getByName('preview').ImageURL=uno.systemPathToFileUrl(str(path)); old=self.preview_file; self.preview_file=path
            if old: old.unlink(missing_ok=True)
            self.model.getByName('status').Label='Preview ready — stored locally when saved.'
        except Exception as error:
            self.model.getByName('preview').ImageURL=''; self.model.getByName('status').Label=str(error)[:100]
    def commit(self,insert):
        name=self.dialog.getControl('name').getText().strip()[:100]
        if not name: raise ValueError('Enter a library name.')
        settings,svg=self.read(); self.result=self.library.save_typed(name,settings,svg,self.item); self.insert_after=insert; self.dialog.endExecute()
    def execute(self):
        try: self.build(); self.dialog.execute()
        finally:
            self.ready=False
            if self.dialog is not None: self.dialog.dispose()
            self.listeners.clear(); self.temp.cleanup()
        return self.result,self.insert_after


# Restoration uses Pillow lazily; other signature modes need no new dependency.
def restoration_source(path):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise RuntimeError('Image restoration requires Pillow. On Ubuntu: sudo apt install python3-pil')
    if path.stat().st_size > IMAGE_LIMIT:
        raise ValueError('Image exceeds 10 MB.')
    with Image.open(path) as original:
        if original.format not in ('PNG','JPEG') or original.width*original.height>25000000:
            raise ValueError('Choose a PNG/JPEG image of at most 25 megapixels.')
        im=ImageOps.exif_transpose(original).convert('RGBA')
    im.thumbnail((2400,2400),Image.LANCZOS)
    return im


def restore_signature(im, settings):
    """Crop, rotate and optionally isolate ink; never alter the input image."""
    from PIL import Image, ImageOps, ImageChops, ImageFilter
    box = settings.get('crop', (0, 0, 1, 1))
    w, h = im.size
    x0, y0, x1, y1 = [max(0., min(1., float(v))) for v in box]
    bounds = (round(x0*w), round(y0*h), round(x1*w), round(y1*h))
    if bounds[2]-bounds[0] < 2 or bounds[3]-bounds[1] < 2:
        raise ValueError('Select a larger crop area.')
    im = im.crop(bounds).convert('RGBA')
    angle = settings.get('rotation', 0)
    if angle:
        im = im.rotate(-angle, resample=Image.BICUBIC, expand=True)
    im.thumbnail((2400, 2400), Image.LANCZOS)
    if not settings.get('remove', False):
        return im
    white = Image.new('RGBA', im.size, 'white')
    white.alpha_composite(im)
    gray = ImageOps.grayscale(white)
    # Estimate the local paper tone at reduced resolution, then interpolate.
    # A maximum filter removes narrow dark strokes from the background estimate.
    small = gray.copy()
    small.thumbnail((256, 256), Image.LANCZOS)
    background = small.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(5))
    background = background.resize(gray.size, Image.BILINEAR)
    darkness = ImageChops.subtract(background, gray)
    strength = max(0, min(100, int(settings.get('strength', 60))))
    enhancement = max(0, min(100, int(settings.get('enhance', 50))))
    cutoff = 3 + strength * .40
    gain = .85 + enhancement * .027
    lut = [round(255*max(0, min(1, (v-cutoff)/max(1, 180-cutoff)*gain))) for v in range(256)]
    alpha = darkness.point(lut)
    alpha = ImageChops.darker(alpha, im.getchannel('A'))
    if not alpha.getbbox():
        raise ValueError('No ink remains. Reduce removal strength.')
    if settings.get('recolor'):
        out = Image.new('RGBA', im.size, portable_color(settings['color']))
    else:
        # Recover dark ink colours from the locally estimated paper matte.
        # Use the unenhanced darkness for colour recovery, not the output alpha.
        matte = darkness.point(lambda v: min(255, round(v*255/180)))
        table = bytes(max(0, min(255, round((v-255*(1-a/255))/(a/255)))) if a else 0
                      for a in range(256) for v in range(256))
        channels = []
        for channel in white.convert('RGB').split():
            normalized = ImageChops.add(channel, ImageOps.invert(background))
            channels.append(Image.frombytes('L', im.size, bytes(table[a*256+v] for a,v in zip(matte.tobytes(), normalized.tobytes()))))
        out = Image.merge('RGB', tuple(channels)).convert('RGBA')
    out.putalpha(alpha)
    if settings.get('autoCrop', True):
        x0,y0,x1,y1 = alpha.getbbox()
        out = out.crop((max(0,x0-4),max(0,y0-4),min(out.width,x1+4),min(out.height,y1+4)))
    return out


from com.sun.star.awt import XAdjustmentListener


class RestoreSliderListener(unohelper.Base, XAdjustmentListener):
    def __init__(self, editor): self.editor = editor
    def adjustmentValueChanged(self, event): self.editor.preview()
    def disposing(self, event): pass


class RestoreCropListener(unohelper.Base, XMouseListener, XMouseMotionListener):
    def __init__(self, editor): self.editor = editor
    def mousePressed(self, event): self.editor.crop_press(event)
    def mouseDragged(self, event): self.editor.crop_drag(event)
    def mouseReleased(self, event): self.editor.crop_release(event)
    def mouseExited(self, event): self.editor.crop_release(event)
    def mouseEntered(self, event): pass
    def mouseMoved(self, event): pass
    def disposing(self, event): pass


class RestorationEditor(SignatureManager):
    DEFAULTS = dict(crop=(0,0,1,1), rotation=0, remove=False, strength=60,
                    enhance=50, recolor=False, color='#243b53', autoCrop=True)

    def __init__(self, manager, path):
        self.handler=manager.handler; self.document=manager.document; self.context=manager.context; self.sm=manager.sm; self.library=manager.library
        self.listeners=[]; self.dialog=None; self.model=None; self.result=None; self.insert_after=False
        self.source=restoration_source(path); self.name=path.stem[:100]
        self.temp=tempfile.TemporaryDirectory(prefix='ss-restore-')
        self.settings=dict(self.DEFAULTS); self.files={}; self.drag_start=None
        self.ready=False; self.busy=False; self.last_overlay=0; self.last_preview=0

    def build(self):
        self.model=self.service('com.sun.star.awt.UnoControlDialogModel')
        self.model.Width=460; self.model.Height=326; self.model.Title='Señor Signature - Restore signature'
        for key,label,x in [('original','Original — drag to crop',10),('preview','Restored preview',235)]:
            self.control(key+'Label','UnoControlFixedTextModel',x,8,215,12,Label=label)
            self.control(key,'UnoControlImageControlModel',x,23,215,120,Border=0,ScaleImage=True,BackgroundColor=0xeeeeee)
        self.button('cropReset','Reset crop',10,148,85)
        self.button('rotateLeft','Rotate -90°',100,148,80)
        self.button('rotateRight','Rotate +90°',185,148,80)
        self.button('fineLeft','-1°',270,148,43)
        self.button('fineRight','+1°',318,148,43)
        self.button('reset','Reset all',366,148,84)
        self.button('remove','Remove background',10,172,220,24)
        self.control('autoCrop','UnoControlCheckBoxModel',240,177,210,15,Label='Trim empty edges automatically',State=1)
        for key,label,y,value in [('strength','Removal strength',205,60),('enhance','Ink enhancement',225,50)]:
            self.control(key+'Label','UnoControlFixedTextModel',10,y+2,95,12,Label=label)
            self.control(key,'UnoControlScrollBarModel',110,y,290,15,Orientation=0,ScrollValueMin=0,ScrollValueMax=100,ScrollValue=value,LineIncrement=1,BlockIncrement=10,LiveScroll=True)
            self.control(key+'Value','UnoControlFixedTextModel',410,y+2,40,12,Label=str(value))
        self.control('recolor','UnoControlCheckBoxModel',10,248,140,15,Label='Recolour ink',State=0)
        self.control('color','UnoControlEditModel',155,246,75,17,Text=self.settings['color'],MaxTextLen=7)
        self.button('apply','Refresh preview',240,246,210)
        self.control('nameLabel','UnoControlFixedTextModel',10,272,75,12,Label='Library name')
        self.control('name','UnoControlEditModel',90,268,360,17,Text=self.name,MaxTextLen=100)
        self.control('status','UnoControlFixedTextModel',10,288,440,12,Label='Drag on the original to select the signature.')
        self.button('save','Save to library',10,305,135)
        self.button('saveInsert','Save & Insert',155,305,135)
        self.button('cancel','Cancel',370,305,80)
        self.dialog=self.service('com.sun.star.awt.UnoControlDialog'); self.dialog.setModel(self.model)
        self.dialog.createPeer(self.service('com.sun.star.awt.Toolkit'),self.handler.frame.getContainerWindow())
        crop=RestoreCropListener(self); self.listeners.append(crop)
        original=self.dialog.getControl('original'); original.addMouseListener(crop); original.addMouseMotionListener(crop)
        for key in ('strength','enhance'):
            listener=RestoreSliderListener(self); self.listeners.append(listener); self.dialog.getControl(key).addAdjustmentListener(listener)
        for key in ('autoCrop','recolor'):
            listener=SignatureItemListener(self.preview); self.listeners.append(listener); self.dialog.getControl(key).addItemListener(listener)
        self.bind('cropReset',self.reset_crop); self.bind('rotateLeft',lambda:self.rotate(-90)); self.bind('rotateRight',lambda:self.rotate(90))
        self.bind('fineLeft',lambda:self.rotate(-1)); self.bind('fineRight',lambda:self.rotate(1)); self.bind('reset',self.reset)
        self.bind('remove',self.toggle_remove); self.bind('apply',lambda:self.preview(force=True)); self.bind('save',lambda:self.commit(False)); self.bind('saveInsert',lambda:self.commit(True)); self.bind('cancel',self.dialog.endExecute)
        self.ready=True; self.overlay(); self.preview(force=True)

    def read(self):
        s=dict(self.settings)
        for key in ('strength','enhance'):
            s[key]=self.dialog.getControl(key).getValue()
            self.model.getByName(key+'Value').Label=str(s[key])
        for key in ('autoCrop','recolor'): s[key]=bool(self.dialog.getControl(key).getState())
        s['color']=self.dialog.getControl('color').getText().strip()
        return s

    def canvas(self,key,image,checker=False):
        from PIL import Image, ImageDraw
        p=self.dialog.getControl(key).getPosSize(); w=max(1,p.Width); h=max(1,p.Height)
        canvas=Image.new('RGB',(w,h),'#eeeeee'); draw=ImageDraw.Draw(canvas)
        if checker:
            for y in range(0,h,12):
                for x in range(0,w,12):
                    if (x//12+y//12)%2: draw.rectangle((x,y,x+11,y+11),fill='#cccccc')
        thumb=image.copy(); thumb.thumbnail((w,h),Image.LANCZOS)
        x=(w-thumb.width)//2; y=(h-thumb.height)//2
        canvas.paste(thumb,(x,y),thumb.getchannel('A') if thumb.mode=='RGBA' else None)
        return canvas,(x,y,thumb.width,thumb.height)

    def display(self,key,image):
        path=Path(self.temp.name)/(uuid.uuid4().hex+'.png'); image.save(path)
        self.model.getByName(key).ImageURL=uno.systemPathToFileUrl(str(path))
        old=self.files.get(key); self.files[key]=path
        if old: old.unlink(missing_ok=True)

    def overlay(self):
        from PIL import Image, ImageDraw
        canvas,self.image_rect=self.canvas('original',self.source)
        x,y,w,h=self.image_rect; l,t,r,b=self.settings['crop']
        rect=(round(x+l*w),round(y+t*h),round(x+r*w)-1,round(y+b*h)-1)
        if rect[2]<rect[0] or rect[3]<rect[1]: return
        shade=Image.new('RGBA',canvas.size,(0,0,0,0)); d=ImageDraw.Draw(shade)
        d.rectangle((x,y,x+w-1,y+h-1),fill=(0,0,0,95)); d.rectangle(rect,fill=(0,0,0,0))
        canvas=Image.alpha_composite(canvas.convert('RGBA'),shade); d=ImageDraw.Draw(canvas)
        d.rectangle(rect,outline='#287bd8',width=2)
        a,c,e,f=rect
        for px,py in ((a,c),(e,c),(a,f),(e,f),((a+e)//2,c),((a+e)//2,f),(a,(c+f)//2),(e,(c+f)//2)):
            d.rectangle((px-3,py-3,px+3,py+3),fill='white',outline='#287bd8')
        self.display('original',canvas)

    def point(self,event):
        x,y,w,h=self.image_rect
        return (max(0.,min(1.,(event.X-x)/w)),max(0.,min(1.,(event.Y-y)/h)))

    def crop_press(self,event):
        if not self.ready or not (event.Buttons & 1): return
        p=self.point(event); l,t,r,b=self.settings['crop']; x,y,w,h=self.image_rect
        nearx=8/max(1,w); neary=8/max(1,h)
        edge_x='l' if abs(p[0]-l)<nearx else 'r' if abs(p[0]-r)<nearx else ''
        edge_y='t' if abs(p[1]-t)<neary else 'b' if abs(p[1]-b)<neary else ''
        # A drag inside the image creates a fresh crop; handles resize it.
        self.drag_start=(p,(l,t,r,b),edge_x if t-neary<=p[1]<=b+neary else '',edge_y if l-nearx<=p[0]<=r+nearx else '')

    def crop_drag(self,event,force=False):
        import time
        if self.drag_start is None: return
        p=self.point(event); start,old,ex,ey=self.drag_start; l,t,r,b=old
        if ex or ey:
            if ex=='l': l=min(p[0],r-.015)
            if ex=='r': r=max(p[0],l+.015)
            if ey=='t': t=min(p[1],b-.015)
            if ey=='b': b=max(p[1],t+.015)
        else: l,r=sorted((start[0],p[0])); t,b=sorted((start[1],p[1]))
        if r-l<.015 or b-t<.015: return
        self.settings['crop']=(l,t,r,b)
        now=time.monotonic()
        if force or now-self.last_overlay>.10:
            self.last_overlay=now; self.overlay()

    def crop_release(self,event):
        if self.drag_start is None: return
        self.crop_drag(event,True); self.drag_start=None; self.preview(force=True)

    def reset_crop(self):
        self.settings['crop']=(0,0,1,1); self.overlay(); self.preview(force=True)

    def rotate(self,delta):
        self.settings['rotation']=(self.settings['rotation']+delta+180)%360-180; self.preview(force=True)

    def toggle_remove(self):
        self.settings['remove']=not self.settings['remove']
        self.model.getByName('remove').Label='Restore background' if self.settings['remove'] else 'Remove background'
        self.preview(force=True)

    def reset(self):
        self.ready=False; self.settings=dict(self.DEFAULTS)
        for key in ('strength','enhance'): self.dialog.getControl(key).setValue(self.settings[key])
        for key in ('recolor','autoCrop'): self.dialog.getControl(key).setState(int(self.settings[key]))
        self.dialog.getControl('color').setText(self.settings['color']); self.model.getByName('remove').Label='Remove background'
        self.ready=True; self.overlay(); self.preview(force=True)

    def preview(self,force=False):
        import time
        if not self.ready or self.busy: return
        now=time.monotonic()
        if not force and now-self.last_preview<.12: return
        self.busy=True; self.last_preview=now
        try:
            source=self.source.copy(); source.thumbnail((640,640),__import__('PIL.Image',fromlist=['Image']).LANCZOS)
            image=restore_signature(source,self.read()); canvas,_=self.canvas('preview',image,True); self.display('preview',canvas)
            self.model.getByName('status').Label='Preview ready | Rotation: %s° | Original unchanged.' % self.settings['rotation']
        except Exception as error:
            self.model.getByName('status').Label=str(error)[:110]
        finally: self.busy=False

    def commit(self,insert):
        name=self.dialog.getControl('name').getText().strip()[:100]
        if not name: raise ValueError('Enter a library name.')
        image=restore_signature(self.source,self.read()); path=Path(self.temp.name)/(uuid.uuid4().hex+'.png'); image.save(path)
        self.result=self.library.import_image(uno.systemPathToFileUrl(str(path)),name=name)
        self.insert_after=insert; self.dialog.endExecute()

    def execute(self):
        try: self.build(); self.dialog.execute()
        finally:
            self.ready=False
            if self.dialog is not None: self.dialog.dispose()
            self.listeners.clear(); self.temp.cleanup()
        return self.result,self.insert_after


g_ImplementationHelper = (
    unohelper.ImplementationHelper()
)

g_ImplementationHelper.addImplementation(
    SignatureHandler,
    IMPLEMENTATION_NAME,
    SERVICE_NAMES,
)
