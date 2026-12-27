#include <stddef.h>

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
#include "../../mkvalidator/mkvalidator.c"

#if defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic pop
#endif
#if defined(_MSC_VER)
#pragma warning(pop)
#endif

#include "unity.h"

void setUp(void)
{
}

void tearDown(void)
{
}

static void assert_profile_name(size_t profile, const tchar_t *expected)
{
    const tchar_t *name = GetProfileName(profile);

    TEST_ASSERT_NOT_NULL(name);
    TEST_ASSERT_EQUAL_INT(0, tcscmp(name, expected));
}

void test_GetProfileName_known_and_unknown(void)
{
    assert_profile_name(PROFILE_MATROSKA_V1, T("matroska v1"));
    assert_profile_name(PROFILE_MATROSKA_V2, T("matroska v2"));
    assert_profile_name(PROFILE_MATROSKA_V3, T("matroska v3"));
    assert_profile_name(PROFILE_WEBM, T("webm"));
    assert_profile_name(PROFILE_DIVX, T("matroska+DivX"));
    assert_profile_name(PROFILE_MATROSKA_V4, T("matroska v4"));
    assert_profile_name(PROFILE_MATROSKA_V5, T("matroska v5"));
    assert_profile_name(0, T("unknown"));
}

void test_gcd_positive_integers(void)
{
    TEST_ASSERT_EQUAL_INT64(6, gcd(48, 18));
    TEST_ASSERT_EQUAL_INT64(6, gcd(18, 48));
    TEST_ASSERT_EQUAL_INT64(17, gcd(17, 17));
    TEST_ASSERT_EQUAL_INT64(1, gcd(100, 1));
    TEST_ASSERT_EQUAL_INT64(21, gcd(1071, 462));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_GetProfileName_known_and_unknown);
    RUN_TEST(test_gcd_positive_integers);
    return UNITY_END();
}
