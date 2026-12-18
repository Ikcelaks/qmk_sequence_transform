from typing import Literal, NewType, Protocol
from dataclasses import dataclass, asdict

def constant(cls):
    return dataclass(frozen=True, init=False)(cls)()

class TrieCode(int):
    def build_index(self, index: int) -> int:
        return index + 1
    def serialize(self) -> bytes:
        return self.to_bytes(1)

OutputCode = NewType('OutputCode', int)
OutputFunc = NewType('OutputFunc', int)

UINT16_MAX = 65535
TRIE_INDEX_BIT_COUNT = 16
TRIE_INDEX_MAX = (1 << TRIE_INDEX_BIT_COUNT)
OUTPUT_INDEX_BIT_COUNT = 14
OUTPUT_INDEX_MAX = (1 << OUTPUT_INDEX_BIT_COUNT)

# @constant
# class TRIENODE:
    # HEADER_HAS_BRANCHING_BIT: int =         0b_1000_0000
    # HEADER_HAS_ANCHOR_MATCH_BIT: int =      0b_0100_0000
    # HEADER_IS_EXTENDED_BIT: int =           0b_0010_0000
    # HEADER_SUB_MATCH_COUNT_LOW_MASK: int =  0b_0001_1111
    # HEADER_HAS_MATCH_MASK: int =            0b_0111_1111
    # HEADER_SUB_MATCH_COUNT_HIGH_LSHIFT: int = 6
    # MATCH_PAYLOAD_SIZE: int = 4
    # TRIE_INDEX_SIZE: int = 2
    # SUB_MATCH_SIZE: int = MATCH_PAYLOAD_SIZE + TRIE_INDEX_SIZE
    # TRIECODE_SIZE: int = 1
    # BRANCH_SIZE: int = TRIECODE_SIZE + TRIE_INDEX_SIZE

@constant
class TRIECODE:
    SEQUENCE_TOKEN_START: TrieCode = TrieCode(0x80)
    SEQUENCE_METACHARACTER_START: TrieCode = TrieCode(0xA0)
    TRANSFORM_SEQ_REFERENCE_START: OutputCode = OutputCode(0x80)
    SEQUENCE_TOKEN_COUNT: int = 5
    SEQUENCE_METACHARACTER_COUNT: int = 8
    TRANSFORM_SEQUENCE_REFERENCE_COUNT: int = 8

SEQUENCE_TOKEN_NAMES = [f'ST_{i}' for i in range(TRIECODE.SEQUENCE_TOKEN_COUNT)]
SEQUENCE_METACHARACTER_NAMES = [
    'SM_UPPER_ALPHA',
    'SM_ALPHA',
    'SM_DIGIT',
    'SM_TERMINATING_PUNCT',
    'SM_NONTERMINATING_PUNCT',
    'SM_PUNCT',
    'SM_WORDBREAK',
    'SM_ANY'
    ]
TRANSFORM_SEQUENCE_REFERENCE_NAMES = [f'TSR_{i}' for i in range(TRIECODE.TRANSFORM_SEQUENCE_REFERENCE_COUNT)]
TRANSFORM_OUTPUT_FUNCTIONS = {
    f'TOF_ONESHOT_CAPITALIZE': OutputFunc(1),
}

RULECODE_DEFAULT_ALIASES = {
    ' ': 'SPACE',
    **{f'ST_MAG{i+1}': f'ST_{i}' for i in range(TRIECODE.SEQUENCE_TOKEN_COUNT)},
    'ST_INDEX1': 'ST_0',
    'ST_THUMB1': 'ST_1',
    'TSR_CURRENT': 'TSR_0',
    **{f'TSR_PREVIOUS_{i}': f'TSR_{i}' for i in range(1, TRIECODE.TRANSFORM_SEQUENCE_REFERENCE_COUNT)}
}

SEQUENCE_METACHARACTER_EXAMPLES = {
    'SM_UPPER_ALPHA': 'A',
    'SM_ALPHA': 'a',
    'SM_DIGIT': '1',
    'SM_TERMINATING_PUNCT': '.',
    'SM_NONTERMINATING_PUNCT': ',',
    'SM_PUNCT': '?',
    'SM_WORDBREAK': ' ',
    'SM_ANY': '*'
}

# TRIECODE_SEQUENCE_TOKEN_START = TrieCode(0x80)
# TRIECODE_SEQUENCE_METACHARACTER_START = TrieCode(0xA0)
# TRIECODE_TRANSFORM_SEQ_REFERENCE_START = OutputCode(0x80)

OUTPUTFUNC_MAX = 1
