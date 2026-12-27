#include <string.h>

#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4505) /* unreferenced local function */
#pragma warning(disable : 4456) /* declaration hides previous local (-Wshadow) */
#pragma warning(disable : 4457) /* declaration hides function parameter (-Wshadow) */
#pragma warning(disable : 4668) /* undefined macro in #if (-Wundef) */
#pragma warning(disable : 4366) /* unary & on unaligned data (-Wcast-align) */
#pragma warning(disable : 4477) /* format string mismatch (-Wformat=2) */
#pragma warning(disable : 4090) /* const mismatch (-Wwrite-strings) */
#endif
#if defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wunused-variable"
#pragma GCC diagnostic ignored "-Wunused-const-variable"
#pragma GCC diagnostic ignored "-Wunused-but-set-variable"
#pragma GCC diagnostic ignored "-Wshadow"
#pragma GCC diagnostic ignored "-Wundef"
#pragma GCC diagnostic ignored "-Wcast-align"
#pragma GCC diagnostic ignored "-Wwrite-strings"
/* -Wformat=2 enables the format warnings suppressed below. */
#pragma GCC diagnostic ignored "-Wformat"
#pragma GCC diagnostic ignored "-Wformat-nonliteral"
#pragma GCC diagnostic ignored "-Wformat-security"
#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC diagnostic ignored "-Wformat-y2k"
#endif
#endif

#define UNIT_TESTING
#include "../../mkparts/mkparts.c" /* NOLINT(bugprone-suspicious-include) */

#if defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic pop
#endif
#if defined(_MSC_VER)
#pragma warning(pop)
#endif

#include "unity.h"

static parsercontext Context;
static textwriter ErrWriter;

void setUp(void)
{
    Split = 1;
    Quiet = 0;
    ParserContext_Init(&Context, NULL, NULL, NULL);
    MATROSKA_Init(&Context);
    /* NOLINTNEXTLINE(clang-analyzer-security.insecureAPI.DeprecatedOrUnsafeBufferHandling) */
    memset(&ErrWriter, 0, sizeof(ErrWriter));
    StdErr = &ErrWriter;
    StdErr->Stream = (struct stream *)NodeSingleton(&Context, STDERR_ID);
}

void tearDown(void)
{
    StdErr = NULL;
    ParserContext_Done(&Context);
}

void test_OutputError_returns_negated_code(void)
{
    TEST_ASSERT_NOT_NULL(StdErr);
    TEST_ASSERT_NOT_NULL(StdErr->Stream);
    TEST_ASSERT_EQUAL_INT(-0x12, OutputError(0x12, T("unit check")));
}

void test_OutputWarning_returns_negated_code(void)
{
    TEST_ASSERT_NOT_NULL(StdErr);
    TEST_ASSERT_NOT_NULL(StdErr->Stream);
    TEST_ASSERT_EQUAL_INT(-3, OutputWarning(3, T("unit check")));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_OutputError_returns_negated_code);
    RUN_TEST(test_OutputWarning_returns_negated_code);
    return UNITY_END();
}
