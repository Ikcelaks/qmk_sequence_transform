from argparse import ArgumentParser
from dataclasses import dataclass, field
import json
from pprint import pprint
import hjson
from logging import config
from pathlib import Path
from typing import Self, NewType

TrieCode = NewType('TrieCode', int)
OutputCode = NewType('OutputCode', int)
OutputFunc = NewType('OutputFunc', int)

SEQUENCE_TOKEN_COUNT = 5
SEQUENCE_TOKEN_NAMES = [f'ST_{i}' for i in range(SEQUENCE_TOKEN_COUNT)]
SEQUENCE_METACHARACTER_NAMES = ['SM_UPPER_ALPHA', 'SM_ALPHA', 'SM_DIGIT', 'SM_TERMINATING_PUNCT', 'SM_NONTERMINATING_PUNCT', 'SM_PUNCT', 'SM_WORDBREAK', 'SM_ANY']
TRANSFORM_SEQUENCE_REFERENCE_COUNT = 8
TRANSFORM_SEQUENCE_REFERENCE_NAMES = [f'TSR_{i}' for i in range(TRANSFORM_SEQUENCE_REFERENCE_COUNT)]
TRANSFORM_OUTPUT_FUNCTIONS = {
    f'TOF_ONESHOT_CAPITALIZE': 1,
}

RULECODE_DEFAULT_ALIASES = {
    ' ': 'SPACE',
    **{f'ST_MAG{i+1}': f'ST_{i}' for i in range(SEQUENCE_TOKEN_COUNT)},
    'ST_INDEX1': 'ST_0',
    'ST_THUMB1': 'ST_1',
    'TSR_CURRENT': 'TSR_0',
    **{f'TSR_PREVIOUS_{i}': f'TSR_{i}' for i in range(1, TRANSFORM_SEQUENCE_REFERENCE_COUNT)}
}

TRIECODE_SEQUENCE_TOKEN_START = TrieCode(0x80)
TRIECODE_SEQUENCE_METACHARACTER_START = TrieCode(0xA0)
OUTPUTCODE_TRANSFORM_SEQ_REFERENCE_START = OutputCode(0x80)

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

@dataclass(frozen=True)
class RuleCode:
    name: str
    triecode: TrieCode | None = field(default=None, compare=False)
    outputcode: OutputCode | None = field(default=None, compare=False)
    outputfunc: OutputFunc | None = field(default=None, compare=False)

    @classmethod
    def from_ascii(cls, code: int):
        return cls(chr(code), triecode=TrieCode(code), outputcode=OutputCode(code))

    def validated_triecode(self, raw_line: str = "UNKNOWN") -> TrieCode:
        if self.triecode is None:
            raise ValueError(f"RuleCode '{self.name}' in Rule '{raw_line}' does not have a valid triecode.")
        return self.triecode
    def validated_outputcode(self, raw_line: str = "UNKNOWN") -> OutputCode:
        if self.outputcode is None:
            raise ValueError(f"RuleCode '{self.name}' in Rule '{raw_line}' does not have a valid outputcode.")
        return self.outputcode

class RuleCodeMap(dict[str, RuleCode]):
    rule_code_map: dict[str, RuleCode]

    def __init__(self, aliases: dict[str, str] = {}):
        super().__init__()
        self.rule_code_map = {
            'SPACE': RuleCode('SPACE', triecode=TrieCode(ord(' ')), outputcode=OutputCode(ord(' '))),
            **{chr(c): RuleCode.from_ascii(c) for c in range(33, 126)},
            **{name: RuleCode(name, triecode=TrieCode(TRIECODE_SEQUENCE_TOKEN_START + i)) for i, name in enumerate(SEQUENCE_TOKEN_NAMES)},
            **{name: RuleCode(name, triecode=TrieCode(TRIECODE_SEQUENCE_METACHARACTER_START + i)) for i, name in enumerate(SEQUENCE_METACHARACTER_NAMES)},
            **{name: RuleCode(name, outputcode=OutputCode(OUTPUTCODE_TRANSFORM_SEQ_REFERENCE_START + i)) for i, name in enumerate(TRANSFORM_SEQUENCE_REFERENCE_NAMES)}
        }
        for alias_map in [RULECODE_DEFAULT_ALIASES, aliases]:
            for alias, original in alias_map.items():
                if original in self.rule_code_map:
                    self.rule_code_map[alias] = self.rule_code_map[original]

    def __getitem__(self, key: str) -> RuleCode:
        if key in self.rule_code_map:
            return self.rule_code_map[key]
        raise KeyError(f"RuleCode '{key}' not found in RuleCodeMap.")

@dataclass(frozen=True)
class ParsedRule:
    sequence: list[RuleCode]
    transform: list[RuleCode]
    outputfunc: OutputFunc | None
    raw_line: str = field(compare=False)
    line_number: int
    file_path: Path

@dataclass
class TransformAction:
    backspace_count: int
    defferred_output_count: int
    output_func: OutputFunc | None
    output_length: int
    output: list[OutputCode]

@dataclass
class CompiledRule:
    parsed_rule: ParsedRule
    triecode_path: list[TrieCode]
    sup_rule: CompiledRule | None
    transform_action: TransformAction

    def update_deferred_output_count(self, new_count: int) -> None:
        if new_count > self.transform_action.defferred_output_count:
            self.transform_action.defferred_output_count = new_count
        if self.sup_rule and new_count > self.transform_action.output_length:
                self.sup_rule.update_deferred_output_count(new_count - self.transform_action.output_length)

    @classmethod
    def build(cls, parsed_rule: ParsedRule, sup_rule: CompiledRule | None = None) -> Self:
        sequence_suffix = parsed_rule.sequence[len(sup_rule.parsed_rule.sequence):] if sup_rule else parsed_rule.sequence
        triecode_path = [rc.validated_triecode(parsed_rule.raw_line) for rc in reversed(sequence_suffix)]
        existing_output = (sup_rule.parsed_rule.transform if sup_rule else []) + sequence_suffix[:-1]
        existing_output_length = len(existing_output)
        first_mismatch = next((j for j, (a, b) in enumerate(zip(parsed_rule.transform, existing_output)) if a != b),
                              min(len(parsed_rule.transform), existing_output_length))
        backspace_count = existing_output_length - first_mismatch
        output_codes = [rc.validated_outputcode(parsed_rule.raw_line) for rc in parsed_rule.transform[first_mismatch:]]
        output_func = parsed_rule.outputfunc
        transform_action = TransformAction(
            backspace_count=backspace_count,
            defferred_output_count=0,
            output_func=output_func,
            output_length=len(output_codes),
            output=output_codes
        )
        if sup_rule and backspace_count > 0:
            sup_rule.update_deferred_output_count(backspace_count)
        return cls(parsed_rule=parsed_rule, triecode_path=triecode_path, sup_rule=sup_rule, transform_action=transform_action)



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
@dataclass
class RuleFamilyTreeNode:
    compiled_rule: CompiledRule | None
    children: dict[TrieCode, 'RuleFamilyTreeNode']

    def insert(self, sequence_tail: list[TrieCode], parsed_rule: ParsedRule, sup_rule: CompiledRule | None = None) -> CompiledRule:
        current_node = self
        if not sequence_tail:
            current_node.compiled_rule = CompiledRule.build(parsed_rule, sup_rule)
            return current_node.compiled_rule
        child_node = current_node.children.setdefault(sequence_tail[0], RuleFamilyTreeNode(compiled_rule=None, children={}))
        return child_node.insert(sequence_tail[1:], parsed_rule, sup_rule=current_node.compiled_rule or sup_rule)

def compile_rules(parsed_rules: list[ParsedRule]) -> list[CompiledRule]:
    def by_sequence_length(rule: ParsedRule) -> int:
        return len(rule.sequence)
    parsed_rules.sort(key=by_sequence_length)
    family_tree: RuleFamilyTreeNode = RuleFamilyTreeNode(compiled_rule=None, children={})
    compiled_rules: list[CompiledRule] = []
    for parsed_rule in parsed_rules:
        compiled_rule = family_tree.insert([rc.validated_triecode(parsed_rule.raw_line) for rc in parsed_rule.sequence],
                                           parsed_rule)
        compiled_rules.append(compiled_rule)
    return compiled_rules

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
            f'  {config.output_func_one_shot_shift_symbol} : OUTPUT_FUNC_ONE_SHOT_SHIFT\n',
            '}\n\n',
            'rules_format_strings: {\n',
            f'# String that separates the Sequence from the Transform\n',
            f'  separator_str: {config.separator_str}\n',
            f'# The comment_str begins comment lines in the rules\n',
            f'  comment_str: "{config.comment_str}"\n',
            '}\n'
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
        transform = [rule_code_map[sym] for sym in transform_str if rule_code_map[sym].outputfunc is None]

        parsed_rule = ParsedRule(
            sequence=sequence,
            transform=transform,
            outputfunc=rule_code_map[transform_str[-1]].outputfunc,
            line_number=line_number,
            file_path=file_path,
            raw_line=stripped_line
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


###############################################################################
if __name__ == '__main__':
    parser = ArgumentParser()

    parser.add_argument(
        "-c", "--config-path", type=Path,
        help="folder containing config and rules files", required=True
    )

    cli_args = parser.parse_args()

    THIS_FOLDER = Path(__file__).parent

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
    compiled_rules = compile_rules(parsed_rules)

    print(parsed_rules)
    pprint(compiled_rules)

    print(f'{user_config_file} {" ".join([str(rf) for rf in config.rules_file_list])}')
