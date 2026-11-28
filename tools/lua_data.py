"""Bounded, data-only reader for WoW's Lua SavedVariables serialization.

Tables are dictionaries; implicit entries use one-based integer keys. Strings
are UTF-8 decoded with surrogateescape, so ``value.encode('utf-8',
'surrogateescape')`` recovers binary strings (for example Auctionator CBOR).
No Lua interpreter, expression evaluator, imports, or function calls are used.
"""
from pathlib import Path
import math
import re


class LuaDataError(ValueError):
    """Malformed, unsupported, or oversized SavedVariables data."""


MAX_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 64
MAX_NODES = 2_000_000
MAX_STRING_BYTES = 16 * 1024 * 1024
_NAME = re.compile(rb"[A-Za-z_][A-Za-z_0-9]*")
_NUMBER = re.compile(rb"[+-]?(?:0[xX][0-9a-fA-F]+|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)")
_LONG = re.compile(rb"\[(=*)\[")
_SPACE = b" \t\r\n\v\f"
_RESERVED = {word.encode("ascii") for word in (
    "and break do else elseif end false for function goto if in local nil not "
    "or repeat return then true until while"
).split()}
_ESCAPES = {ord(k): ord(v) for k, v in {
    "a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r",
    "t": "\t", "v": "\v", "\\": "\\", '"': '"', "'": "'",
}.items()}


class _Parser:
    def __init__(self, data, max_depth, max_nodes, max_string_bytes):
        self.data = data
        self.pos = 0
        self.max_depth = max_depth
        self.max_nodes = max_nodes
        self.max_string_bytes = max_string_bytes
        self.nodes = 0

    def error(self, message):
        # Never include source excerpts: neighboring data may be private.
        raise LuaDataError("%s at byte %d" % (message, self.pos))

    def long_string(self, match, comment=False):
        start = match.end()
        end = self.data.find(b"]" + match[1] + b"]", start)
        if end < 0:
            self.error("Unterminated long string or comment")
        self.pos = end + len(match[1]) + 2
        if comment:
            return None
        if end - start > self.max_string_bytes:
            self.error("String size limit exceeded")
        raw = self.data[start:end]
        # Lua ignores the first newline and normalizes line endings.
        raw = raw.replace(b"\r\n", b"\n").replace(b"\n\r", b"\n").replace(b"\r", b"\n")
        if raw.startswith(b"\n"):
            raw = raw[1:]
        return raw.decode("utf-8", "surrogateescape")

    def skip(self):
        data = self.data
        while self.pos < len(data):
            if data[self.pos] in _SPACE:
                self.pos += 1
            elif data.startswith(b"--", self.pos):
                self.pos += 2
                match = _LONG.match(data, self.pos)
                if match:
                    self.long_string(match, comment=True)
                else:
                    while self.pos < len(data) and data[self.pos] not in b"\r\n":
                        self.pos += 1
            else:
                return

    def expect(self, token):
        self.skip()
        if not self.data.startswith(token, self.pos):
            self.error("Expected %s" % token.decode("ascii"))
        self.pos += len(token)

    def quoted(self):
        quote = self.data[self.pos]
        self.pos += 1
        output = bytearray()
        while self.pos < len(self.data):
            char = self.data[self.pos]
            self.pos += 1
            if char == quote:
                return output.decode("utf-8", "surrogateescape")
            if char in (10, 13):
                self.error("Unescaped newline in quoted string")
            if char == 92:
                if self.pos == len(self.data):
                    self.error("Unterminated string escape")
                char = self.data[self.pos]
                self.pos += 1
                if char in _ESCAPES:
                    output.append(_ESCAPES[char])
                elif 48 <= char <= 57:
                    start = self.pos - 1
                    while self.pos < min(start + 3, len(self.data)) and 48 <= self.data[self.pos] <= 57:
                        self.pos += 1
                    value = int(self.data[start:self.pos])
                    if value > 255:
                        self.error("Decimal escape exceeds one byte")
                    output.append(value)
                elif char in (10, 13):
                    if self.pos < len(self.data) and self.data[self.pos] in (10, 13) and self.data[self.pos] != char:
                        self.pos += 1
                    output.append(10)
                elif char == ord("x"):
                    digits = self.data[self.pos:self.pos + 2]
                    if len(digits) != 2 or not re.fullmatch(rb"[0-9a-fA-F]{2}", digits):
                        self.error("Invalid hexadecimal escape")
                    output.append(int(digits, 16))
                    self.pos += 2
                elif char == ord("z"):
                    while self.pos < len(self.data) and self.data[self.pos] in _SPACE:
                        self.pos += 1
                else:
                    self.error("Unsupported string escape")
            else:
                output.append(char)
            if len(output) > self.max_string_bytes:
                self.error("String size limit exceeded")
        self.error("Unterminated quoted string")

    def value(self, depth=0):
        self.nodes += 1
        if self.nodes > self.max_nodes:
            self.error("Value count limit exceeded")
        if depth > self.max_depth:
            self.error("Nesting depth limit exceeded")
        self.skip()
        if self.pos >= len(self.data):
            self.error("Expected value")
        char = self.data[self.pos]
        if char in (34, 39):
            return self.quoted()
        match = _LONG.match(self.data, self.pos)
        if match:
            return self.long_string(match)
        if char == 123:
            return self.table(depth + 1)
        match = _NUMBER.match(self.data, self.pos)
        if match:
            self.pos = match.end()
            token = match[0].decode("ascii")
            if len(token) > 256:
                self.error("Numeric literal size limit exceeded")
            try:
                if "x" in token.lower():
                    return int(token, 16)
                if "." not in token and "e" not in token.lower():
                    return int(token)
                result = float(token)
            except ValueError:
                self.error("Invalid number")
            if not math.isfinite(result):
                self.error("Non-finite number")
            return result
        match = _NAME.match(self.data, self.pos)
        if match:
            self.pos = match.end()
            if match[0] == b"true":
                return True
            if match[0] == b"false":
                return False
            if match[0] == b"nil":
                return None
        self.error("Only literal data is supported")

    def table(self, depth):
        self.pos += 1
        result = {}
        index = 1
        while True:
            self.skip()
            if self.data.startswith(b"}", self.pos):
                self.pos += 1
                return result
            if self.data.startswith(b"[", self.pos) and not _LONG.match(self.data, self.pos):
                self.pos += 1
                key = self.value(depth)
                if isinstance(key, bool) or not isinstance(key, (str, int, float)):
                    self.error("Table keys must be strings or numbers")
                self.expect(b"]")
                self.expect(b"=")
                value = self.value(depth)
            else:
                before = self.pos
                match = _NAME.match(self.data, self.pos)
                if match:
                    self.pos = match.end()
                    self.skip()
                if match and self.data.startswith(b"=", self.pos):
                    key = match[0].decode("ascii")
                    if match[0] in _RESERVED:
                        self.error("Reserved word used as table key")
                    self.pos += 1
                    value = self.value(depth)
                else:
                    self.pos = before
                    key = index
                    index += 1
                    value = self.value(depth)
            if value is None:
                result.pop(key, None)
            else:
                result[key] = value
            self.skip()
            if self.data[self.pos:self.pos + 1] in (b",", b";"):
                self.pos += 1
            elif not self.data.startswith(b"}", self.pos):
                self.error("Expected table separator or closing brace")

    def parse(self):
        result = {}
        while True:
            self.skip()
            if self.pos == len(self.data):
                return result
            match = _NAME.match(self.data, self.pos)
            if not match or match[0] in _RESERVED:
                self.error("Expected global assignment")
            name = match[0].decode("ascii")
            self.pos = match.end()
            self.expect(b"=")
            result[name] = self.value()
            self.skip()
            if self.data.startswith(b";", self.pos):
                self.pos += 1


def loads(text, *, max_bytes=MAX_BYTES, max_depth=MAX_DEPTH,
          max_nodes=MAX_NODES, max_string_bytes=MAX_STRING_BYTES):
    """Parse literal global assignments from str or bytes; reject executable Lua.

    Limits can be lowered by callers. All failures are LuaDataError; source
    contents are deliberately omitted from diagnostic messages.
    """
    if not isinstance(text, (str, bytes)):
        raise TypeError("Expected str or bytes")
    data = text.encode("utf-8", "surrogateescape") if isinstance(text, str) else text
    if len(data) > max_bytes:
        raise LuaDataError("File size limit exceeded")
    if min(max_bytes, max_depth, max_nodes, max_string_bytes) < 0:
        raise ValueError("Parser limits must be nonnegative")
    return _Parser(data, max_depth, max_nodes, max_string_bytes).parse()


def load(path, *, max_bytes=MAX_BYTES, **limits):
    """Read one bounded SavedVariables file without modifying it."""
    if max_bytes < 0:
        raise ValueError("Parser limits must be nonnegative")
    with Path(path).open("rb") as stream:
        data = stream.read(max_bytes + 1)
    return loads(data, max_bytes=max_bytes, **limits)
