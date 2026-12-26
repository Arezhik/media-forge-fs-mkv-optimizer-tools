/*****************************************************************************
 *
 * Copyright (c) 2026, CoreCodec, Inc.
 * SPDX-License-Identifier: BSD-3-Clause
 *
 * Issue #107: the macOS UNICODE test copy of corec must not compile
 * file_libc.c. POSIX open() takes a char* path, and CONFIG_UNICODE_WCHAR
 * makes tchar_t wchar_t. ParserContext_Init still calls CoreC_FileInit,
 * which registers File_Class. This stub is that class. The test does not
 * open a file. The default corec_file library still uses file_libc.c.
 *
 ****************************************************************************/

#include <corec/helpers/file/streams.h>

META_START(File_Class, FILE_CLASS)
META_CLASS(PRIORITY, PRI_MINIMUM)
META_END(STREAM_CLASS)

bool_t FileErase(const tchar_t *Path, bool_t Force, bool_t Safe)
{
    (void)Path;
    (void)Force;
    (void)Safe;
    return 0;
}

bool_t PathIsFolder(const tchar_t *Path)
{
    (void)Path;
    return 0;
}
