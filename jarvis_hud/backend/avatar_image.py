"""Validierung und lokale Ablage des Avatarbildes."""

import io
import os
import re
import tempfile
import warnings
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, UnidentifiedImageError

def _local_data():
    if os.name == "nt":
        # Der portable Starter setzt LOCALAPPDATA auf seinen eigenen Laufzeitordner.
        import ctypes

        folder = ctypes.create_unicode_buffer(260)
        csidl_local_appdata = 0x001C
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl_local_appdata, None, 0, folder) == 0 and folder.value:
            return Path(folder.value)
    return Path.home() / "AppData" / "Local"


MAX_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 4096 * 4096
LOCAL_DATA = _local_data()
FILE = LOCAL_DATA / "Solaris" / ".runtime" / "avatar"
PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
SVG_NS = "{" + SVG_NAMESPACE + "}"
ET.register_namespace("", SVG_NAMESPACE)
SVG_TAGS = frozenset("""
    svg g defs path rect circle ellipse line polyline polygon
    linearGradient radialGradient stop clipPath mask title desc text tspan
""".split())
SVG_ATTRS = frozenset("""
    id version viewBox width height x y x1 y1 x2 y2 cx cy r rx ry fx fy fr dx dy
    d points transform preserveAspectRatio
    fill fill-rule fill-opacity stroke stroke-width stroke-opacity stroke-linecap
    stroke-linejoin stroke-miterlimit stroke-dasharray stroke-dashoffset opacity
    gradientUnits gradientTransform spreadMethod offset stop-color stop-opacity
    clip-path clip-rule clipPathUnits mask maskUnits maskContentUnits
    font-size font-weight font-family text-anchor dominant-baseline
""".split())
PAINT = {"fill", "stroke", "clip-path", "mask"}
LOCAL_REFERENCE = re.compile(r"url\(\s*#[A-Za-z0-9_.:-]+\s*\)", re.I)
ERROR = "Bitte ein gültiges PNG-, JPG- oder statisches SVG-Bild bis 2 MB auswählen."


class StaticSvgBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError(ERROR)


def static_svg(data):
    parser = ET.XMLParser(target=StaticSvgBuilder())
    try:
        root = ET.fromstring(data, parser=parser)
    except (ET.ParseError, LookupError) as error:
        raise ValueError(ERROR) from error
    if root.tag != SVG_NS + "svg":
        raise ValueError(ERROR)
    for count, element in enumerate(root.iter(), start=1):
        if count > 10_000 or not element.tag.startswith(SVG_NS) or element.tag[len(SVG_NS):] not in SVG_TAGS:
            raise ValueError(ERROR)
        for attribute, value in element.attrib.items():
            if attribute not in SVG_ATTRS or re.search(r"[\\;{}@]", value):
                raise ValueError(ERROR)
            if attribute in PAINT and re.search(r"\burl\s*\(", value, re.I) and not LOCAL_REFERENCE.fullmatch(value):
                raise ValueError(ERROR)
            if attribute == "font-family" and not re.fullmatch(r"[A-Za-z0-9 ,_'\x22-]+", value):
                raise ValueError(ERROR)
    # Der Parser verwirft Kommentare und Verarbeitungsanweisungen. Die
    # Ausgabe besteht ausschließlich aus den geprüften Elementen.
    try:
        output = ET.tostring(root, encoding="utf-8")
    except RecursionError as error:
        raise ValueError(ERROR) from error
    if len(output) > MAX_BYTES:
        raise ValueError(ERROR)
    return output


def validate(data, media_type):
    if not data or len(data) > MAX_BYTES:
        raise ValueError(ERROR)
    if media_type == "image/svg+xml":
        return static_svg(data)
    expected = {"image/png": "PNG", "image/jpeg": "JPEG"}.get(media_type)
    if not expected or not data.startswith(PNG if expected == "PNG" else JPEG):
        raise ValueError(ERROR)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=[expected]) as image:
                if image.width * image.height > MAX_PIXELS or getattr(image, "is_animated", False):
                    raise ValueError(ERROR)
                image.verify()
            with Image.open(io.BytesIO(data), formats=[expected]) as image:
                image.load()
    except (OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise ValueError(ERROR) from error
    return data


def save(data, media_type):
    image = validate(data, media_type)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=FILE.parent, delete=False) as temp:
        path = Path(temp.name)
        try:
            temp.write(image)
            temp.close()
            path.replace(FILE)
        finally:
            temp.close()
            path.unlink(missing_ok=True)


def read():
    data = FILE.read_bytes()
    if data.startswith(PNG):
        return data, "image/png"
    if data.startswith(JPEG):
        return data, "image/jpeg"
    return data, "image/svg+xml"


def revision():
    try:
        return str(FILE.stat().st_mtime_ns)
    except OSError:
        return None

