/*****************************************************************************
 *
 * Issue #76: a successful iconv in charconvert_linux.c must not write the
 * trailing NUL past the end of an exact-fit output buffer.
 * Issue #87: CharConvSW and CharConvSU pass iconv the input length in bytes.
 * Issues #92 and #93: macOS NULL CFStringCreate results and exact-fit NULs.
 * Issue #97: macOS CharConvUS and CharConvWW pass the output size in bytes
 * and keep the terminator inside Out.
 * Issue #98: Windows CharConvDefault returns the ACP name and honors OutLen.
 * Issue #101: macOS CharConvWW clears a whole wchar_t when CFStringCreate fails.
 * Issue #102: macOS CharConvWW reads a native 32-bit wchar_t string, not UTF-16.
 *
 ****************************************************************************/

#include <corec/helpers/charconvert/charconvert.h>
#include <corec/str/str.h>

#include <locale.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#if defined(TARGET_WIN)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

static int failures;

static void check(int cond, const char *what)
{
    if (!cond)
    {
        fprintf(stderr, "FAIL: %s\n", what);
        failures++;
    }
}

#if defined(TARGET_LINUX) || defined(TARGET_OSX)

static void *alloc_filled(size_t bytes, const char *what)
{
    void *block = malloc(bytes);

    check(block != NULL, what);
    if (block)
        memset(block, 0x5A, bytes);
    return block;
}

static charconv *open_conv(const tchar_t *from, const tchar_t *to, const char *what)
{
    charconv *cc = CharConvOpen(from, to);

    check(cc != NULL, what);
    return cc;
}

#endif

#if defined(TARGET_LINUX)

static charconv *open_wchar_sink(const char *what)
{
    charconv *cc = CharConvOpen(T("UTF-8"), T("WCHAR_T"));

    if (!cc && sizeof(wchar_t) == 4)
        cc = CharConvOpen(T("UTF-8"), T("UTF-32LE"));
    check(cc != NULL, what);
    return cc;
}

/* "Ab" is 3 bytes in ASCII and UTF-8, including the NUL. */
static void test_ss(void)
{
    static const char in[] = "Ab";
    charconv *cc = open_conv(T("ASCII"), T("UTF-8"), "open SS");
    char *exact;
    char *short_buf;
    char *minimal;

    if (!cc)
        return;

    exact = alloc_filled(3, "ss exact alloc");
    if (exact)
    {
        CharConvSS(cc, exact, 3, in);
        check(strcmp(exact, "Ab") == 0, "ss exact");
        free(exact);
    }

    short_buf = alloc_filled(2, "ss short alloc");
    if (short_buf)
    {
        CharConvSS(cc, short_buf, 2, in);
        check(strcmp(short_buf, "A") == 0, "ss one short");
        free(short_buf);
    }

    minimal = alloc_filled(1, "ss min alloc");
    if (minimal)
    {
        CharConvSS(cc, minimal, 1, in);
        check(minimal[0] == 0, "ss minimal");
        free(minimal);
    }

    CharConvClose(cc);
}

static void test_ws(void)
{
    static const char in[] = "Ab";
    charconv *cc = open_wchar_sink("open WS");
    wchar_t *exact;
    wchar_t *short_buf;
    wchar_t *minimal;

    if (!cc)
        return;

    exact = alloc_filled(3 * sizeof(wchar_t), "ws exact alloc");
    if (exact)
    {
        CharConvWS(cc, exact, 3, in);
        check(exact[0] == L'A' && exact[1] == L'b' && exact[2] == 0, "ws exact");
        free(exact);
    }

    short_buf = alloc_filled(2 * sizeof(wchar_t), "ws short alloc");
    if (short_buf)
    {
        CharConvWS(cc, short_buf, 2, in);
        check(short_buf[0] == L'A' && short_buf[1] == 0, "ws one short");
        free(short_buf);
    }

    minimal = alloc_filled(sizeof(wchar_t), "ws min alloc");
    if (minimal)
    {
        CharConvWS(cc, minimal, 1, in);
        check(minimal[0] == 0, "ws minimal");
        free(minimal);
    }

    CharConvClose(cc);
}

static void test_us(void)
{
    static const char in[] = "Ab";
    charconv *cc = open_conv(T("UTF-8"), T("UTF-16LE"), "open US");
    utf16_t *exact;
    utf16_t *short_buf;
    utf16_t *minimal;

    if (!cc)
        return;

    exact = alloc_filled(3 * sizeof(utf16_t), "us exact alloc");
    if (exact)
    {
        CharConvUS(cc, exact, 3, in);
        check(exact[0] == (utf16_t)'A' && exact[1] == (utf16_t)'b' && exact[2] == 0, "us exact");
        free(exact);
    }

    short_buf = alloc_filled(2 * sizeof(utf16_t), "us short alloc");
    if (short_buf)
    {
        CharConvUS(cc, short_buf, 2, in);
        check(short_buf[0] == (utf16_t)'A' && short_buf[1] == 0, "us one short");
        free(short_buf);
    }

    minimal = alloc_filled(sizeof(utf16_t), "us min alloc");
    if (minimal)
    {
        CharConvUS(cc, minimal, 1, in);
        check(minimal[0] == 0, "us minimal");
        free(minimal);
    }

    CharConvClose(cc);
}

static int wchar_bits(wchar_t value, uint32_t expect)
{
    uint32_t got;

    if (sizeof(wchar_t) != sizeof(got))
        return 0;
    memcpy(&got, &value, sizeof(got));
    return got == expect;
}

static void test_ww(void)
{
    wchar_t in[3];
    charconv *cc;
    wchar_t *exact;
    wchar_t *short_buf;
    wchar_t *minimal;

    check(sizeof(wchar_t) == 4, "ww wchar size");
    if (sizeof(wchar_t) != 4)
        return;

    in[0] = L'A';
    in[1] = L'b';
    in[2] = 0;
    cc = open_conv(T("UTF-32LE"), T("UTF-32BE"), "open WW");
    if (!cc)
        return;

    exact = alloc_filled(3 * sizeof(wchar_t), "ww exact alloc");
    if (exact)
    {
        CharConvWW(cc, exact, 3, in);
        check(wchar_bits(exact[0], 0x41000000u) && wchar_bits(exact[1], 0x62000000u) && exact[2] == 0,
              "ww exact");
        free(exact);
    }

    /* iconv returns E2BIG, so the fallback copies native wchar_t units. */
    short_buf = alloc_filled(2 * sizeof(wchar_t), "ww short alloc");
    if (short_buf)
    {
        CharConvWW(cc, short_buf, 2, in);
        check(short_buf[0] == L'A' && short_buf[1] == 0, "ww one short");
        free(short_buf);
    }

    minimal = alloc_filled(sizeof(wchar_t), "ww min alloc");
    if (minimal)
    {
        CharConvWW(cc, minimal, 1, in);
        check(minimal[0] == 0, "ww minimal");
        free(minimal);
    }

    CharConvClose(cc);
}

/*
 * UTF-32LE -> UTF-8 of L"Ab" is 3 bytes including the NUL. OutLen 3 takes the
 * success path and must keep that NUL inside the buffer. A shorter buffer
 * returns E2BIG and the fallback copies code units.
 * ASCII as the source sees the whole wchar_t byte string. Those bytes do not
 * fit in 3 output bytes, so that path falls back and still terminates in range.
 */
static void test_sw(void)
{
    wchar_t wide[3];
    wchar_t bytes[3];
    charconv *utf32;
    charconv *ascii;
    char *exact;
    char *short_buf;
    char *minimal;

    wide[0] = L'A';
    wide[1] = L'b';
    wide[2] = 0;
    utf32 = open_conv(T("UTF-32LE"), T("UTF-8"), "open SW utf32");
    if (utf32)
    {
        exact = alloc_filled(3, "sw fallback exact alloc");
        if (exact)
        {
            CharConvSW(utf32, exact, 3, wide);
            check(strcmp(exact, "Ab") == 0, "sw fallback exact");
            free(exact);
        }

        short_buf = alloc_filled(2, "sw fallback short alloc");
        if (short_buf)
        {
            CharConvSW(utf32, short_buf, 2, wide);
            check(strcmp(short_buf, "A") == 0, "sw fallback one short");
            free(short_buf);
        }

        minimal = alloc_filled(1, "sw fallback min alloc");
        if (minimal)
        {
            CharConvSW(utf32, minimal, 1, wide);
            check(minimal[0] == 0, "sw fallback minimal");
            free(minimal);
        }
        CharConvClose(utf32);
    }

    bytes[0] = L'A';
    bytes[1] = L'b';
    bytes[2] = 0;
    ascii = open_conv(T("ASCII"), T("UTF-8"), "open SW ascii");
    if (!ascii)
        return;

    exact = alloc_filled(3, "sw exact alloc");
    if (exact)
    {
        CharConvSW(ascii, exact, 3, bytes);
        check(strcmp(exact, "Ab") == 0, "sw ascii units");
        free(exact);
    }

    short_buf = alloc_filled(2, "sw short alloc");
    if (short_buf)
    {
        CharConvSW(ascii, short_buf, 2, bytes);
        check(strcmp(short_buf, "A") == 0, "sw one short");
        free(short_buf);
    }

    minimal = alloc_filled(1, "sw min alloc");
    if (minimal)
    {
        CharConvSW(ascii, minimal, 1, bytes);
        check(minimal[0] == 0, "sw minimal");
        free(minimal);
    }

    CharConvClose(ascii);
}

/*
 * UTF-16LE -> UTF-8 of "Ab" is 3 bytes including the NUL. OutLen 3 takes the
 * success path and must keep that NUL inside the buffer. A shorter buffer
 * returns E2BIG and the fallback copies code units.
 * ASCII as the source sees the whole UTF-16 byte string. Those bytes do not
 * fit in 3 output bytes, so that path falls back and still terminates in range.
 */
static void test_su(void)
{
    utf16_t wide[3];
    utf16_t bytes[3];
    charconv *utf16;
    charconv *ascii;
    char *exact;
    char *short_buf;
    char *minimal;

    wide[0] = (utf16_t)'A';
    wide[1] = (utf16_t)'b';
    wide[2] = 0;
    /* Referenced here so the static link pulls str.c and str_linux.c ahead of
       charconvert_linux.c, which calls utf16len, tcscpy_s, and tcsicmp. */
    check(utf16len(wide) == 2, "su utf16len");
    check(tcsicmp(T("UTF-16LE"), T("UTF-8")) != 0, "su charset names differ");
    utf16 = open_conv(T("UTF-16LE"), T("UTF-8"), "open SU utf16");
    if (utf16)
    {
        exact = alloc_filled(3, "su fallback exact alloc");
        if (exact)
        {
            CharConvSU(utf16, exact, 3, wide);
            check(strcmp(exact, "Ab") == 0, "su fallback exact");
            free(exact);
        }

        short_buf = alloc_filled(2, "su fallback short alloc");
        if (short_buf)
        {
            CharConvSU(utf16, short_buf, 2, wide);
            check(strcmp(short_buf, "A") == 0, "su fallback one short");
            free(short_buf);
        }

        minimal = alloc_filled(1, "su fallback min alloc");
        if (minimal)
        {
            CharConvSU(utf16, minimal, 1, wide);
            check(minimal[0] == 0, "su fallback minimal");
            free(minimal);
        }
        CharConvClose(utf16);
    }

    bytes[0] = (utf16_t)'A';
    bytes[1] = (utf16_t)'b';
    bytes[2] = 0;
    ascii = open_conv(T("ASCII"), T("UTF-8"), "open SU ascii");
    if (!ascii)
        return;

    exact = alloc_filled(3, "su exact alloc");
    if (exact)
    {
        CharConvSU(ascii, exact, 3, bytes);
        check(strcmp(exact, "Ab") == 0, "su ascii units");
        free(exact);
    }

    short_buf = alloc_filled(2, "su short alloc");
    if (short_buf)
    {
        CharConvSU(ascii, short_buf, 2, bytes);
        check(strcmp(short_buf, "A") == 0, "su one short");
        free(short_buf);
    }

    minimal = alloc_filled(1, "su min alloc");
    if (minimal)
    {
        CharConvSU(ascii, minimal, 1, bytes);
        check(minimal[0] == 0, "su minimal");
        free(minimal);
    }

    CharConvClose(ascii);
}

/* wchar_t on this Linux ABI is UTF-32LE. WCHAR_T follows the process locale. */
static charconv *open_wchar_to_utf8(const char *what)
{
    charconv *cc = NULL;

    if (sizeof(wchar_t) == 4)
        cc = CharConvOpen(T("UTF-32LE"), T("UTF-8"));
    if (!cc)
        cc = CharConvOpen(T("WCHAR_T"), T("UTF-8"));
    check(cc != NULL, what);
    return cc;
}

static void test_sw_bytes(void)
{
    static const wchar_t ascii[] = L"Ab";
    static const wchar_t accent[] = L"h\u00e9llo";
    static const unsigned char expect[] = {0x68, 0xc3, 0xa9, 0x6c, 0x6c, 0x6f};
    charconv *cc = open_wchar_to_utf8("open SW bytes");
    char ascii_out[8];
    char accent_out[16];

    if (!cc)
        return;

    memset(ascii_out, 0x5A, sizeof(ascii_out));
    CharConvSW(cc, ascii_out, sizeof(ascii_out), ascii);
    check(strcmp(ascii_out, "Ab") == 0, "sw ascii unchanged");

    memset(accent_out, 0x5A, sizeof(accent_out));
    CharConvSW(cc, accent_out, sizeof(accent_out), accent);
    check(memcmp(accent_out, expect, sizeof(expect)) == 0, "sw accent bytes");
    check(accent_out[sizeof(expect)] == 0, "sw accent nul");
    CharConvClose(cc);
}

static void test_su_bytes(void)
{
    static const utf16_t ascii[] = {(utf16_t)'A', (utf16_t)'b', 0};
    static const utf16_t accent[] = {(utf16_t)'h', 0x00e9, (utf16_t)'l', (utf16_t)'l', (utf16_t)'o', 0};
    static const unsigned char expect[] = {0x68, 0xc3, 0xa9, 0x6c, 0x6c, 0x6f};
    charconv *cc = open_conv(T("UTF-16LE"), T("UTF-8"), "open SU bytes");
    char ascii_out[8];
    char accent_out[16];

    if (!cc)
        return;

    memset(ascii_out, 0x5A, sizeof(ascii_out));
    CharConvSU(cc, ascii_out, sizeof(ascii_out), ascii);
    check(strcmp(ascii_out, "Ab") == 0, "su ascii unchanged");

    memset(accent_out, 0x5A, sizeof(accent_out));
    CharConvSU(cc, accent_out, sizeof(accent_out), accent);
    check(memcmp(accent_out, expect, sizeof(expect)) == 0, "su accent bytes");
    check(accent_out[sizeof(expect)] == 0, "su accent nul");
    CharConvClose(cc);
}

#endif

#if defined(TARGET_OSX)

static void pass_if_clean(int before, const char *line);

/* 0xFF 0xFE is not UTF-8, so CFStringCreateWithCString fails and Out is empty. */
static void test_osx_ss_reject(void)
{
    char *out;
    charconv *cc = open_conv(T("UTF-8"), T("ASCII"), "open OSX SS reject");

    if (!cc)
        return;

    out = alloc_filled(4, "osx ss reject alloc");
    if (out)
    {
        CharConvSS(cc, out, 4, "\xFF\xFE");
        check(out[0] == 0, "osx ss reject empty");
        free(out);
    }
    CharConvClose(cc);
}

static void test_osx_ss_ascii(void)
{
    char *out;
    charconv *cc = open_conv(T("ASCII"), T("UTF-8"), "open OSX SS ascii");

    if (!cc)
        return;

    out = alloc_filled(4, "osx ss ascii alloc");
    if (out)
    {
        CharConvSS(cc, out, 4, "Ab");
        check(strcmp(out, "Ab") == 0, "osx ss ascii");
        free(out);
    }
    CharConvClose(cc);
}

/*
 * CharConvSU feeds the utf16_t bytes to the source encoding and stops at the
 * first zero unit. 0xFF 0xFE is not UTF-8, and that first unit is non-zero.
 */
static void test_osx_su_reject(void)
{
    utf16_t in[2];
    static const unsigned char raw[] = {0xFF, 0xFE};
    char *out;
    charconv *cc = open_conv(T("UTF-8"), T("ASCII"), "open OSX SU reject");

    if (!cc)
        return;

    memcpy(in, raw, sizeof(raw));
    in[1] = 0;
    out = alloc_filled(4, "osx su reject alloc");
    if (out)
    {
        CharConvSU(cc, out, 4, in);
        check(out[0] == 0, "osx su reject empty");
        free(out);
    }
    CharConvClose(cc);
}

/* CP1200 is UTF-16LE, the in-memory utf16_t order on little-endian macOS. */
static void test_osx_su_ascii(void)
{
    utf16_t in[3];
    char *out;
    charconv *cc = open_conv(T("CP1200"), T("UTF-8"), "open OSX SU ascii");

    if (!cc)
        return;

    in[0] = (utf16_t)'A';
    in[1] = (utf16_t)'b';
    in[2] = 0;
    out = alloc_filled(8, "osx su ascii alloc");
    if (out)
    {
        CharConvSU(cc, out, 8, in);
        check(strcmp(out, "Ab") == 0, "osx su ascii");
        free(out);
    }
    CharConvClose(cc);
}

/*
 * Issue #101: a failed CFStringCreateWithBytes clears the whole first wchar_t.
 * Issue #102 reads wchar_t as native UTF-32, so U+110000 is not a scalar and
 * CFStringCreateWithBytes fails. assert(TmpIn) aborts this branch unless NDEBUG.
 */
static void test_osx_ww_reject(void)
{
#if defined(NDEBUG)
    int before = failures;
    wchar_t in[2];
    union
    {
        wchar_t wide[2];
        unsigned char bytes[2 * sizeof(wchar_t) + 1];
    } *block;
    union
    {
        wchar_t wide[1];
        unsigned char bytes[sizeof(wchar_t) + 1];
    } *one;
    charconv *cc = open_conv(T("UTF-8"), T("ASCII"), "open OSX WW reject");

    if (!cc)
        return;

    in[0] = (wchar_t)0x110000;
    in[1] = 0;

    block = alloc_filled(sizeof(*block), "osx ww reject alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 2, in);
        check(block->wide[0] == 0, "osx ww reject empty");
        check(block->bytes[0] == 0 && block->bytes[1] == 0 && block->bytes[2] == 0 &&
                  block->bytes[3] == 0,
              "osx ww reject four bytes");
        check(block->bytes[4] == 0x5A && block->bytes[5] == 0x5A && block->bytes[6] == 0x5A &&
                  block->bytes[7] == 0x5A,
              "osx ww reject outlen2 tail");
        check(block->bytes[2 * sizeof(wchar_t)] == 0x5A, "osx ww reject canary");
        free(block);
    }

    one = alloc_filled(sizeof(*one), "osx ww reject outlen1 alloc");
    if (one)
    {
        CharConvWW(cc, one->wide, 1, in);
        check(one->wide[0] == 0, "osx ww reject outlen1 empty");
        check(one->bytes[0] == 0 && one->bytes[1] == 0 && one->bytes[2] == 0 &&
                  one->bytes[3] == 0,
              "osx ww reject outlen1 four bytes");
        check(one->bytes[sizeof(wchar_t)] == 0x5A, "osx ww reject outlen1 canary");
        free(one);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW reject passed");
#else
    /* assert(TmpIn) aborts before the empty-output branch while asserts are enabled. */
    printf("osx CharConvWW reject skipped asserts\n");
#endif
}

static void test_osx_ww_ascii(void)
{
    int before = failures;
    static const wchar_t text[] = L"A";
    union
    {
        wchar_t wide[4];
        unsigned char bytes[4 * sizeof(wchar_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-32"), T("UTF-8"), "open OSX WW ascii");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx ww ascii alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 4, text);
        check(block->bytes[0] == 'A' && block->bytes[1] == 0, "osx ww ascii");
        check(block->bytes[4 * sizeof(wchar_t)] == 0x5A, "osx ww ascii canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW ascii passed");
}

static void test_osx_ss_nul(void)
{
    char *exact;
    char *room;
    char *minimal;
    charconv *cc = open_conv(T("ASCII"), T("UTF-8"), "open OSX SS nul");

    if (!cc)
        return;

    exact = alloc_filled(4, "osx ss exact alloc");
    if (exact)
    {
        CharConvSS(cc, exact, 3, "abc");
        check(exact[2] == 0, "osx ss exact nul");
        check((unsigned char)exact[3] == 0x5A, "osx ss exact canary");
        free(exact);
    }

    room = alloc_filled(5, "osx ss room alloc");
    if (room)
    {
        CharConvSS(cc, room, 4, "abc");
        check(strcmp(room, "abc") == 0, "osx ss room");
        check((unsigned char)room[4] == 0x5A, "osx ss room canary");
        free(room);
    }

    minimal = alloc_filled(2, "osx ss min alloc");
    if (minimal)
    {
        CharConvSS(cc, minimal, 1, "abc");
        check(minimal[0] == 0, "osx ss minimal");
        check((unsigned char)minimal[1] == 0x5A, "osx ss min canary");
        free(minimal);
    }
    CharConvClose(cc);
}

static void test_osx_su_nul(void)
{
    utf16_t in[4];
    char *exact;
    char *room;
    char *minimal;
    charconv *cc = open_conv(T("CP1200"), T("UTF-8"), "open OSX SU nul");

    if (!cc)
        return;

    in[0] = (utf16_t)'a';
    in[1] = (utf16_t)'b';
    in[2] = (utf16_t)'c';
    in[3] = 0;

    exact = alloc_filled(4, "osx su exact alloc");
    if (exact)
    {
        CharConvSU(cc, exact, 3, in);
        check(exact[2] == 0, "osx su exact nul");
        check((unsigned char)exact[3] == 0x5A, "osx su exact canary");
        free(exact);
    }

    room = alloc_filled(5, "osx su room alloc");
    if (room)
    {
        CharConvSU(cc, room, 4, in);
        check(strcmp(room, "abc") == 0, "osx su room");
        check((unsigned char)room[4] == 0x5A, "osx su room canary");
        free(room);
    }

    minimal = alloc_filled(2, "osx su min alloc");
    if (minimal)
    {
        CharConvSU(cc, minimal, 1, in);
        check(minimal[0] == 0, "osx su minimal");
        check((unsigned char)minimal[1] == 0x5A, "osx su min canary");
        free(minimal);
    }
    CharConvClose(cc);
}

static void pass_if_clean(int before, const char *line)
{
    if (failures == before)
        printf("%s\n", line);
}

/* UTF-8 "abcd" is four UTF-16LE units. OutLen 8 must keep all four plus NUL. */
static void test_osx_us_abcd(void)
{
    int before = failures;
    utf16_t *out;
    charconv *cc = open_conv(T("UTF-8"), T("CP1200"), "open OSX US abcd");

    if (!cc)
        return;

    out = alloc_filled(8 * sizeof(utf16_t), "osx us abcd alloc");
    if (out)
    {
        CharConvUS(cc, out, 8, "abcd");
        check(out[0] == (utf16_t)'a' && out[1] == (utf16_t)'b' &&
                  out[2] == (utf16_t)'c' && out[3] == (utf16_t)'d' && out[4] == 0,
              "osx us abcd");
        free(out);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvUS abcd passed");
}

/* A one-unit buffer is two bytes. The UTF-16 NUL must stay inside it. */
static void test_osx_us_outlen1(void)
{
    int before = failures;
    union
    {
        utf16_t units[1];
        unsigned char bytes[sizeof(utf16_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-8"), T("CP1200"), "open OSX US outlen1");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx us outlen1 alloc");
    if (block)
    {
        CharConvUS(cc, block->units, 1, "abcd");
        check(block->units[0] == 0, "osx us outlen1 nul");
        check(block->bytes[sizeof(utf16_t)] == 0x5A, "osx us outlen1 canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvUS outlen1 passed");
}

/* OutLen 5 is the converted units of "abcd" including the terminator. */
static void test_osx_us_exact(void)
{
    int before = failures;
    union
    {
        utf16_t units[5];
        unsigned char bytes[5 * sizeof(utf16_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-8"), T("CP1200"), "open OSX US exact");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx us exact alloc");
    if (block)
    {
        CharConvUS(cc, block->units, 5, "abcd");
        check(block->units[0] == (utf16_t)'a' && block->units[1] == (utf16_t)'b' &&
                  block->units[2] == (utf16_t)'c' && block->units[3] == (utf16_t)'d' &&
                  block->units[4] == 0,
              "osx us exact");
        check(block->bytes[5 * sizeof(utf16_t)] == 0x5A, "osx us exact canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvUS exact passed");
}

/* Native L"abcd" is four UTF-8 bytes plus a terminator, inside a roomy buffer. */
static void test_osx_ww_abcd(void)
{
    int before = failures;
    static const wchar_t text[] = L"abcd";
    union
    {
        wchar_t wide[4];
        unsigned char bytes[4 * sizeof(wchar_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-32"), T("UTF-8"), "open OSX WW abcd");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx ww abcd alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 4, text);
        check(block->bytes[0] == 'a' && block->bytes[1] == 'b' && block->bytes[2] == 'c' &&
                  block->bytes[3] == 'd' && block->bytes[4] == 0,
              "osx ww abcd");
        check(block->bytes[4 * sizeof(wchar_t)] == 0x5A, "osx ww abcd canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW abcd passed");
}

/* U+00E9 is not the first character, so a UTF-16 length stop would drop it. */
static void test_osx_ww_accent(void)
{
    int before = failures;
    static const wchar_t text[] = L"h\u00e9llo";
    static const unsigned char expect[] = {0x68, 0xc3, 0xa9, 0x6c, 0x6c, 0x6f};
    union
    {
        wchar_t wide[4];
        unsigned char bytes[4 * sizeof(wchar_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-32"), T("UTF-8"), "open OSX WW accent");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx ww accent alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 4, text);
        check(memcmp(block->bytes, expect, sizeof(expect)) == 0 &&
                  block->bytes[sizeof(expect)] == 0,
              "osx ww accent");
        check(block->bytes[4 * sizeof(wchar_t)] == 0x5A, "osx ww accent canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW accent passed");
}

static void test_osx_ww_empty(void)
{
    int before = failures;
    static const wchar_t text[] = L"";
    union
    {
        wchar_t wide[2];
        unsigned char bytes[2 * sizeof(wchar_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-32"), T("UTF-8"), "open OSX WW empty");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx ww empty alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 2, text);
        check(block->wide[0] == 0, "osx ww empty");
        check(block->bytes[2 * sizeof(wchar_t)] == 0x5A, "osx ww empty canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW empty passed");
}

/* Eight UTF-8 bytes must fit in 3 wchar_t (12 bytes), not stop at OutLen bytes. */
static void test_osx_ww_long(void)
{
    int before = failures;
    static const wchar_t text[] = L"abcdefgh";
    union
    {
        wchar_t wide[3];
        unsigned char bytes[3 * sizeof(wchar_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-32"), T("UTF-8"), "open OSX WW long");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx ww long alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 3, text);
        check(block->bytes[0] == 'a' && block->bytes[1] == 'b' && block->bytes[2] == 'c' &&
                  block->bytes[3] == 'd' && block->bytes[4] == 'e' && block->bytes[5] == 'f' &&
                  block->bytes[6] == 'g' && block->bytes[7] == 'h',
              "osx ww long bytes");
        check(block->wide[2] == 0, "osx ww long nul");
        check(block->bytes[3 * sizeof(wchar_t)] == 0x5A, "osx ww long canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW long passed");
}

/* "abcd" is 4 UTF-8 bytes. With a wchar_t NUL that is exactly 2 wchar_t. */
static void test_osx_ww_exact(void)
{
    int before = failures;
    static const wchar_t text[] = L"abcd";
    union
    {
        wchar_t wide[2];
        unsigned char bytes[2 * sizeof(wchar_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-32"), T("UTF-8"), "open OSX WW exact");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx ww exact alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 2, text);
        check(block->bytes[0] == 'a' && block->bytes[1] == 'b' && block->bytes[2] == 'c' &&
                  block->bytes[3] == 'd',
              "osx ww exact bytes");
        check(block->wide[1] == 0, "osx ww exact nul");
        check(block->bytes[2 * sizeof(wchar_t)] == 0x5A, "osx ww exact canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW exact passed");
}

static void test_osx_ww_outlen1(void)
{
    int before = failures;
    static const wchar_t text[] = L"abcd";
    union
    {
        wchar_t wide[1];
        unsigned char bytes[sizeof(wchar_t) + 1];
    } *block;
    charconv *cc = open_conv(T("UTF-32"), T("UTF-8"), "open OSX WW outlen1");

    if (!cc)
        return;

    block = alloc_filled(sizeof(*block), "osx ww outlen1 alloc");
    if (block)
    {
        CharConvWW(cc, block->wide, 1, text);
        check(block->wide[0] == 0, "osx ww outlen1 nul");
        check(block->bytes[sizeof(wchar_t)] == 0x5A, "osx ww outlen1 canary");
        free(block);
    }
    CharConvClose(cc);
    pass_if_clean(before, "osx CharConvWW outlen1 passed");
}

#endif

#if defined(TARGET_WIN)

static int name_terminated(const tchar_t *buf, size_t len)
{
    size_t i;

    for (i = 0; i < len; ++i)
    {
        if (buf[i] == 0)
            return 1;
    }
    return 0;
}

static void pass_if_clean(int before, const char *line)
{
    if (failures == before)
        printf("%s\n", line);
}

/* The name must be non-empty, NUL-terminated, and open as the system ACP. */
static void test_win_default_name(void)
{
    int before = failures;
    tchar_t buf[16];
    charconv *cc;
    unsigned from;
    unsigned to;

    memset(buf, 0x5A, sizeof(buf));
    CharConvDefault(buf, 16);
    check(buf[0] != 0, "win default non-empty");
    check(name_terminated(buf, 16), "win default nul");
    if (name_terminated(buf, 16))
    {
        cc = CharConvOpen(buf, T("UTF-8"));
        check(cc != NULL, "win default open");
        if (cc)
        {
            from = (unsigned)(((uintptr_t)cc >> 16) & 0xFFFFu);
            to = (unsigned)((uintptr_t)cc & 0xFFFFu);
            check(from == (unsigned)GetACP(), "win default matches acp");
            check(to == (unsigned)CP_UTF8, "win default to utf-8");
            CharConvClose(cc);
        }
    }
    pass_if_clean(before, "win CharConvDefault name passed");
}

/* OutLen 2 keeps the first character and a NUL, and does not write past buf. */
static void test_win_default_truncate(void)
{
    int before = failures;
    tchar_t full[16];
    union
    {
        tchar_t chars[3];
        unsigned char bytes[sizeof(tchar_t) * 3];
    } tiny;
    size_t i;
    int intact;

    memset(full, 0x5A, sizeof(full));
    CharConvDefault(full, 16);
    check(full[0] != 0 && full[1] != 0, "win truncate source longer than one");

    memset(tiny.bytes, 0x5A, sizeof(tiny.bytes));
    CharConvDefault(tiny.chars, 2);
    check(tiny.chars[0] == full[0], "win truncate first");
    check(tiny.chars[1] == 0, "win truncate nul");
    intact = 1;
    for (i = sizeof(tchar_t) * 2; i < sizeof(tiny.bytes); ++i)
    {
        if (tiny.bytes[i] != 0x5A)
            intact = 0;
    }
    check(intact, "win truncate canary");
    pass_if_clean(before, "win CharConvDefault truncate passed");
}

static void test_win_default_zero(void)
{
    int before = failures;
    union
    {
        tchar_t chars[4];
        unsigned char bytes[sizeof(tchar_t) * 4];
    } buf;
    size_t i;
    int intact;

    memset(buf.bytes, 0x5A, sizeof(buf.bytes));
    CharConvDefault(buf.chars, 0);
    intact = 1;
    for (i = 0; i < sizeof(buf.bytes); ++i)
    {
        if (buf.bytes[i] != 0x5A)
            intact = 0;
    }
    check(intact, "win zero no write");
    pass_if_clean(before, "win CharConvDefault zero passed");
}

static void test_win_default_null(void)
{
    int before = failures;

    CharConvDefault(NULL, 0);
    CharConvDefault(NULL, 16);
    pass_if_clean(before, "win CharConvDefault null passed");
}

#endif

int main(void)
{
#if defined(TARGET_LINUX)
    if (!setlocale(LC_ALL, "C.UTF-8"))
        setlocale(LC_ALL, "en_US.UTF-8");
    test_ss();
    test_ws();
    test_us();
    test_ww();
    test_sw();
    test_su();
    test_sw_bytes();
    test_su_bytes();
#endif
#if defined(TARGET_OSX)
    test_osx_ss_reject();
    test_osx_ss_ascii();
    test_osx_su_reject();
    test_osx_su_ascii();
    test_osx_ww_reject();
    test_osx_ww_ascii();
    test_osx_ww_abcd();
    test_osx_ww_accent();
    test_osx_ww_empty();
    test_osx_ss_nul();
    test_osx_su_nul();
    test_osx_us_abcd();
    test_osx_us_outlen1();
    test_osx_us_exact();
    test_osx_ww_long();
    test_osx_ww_exact();
    test_osx_ww_outlen1();
#endif
#if defined(TARGET_WIN)
    test_win_default_name();
    test_win_default_truncate();
    test_win_default_zero();
    test_win_default_null();
#endif
#if defined(TARGET_LINUX) || defined(TARGET_OSX) || defined(TARGET_WIN)
    if (failures)
    {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("charconvert_nul_test passed\n");
    return 0;
#else
    printf("charconvert_nul_test skipped\n");
    return 0;
#endif
}
