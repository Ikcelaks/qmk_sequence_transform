// Copyright 2024 Guillaume Stordeur <guillaume.stordeur@gmail.com>
// Copyright 2024 Matt Skalecki <ikcelaks@gmail.com>
// Copyright 2024 QKekos <q.kekos.q@gmail.com>
// SPDX-License-Identifier: Apache-2.0

#include <stdint.h>
#include "st_defaults.h"
#include "qmk_wrapper.h"
#include "sequence_transform.h"
#include "tester.h"

//////////////////////////////////////////////////////////////////////
void test_cursor(const st_test_rule_t *rule, st_test_result_t *res)
{
    sim_st_perform(rule->sequence);
    const uint8_t * trie = st_get_trie();
    const uint8_t * outputs = st_get_outputs();
    st_key_buffer_t * buffer = st_get_key_buffer();
    st_cursor_configure(trie, outputs, buffer);
    st_cursor_t cursor;
    st_cursor_init(&cursor, false);
    for (int i = 0; i < 200; ++i) {
        st_cursor_next(&cursor);
    }
    if (cursor.index != buffer->size) {
        RES_FAIL("input cursor didn't stop at end: cursor index %d; buffer size: %d",
                 cursor.index, buffer->size);
        return;
    }
    if (st_cursor_init(&cursor, true)) {
        for (int i = 0; i < 200; ++i) {
            st_cursor_next(&cursor);
        }
    }
    if (cursor.index != buffer->size) {
        RES_FAIL("output cursor didn't stop at end: cursor index %d; buffer size: %d",
                 cursor.index, buffer->size);
    }
}
