"""Minimal reader/writer for Android binary XML (AXML).

Only the node kinds that occur in AndroidManifest.xml are supported: namespace
start/end, element start/end and CDATA. The string pool is rebuilt on write:
attribute names first (they are indexed by the resource-map chunk, which maps a
string index to a framework attribute resource id), then every other string in
order of first use. Strings are emitted as UTF-16LE, matching aapt's output for
manifests that contain no non-ASCII text.
"""
import struct

ANDROID_NS = "http://schemas.android.com/apk/res/android"

NS_START, NS_END, START, END, CDATA = range(5)

# Framework attribute ids used by the manifest (android.R.attr.*).
ATTR_RES_IDS = {
    "theme": 0x01010000,
    "label": 0x01010001,
    "icon": 0x01010002,
    "name": 0x01010003,
    "enabled": 0x0101000E,
    "exported": 0x01010010,
    "screenOrientation": 0x0101001E,
    "configChanges": 0x0101001F,
    "value": 0x01010024,
    "scheme": 0x01010027,
    "minSdkVersion": 0x0101020C,
    "versionCode": 0x0101021B,
    "versionName": 0x0101021C,
    "noHistory": 0x0101022D,
    "targetSdkVersion": 0x01010270,
    "anyDensity": 0x0101026C,
    "smallScreens": 0x01010284,
    "normalScreens": 0x01010285,
    "largeScreens": 0x01010286,
    "xlargeScreens": 0x010102BF,
    "hardwareAccelerated": 0x010102D3,
    "required": 0x0101028E,
    "installLocation": 0x010102B7,
}

TYPE_STRING = 0x03
TYPE_INT_DEC = 0x10
TYPE_INT_BOOLEAN = 0x12


class Node(object):
    def __init__(self, kind, **kw):
        self.kind = kind
        self.__dict__.update(kw)

    def __repr__(self):
        return "Node(%s, %r)" % (self.kind, self.__dict__)


def _read_string_pool(data, off):
    ctype, hsize, size = struct.unpack_from("<HHI", data, off)
    assert ctype == 0x0001, hex(ctype)
    count, style_count, flags, strings_start, _styles_start = struct.unpack_from(
        "<IIIII", data, off + 8)
    assert style_count == 0, "styled string pools are not supported"
    utf8 = bool(flags & 0x100)
    offsets = [struct.unpack_from("<I", data, off + hsize + 4 * i)[0]
               for i in range(count)]

    def get(i):
        b = off + strings_start + offsets[i]
        if utf8:
            n = data[b]
            b += 2 if (n & 0x80) else 1
            n = data[b]
            if n & 0x80:
                n = ((n & 0x7F) << 8) | data[b + 1]
                b += 2
            else:
                b += 1
            return bytes(data[b:b + n]).decode("utf-8", "replace")
        n = struct.unpack_from("<H", data, b)[0]
        b += 2
        if n & 0x8000:
            n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, b)[0]
            b += 2
        return bytes(data[b:b + 2 * n]).decode("utf-16-le", "replace")

    return [get(i) for i in range(count)], size


def parse(data):
    """Return (nodes, res_ids) where res_ids maps attribute name -> attribute id."""
    ctype, hsize, total = struct.unpack_from("<HHI", data, 0)
    assert ctype == 0x0003 and total == len(data), "not a binary XML document"
    off = hsize
    strings = None
    res_ids = {}
    nodes = []
    while off < len(data):
        ctype, chsize, size = struct.unpack_from("<HHI", data, off)
        if ctype == 0x0001:
            strings, _ = _read_string_pool(data, off)
        elif ctype == 0x0180:
            n = (size - chsize) // 4
            for i in range(n):
                res_ids[strings[i]] = struct.unpack_from("<I", data, off + chsize + 4 * i)[0]
        elif ctype == 0x0100:
            line = struct.unpack_from("<I", data, off + 8)[0]
            prefix, uri = struct.unpack_from("<II", data, off + chsize)
            nodes.append(Node(NS_START, line=line, prefix=strings[prefix],
                              uri=strings[uri]))
        elif ctype == 0x0101:
            line = struct.unpack_from("<I", data, off + 8)[0]
            prefix, uri = struct.unpack_from("<II", data, off + chsize)
            nodes.append(Node(NS_END, line=line, prefix=strings[prefix],
                              uri=strings[uri]))
        elif ctype == 0x0102:
            line = struct.unpack_from("<I", data, off + 8)[0]
            ns, name, attr_start, attr_size, attr_count = struct.unpack_from(
                "<IIHHH", data, off + chsize)
            attrs = []
            for i in range(attr_count):
                a = off + chsize + attr_start + i * attr_size
                ans, aname, raw = struct.unpack_from("<III", data, a)
                _vsize, _res0, dtype, dval = struct.unpack_from("<HBBI", data, a + 12)
                if dtype == TYPE_STRING:
                    dval = strings[dval]
                raw = None if raw == 0xFFFFFFFF else strings[raw]
                attrs.append((None if ans == 0xFFFFFFFF else strings[ans],
                              strings[aname], raw, dtype, dval))
            nodes.append(Node(START, line=line,
                              ns=None if ns == 0xFFFFFFFF else strings[ns],
                              name=strings[name], attrs=attrs))
        elif ctype == 0x0103:
            line = struct.unpack_from("<I", data, off + 8)[0]
            ns, name = struct.unpack_from("<II", data, off + chsize)
            nodes.append(Node(END, line=line,
                              ns=None if ns == 0xFFFFFFFF else strings[ns],
                              name=strings[name]))
        elif ctype == 0x0104:
            line, _comment, dval = struct.unpack_from("<III", data, off + chsize)
            nodes.append(Node(CDATA, line=line, text=strings[dval]))
        else:
            raise SystemExit("unsupported XML chunk 0x%04x" % ctype)
        off += size
    return nodes, res_ids


def _encode_utf16(s):
    raw = s.encode("utf-16-le")
    n = len(raw) // 2
    if n > 0x7FFF:
        return (struct.pack("<H", (n >> 16) | 0x8000) + struct.pack("<H", n & 0xFFFF)
                + raw + b"\0\0")
    return struct.pack("<H", n) + raw + b"\0\0"


def build(nodes, res_ids):
    # Attribute names that carry a framework resource id must come first: the
    # resource map is indexed by string index, so attributes without an id (such
    # as manifest's "package") must sit past the end of the map.
    all_attr_names = []
    for node in nodes:
        if node.kind == START:
            for attr in node.attrs:
                if attr[1] not in all_attr_names:
                    all_attr_names.append(attr[1])

    def res_id(name):
        return res_ids.get(name, ATTR_RES_IDS.get(name, 0))

    attr_names = [n for n in all_attr_names if res_id(n)]
    strings = attr_names + [n for n in all_attr_names if not res_id(n)]
    index = {s: i for i, s in enumerate(strings)}

    def intern(s):
        if s not in index:
            index[s] = len(strings)
            strings.append(s)
        return index[s]

    res_map = [res_id(name) for name in attr_names]

    # Serialise nodes, interning every referenced string.
    body = bytearray()

    def put_ns(ctype, node):
        body.extend(struct.pack("<HHIIIII", ctype, 16, 24, node.line, 0xFFFFFFFF,
                                intern(node.prefix), intern(node.uri)))

    for node in nodes:
        if node.kind == NS_START:
            put_ns(0x0100, node)
        elif node.kind == NS_END:
            put_ns(0x0101, node)
        elif node.kind == START:
            attrs = bytearray()
            for ans, aname, raw, dtype, dval in node.attrs:
                if dtype == TYPE_STRING:
                    dval = intern(dval)
                attrs.extend(struct.pack(
                    "<IIIHBBI",
                    0xFFFFFFFF if ans is None else intern(ans),
                    intern(aname),
                    0xFFFFFFFF if raw is None else intern(raw),
                    20, 0, dtype, dval))
            size = 16 + 20 + len(attrs)
            body.extend(struct.pack(
                "<HHIIIIIHHHHHH",
                0x0102, 16, size, node.line, 0xFFFFFFFF,
                0xFFFFFFFF if node.ns is None else intern(node.ns),
                intern(node.name),
                20, 20, len(node.attrs), 0, 0, 0))
            body.extend(attrs)
        elif node.kind == END:
            body.extend(struct.pack(
                "<HHIIIII", 0x0103, 16, 24, node.line, 0xFFFFFFFF,
                0xFFFFFFFF if node.ns is None else intern(node.ns),
                intern(node.name)))
        elif node.kind == CDATA:
            body.extend(struct.pack("<HHIIII", 0x0104, 16, 28, node.line, 0xFFFFFFFF,
                                    intern(node.text)))

    # String pool.
    offsets = bytearray()
    pool = bytearray()
    for s in strings:
        offsets.extend(struct.pack("<I", len(pool)))
        pool.extend(_encode_utf16(s))
    while len(pool) % 4:
        pool.extend(b"\0")
    sp_header = 28
    strings_start = sp_header + len(offsets)
    sp_size = strings_start + len(pool)
    string_pool = struct.pack(
        "<HHIIIIII", 0x0001, sp_header, sp_size,
        len(strings), 0, 0, strings_start, sp_size) + offsets + pool

    # Resource map.
    res_chunk = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(res_map))
    res_chunk += b"".join(struct.pack("<I", r) for r in res_map)

    total = 8 + len(string_pool) + len(res_chunk) + len(body)
    return (struct.pack("<HHI", 0x0003, 8, total) + string_pool + res_chunk
            + bytes(body))
