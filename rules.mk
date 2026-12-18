# ST_GEN_PY := $(MODULE_PATH_SEQUENCE_TRANSFORM)/generator/sequence_transform_data.py
ST_GEN_SETUP_PY := $(MODULE_PATH_SEQUENCE_TRANSFORM)/generator/sequence_transform_setup.py
ST_GEN_LIB_DIR ?= $(MODULE_PATH_SEQUENCE_TRANSFORM)/generator/stgenerator
ST_GEN_LIB_FILES := $(shell find $(ST_GEN_LIB_DIR) -type f)
ST_GEN_CONFIG_DIR := $(KEYMAP_PATH)/sequence_transform_config
ST_GEN_CONFIG_FILES := $(shell find $(ST_GEN_CONFIG_DIR) -type f)
ST_GEN_IN := $(ST_GEN_CONFIG_DIR) $(ST_GEN_CONFIG_FILES)

ST_GEN_OUT := $(INTERMEDIATE_OUTPUT)/src/st_gen_data.h $(INTERMEDIATE_OUTPUT)/src/st_gen_rulemetadata.h $(INTERMEDIATE_OUTPUT)/src/st_gen_triecode.h  $(INTERMEDIATE_OUTPUT)/src/st_gen_trienode.h

all: $(ST_GEN_OUT)

$(ST_GEN_OUT): $(ST_GEN_IN) $(ST_GEN_SETUP_PY) $(ST_GEN_LIB_FILES)
	@echo Running sequence_transform generator
	python3 $(ST_GEN_SETUP_PY) -c $(ST_GEN_CONFIG_DIR) --output-path $(INTERMEDIATE_OUTPUT)/src/


LIB_SRC += utils.c
LIB_SRC += trie.c
LIB_SRC += keybuffer.c
LIB_SRC += cursor.c
LIB_SRC += key_stack.c
LIB_SRC += triecodes.c
LIB_SRC += predicates.c
LIB_SRC += st_debug.c
