"""Generic JSON-object syntax and Inkling's channel protocol. No game rules or keys."""
import regex

# RFC 8259. Work on UTF-8 bytes so BPE tokens can split a code point.
OBJECT = regex.compile(br'''
(?(DEFINE)
(?P<ws>[\x20\x09\x0a\x0d]*+)
(?P<utf8>[\xC2-\xDF][\x80-\xBF]|\xE0[\xA0-\xBF][\x80-\xBF]|[\xE1-\xEC\xEE\xEF][\x80-\xBF]{2}|\xED[\x80-\x9F][\x80-\xBF]|\xF0[\x90-\xBF][\x80-\xBF]{2}|[\xF1-\xF3][\x80-\xBF]{3}|\xF4[\x80-\x8F][\x80-\xBF]{2})
(?P<s>"(?:[\x20-\x21\x23-\x5b\x5d-\x7f]|(?&utf8)|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*+")
(?P<num>-?(?:0|[1-9][0-9]*+)(?:\.[0-9]++)?(?:[eE][+-]?[0-9]++)?)
(?P<val>(?&s)|(?&num)|true|false|null|(?&obj)|(?&arr))
(?P<field>(?&s)(?&ws):(?&ws)(?&val)(?&ws))
(?P<obj>\{(?&ws)(?:(?&field)(?:,(?&ws)(?&field))*)?\})
(?P<arr>\[(?&ws)(?:(?&val)(?&ws)(?:,(?&ws)(?&val)(?&ws))*)?\])
)
(?&ws)(?&obj)(?&ws)
''', regex.VERBOSE)

def viable(data):
    return OBJECT.fullmatch(data, partial=True) is not None

def complete(data):
    return OBJECT.fullmatch(data) is not None

def token_bytes(vocabulary):
    # GPT byte alphabet used by this pinned tokenizer's ByteLevel decoder
    direct = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    order = direct + [x for x in range(256) if x not in direct]
    inv = dict(zip(map(chr, direct + list(range(256, 256 + 256 - len(direct)))), order))
    out = {}
    for token, i in vocabulary.items():
        if token and all(c in inv for c in token):
            out[i] = bytes(inv[c] for c in token)
    return out
