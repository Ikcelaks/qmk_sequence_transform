# Copyright 2021 Google LLC
# Copyright 2024 Guillaume Stordeur <guillaume.stordeur@gmail.com>
# Copyright 2024 Matt Skalecki <ikcelaks@gmail.com>
# Copyright 2024 QKekos <q.kekos.q@gmail.com>
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Python program to generate header files required by Sequence Transform.

This program takes user provided config and rules files and produces c header
files containing the data and metadata needed by the community module to match
sequences of input and produce transformed output as defined by the user's rule
files.

This program is ran automatically when building either the QMK firmware or the
included tester program, so the user never needs to run this manually. If any of
the expected config or rules files are missing, the program creates them from
templates in the specified path.
"""

from argparse import ArgumentParser
from dataclasses import dataclass
from functools import reduce
import json
from pprint import pprint
from logging import config
from pathlib import Path
from typing import Self

from lib.constants import OutputCode, OutputFunc, TrieCode
from lib.ruleparse import ParsedRule, SequenceTransformConfig, parse_or_create_rules_files
from lib.triebuild import MatchPayload, OutputIndex, RuleMatchTrie, TrieIndex, TrieNode
from lib.gencheaders import RuleMetaData, write_st_gen_data_h, write_st_gen_rulemetadata_h, write_st_gen_test_data_h, write_st_gen_triecode_h, write_st_gen_trienode_h

@dataclass
class OutputAction:
    backspace_count: int
    defferred_output_count: int
    output_length: int
    output_func: OutputFunc | None
    output_index: OutputIndex

class OutputTable:
    _outputs_index_map: dict[bytes, OutputIndex] = {}

    def add_output(self, output: list[OutputCode]) -> OutputIndex:
        return self._outputs_index_map.setdefault(bytes(output), OutputIndex())

    def make(self) -> tuple[bytes, int]:
        unique_outputs = sorted(self._outputs_index_map.items(), key=lambda x: len(x[0]), reverse=True)
        max_output_length = len(unique_outputs[0][0]) if unique_outputs else 0
        output_bytes = bytearray()
        for output, output_index in unique_outputs:
            if len(output) == 0:
                output_index.set_index(-1)
                continue
            i = output_bytes.find(output)
            if i == -1:
                i = len(output_bytes)
                output_bytes.extend(output)
            output_index.set_index(i)
        return bytes(output_bytes), max_output_length

@dataclass
class CompiledRule:
    parsed_rule: ParsedRule
    sequence_match_path: list[TrieCode]
    sup_rule: CompiledRule | None
    output_action: OutputAction
    match_index: TrieIndex

    def update_deferred_output_count(self, new_count: int) -> None:
        if new_count > self.output_action.defferred_output_count:
            self.output_action.defferred_output_count = new_count
            if self.sup_rule:
                parent_min_deffer_count = new_count - self.output_action.output_length + self.output_action.backspace_count
                self.sup_rule.update_deferred_output_count(parent_min_deffer_count)

    @classmethod
    def build(cls, outputs: OutputTable, parsed_rule: ParsedRule, sup_rule: CompiledRule | None = None) -> Self:
        sequence_suffix = parsed_rule.sequence[len(sup_rule.parsed_rule.sequence):] if sup_rule else parsed_rule.sequence
        sequence_match_path = [rc.validated_trie_code(parsed_rule.raw_line) for rc in reversed(sequence_suffix)]
        existing_output = (sup_rule.parsed_rule.transform if sup_rule else []) + sequence_suffix[:-1]
        existing_output_length = len(existing_output)
        first_mismatch = next((j for j, (a, b) in enumerate(zip(parsed_rule.transform, existing_output)) if a != b),
                              min(len(parsed_rule.transform), existing_output_length))
        backspace_count = existing_output_length - first_mismatch
        output_codes = [rc.validated_output_code(parsed_rule.raw_line) for rc in parsed_rule.transform[first_mismatch:]]
        output_index = outputs.add_output(output_codes)
        output_func = parsed_rule.outputfunc
        transform_action = OutputAction(
            backspace_count=backspace_count,
            defferred_output_count=0,
            output_func=output_func,
            output_index=output_index,
            output_length=len(output_codes),
        )
        if sup_rule and backspace_count > 0:
            sup_rule.update_deferred_output_count(backspace_count)
        return cls(parsed_rule=parsed_rule,
                   sequence_match_path=sequence_match_path,
                   sup_rule=sup_rule,
                   output_action=transform_action,
                   match_index=TrieIndex())

@dataclass
class RuleFamilyTrie:
    compiled_rule: CompiledRule | None
    children: dict[TrieCode, 'RuleFamilyTrie']

    def lookup(self, sequence: list[TrieCode]) -> RuleFamilyTrie | None:
        if sequence:
            child = self.children.get(sequence[0], None)
            return child.lookup(sequence[1:]) if child else None
        return self

    def build_and_add_compiledrule(self,
                                   outputs: OutputTable,
                                   sequence_tail: list[TrieCode],
                                   parsed_rule: ParsedRule,
                                   sup_rule: CompiledRule | None = None
                                   ) -> CompiledRule:
        current_node = self
        if not sequence_tail:
            current_node.compiled_rule = CompiledRule.build(outputs, parsed_rule, sup_rule)
            return current_node.compiled_rule
        child_node = current_node.children.setdefault(sequence_tail[0], RuleFamilyTrie(compiled_rule=None, children={}))
        return child_node.build_and_add_compiledrule(outputs,
                                                     sequence_tail[1:],
                                                     parsed_rule,
                                                     sup_rule=current_node.compiled_rule or sup_rule)

###############################################################################
def compile_rules(parsed_rules: list[ParsedRule]) -> tuple[list[CompiledRule], OutputTable, RuleFamilyTrie]:
    def by_sequence_length(rule: ParsedRule) -> int:
        return len(rule.sequence)
    outputs = OutputTable()
    parsed_rules.sort(key=by_sequence_length)
    family_tree: RuleFamilyTrie = RuleFamilyTrie(compiled_rule=None, children={})
    return (
        [family_tree.build_and_add_compiledrule(outputs,
                                                [rc.validated_trie_code(parsed_rule.raw_line)
                                                 for rc in parsed_rule.sequence
                                                 ],
                                                 parsed_rule)
            for parsed_rule in parsed_rules
            ],
            outputs,
            family_tree
    )

###############################################################################
def build_trie_and_output_tables(
        compiled_rules: list[CompiledRule],
        outputs: OutputTable,
        ) -> tuple[bytes, int, bytes, int]:
    output_bytes, output_length_max = outputs.make()
    root = RuleMatchTrie()
    compiled_rules.sort(key=lambda r: len(r.sequence_match_path), reverse=True)
    for rule in compiled_rules:
        match_payload = MatchPayload(
            backspace_count=rule.output_action.backspace_count,
            defferred_output_count=rule.output_action.defferred_output_count,
            output_length=rule.output_action.output_length,
            output_func=rule.output_action.output_func or 0,
            output_index=rule.output_action.output_index.get_index()
            )
        root.add_match(sequence_match_path=rule.sequence_match_path,
                       match_payload=match_payload,
                       match_index=rule.match_index,
                       sup_match_index=rule.sup_rule.match_index if rule.sup_rule else None)

    trie_table: list[TrieNode] = []
    final_index = root.build_table(0, trie_table)

    serialized_trie = [ e.serialize() for e in trie_table]
    trie_bytes = b''.join(serialized_trie)
    return trie_bytes, final_index, output_bytes, output_length_max

###############################################################################
# class CustomJSONEncoder(json.JSONEncoder):
#     def default(self, o):
#         if isinstance(o, RuleCode):
#             data = o.__dict__.copy()
#             data['_type_'] = o.__class__.__name__
#             return data
#         if isinstance(o, CompiledRule):
#             data = o.__dict__.copy()
#             data['parsed_rule'] = self.default(o.parsed_rule)
#             data['sequence_match_path'] = [int(tc) for tc in o.sequence_match_path]
#             data['sup_rule'] = o.sup_rule.parsed_rule.raw_line if o.sup_rule else None
#             data['transform_action'] = self.default(o.output_action)
#             return data
#         if isinstance(o, ParsedRule):
#             data = o.__dict__.copy()
#             data['sequence'] = [self.default(rc) for rc in o.sequence]
#             data['transform'] = [self.default(rc) for rc in o.transform]
#             return data
#         if isinstance(o, OutputAction):
#             data = o.__dict__.copy()
#             data['output'] = [int(oc) for oc in o.output]
#             return data
#         if isinstance(o, SinglePathNode):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, BranchNode):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, BranchCase):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, MatchNode):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, SubMatchPayloadIndexed):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, MatchPayloadIndexed):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, MatchPayload):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, TrieIndex):
#             data = o.__dict__.copy()
#             return data
#         if isinstance(o, OutputIndex):
#             data = o.__dict__.copy()
#             return data
#         return super().default(o)

###############################################################################
if __name__ == '__main__':
    THIS_FOLDER = Path(__file__).parent

    parser = ArgumentParser()

    parser.add_argument(
        "-c", "--config-path", type=Path,
        help="folder containing config and rules files", required=True
    )
    parser.add_argument("-o", "--output-path", type=Path,
                        default= THIS_FOLDER / "..")

    cli_args = parser.parse_args()

    default_config_file = THIS_FOLDER / "sequence_transform_config_default.json"
    user_config_path = cli_args.config_path # type: Path
    user_config_file = user_config_path / "config.json"
    Path.mkdir(user_config_path, exist_ok=True)

    if not user_config_file.is_file():
        with open(file=user_config_file, mode="a") as cf:
            json.dump({ "rules_file_list": ["default_rules.hjson"] }, cf, ensure_ascii=False, indent=4)

    config = SequenceTransformConfig.build(default_config_file, user_config_files=[user_config_file])

    rules_file_path_list = [user_config_path / rules_file for rules_file in config.rules_file_list]
    parsed_rules = parse_or_create_rules_files(config, rules_file_path_list)
    compiled_rules, outputs, family_tree = compile_rules(parsed_rules)

    trie_bytes, final_index, output_bytes, output_length_max = build_trie_and_output_tables(compiled_rules, outputs)

    rule_meta_data = RuleMetaData(
        sequence_length_max=max(map(lambda r: len(r.sequence), parsed_rules)),
        transform_length_max=max(map(lambda r: len(r.transform), parsed_rules)),
        output_length_max=output_length_max,
        backspace_count_max=max(map(lambda r: r.output_action.backspace_count, compiled_rules)),
        defferred_output_count_max=max(map(lambda r: r.output_action.defferred_output_count, compiled_rules)),
    )

    # pprint(parsed_rules)
    # pprint(compiled_rules)
    # print(CustomJSONEncoder(indent=4, ensure_ascii=False).encode(compiled_rules))
    # print(output_bytes)

    output_path = cli_args.output_path # type: Path

    with open(file=output_path / "st_gen_data.h", mode="w", encoding="utf-8") as f:
        write_st_gen_data_h(trie_bytes, output_bytes, stream=f)
    with open(file=output_path / "st_gen_rulemetadata.h", mode="w", encoding="utf-8") as f:
        write_st_gen_rulemetadata_h(rule_meta_data, stream=f)
    with open(file=output_path / "st_gen_trienode.h", mode="w", encoding="utf-8") as f:
        write_st_gen_trienode_h(stream=f)
    with open(file=output_path / "st_gen_triecode.h", mode="w", encoding="utf-8") as f:
        write_st_gen_triecode_h(config, stream=f)
    with open(file=output_path / "st_gen_test_data.h", mode="w", encoding="utf-8") as f:
        write_st_gen_test_data_h(config, parsed_rules=parsed_rules, stream=f)

    # print(f'{user_config_file} {" ".join([str(rf) for rf in config.rules_file_list])}')
