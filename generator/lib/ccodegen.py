from typing import Iterator

from .constants import constant

@constant
class C_CODE:
    TRIE_DATA_NAME: str = "trie_data"
    OUTPUT_DATA_NAME: str = "output_data"
    TRIENODE_HEADER_TYPE_NAME: str = "trienode_header_t"
    MATCH_PAYLOAD_TYPE_NAME: str = "match_payload_t"
    TRIE_DATA_VAR_NAME: str = "trie"
    TRIE_OFFSET_VAR_NAME: str = "offset"
    TRIE_OFFSET_TYPE_NAME: str = "trie_offset_t"

def c_define_int(private: bool, name: str, value: int) -> str:
    return f"#define {'_' if private else ''}{name} {value}"

def c_define_str(private: bool, name: str, value: str) -> str:
    return f'#define {'_' if private else ''}{name} "{value}"'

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

