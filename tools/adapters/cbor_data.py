"""Bounded, data-only CBOR reader for Auctionator's persisted price tables."""
import math
import struct


class CBORError(ValueError):
    pass


def loads(data, max_bytes=64 * 1024 * 1024, max_items=2000000, max_depth=64):
    if isinstance(data, str):
        data = data.encode('utf-8', 'surrogateescape')
    if not isinstance(data, bytes) or len(data) > max_bytes:
        raise CBORError('Invalid CBOR input or size limit exceeded')
    pos = 0
    items = 0

    def take(count):
        nonlocal pos
        if count > len(data) - pos:
            raise CBORError('Truncated CBOR')
        result = data[pos:pos + count]
        pos += count
        return result

    def read(depth=0):
        nonlocal items
        items += 1
        if items > max_items or depth > max_depth:
            raise CBORError('CBOR resource limit exceeded')
        head = take(1)[0]
        major, extra = head >> 5, head & 31
        if major == 7:
            if extra in (20, 21):
                return extra == 21
            if extra == 22:
                return None
            if extra in (25, 26, 27):
                result = struct.unpack({25: '>e', 26: '>f', 27: '>d'}[extra], take({25: 2, 26: 4, 27: 8}[extra]))[0]
                if not math.isfinite(result):
                    raise CBORError('Non-finite CBOR number')
                return result
            raise CBORError('Unsupported CBOR simple value')
        if extra < 24:
            value = extra
        elif extra in (24, 25, 26, 27):
            value = int.from_bytes(take(1 << (extra - 24)), 'big')
        else:
            raise CBORError('Indefinite or reserved CBOR encoding is unsupported')
        if major == 0:
            return value
        if major == 1:
            return -1 - value
        if major in (2, 3):
            # Blizzard serializes Lua strings as CBOR bytes; LibCBOR uses text.
            return take(value).decode('utf-8', 'surrogateescape')
        if major in (4, 5):
            if value > max_items - items:
                raise CBORError('CBOR container limit exceeded')
            if major == 4:
                return {i + 1: read(depth + 1) for i in range(value)}
            result = {}
            for _ in range(value):
                key = read(depth + 1)
                if not isinstance(key, (str, int, float)) or isinstance(key, bool):
                    raise CBORError('Unsupported CBOR map key')
                if key in result:
                    raise CBORError('Duplicate CBOR map key')
                result[key] = read(depth + 1)
            return result
        raise CBORError('Unsupported CBOR tag/type')

    result = read()
    if pos != len(data):
        raise CBORError('Trailing CBOR data')
    return result
