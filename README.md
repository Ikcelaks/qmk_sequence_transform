# QMK Sequence Transform
Sequence-Transform is a user library for QMK that enables a rich declarative ruleset for transforming a sequence of keypresses into any output you would like.

Inspiration for Sequence-Transform was taken from Pascal Getreuer's innovative [Autocorrect feature](https://getreuer.info/posts/keyboards/autocorrection/index.html),
without which we would not have even conceived this idea!

# User Guide
THIS LIBRARY IS NOT FINALIZED. A user who isn't looking to get involved in development should only use this right now if they want to test things out and are
willing to deal with frequent breaking design changes.
## Installation
This library is now implemented as a QMK [Community Module](https://docs.qmk.fm/features/community_modules).

This [working example](https://github.com/Ikcelaks/qmk_userspace/tree/main/keyboards/moonlander/keymaps/ikcelaks) is a fairly minimal keymap that is using this library.

### Step 1: Determine your QMK directory
Future steps will depend on a path to your QMK directory (referred to as `{qmk_path}`). This will vary depending on how you installed QMK.

If you're using a QMK external userspace, the directory will be named `qmk_userspace`, otherwise, it will be named `qmk_firmware`.

> [!Tip]
> If you're using the external userspace installed directly into your home directory on either Linux or WSL, your `qmk_path` will be `~/qmk_userspace`

### Step 2: Clone the library into your `modules` folder
In a terminal run the following commands to clone (first replace `{qmk_path}` with the path determined in step 1):
```bash
cd {qmk_path}
mkdir -p modules
git submodule add https://github.com/ikcelaks/qmk_sequence_transform.git modules/ikcelaks/sequence_transform
git submodule update --init --recursive
```

### Step 3: Add `ikcelaks/sequence_transform` to your `keymap.json`
Add `"ikcelaks/sequence_transform"` to the `modules` array in your `keymap.json` file.

If you don't yet have a `keymap.json` file, create one and add the following contents:
```json
{
    "modules": ["ikcelaks/sequence_transform"]
}
```

## Configuration
All configuration is done by modifying the `config.json` and `*_rules.hjson` files in the `sequence_transform_config` folder created in your keymap folder. **DO NOT** make any changes to any files in the `sequence_transform` directory or its sub-directories.

### Generator Configuration File `confg.json`
This file is used to tell the rules generator script which rules files to use for your keymap and how to display debug information. A full description of each setting is provided in the Wiki (TODO).

### Rule Set Files `*_rules.txt`
This file contains a list of all the rules that the generator script will encode into the trie structure.
A full explanation of how rules are constructed, how they manipulate the result of your keypresses, and how they interact with each other is found in the Wiki (TODO).

> [!TIP]
> For ideas on what rules you can write, take a look at the [sample dictionary](generator/sequence_transform_dict_sample.txt).

### Add Sequence Tokens to your keymap
This library defines five custom keycodes (`ST_0, ST_1 .. ST_4`) to be used as Sequence Tokens (For backward compatibility, `ST_MAG1, ST_MAG2 .. ST_MAG5` are retained as aliases (`ST_MAG1 == ST_0`, etc)). These keys will be matched symbols defined in `symbol_map` at the top of each of your rules files.

Symbols chosen can be any utf-8 symbol you like. The sample config and dictionary use a pointing finger and thumb emoji to aid in remembering which `Sequence Token key` is being used, which you may find helpful.

## Building
No special steps are required to build your firmware while using this library! Your rule set dictionary is automatically built into the required datastructure if necessary everytime you re-compile your firmware.

## Multiple Rule Sets
You can split your rule sets into multiple files. The rules in each file define their own `symbol_map`, so they can use different symbols if desired The main use case is to split out rules with private or personal information into a file that is ignored by Git.

By default, Sequence Transform creates two rules files and references them in `config.json`:
```json
{
    "rules_file_list": [
        "default_rules.hjson",
        "default_private_rules.hjson"
    ]
}
```

If you want to add private rules that do not get pushed to GitHub, put them in the `default_private_rules.hjson` rule file and add `*_private_rules.hjson` to your `.gitignore` file. The `.gitignore` file you want to change is probably at the root of your fork of the `qmk_userspace` or `qmk_firmware` repo.

> [!TIP]
> If two rules files define the rules with matching sequences, the rule in the *last* rules file listed wins.

## Testing
Sequence Transform provides an offline `tester` utility that will allow you to test changes to your rules without needing to flash a new firmware to your keyboard. This tool was instrumental during the development process, but we think you will enjoy it too as you explore new and increasingly complex rules to add to your arsenal. We have tried very hard to minimize the complexities of writing and understanding rules, but even the developers sometimes write rules that work differently than envisioned.

Instructions for building and using the `tester` utility are found in the Wiki. (TODO)
