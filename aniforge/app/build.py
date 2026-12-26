"""Private character workshop. The only external inputs are the agreed brief and pixel previews."""
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from PySide6.QtCore import QBuffer, QIODevice, QRect, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter

from ..config import write_json
from ..sarvam import construction, designer
from ..shared.design import check_design
from ..shared.formats import check_build


def image_png(image):
    if image.isNull():
        raise ValueError("Cannot read the picture.")
    if max(image.width(), image.height()) > 768:
        image = image.scaled(768, 768, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    # Copy only the pixels, dropping embedded paths, comments and other metadata.
    if image.hasAlphaChannel():
        opaque = QImage(image.size(), QImage.Format.Format_RGB32)
        opaque.fill(0xffffffff)
        painter = QPainter(opaque)
        painter.drawImage(0, 0, image)
        painter.end()
        image = opaque
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    pixels = QImage(image.constBits(), image.width(), image.height(), image.bytesPerLine(), image.format())
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not pixels.save(buffer, "PNG"):
        raise ValueError("Cannot prepare the picture for review.")
    return bytes(buffer.data())


def reference_png(path):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if (bytes(reader.format()).lower() not in (b"png", b"jpeg", b"webp") or not size.isValid()
            or size.width() * size.height() > 32_000_000):
        raise ValueError("Choose a PNG, JPEG or WebP reference up to 32 megapixels.")
    return image_png(reader.read())


def contact_sheet(folder, reference=None):
    sheet = QImage(768, 768, QImage.Format.Format_RGB32)
    sheet.fill(0xffedf0f6)
    painter = QPainter(sheet)
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for i, name in enumerate(("angle", "front", "side", "back")):
            image = QImage.fromData(reference) if not i and reference else QImage(str(folder / f"{name}.png"))
            if image.isNull():
                raise ValueError("Blender did not return all four views.")
            size = image.size().scaled(380, 380, Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(0, 0, size.width(), size.height())
            target.moveCenter(QRect((i % 2)*384, (i // 2)*384, 384, 384).center())
            painter.drawImage(target, image)
    finally:
        painter.end()
    return image_png(sheet)


def render_source(blender, folder, source, style):
    """Four views and the rig of one character, in a folder that is thrown away."""
    errors = check_design(source.get("design")) if source["type"] == "design" else check_build(source.get("plan"))
    if errors:
        raise ValueError(errors[0])
    order = folder / "order.json"
    write_json(order, {"id": "actor", "name": "Actor", "style": style, "source": source})
    blender.run("--build", order, folder)


@dataclass
class Version:
    source: dict
    sheet: bytes
    portrait: bytes
    description: str
    review: dict | None = None
    missing: list = field(default_factory=list)  # wishes that no part can show


class Workshop:
    def __init__(self, blender):
        self.blender = blender
        self.cancelled = Event()

    def stop(self):
        self.cancelled.set()
        self.blender.stop()

    def check(self):
        if self.cancelled.is_set():
            raise RuntimeError("Character creation stopped. The original project is unchanged.")

    def run(self, api, prompt, reference, style, corrections, report, free=False):
        """Design, build, look, correct. `free` lets the model invent every shape itself, for things that have no body plan."""
        if type(corrections) is not int or not 0 <= corrections <= 2 or not (prompt.strip() or reference):
            raise ValueError("Give a brief or reference and choose up to two corrections.")
        self.check()
        propose = self._free(api, prompt, reference, report) if free else self._designed(api, prompt, reference, report)
        versions = []
        previous = correction = warning = None
        try:
            for index in range(corrections + 1):
                self.check()
                source, brief, summary, missing = propose(previous, correction, index)
                if source == previous:
                    warning = "The proposed revision repeated the last design."
                    break
                self.check()
                report(f"Blender is building the rig and drawing four views · version {index+1}")
                with TemporaryDirectory() as temp:
                    folder = Path(temp)
                    render_source(self.blender, folder, source, style)
                    version = Version(source, contact_sheet(folder), (folder / "angle.png").read_bytes(), summary, missing=missing)
                    versions.append(version)
                    review_sheet = contact_sheet(folder, reference) if reference else version.sheet
                if not index and not corrections and not free:
                    break  # nobody asked for a second opinion
                self.check()
                report(f"GLM is comparing the design with the renders · version {index+1}")
                version.review = construction.inspect(api, brief, review_sheet, bool(reference))
                if version.review["approved"]:
                    break
                previous, correction = source, version.review["correction"]
        except (ValueError, RuntimeError, OSError) as problem:
            if not versions:
                raise
            warning = f"Stopped before finishing the review cycle. {problem}"
        self.check()
        return versions, warning

    def _designed(self, api, prompt, reference, report):
        def propose(previous, correction, index):
            report("Sarvam is designing the character" if not index else f"Sarvam is improving the design · version {index+1}")
            answer = designer.design_character(api, prompt, reference, previous and previous["design"], correction)
            chosen = answer["design"]
            what = {"person": f"{chosen['body']}, {chosen['hair'].replace('_', ' ')} hair, {chosen['outfit'].replace('_', ' ')}"}.get(chosen["stance"], f"{chosen['covering']} {chosen['like']}, {chosen['stance'].replace('_', ' ')}")
            brief = {"request": prompt or "Follow the reference picture.", "design": chosen, "cannot_be_shown": [m["asked"] for m in answer["not_available"]]}
            return {"type": "design", "design": chosen}, brief, prompt or f"{what}, {chosen['manner']}", answer["not_available"]
        return propose

    def _free(self, api, prompt, reference, report):
        report("GLM is designing the character")
        brief = construction.design(api, prompt, reference)

        def propose(previous, correction, index):
            report(f"DeepSeek is planning the mesh and joints · version {index+1}")
            plan = construction.construct(api, brief, previous and previous["plan"], correction)
            return {"type": "build", "plan": plan}, brief, brief["silhouette"], []
        return propose
