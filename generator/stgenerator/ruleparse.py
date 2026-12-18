from abc import ABC
from dataclasses import dataclass, field
import json
from pathlib import Path
from types import MappingProxyType
from typing import Self

import hjson
from .constants import (
    TRIECODE,
    OUTPUTFUNC_MAX,
    RULECODE_DEFAULT_ALIASES,
    SEQUENCE_METACHARACTER_NAMES,
    SEQUENCE_TOKEN_NAMES,
    TRANSFORM_OUTPUT_FUNCTIONS,
    TRANSFORM_SEQUENCE_REFERENCE_NAMES,
    OutputCode, OutputFunc, TrieCode
)

@dataclass(frozen=True)
class RuleFile:
    symbol_map: dict[str, str]
    rules_format_strings: dict[str, str]
    rules: str
    first_rule_line_number: int

    @classmethod
    def from_file(cls, file_path: Path):
        with open(file_path, mode="rt", encoding="utf-8") as rf:
            lines = rf.readlines()
        first_rule_line_number = 0
        for i, line in enumerate(lines, start=1):
            if line.strip().startswith('rules:'):
                first_rule_line_number = i + 1
                break
        with open(file_path, mode="rt", encoding="utf-8") as rf:
            rule_file_dict = hjson.load(rf)
        return cls(**rule_file_dict, first_rule_line_number=first_rule_line_number)

class RuleCode(ABC):
    name: str

    def __init__(self, name: str):
        self.name = name

    def trie_code(self) -> TrieCode | None:
        return None

    def output_code(self) -> OutputCode | None:
        return None

    def output_func_code(self) -> OutputFunc | None:
        return None

    def validated_trie_code(self, raw_line: str = "UNKNOWN") -> TrieCode:
        triecode = self.trie_code()
        if triecode is None:
            raise ValueError(f"RuleCode '{self.name}' in Rule '{raw_line}' does not have a valid triecode.")
        return triecode

    def validated_output_code(self, raw_line: str = "UNKNOWN") -> OutputCode:
        outputcode = self.output_code()
        if outputcode is None:
            raise ValueError(f"RuleCode '{self.name}' in Rule '{raw_line}' does not have a valid outputcode.")
        return outputcode

    def validated_output_func_code(self, raw_line: str = "UNKNOWN") -> OutputFunc:
        outputfunc = self.output_func_code()
        if outputfunc is None:
            raise ValueError(f"RuleCode '{self.name}' in Rule '{raw_line}' does not have a valid outputfunc.")
        return outputfunc

class RealCharRuleCode(RuleCode):
    _code: int

    def __init__(self, name: str, code: int):
        if code < 0 or code > 127:
            raise ValueError(f"Invalid ASCII code: {code}")
        super().__init__(name)
        self._code = code

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}('{chr(self._code)}')"

    @classmethod
    def from_ascii(cls, code: int):
        return cls(chr(code), code)

    def trie_code(self) -> TrieCode:
        return TrieCode(self._code)

    def output_code(self) -> OutputCode:
        return OutputCode(self._code)

class SequenceRuleCode(RuleCode):
    _sequence_code: int

    def __init__(self, name: str, sequence_code: int):
        if sequence_code < 0 or sequence_code > 255:
            raise ValueError(f"Code must be between 0 and 255: {sequence_code}")
        super().__init__(name)
        self._sequence_code = sequence_code

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._sequence_code})'

    def trie_code(self) -> TrieCode:
        return TrieCode(self._sequence_code)

class TransformRuleCode(RuleCode):
    _transform_code: int

    def __init__(self, name: str, transform_code: int):
        if transform_code < 0 or transform_code > 255:
            raise ValueError(f"Code must be between 0 and 255: {transform_code}")
        super().__init__(name)
        self._transform_code = transform_code

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._transform_code})'

    def output_code(self) -> OutputCode:
        return OutputCode(self._transform_code)

class OutputFuncRuleCode(RuleCode):
    _output_func_code: int

    def __init__(self, name: str, output_func_code: int):
        if output_func_code < 0 or output_func_code > OUTPUTFUNC_MAX:
            raise ValueError(f"Code must be between 0 and {OUTPUTFUNC_MAX}: {output_func_code}")
        super().__init__(name)
        self._output_func_code = output_func_code

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._output_func_code}))'

    def output_func_code(self) -> OutputFunc:
        return OutputFunc(self._output_func_code)

canonical_rule_code_map: MappingProxyType[str, RuleCode] = MappingProxyType({
            'SPACE': RealCharRuleCode('SPACE', code=ord(' ')),
            **{chr(c): RealCharRuleCode.from_ascii(c) for c in range(33, 126)},
            **{name: SequenceRuleCode(name, sequence_code=TRIECODE.SEQUENCE_TOKEN_START + i)
               for i, name in enumerate(SEQUENCE_TOKEN_NAMES)
               },
            **{name: SequenceRuleCode(name, sequence_code=TRIECODE.SEQUENCE_METACHARACTER_START + i)
               for i, name in enumerate(SEQUENCE_METACHARACTER_NAMES)
               },
            **{name: TransformRuleCode(name, transform_code=TRIECODE.TRANSFORM_SEQ_REFERENCE_START + i)
               for i, name in enumerate(TRANSFORM_SEQUENCE_REFERENCE_NAMES)
               },
            **{name: OutputFuncRuleCode(name, output_func_code=code)
               for name, code in TRANSFORM_OUTPUT_FUNCTIONS.items()
               }
        })

class RuleCodeMap:
    _rule_code_map: MappingProxyType[str, RuleCode] = canonical_rule_code_map
    _alias_map: dict[str, str]

    def __init__(self, aliases: dict[str, str] = {}):
        self._alias_map = RULECODE_DEFAULT_ALIASES | aliases

    def __getitem__(self, key: str) -> RuleCode:
        canonical_key = self._alias_map.get(key, key)
        if canonical_key in self._rule_code_map:
            return self._rule_code_map[canonical_key]
        raise KeyError(f"RuleCode '{key}' not found in RuleCodeMap.")

@dataclass(frozen=True)
class ParsedRule:
    sequence: list[RuleCode]
    transform: list[RuleCode]
    outputfunc: OutputFunc | None
    raw_line: str = field(compare=False)
    source: str = field(compare=False)

@dataclass
class SequenceTransformConfig:
    sequence_token_symbols: list[str]
    sequence_token_ascii_characters: list[str]
    space_symbol: str
    wordbreak_symbol: str
    digit_symbol: str
    alpha_symbol: str
    upper_alpha_symbol: str
    punct_symbol: str
    nonterminating_punct_symbol: str
    terminating_punct_symbol: str
    any_symbol: str
    output_func_one_shot_shift_symbol: str
    transform_sequence_reference_symbols: list[str]
    comment_str: str
    separator_str: str
    implicit_transform_leading_wordbreak: bool
    rules_file_list: list[str]

    @classmethod
    def build(cls, default_config_file: Path, user_config_files: list[Path]) -> Self:
        with open(default_config_file, 'rt', encoding="utf-8") as cf:
            config_data = json.load(cf)
        for user_config_file in user_config_files:
            if user_config_file.is_file():
                with open(user_config_file, 'rt', encoding="utf-8") as ucf:
                    user_config = json.load(ucf)
                config_data.update(user_config)
        return cls(**config_data)

###############################################################################
def create_rules_file(file_path: Path, config: SequenceTransformConfig) -> None:
    with open(file_path, mode="a", encoding="utf-8") as rf:
        rf.writelines([
            f'# Sequence Transform Rule File: {file_path.name}\n',
            'symbol_map: {\n',
            f'# Sequence Tokens:\n',
            *[f'  {st} : ST_{i}\n' for i, st in enumerate(config.sequence_token_symbols)],
            f'\n# Transform Sequence Reference Symbols\n',
            *[f'  {tsr} : TSR_{i}\n' for i, tsr in enumerate(config.transform_sequence_reference_symbols)],
            f'\n# Symbol representing the Space character\n',
            f'  {config.space_symbol} : SPACE\n',
            f'\n# MetaCharacter Symbols\n',
            f'  {config.wordbreak_symbol} : SM_WORDBREAK\n',
            f'  {config.digit_symbol} : SM_DIGIT\n',
            f'  {config.alpha_symbol} : SM_ALPHA\n',
            f'  {config.upper_alpha_symbol} : SM_UPPER_ALPHA\n',
            f'  {config.terminating_punct_symbol} : SM_TERMINATING_PUNCT\n',
            f'  {config.nonterminating_punct_symbol} : SM_NONTERMINATING_PUNCT\n',
            f'  {config.punct_symbol} : SM_PUNCT\n',
            f'  {config.any_symbol} : SM_ANY\n',
            f'\n# Symbol representing the Output Function One-Shot Shift\n',
            f'  {config.output_func_one_shot_shift_symbol} : TOF_ONESHOT_CAPITALIZE\n',
            '}\n\n',
            'rules_format_strings: {\n',
            f'# String that separates the Sequence from the Transform\n',
            f'  separator_str: {config.separator_str}\n',
            f'# The comment_str begins comment lines in the rules\n',
            f'  comment_str: "{config.comment_str}"\n',
            '}\n',
            "rules: '''\n",
            "// This is a rules comment\n",
            "// The rule below makes ST_MAG2 act as a repeat key\n",
            "//∀👍 ⇒ ∀⑴\n",
            "'''\n"
        ])

###############################################################################
def add_rules_from_file(file_path: Path, config: SequenceTransformConfig, raw_rules: list[ParsedRule]) -> None:
    rule_file = RuleFile.from_file(file_path)
    rule_lines = rule_file.rules.splitlines()
    rule_code_map = RuleCodeMap(aliases=rule_file.symbol_map)
    separator_str = rule_file.rules_format_strings.get('separator_str', config.separator_str)
    comment_str = rule_file.rules_format_strings.get('comment_str', config.comment_str)

    for line_number, line in enumerate(rule_lines, start=rule_file.first_rule_line_number):
        stripped_line = line.strip()
        if not stripped_line or stripped_line.startswith(comment_str):
            continue

        # Split the line on whitespace and filter out separator strings, then strip whitespace from each token
        tokens = [token.strip() for token in stripped_line.split() if not token.startswith(separator_str)]

        sequence_str, transform_str = tokens[0], tokens[1]
        sequence = [rule_code_map[sym] for sym in sequence_str]
        transform = [rule_code_map[sym] for sym in transform_str if rule_code_map[sym].output_func_code() is None]

        parsed_rule = ParsedRule(
            sequence=sequence,
            transform=transform,
            outputfunc=rule_code_map[transform_str[-1]].output_func_code(),
            raw_line=stripped_line,
            source=f'{file_path}:{line_number}'
        )
        raw_rules.append(parsed_rule)

###############################################################################
def parse_or_create_rules_files(
    config: SequenceTransformConfig,
    file_paths: list[Path]
) -> list[ParsedRule]:
    raw_rules: list[ParsedRule] = []
    for file_name in file_paths:
        if not file_name.is_file():
            create_rules_file(file_name, config)
            continue

        # Rules file exists, so read it, validate it, and parse rules into a list of Rule objects
        add_rules_from_file(file_name, config, raw_rules)

    return raw_rules
