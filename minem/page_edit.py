"""Edit individual HTML text nodes without reserializing the page."""
import re
from bisect import bisect_right
from html import unescape
from html.parser import HTMLParser


class PageText(HTMLParser):
    def __init__(self, document, *, embedded=False):
        super().__init__(convert_charrefs=False)
        self.document = document
        self.embedded = embedded
        self.offsets = [0]
        for newline in re.finditer("\n", document):
            self.offsets.append(newline.end())
        self.nodes = []
        self.images = []
        self.ignored = None
        self.frames = []
        self.feed(document)
        self.close()
        self.nodes = [(*node, False) for node in self.nodes]
        self.images = [(*image, False) for image in self.images]
        for offset, attribute in self.frames:
            # Translate decoded HTML positions back to the original attribute.
            # This preserves scripts, styling, and entity spelling outside the edit.
            parts = []
            entity_ends = []
            adjustments = []
            cursor = 0
            decoded_length = 0
            for match in re.finditer(r"&(?:#[xX][0-9a-fA-F]+;?|#[0-9]+;?|[a-zA-Z][a-zA-Z0-9]*;)", attribute):
                decoded = unescape(match[0])
                parts.extend((attribute[cursor:match.start()], decoded))
                decoded_length += match.start() - cursor + len(decoded)
                cursor = match.end()
                entity_ends.append(decoded_length)
                adjustments.append(cursor - decoded_length)
            parts.append(attribute[cursor:])

            def position(index):
                prior = bisect_right(entity_ends, index)
                return offset + index + (adjustments[prior - 1] if prior else 0)

            child = PageText("".join(parts), embedded=True)
            for group, target in ((child.nodes, self.nodes), (child.images, self.images)):
                for start, end, label, _ in group:
                    target.append((position(start), position(end), label, True))
        self.nodes.sort()
        self.images.sort()

    def handle_starttag(self, tag, attrs):
        if tag == "iframe" and not self.embedded and not self.ignored:
            raw = self.get_starttag_text()
            # Tokenize quoted attributes so a string inside another attribute
            # cannot be mistaken for the frame document.
            for attr in re.finditer(r"""([^\s=<>]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|[^\s>]+)""", raw):
                if attr[1].lower() == "srcdoc" and (attr[2] is not None or attr[3] is not None):
                    group = 2 if attr[2] is not None else 3
                    line, column = self.getpos()
                    self.frames.append((self.offsets[line - 1] + column + attr.start(group), attr[group]))
                    break
        if tag == "img" and not self.ignored and "srcset" not in dict(attrs):
            source = re.search(r"""\ssrc\s*=\s*(["'])(.*?)\1""", self.get_starttag_text(), re.S | re.I)
            if source:
                line, column = self.getpos()
                offset = self.offsets[line - 1] + column
                self.images.append((offset + source.start(2), offset + source.end(2),
                                    dict(attrs).get("alt") or "图片"))
        if not self.ignored and tag in {"script", "style", "title", "textarea"}:
            self.ignored = tag

    def handle_endtag(self, tag):
        if tag == self.ignored:
            self.ignored = None

    def handle_data(self, data):
        if self.ignored or not data.strip():
            return
        line, column = self.getpos()
        start = self.offsets[line - 1] + column
        left = len(data) - len(data.lstrip())
        self.add_node(start + left, start + len(data.rstrip()), data.strip())

    def handle_entityref(self, name):
        self.add_entity("&" + name)

    def handle_charref(self, name):
        self.add_entity("&#" + name)

    def add_entity(self, value):
        if self.ignored:
            return
        line, column = self.getpos()
        start = self.offsets[line - 1] + column
        end = start + len(value)
        if self.document[end:end + 1] == ";":
            end += 1
        self.add_node(start, end, unescape(self.document[start:end]))

    def add_node(self, start, end, value):
        if self.nodes and self.nodes[-1][1] <= start:
            previous_start, previous_end, previous_value = self.nodes[-1]
            gap = self.document[previous_end:start]
            if not gap or gap.isspace():
                self.nodes[-1] = (previous_start, end, previous_value + gap + value)
                return
        self.nodes.append((start, end, value))


def image_source(value):
    """Only accept validated raster images, leaving existing image styles intact."""
    from base64 import b64decode
    from binascii import Error
    from io import BytesIO

    from PIL import Image

    allowed = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP", "image/gif": "GIF"}
    if not isinstance(value, str) or len(value) > 2_700_000:
        raise ValueError("单张图片需小于 2 MB")
    prefix, separator, data = value.partition(",")
    mime = prefix.removeprefix("data:").removesuffix(";base64")
    if not separator or mime not in allowed or prefix != f"data:{mime};base64":
        raise ValueError("请选择 PNG、JPEG、WebP 或 GIF 图片")
    try:
        with Image.open(BytesIO(b64decode(data, validate=True))) as image:
            if image.format != allowed[mime] or image.width * image.height > 20_000_000:
                raise ValueError("图片格式或尺寸不符合要求")
            image.verify()
    except (Error, OSError, Image.DecompressionBombError) as error:
        raise ValueError("图片无法读取") from error
    return value
