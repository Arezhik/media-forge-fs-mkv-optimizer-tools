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
#include "../../mkclean/mkclean.c"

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

void test_GetProfileId_maps_profiles(void)
{
    TEST_ASSERT_EQUAL_INT(1, GetProfileId(PROFILE_MATROSKA_V1));
    TEST_ASSERT_EQUAL_INT(2, GetProfileId(PROFILE_MATROSKA_V2));
    TEST_ASSERT_EQUAL_INT(3, GetProfileId(PROFILE_MATROSKA_V3));
    TEST_ASSERT_EQUAL_INT(4, GetProfileId(PROFILE_WEBM));
    TEST_ASSERT_EQUAL_INT(5, GetProfileId(PROFILE_DIVX));
    TEST_ASSERT_EQUAL_INT(6, GetProfileId(PROFILE_MATROSKA_V4));
    TEST_ASSERT_EQUAL_INT(7, GetProfileId(PROFILE_MATROSKA_V5));
    TEST_ASSERT_EQUAL_INT(0, GetProfileId(0));
}

void test_BufferKiBFromArg_parses_and_rejects(void)
{
    int kib = 99;

    TEST_ASSERT_EQUAL_INT(0, BufferKiBFromArg(NULL, &kib));
    TEST_ASSERT_EQUAL_INT(99, kib);
    TEST_ASSERT_EQUAL_INT(0, BufferKiBFromArg(T(""), &kib));
    TEST_ASSERT_EQUAL_INT(99, kib);
    TEST_ASSERT_EQUAL_INT(0, BufferKiBFromArg(T("12x"), &kib));
    TEST_ASSERT_EQUAL_INT(99, kib);
    TEST_ASSERT_EQUAL_INT(0, BufferKiBFromArg(T("-"), &kib));
    TEST_ASSERT_EQUAL_INT(99, kib);

    TEST_ASSERT_EQUAL_INT(1, BufferKiBFromArg(T("64"), &kib));
    TEST_ASSERT_EQUAL_INT(64, kib);
    TEST_ASSERT_EQUAL_INT(1, BufferKiBFromArg(T("16384"), &kib));
    TEST_ASSERT_EQUAL_INT(BUFFER_KIB_MAX, kib);
    TEST_ASSERT_EQUAL_INT(1, BufferKiBFromArg(T("16385"), &kib));
    TEST_ASSERT_EQUAL_INT(BUFFER_KIB_MAX + 1, kib);
    TEST_ASSERT_EQUAL_INT(1, BufferKiBFromArg(T("-2"), &kib));
    TEST_ASSERT_EQUAL_INT(-1, kib);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_GetProfileName_known_and_unknown);
    RUN_TEST(test_GetProfileId_maps_profiles);
    RUN_TEST(test_BufferKiBFromArg_parses_and_rejects);
    return UNITY_END();
}
