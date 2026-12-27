#include <string.h>

#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4505) /* unreferenced local function */
#endif
#if defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wunused-variable"
#pragma GCC diagnostic ignored "-Wunused-const-variable"
#pragma GCC diagnostic ignored "-Wunused-but-set-variable"
#endif

#define UNIT_TESTING
#include "../../mkparts/mkparts.c"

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
