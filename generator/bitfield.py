import ctypes
from dataclasses import dataclass
from typing import Any, Callable, Iterator

class CBitfield(ctypes.LittleEndianStructure):
    _name_prefix: str
    _ctype: type[ctypes.c_uint16 | ctypes.c_uint32]

    # Inspired by https://stackoverflow.com/a/26284251
    @classmethod
    def get_c_defines(cls) -> Iterator[str]:
        def trunc(i: int) -> int:
            # truncate ints that overflow the target ctype
            return cls._ctype(i).value
        shift = 0
        bitfields = [field for field in cls._fields_ if len(field) == 3]
        for name, _, bits in bitfields:
            d_name = f"{cls._name_prefix}_{name}"
            d_bits_name = d_name + "_BITS"
            d_shift_name = d_name + "_SHIFT"
            d_mask_name = d_name + "_MASK"
            d_test_name = "test_" + d_name.lower()
            d_get_name = "get_" + d_name.lower()
            yield f"#define {d_bits_name} {bits}"
            yield f"#define {d_shift_name} {shift}"
            mask = trunc((~trunc(trunc(-1) << bits)) << shift)
            yield f"#define {d_mask_name} 0b{mask:0{ctypes.sizeof(cls._ctype)*8}b}"
            yield f"#define {d_test_name}(i) ((i) & {d_mask_name})"
            yield f"#define {d_get_name}(i) ({d_test_name}(i) >> {d_shift_name})"
            yield ""
            shift += bits

def create_cbitfield_class(class_name: str, ctype: type[ctypes.c_uint16 | ctypes.c_uint32], prefix: str, fields: list[tuple[str, int]]):
    return type(class_name, (CBitfield,), {
        "_name_prefix": prefix,
        "_ctype": ctype,
        "_fields_": [(name, ctype, bits) for name, bits in fields],
    })

MatchPayload = create_cbitfield_class(
    class_name='MatchPayload',
    ctype=ctypes.c_uint32,
    prefix="MATCH_PAYLOAD",
    fields = [
        ("backspace_count", 4),
        ("deferred_count", 4),
        ("output_length", 8),
        ("output_func", 2),
        ("output_index", 14),
    ])

TrienodeHeader = create_cbitfield_class(
    class_name='TrienodeHeader',
    ctype=ctypes.c_uint16,
    prefix="TRIE_HEADER",
    fields = [
        ("is_extended", 1),
        ("has_branch", 1),
        ("has_anchor_match", 1),
        ("sub_match_count", 13),
    ])

trienode_header = TrienodeHeader(0b1, 0b1, 0b1, 0b1_0000_0000_0001)
match_payload = MatchPayload(0b1001, 0b1001, 0b10000001, 0b11, 0b10_0000_0000_0001)

raw_bytes = bytes(match_payload)

def print_bits(bs: bytes):
    print(" ".join(f"{byte:08b}" for byte in bs))

def third(f): f[2]

