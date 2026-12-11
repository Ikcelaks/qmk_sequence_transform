from dataclasses import dataclass, field
from typing import Protocol, Self

from constants import OUTPUT_INDEX_BIT_COUNT, TRIE_INDEX_BIT_COUNT, TRIENODE, UINT16_MAX, TrieCode

class Uint16Index:
    _index: int | None = None

    def validate(self) -> None:
        if self._index is not None and ( self._index < 0 or self._index > UINT16_MAX):
            raise ValueError(f"Index '{self._index}' exceeds maximum uint16_t value ({UINT16_MAX}).")

    def set_index(self, index: int):
        self._index = index
        self.validate()

    def serialize(self) -> tuple[int,int]:
        if self._index is None:
            raise ValueError(f"Can't serialize empty {self.__class__}")
        return divmod(self._index, 0x100)

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._index})'

class TrieIndex(Uint16Index):
    def validate(self) -> None:
        if self._index and self._index >= (1 << TRIE_INDEX_BIT_COUNT):
            raise ValueError(f"TrieIndex '{self._index}' exceeds maximum value ({(1 << TRIE_INDEX_BIT_COUNT)-1}).")

class OutputIndex(Uint16Index):
    def validate(self) -> None:
        if self._index and self._index >= (1 << OUTPUT_INDEX_BIT_COUNT):
            raise ValueError(f"OutputIndex '{self._index}' exceeds maximum value ({(1 << OUTPUT_INDEX_BIT_COUNT)-1}).")

@dataclass
class MatchPayload:
    backspace_count: int
    defferred_output_count: int
    output_length: int
    output_func: int
    output_index: OutputIndex

    def serialize(self) -> bytes:
        assert 0 <= self.backspace_count < 16
        assert 0 <= self.defferred_output_count < 16
        assert 0 <= self.output_length < 256
        assert 0 <= self.output_func < 4
        output_index_byte_1, output_index_byte_2 = self.output_index.serialize()
        return bytes([
            self.backspace_count << 4 | self.defferred_output_count,
            self.output_length,
            output_index_byte_1 | self.output_func << 6,
            output_index_byte_2
        ])

class MatchPayloadIndexed:
    match_payload: MatchPayload
    _match_index: TrieIndex

    def __init__(self, match_index: TrieIndex, match_payload: MatchPayload) -> None:
        self._match_index = match_index
        self.match_payload = match_payload

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._match_index.__repr__()}, {self.match_payload.__repr__()})'

    def build_index(self, index: int) -> int:
        self._match_index.set_index(index)
        return index + TRIENODE.MATCH_PAYLOAD_SIZE

    def serialize(self) -> bytes:
        return self.match_payload.serialize()

class SubMatchPayloadIndexed:
    sup_match_index: TrieIndex
    match_payload_indexed: MatchPayloadIndexed

    def __init__(self, sup_match_index: TrieIndex, match_index: TrieIndex, match_payload: MatchPayload) -> None:
        self.sup_match_index = sup_match_index
        self.match_payload_indexed = MatchPayloadIndexed(match_index, match_payload)

    def build_index(self, index: int) -> int:
        return self.match_payload_indexed.build_index(index + TRIENODE.TRIE_INDEX_SIZE)

    def serialize(self) -> bytes:
        return bytes(self.sup_match_index.serialize()) + self.match_payload_indexed.serialize()

@dataclass
class MatchNode:
    sub_matches: list[SubMatchPayloadIndexed]
    anchor_match_payload: MatchPayloadIndexed | None
    is_leaf: bool
    _node_index: TrieIndex

    @classmethod
    def from_match_payload(cls,
                           node_index: TrieIndex,
                           is_leaf: bool,
                           match_payload : MatchPayload,
                           match_index: TrieIndex,
                           sup_match_index: TrieIndex | None = None
                           ) -> Self:
        if sup_match_index:
            return cls(sub_matches=[SubMatchPayloadIndexed(sup_match_index, match_index, match_payload)],
                       anchor_match_payload=None,
                       is_leaf=is_leaf,
                       _node_index=node_index)
        else:
            return cls(sub_matches=[],
                       anchor_match_payload=MatchPayloadIndexed(match_index, match_payload),
                       is_leaf=is_leaf, _node_index=node_index)

    def add_match_payload(self, match_payload : MatchPayload,
                          match_index: TrieIndex,
                          sup_match_index: TrieIndex | None = None
                          ) -> None:
        if sup_match_index:
            self.sub_matches.append(SubMatchPayloadIndexed(sup_match_index, match_index, match_payload))
        else:
            assert not self.anchor_match_payload
            self.anchor_match_payload = MatchPayloadIndexed(match_index, match_payload)

    def build_index(self, index: int) -> int:
        self._node_index.set_index(index)
        sub_matches_count = len(self.sub_matches)
        header_size = 2 if sub_matches_count > TRIENODE.HEADER_SUB_MATCH_COUNT_LOW_MASK else 1
        next_index = index + header_size

        for sm in self.sub_matches:
            next_index = sm.build_index(next_index)

        if self.anchor_match_payload:
            next_index = self.anchor_match_payload.build_index(next_index)

        return next_index

    def serialize(self) -> bytes:
        sub_match_count_high_byte, sub_match_count_low_byte = divmod(len(self.sub_matches), TRIENODE.HEADER_SUB_MATCH_COUNT_LOW_MASK+1)
        if sub_match_count_high_byte > 255:
            raise ValueError(f"Sub_match count '{len(self.sub_matches)}' exceeds ({2**(TRIENODE.HEADER_SUB_MATCH_COUNT_LOW_MASK+1)*256-1}).")

        serialized_matches = [ sm.serialize() for sm in self.sub_matches ]

        header_init = sub_match_count_low_byte
        if not self.is_leaf:
            header_init |= TRIENODE.HEADER_HAS_BRANCHING_BIT
        if self.anchor_match_payload:
            header_init |= TRIENODE.HEADER_HAS_ANCHOR_MATCH_BIT
            serialized_anchor_match_payload = self.anchor_match_payload.serialize()
            serialized_matches.append(serialized_anchor_match_payload)

        header = [ header_init | TRIENODE.HEADER_IS_EXTENDED_BIT,
                   sub_match_count_high_byte ] if sub_match_count_high_byte > 0 else [ header_init ]

        return b''.join([
            bytes(header),
            *serialized_matches
        ])

@dataclass
class BranchCase:
    triecode: TrieCode
    jump_index: TrieIndex

    def serialize(self) -> bytes:
        return bytes([self.triecode]) + bytes(self.jump_index.serialize())

@dataclass
class BranchNode:
    branches: list[BranchCase]
    _node_index: TrieIndex | None

    def __init__(self, branch_cases: list[BranchCase], node_index: TrieIndex | None = None):
        self.branches = branch_cases
        self._node_index = node_index

    def build_index(self, index: int) -> int:
        if self._node_index:
            self._node_index.set_index(index)
        header_size = 1
        end_null_size = 1
        return index + header_size + (TRIENODE.BRANCH_SIZE * len(self.branches)) + end_null_size

    def serialize(self) -> bytes:
        return b''.join([
            TRIENODE.HEADER_HAS_BRANCHING_BIT.to_bytes(),
            *[bc.serialize() for bc in self.branches ],
            b'\0'
        ])

@dataclass
class SinglePathNode:
    path: list[TrieCode]
    _node_index: TrieIndex | None

    def __init__(self, path: list[TrieCode], node_index: TrieIndex | None = None):
        self.path = path
        self._node_index = node_index

    def build_index(self, index: int) -> int:
        if self._node_index:
            self._node_index.set_index(index)
        header_size = 1
        return index + header_size + len(self.path) + 1

    def serialize(self) -> bytes:
        return bytes([
            0,
            *self.path,
            0
        ])

class TrieNode(Protocol):
    def build_index(self, index: int) -> int:
        ...

    def serialize(self) -> bytes:
        ...

@dataclass
class RuleMatchTrie:
    match_node: MatchNode | None = None
    branches: dict[TrieCode, RuleMatchTrie] = field(default_factory=dict)
    _node_index: TrieIndex = field(default_factory=TrieIndex)

    def add_match(self, sequence_match_path: list[TrieCode],
                  match_payload: MatchPayload,
                  match_index: TrieIndex,
                  sup_match_index: TrieIndex | None = None
                  ) -> None:
        if sequence_match_path:
            child_node = self.branches.setdefault(sequence_match_path[0], RuleMatchTrie())
            child_node.add_match(sequence_match_path[1:], match_payload, match_index, sup_match_index)
        else:
            if self.match_node:
                self.match_node.add_match_payload(match_payload, match_index, sup_match_index)
            else:
                self.match_node = MatchNode.from_match_payload(match_payload=match_payload,
                                                               is_leaf=not self.branches,
                                                               node_index=self._node_index,
                                                               match_index=match_index,
                                                               sup_match_index=sup_match_index)

    def build_table(self, index: int, trienode_table: list[TrieNode]) -> int:
        if self.match_node:
            index = self.match_node.build_index(index)
            trienode_table.append(self.match_node)
            branch_node_index = None    # branch node is continuation of match node and isn't addressed
        else:
            branch_node_index = self._node_index
        match len(self.branches):
            case 0:
                return index
            case 1:
                triecode, child_node = next(iter(self.branches.items()))
                path = [triecode]
                while len(child_node.branches) == 1 and not child_node.match_node:
                    triecode, child_node = next(iter(child_node.branches.items()))
                    path.append(triecode)
                single_path_node = SinglePathNode(path, branch_node_index)
                index = single_path_node.build_index(index)
                trienode_table.append(single_path_node)
                index = child_node.build_table(index, trienode_table)
                return index
            case _:
                branch_cases = [BranchCase(triecode, child_node._node_index) for triecode, child_node in self.branches.items()]
                branch_node = BranchNode(branch_cases, branch_node_index)
                index = branch_node.build_index(index)
                trienode_table.append(branch_node)
                for child_node in self.branches.values():
                    index = child_node.build_table(index, trienode_table)
                return index
