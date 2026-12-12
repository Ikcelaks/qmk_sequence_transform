from ctypes import CField, LittleEndianStructure, c_uint16, c_uint32, sizeof
from typing import Iterator

from .constants import C_CODE

def create_c_typedef_and_load_function(name: str, ttype: str, full_byte_count: int, extended_bit_test: str | None = None) -> Iterator[str]:
    yield f"typedef {ttype} {name}_t\n"
    yield f"static inline {name}_t load_{name}(const uint8_t * const {C_CODE.TRIE_DATA_VAR_NAME}, {C_CODE.TRIE_OFFSET_TYPE_NAME} *{C_CODE.TRIE_OFFSET_VAR_NAME})"
    yield "{"
    yield f"    {name}_t ret = ({name}_t)TDATA({C_CODE.TRIE_DATA_VAR_NAME}, (*{C_CODE.TRIE_OFFSET_VAR_NAME})++);"
    reg_byte_count = full_byte_count - 1 if extended_bit_test else full_byte_count
    for i in range(1, reg_byte_count):
        yield f"    ret |= ({name}_t)TDATA({C_CODE.TRIE_DATA_VAR_NAME}, (*{C_CODE.TRIE_OFFSET_VAR_NAME})++) << {i*8};"
    if extended_bit_test:
        yield f"    if ({extended_bit_test}(ret)) {{ ret |= ({name}_t)TDATA({C_CODE.TRIE_DATA_VAR_NAME}, (*{C_CODE.TRIE_OFFSET_VAR_NAME})++) << {(full_byte_count-1)*8}; }}"
    yield "    return ret;"
    yield "}"

class CBitfield(LittleEndianStructure):
    _name_prefix: str
    _ctype: type[c_uint16 | c_uint32]
    _full_size: int

    @classmethod
    def get_field_mask(cls, f_desc: CField) -> int:
        def trunc(i: int) -> int:
            # truncate ints that overflow the target ctype
            return cls._ctype(i).value
        return trunc((~trunc(trunc(-1) << f_desc.bit_size)) << f_desc.bit_offset)

    # Inspired by https://stackoverflow.com/a/26284251
    @classmethod
    def create_c_defines(cls) -> Iterator[str]:
        for field in cls._fields_:
            name = field[0]
            f_desc: CField = getattr(cls, name)
            if not f_desc.is_bitfield:
                continue
            if name.startswith('_'):
                p = '_'
                name = name[1:]
            else:
                p = ''
            d_name = f"{cls._name_prefix}_{name}"
            d_bits_name = d_name + "_BITS"
            d_shift_name = d_name + "_SHIFT"
            d_mask_name = d_name + "_MASK"
            d_test_name = "test_" + d_name.lower()
            d_get_name = "get_" + d_name.lower()
            yield f"#define {p}{d_bits_name} {f_desc.bit_size}"
            yield f"#define {p}{d_shift_name} {f_desc.bit_offset}"
            yield f"#define {p}{d_mask_name} 0b{cls.get_field_mask(f_desc):0{sizeof(cls._ctype)*8}b}"
            yield f"#define {p}{d_test_name}(i) ((i) & {d_mask_name})"
            yield f"#define {p}{d_get_name}(i) ({d_test_name}(i) >> {d_shift_name})"
            yield ""
        extended_bit_test_name = f"_test_{cls._name_prefix.lower()}_is_extended" if cls._fields_[0][0] == "_is_extended" else None
        yield from create_c_typedef_and_load_function(cls._name_prefix.lower(),
                                                      f"uint{sizeof(cls._ctype)*4}_t",
                                                      cls._full_size,
                                                      extended_bit_test_name)

    def __repr__(self) -> str:
        fields = [f"{f[0]}={getattr(self, f[0])}" for f in self._fields_]
        return f'{self.__class__.__name__}({', '.join(fields)})'

    def serialize(self) -> bytes:
        bys = bytes(self)
        if self._fields_[0][0] == "_is_extended" and bys[self._full_size-1] == 0:
            setattr(self, "_is_extended", 0)
            return bys[:self._full_size-1]
        else:
            setattr(self, "_is_extended", 1)
            return bytes(self)[:self._full_size]

    def build_index(self, index: int) -> int:
        return index + len(self.serialize())

def create_cbitfield_class(class_name: str,
                           ctype: type[c_uint16 | c_uint32],
                           prefix: str,
                           fields: list[tuple[str, int]],
                           ) -> type[CBitfield]:
    cls = type(class_name, (CBitfield,), {
        "_name_prefix": prefix,
        "_ctype": ctype,
        "_fields_": [(name, ctype, bits) for name, bits in fields],
    })
    last_field: CField = getattr(cls, fields[-1][0])
    required_bits = last_field.bit_size + last_field.bit_offset
    if last_field.byte_offset > 0:
        raise ValueError(f"{class_name} fields require {required_bits} bits, which doesn't fit in a {ctype.__name__}")
    cls._full_size = -(required_bits // -8) # calculate ceiling using upside-down floor
    return cls

# MatchPayload = create_cbitfield_class(
#     class_name='MatchPayload',
#     ctype=c_uint32,
#     prefix="MATCH_PAYLOAD",
#     fields = [
#         ("backspace_count", 4),
#         ("deferred_count", 4),
#         ("output_length", 8),
#         ("output_func", 2),
#         ("output_index", 14),
#     ])

# TrienodeHeader = create_cbitfield_class(
#     class_name='TrienodeHeader',
#     ctype=c_uint16,
#     prefix="TRIE_HEADER",
#     fields = [
#         ("_is_extended", 1),
#         ("has_branch", 1),
#         ("has_anchor_match", 1),
#         ("sub_match_count", 13),
#     ])

# FitsInByte = create_cbitfield_class(
#     class_name='TrienodeHeader',
#     ctype=c_uint16,
#     prefix="TRIE_HEADER",
#     fields = [
#         ("_is_extended", 1),
#         ("has_branch", 1),
#         ("has_anchor_match", 1),
#     ])

# trienode_header = TrienodeHeader(0b1, 0b1, 0b1, 0b1_0000_0000_0001)
# trienode_header_small = TrienodeHeader(0b1, 0b1, 0b1, 0b0_0000_0000_0001)
# match_payload = MatchPayload(0b1001, 0b1001, 0b10000001, 0b11, 0b10_0000_0000_0001)

# raw_bytes = bytes(match_payload)

# def print_bits(bs: bytes):
#     print(" ".join(f"{byte:08b}" for byte in bs))

# def third(f): f[2]

