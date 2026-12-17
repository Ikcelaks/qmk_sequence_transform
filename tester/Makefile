CC			:= gcc
PYTHON		:= python3
ODIR		:= build
QMKPATH		?= $(QMK_HOME)
ST_GEN_SRC_PATH := $(ODIR)/src
# ST_GEN_PY	?= ../generator/sequence_transform_data.py
ST_GEN_SETUP_PY ?= ../generator/sequence_transform_setup.py
ST_GEN_LIB_DIR ?= ../generator/stgenerator
ST_GEN_LIB_FILES := $(shell find $(ST_GEN_LIB_DIR) -type f)
# ST_DICT 	?= sequence_transform_dict.txt
ST_GEN_CONFIG_DIR	?= /workspaces/qmk_userspace/keyboards/moonlander/keymaps/ikcelaks/sequence_transform_config
ST_GEN_CONFIG_FILES := $(shell find $(ST_GEN_CONFIG_DIR) -type f)
ST_GEN_IN 	:= $(ST_GEN_CONFIG_DIR) $(ST_GEN_CONFIG_FILES) $(ST_GEN_SETUP_PY) $(ST_GEN_LIB_FILES)

LIB_DIR			:= ../
TESTER_DIR		:= ./
LIB_SOURCES		:= $(wildcard $(LIB_DIR)/*.c)
LIB_OBJECTS		:= $(LIB_SOURCES:$(LIB_DIR)/%.c=$(ODIR)/%.o)
TESTER_SOURCES	:= $(wildcard $(TESTER_DIR)/*.c)
TESTER_OBJECTS	:= $(TESTER_SOURCES:$(TESTER_DIR)/%.c=$(ODIR)/%.o) $(LIB_OBJECTS)
DEPENDS			:= $(TESTER_OBJECTS:%.o=%.d)

vpath %.c  $(LIB_DIR) $(TESTER_DIR)

OSFLAG :=
ifeq ($(OS),Windows_NT)
	OSFLAG += -D WIN32
endif

CFLAGS := -Werror -Wundef \
	-I. \
	-I$(QMKPATH)/platforms \
	-I$(QMKPATH)/quantum \
	-I$(QMKPATH)/quantum/sequencer \
	-I$(QMKPATH)/quantum/logging \
	-I$(QMKPATH)/quantum/keymap_extras \
	-I.. \
	-I$(ST_GEN_SRC_PATH) \
	-DST_TESTER \
	-DSEQUENCE_TRANSFORM_DEBUG=1 \
	-DSEQUENCE_TRANSFORM_ENHANCED_BACKSPACE=1 \
	-D_CONSOLE \
	$(OSFLAG)

ST_GEN_OUT := $(ST_GEN_SRC_PATH)/st_gen_data.h \
	$(ST_GEN_SRC_PATH)/st_gen_rulemetadata.h \
	$(ST_GEN_SRC_PATH)/st_gen_trienode.h \
	$(ST_GEN_SRC_PATH)/st_gen_triecode.h \
	$(ST_GEN_SRC_PATH)/st_gen_test_data.h

all: gen tester

$(ST_GEN_OUT): $(ST_GEN_IN) | $(ST_GEN_SRC_PATH)
	@echo Running generator
	$(PYTHON) $(ST_GEN_SETUP_PY) -c $(ST_GEN_CONFIG_DIR) --output-path $(ST_GEN_SRC_PATH)

gen: $(ST_GEN_OUT)

tester: $(TESTER_OBJECTS)
	@$(CC) -o $@ $^ $(CFLAGS)
	@echo "Build successful!"

-include $(DEPENDS)

$(ODIR)/%.o: %.c | $(ODIR)
	@echo Compiling $<
	@$(CC) -MMD -c -o $@ $< $(CFLAGS)

$(ODIR):
	@mkdir -p $@

$(ST_GEN_SRC_PATH): | $(ODIR)
	@mkdir -p $@

.PHONY: clean

clean:
	rm -f $(ODIR)/*.o $(ODIR)/*.d $(ST_GEN_SRC_PATH)/*.h
