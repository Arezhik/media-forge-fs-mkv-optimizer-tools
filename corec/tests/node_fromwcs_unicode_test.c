/*****************************************************************************
 *
 * Copyright (c) 2026, CoreCodec, Inc.
 * SPDX-License-Identifier: BSD-3-Clause
 *
 * Issue #105: on macOS with UNICODE (CONFIG_UNICODE=wchar), Node_FromWcs
 * must write native wchar_t values. The default library is built without
 * UNICODE, so this file is compiled into its own target with
 * CONFIG_UNICODE_WCHAR on Apple and linked to a UNICODE copy of corec.
 * Elsewhere it prints a skip line and exits 0.
 *
 ****************************************************************************/

#include <corec/helpers/parser/parser.h>

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#if defined(TARGET_OSX) && defined(UNICODE)

#define CANARY_BYTES 16

static int g_failures;

static void fail(const char *name)
{
    fprintf(stderr, "FAIL %s\n", name);
    g_failures++;
}

/* malloc is aligned for wchar_t. The canary sits immediately after Out. */
static wchar_t *alloc_out(size_t chars, unsigned char **canary)
{
    size_t bytes = chars * sizeof(wchar_t);
    unsigned char *block = (unsigned char *)malloc(bytes + CANARY_BYTES);

    if (!block)
        return NULL;
    memset(block, 0x5A, bytes + CANARY_BYTES);
    *canary = block + bytes;
    return (wchar_t *)block;
}

static int canary_ok(const unsigned char *canary)
{
    size_t i;

    for (i = 0; i < CANARY_BYTES; ++i)
    {
        if (canary[i] != 0x5A)
            return 0;
    }
    return 1;
}

/* Compare only within cap so a missing NUL cannot read past the buffer. */
static int wcs_eq_cap(const wchar_t *got, const wchar_t *want, size_t cap)
{
    size_t i;

    for (i = 0; i < cap; ++i)
    {
        if (got[i] != want[i])
            return 0;
        if (want[i] == 0)
            return 1;
    }
    return 0;
}

static void dump_wcs(const wchar_t *got, size_t cap)
{
    size_t i;

    fprintf(stderr, "  got:");
    for (i = 0; i < cap; ++i)
        fprintf(stderr, " 0x%lx", (unsigned long)got[i]);
    fprintf(stderr, "\n");
}

static void check_conv(anynode *node, int from_wcs, const wchar_t *in, size_t out_len,
                       const wchar_t *want, const char *name, const char *ok_line)
{
    unsigned char *canary = NULL;
    wchar_t *out = alloc_out(out_len, &canary);

    if (!out)
    {
        fail(name);
        fprintf(stderr, "  alloc failed\n");
        return;
    }

    if (from_wcs)
        Node_FromWcs(node, out, out_len, in);
    else
        Node_ToWcs(node, out, out_len, in);

    if (!wcs_eq_cap(out, want, out_len) || !canary_ok(canary))
    {
        fail(name);
        if (!canary_ok(canary))
            fprintf(stderr, "  canary changed\n");
        dump_wcs(out, out_len);
    }
    else
        printf("%s\n", ok_line);

    free(out);
}

static const wchar_t k_empty[1] = {0};

int main(void)
{
    parsercontext ctx;
    static const wchar_t ab[] = {0x61, 0x62, 0};
    static const wchar_t accent[] = {0x68, 0x00e9, 0x6c, 0x6c, 0x6f, 0};

    if (sizeof(wchar_t) != 4)
    {
        fprintf(stderr, "FAIL wchar_t size %u\n", (unsigned)sizeof(wchar_t));
        return 1;
    }

    ParserContext_Init(&ctx, NULL, NULL, NULL);

    /* Exact-fit: L"ab" is two wchar_t values then 0. */
    check_conv(&ctx, 1, ab, 3, ab, "fromwcs ab", "node_fromwcs_unicode ab ok");
    check_conv(&ctx, 1, accent, 6, accent, "fromwcs accent", "node_fromwcs_unicode accent ok");
    /* OutLen 1 has room only for the terminator. */
    check_conv(&ctx, 1, ab, 1, k_empty, "fromwcs outlen1", "node_fromwcs_unicode outlen1 ok");
    /* Longer buffer: terminator stays inside Out and the canary is untouched. */
    check_conv(&ctx, 1, ab, 8, ab, "fromwcs exact room", "node_fromwcs_unicode exact ok");

    check_conv(&ctx, 0, ab, 3, ab, "towcs ab", "node_towcs_unicode ab ok");
    check_conv(&ctx, 0, accent, 6, accent, "towcs accent", "node_towcs_unicode accent ok");
    check_conv(&ctx, 0, ab, 1, k_empty, "towcs outlen1", "node_towcs_unicode outlen1 ok");
    check_conv(&ctx, 0, ab, 8, ab, "towcs exact room", "node_towcs_unicode exact ok");

    ParserContext_Done(&ctx);

    if (g_failures)
    {
        fprintf(stderr, "node_fromwcs_unicode_test failures %d\n", g_failures);
        return 1;
    }
    printf("node_fromwcs_unicode_test ok\n");
    return 0;
}

#else

int main(void)
{
    printf("node_fromwcs_unicode_test skip-non-osx-unicode\n");
    return 0;
}

#endif
