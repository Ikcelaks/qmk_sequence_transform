from abc import ABC, abstractmethod
from ctypes import c_uint16, c_uint32
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Iterator, Protocol, Self, override

from .constants import OUTPUT_INDEX_BIT_COUNT, TRIE_INDEX_BIT_COUNT, UINT16_MAX, TrieCode
from .bitfield import CBitfield, create_cbitfield_class
from .ccodegen import create_c_typedef_load_read_and_skip_functions

class Uint16Index:
    _index: int | None = None
    _size: int = 2

    def validate(self) -> None:
        if self._index is not None and ( self._index < 0 or self._index > UINT16_MAX):
            raise ValueError(f"Index '{self._index}' exceeds maximum uint16_t value ({UINT16_MAX}).")

    def set_index(self, index: int):
        self._index = index
        self.validate()

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._index})'

class TrieIndex(Uint16Index):
    @classmethod
    def create_c_defines(cls) -> Iterator[str]:
        yield from create_c_typedef_load_read_and_skip_functions("trie_index", "uint16_t", 2, None)

    def validate(self) -> None:
        if self._index and self._index >= (1 << TRIE_INDEX_BIT_COUNT):
            raise ValueError(f"TrieIndex '{self._index}' exceeds maximum value ({(1 << TRIE_INDEX_BIT_COUNT)-1}).")

    def build_index(self, index) -> int:
        return index + self._size

    def serialize(self) -> bytes:
        if self._index is None:
            raise ValueError(f"Can't serialize empty {self.__class__}")
        return self._index.to_bytes(self._size, 'little')

class OutputIndex(Uint16Index):
    def validate(self) -> None:
        if self._index and self._index >= (1 << OUTPUT_INDEX_BIT_COUNT):
            raise ValueError(f"OutputIndex '{self._index}' exceeds maximum value ({(1 << OUTPUT_INDEX_BIT_COUNT)-1}).")

    def get_index(self) -> int:
        if self._index is None:
            raise ValueError(f"Can't serialize empty {self.__class__}")
        return self._index

class TrieNode(Protocol):
    def build_index(self, index: int) -> int:
        ...

    def serialize(self) -> bytes:
        ...

def build_indexes(nodes: list[TrieNode], index: int) -> int:
    for n in nodes:
        index = n.build_index(index)
    return index

def serialize_trienodes(nodes: list[TrieNode]) -> bytes:
    return b''.join([n.serialize() for n in nodes])

if TYPE_CHECKING:
    class TrienodeHeader(CBitfield):
        ...
else:
    TrienodeHeader = create_cbitfield_class(
        class_name='TrienodeHeader',
        ctype=c_uint16,
        prefix="TRIENODE_HEADER",
        fields = [
            ("_is_extended", 1),
            ("has_branch", 1),
            ("has_anchor_match", 1),
            ("sub_match_count", 13),
        ])

if TYPE_CHECKING:
    class MatchPayload(CBitfield):
        ...
else:
    MatchPayload = create_cbitfield_class(
        class_name='MatchPayload',
        ctype=c_uint32,
        prefix="MATCH_PAYLOAD",
        fields = [
            ("backspace_count", 4),
            ("deferred_count", 4),
            ("output_length", 8),
            ("output_func", 2),
            ("output_index", 14),
        ])

default_match_payload = MatchPayload(backspace_count=0, deferred_count=0, output_length=1, output_func=0, output_index=-1)

class ContainerTrieNode(ABC):
    @abstractmethod
    def list_subnodes(self) -> list[TrieNode]:
        ...

    def set_index(self, index: int) -> None:
        pass

    def build_index(self, index: int) -> int:
        self.set_index(index)
        return build_indexes(self.list_subnodes(), index)

    def serialize(self) -> bytes:
        return serialize_trienodes(self.list_subnodes())

class MatchPayloadIndexed(ContainerTrieNode):
    match_payload: MatchPayload
    _match_index: TrieIndex

    def __init__(self, match_index: TrieIndex, match_payload: MatchPayload) -> None:
        self._match_index = match_index
        self.match_payload = match_payload

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._match_index.__repr__()}, {self.match_payload.__repr__()})'

    @override
    def set_index(self, index: int) -> None:
        self._match_index.set_index(index)

    @override
    def list_subnodes(self) -> list[TrieNode]:
        return [self.match_payload]

class SubMatchPayloadIndexed(ContainerTrieNode):
    sup_match_index: TrieIndex
    match_payload_indexed: MatchPayloadIndexed

    def __init__(self, sup_match_index: TrieIndex, match_index: TrieIndex, match_payload: MatchPayload) -> None:
        self.sup_match_index = sup_match_index
        self.match_payload_indexed = MatchPayloadIndexed(match_index, match_payload)

    @override
    def list_subnodes(self) -> list[TrieNode]:
        return [self.sup_match_index, self.match_payload_indexed]

@dataclass
class MatchNode(ContainerTrieNode):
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

    @override
    def list_subnodes(self) -> list[TrieNode]:
        header = TrienodeHeader(
            has_branch=not self.is_leaf,
            has_anchor_match=self.anchor_match_payload is not None,
            sub_match_count=len(self.sub_matches)
        )
        sub_nodes = [header, *self.sub_matches]
        if self.anchor_match_payload:
            sub_nodes.append(self.anchor_match_payload)
        return sub_nodes

    @override
    def set_index(self, index) -> None:
        self._node_index.set_index(index)

class EndNode:
    def build_index(self, index) -> int:
        return index + 1

    def serialize(self) -> bytes:
        return b'\0'

@dataclass(order=True)
class BranchCase:
    triecode: TrieCode
    jump_index: TrieIndex

    def build_index(self, index: int) -> int:
        return build_indexes([self.triecode, self.jump_index], index)

    def serialize(self) -> bytes:
        return bytes([self.triecode]) + self.jump_index.serialize()

@dataclass
class BranchNode(ContainerTrieNode):
    branches: list[BranchCase]
    _node_index: TrieIndex | None

    def __init__(self, branch_cases: list[BranchCase], node_index: TrieIndex | None = None):
        self.branches = branch_cases
        self._node_index = node_index

    @override
    def list_subnodes(self) -> list[TrieNode]:
        return [TrienodeHeader(has_branch=1), *sorted(self.branches), EndNode()]

    @override
    def set_index(self, index: int) -> None:
        if self._node_index:
            self._node_index.set_index(index)

@dataclass
class SinglePathNode(ContainerTrieNode):
    path: list[TrieCode]
    _node_index: TrieIndex | None

    def __init__(self, path: list[TrieCode], node_index: TrieIndex | None = None):
        self.path = path
        self._node_index = node_index

    @override
    def list_subnodes(self) -> list[TrieNode]:
        return [TrienodeHeader(), *self.path, EndNode()]

    @override
    def set_index(self, index: int) -> None:
        if self._node_index:
            self._node_index.set_index(index)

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
