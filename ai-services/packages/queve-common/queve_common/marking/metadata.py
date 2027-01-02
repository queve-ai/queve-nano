"""The second layer of metadata, without a signature, for the readers that do not understand C2PA
(docs/design/content-marking.md, 3): IPTC DigitalSourceType in XMP for PNG and JPEG (what Meta and Google read for
their label «AI info»), an ID3 frame in MP3, a Vorbis comment in FLAC and an INFO chunk in WAV. Standard library only.

It goes before the signature: the manifest of C2PA covers these bytes, so changing them afterwards breaks it. A file
that already has an XMP packet, or a tag that this does not know how to extend (ID3 with unsynchronisation or an
extended header), is left as it is: the signed manifest is the layer that counts. MP4 (its comment, with ffmpeg in
video.merge), WebP, Opus and AAC get nothing here.
"""

from __future__ import annotations

import struct
import zlib
from xml.sax.saxutils import escape, quoteattr

DIGITAL_SOURCE_TYPE = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"
XMP_NAMESPACE = b"http://ns.adobe.com/xap/1.0/\x00"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def xmp(description: str, tool: str) -> bytes:
    """An XMP packet with the IPTC digital source type, a description and the tool that made it."""
    return (
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/"'
        ' xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xmp="http://ns.adobe.com/xap/1.0/"'
        f' Iptc4xmpExt:DigitalSourceType={quoteattr(DIGITAL_SOURCE_TYPE)} xmp:CreatorTool={quoteattr(tool)}>'
        f'<dc:description><rdf:Alt><rdf:li xml:lang="x-default">{escape(description)}</rdf:li></rdf:Alt>'
        '</dc:description></rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>'
    ).encode()


def add(data: bytes, mime: str, description: str, tool: str) -> bytes:
    """The bytes with the unsigned metadata of their format, or as they are if it has none here."""
    writer = WRITERS.get(mime)
    return writer(data, description, tool) if writer else data


# -- PNG: an iTXt chunk "XML:com.adobe.xmp" after IHDR ---------------------------------------------------------------

def _png_chunks(data: bytes):
    pos = len(PNG_SIGNATURE)
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        yield pos, kind, data[pos + 8:pos + 8 + length]
        pos += 12 + length


def png(data: bytes, description: str, tool: str) -> bytes:
    if not data.startswith(PNG_SIGNATURE):
        return data
    chunks = list(_png_chunks(data))
    if not chunks or chunks[0][1] != b"IHDR":
        return data
    if any(kind == b"iTXt" and body.startswith(b"XML:com.adobe.xmp\x00") for _, kind, body in chunks):
        return data
    body = b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + xmp(description, tool)
    chunk = struct.pack(">I", len(body)) + b"iTXt" + body + struct.pack(">I", zlib.crc32(b"iTXt" + body) & 0xFFFFFFFF)
    after_ihdr = len(PNG_SIGNATURE) + 12 + len(chunks[0][2])
    return data[:after_ihdr] + chunk + data[after_ihdr:]


# -- JPEG: an APP1 segment of XMP after SOI and the APP0 of JFIF ------------------------------------------------------

def jpeg(data: bytes, description: str, tool: str) -> bytes:
    if not data.startswith(b"\xff\xd8"):
        return data
    pos, insert = 2, 2
    while pos + 4 <= len(data) and data[pos] == 0xFF and 0xE0 <= data[pos + 1] <= 0xEF:
        length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        if data[pos + 1] == 0xE1 and data[pos + 4:pos + 4 + len(XMP_NAMESPACE)] == XMP_NAMESPACE:
            return data
        if data[pos + 1] == 0xE0:
            insert = pos + 2 + length
        pos += 2 + length
    payload = XMP_NAMESPACE + xmp(description, tool)
    if len(payload) + 2 > 0xFFFF:
        return data
    segment = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return data[:insert] + segment + data[insert:]


# -- MP3: TXXX and COMM frames in its ID3v2 tag (a new ID3v2.4 tag if it has none) ------------------------------------

def _synchsafe(n: int) -> bytes:
    return bytes(((n >> 21) & 0x7F, (n >> 14) & 0x7F, (n >> 7) & 0x7F, n & 0x7F))


def unsynchsafe(b: bytes) -> int:
    return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]


def _id3_frame(version: int, kind: bytes, body: bytes) -> bytes:
    size = _synchsafe(len(body)) if version == 4 else struct.pack(">I", len(body))
    return kind + size + b"\x00\x00" + body


def _id3_frames(version: int, description: str, tool: str, present: frozenset = frozenset()) -> bytes:
    """TXXX (DigitalSourceType), COMM and TSSE, these two only if the tag has none (the comment and the encoder of
    ffmpeg stay): UTF-8 (3) in ID3v2.4; UTF-16 with its BOM (1) in ID3v2.3, without UTF-8. A string that another one
    follows ends with its terminator."""
    enc, end = (b"\x03", b"\x00") if version == 4 else (b"\x01", b"\x00\x00")

    def text(value: str) -> bytes:
        return value.encode() if version == 4 else value.encode("utf-16")

    frames = _id3_frame(version, b"TXXX", enc + text("DigitalSourceType") + end + text(DIGITAL_SOURCE_TYPE))
    if b"COMM" not in present:
        frames += _id3_frame(version, b"COMM", enc + b"spa" + text("") + end + text(description))
    if b"TSSE" not in present:
        frames += _id3_frame(version, b"TSSE", enc + text(tool))
    return frames


def mp3(data: bytes, description: str, tool: str) -> bytes:
    if data[:3] != b"ID3":
        frames = _id3_frames(4, description, tool)
        return b"ID3\x04\x00\x00" + _synchsafe(len(frames)) + frames + data
    version, flags = data[3], data[5]
    if version not in (3, 4) or flags & 0xF0:     # unsynchronisation, extended header, experimental or footer
        return data
    size = unsynchsafe(data[6:10])
    existing = data[10:10 + size]
    if b"DigitalSourceType" in existing or "DigitalSourceType".encode("utf-16-le") in existing:
        return data
    # The frames, then its padding (zeros) if any: the new frames go before the padding.
    used, ids = 0, set()
    while used + 10 <= len(existing) and existing[used:used + 4] != b"\x00\x00\x00\x00":
        ids.add(existing[used:used + 4])
        raw = existing[used + 4:used + 8]
        used += 10 + (unsynchsafe(raw) if version == 4 else struct.unpack(">I", raw)[0])
    if used > len(existing):
        return data
    body = existing[:used] + _id3_frames(version, description, tool, frozenset(ids)) + existing[used:]
    return data[:6] + _synchsafe(len(body)) + body + data[10 + size:]


# -- FLAC: comments in its VORBIS_COMMENT block (a new one after STREAMINFO if it has none) ---------------------------

def _vorbis(vendor: bytes, comments: list[bytes]) -> bytes:
    return (struct.pack("<I", len(vendor)) + vendor + struct.pack("<I", len(comments))
            + b"".join(struct.pack("<I", len(c)) + c for c in comments))


def flac(data: bytes, description: str, tool: str) -> bytes:
    if not data.startswith(b"fLaC"):
        return data
    blocks, pos, last = [], 4, False
    while not last and pos + 4 <= len(data):
        header = data[pos]
        last, kind = bool(header & 0x80), header & 0x7F
        length = int.from_bytes(data[pos + 1:pos + 4], "big")
        blocks.append([kind, data[pos + 4:pos + 4 + length]])
        pos += 4 + length
    if not blocks or blocks[0][0] != 0:
        return data
    ours = [f"DIGITALSOURCETYPE={DIGITAL_SOURCE_TYPE}".encode(), f"DESCRIPTION={description}".encode(),
            f"ENCODER={tool}".encode()]
    for block in blocks:
        if block[0] == 4:
            body = block[1]
            n = struct.unpack("<I", body[:4])[0]
            vendor = body[4:4 + n]
            count = struct.unpack("<I", body[4 + n:8 + n])[0]
            comments, p = [], 8 + n
            for _ in range(count):
                size = struct.unpack("<I", body[p:p + 4])[0]
                comments.append(body[p + 4:p + 4 + size])
                p += 4 + size
            if any(c.upper().startswith(b"DIGITALSOURCETYPE=") for c in comments):
                return data
            block[1] = _vorbis(vendor, comments + ours)
            break
    else:
        blocks.insert(1, [4, _vorbis(b"queve", ours)])
    out = bytearray(b"fLaC")
    for i, (kind, body) in enumerate(blocks):
        out += bytes(((0x80 if i == len(blocks) - 1 else 0) | kind,)) + len(body).to_bytes(3, "big") + body
    return bytes(out) + data[pos:]


# -- WAV: a LIST INFO chunk with its comment (ICMT) and its software (ISFT) -------------------------------------------

def wav(data: bytes, description: str, tool: str) -> bytes:
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return data
    pos = 12
    while pos + 8 <= len(data):
        kind, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        if kind == b"LIST" and data[pos + 8:pos + 12] == b"INFO":
            return data
        pos += 8 + size + (size & 1)

    def sub(kind: bytes, value: str) -> bytes:
        body = value.encode() + b"\x00"
        return kind + struct.pack("<I", len(body)) + body + (b"\x00" if len(body) & 1 else b"")

    info = b"INFO" + sub(b"ICMT", f"{description} ({DIGITAL_SOURCE_TYPE})") + sub(b"ISFT", tool)
    chunk = b"LIST" + struct.pack("<I", len(info)) + info
    end = 8 + struct.unpack("<I", data[4:8])[0]
    body = data[:end] + chunk
    return b"RIFF" + struct.pack("<I", len(body) - 8) + body[8:] + data[end:]


WRITERS = {"image/png": png, "image/jpeg": jpeg, "audio/mpeg": mp3, "audio/flac": flac, "audio/wav": wav}
