add_executable("string_test" string_test.c)
target_link_libraries("string_test" PUBLIC "corec")
if(UNIX)
  # string_test.c calls POSIX strcasecmp without including <strings.h>.
  # DEV_MODE uses -std=c17 and -Werror=implicit-function-declaration.
  target_compile_options("string_test" PRIVATE -include strings.h)
endif()
if (CYGWIN)
# if CMake wasn't this piece of shit this would simply work
  target_link_libraries("string_test" PRIVATE iconv)
endif (CYGWIN)

add_executable("file_test" file_test.c)
target_link_libraries("file_test" PUBLIC "corec")

add_executable("node_test" node_test.c)
target_link_libraries("node_test" PUBLIC "corec")

# Issue #12: huge sizes must fail without wrapping the allocation.
# CTest registration is in tests/CMakeLists.txt, after enable_testing().
add_executable("array_overflow_test" array_overflow_test.c)
target_link_libraries("array_overflow_test" PUBLIC "corec")

# Issue #5: removing a notify item from its own callback must not crash.
# CTest registration is in tests/CMakeLists.txt, after enable_testing().
add_executable("node_notify_test" node_notify_test.c)
target_link_libraries("node_notify_test" PUBLIC "corec")

# Issue #15: unaligned void* loads must match aligned results under UBSan.
# CTest registration is in tests/CMakeLists.txt, after enable_testing().
add_executable("unaligned_pun_test" unaligned_pun_test.c)
target_link_libraries("unaligned_pun_test" PUBLIC "corec")

# Issue #76: iconv success must not write a NUL past an exact-fit buffer.
# CTest registration is in tests/CMakeLists.txt, after enable_testing().
add_executable("charconvert_nul_test" charconvert_nul_test.c)
target_link_libraries("charconvert_nul_test" PUBLIC "corec")

# Issue #105: macOS UNICODE Node_FromWcs must write wchar_t, not UTF-8 bytes.
# The default corec build stays CONFIG_UNICODE=best. On Apple this target
# rebuilds the corec static libraries with CONFIG_UNICODE_WCHAR. Elsewhere
# the same source skips and exits 0 so Linux and Windows CI stay green.
# Issue #107: file_libc.c is left out of that copy. POSIX open() takes char*,
# and tchar_t is wchar_t under CONFIG_UNICODE_WCHAR. The test never opens a
# file. node_fromwcs_file_stub.c supplies File_Class for ParserContext_Init.
# CTest registration is in tests/CMakeLists.txt, after enable_testing().
add_executable("node_fromwcs_unicode_test" node_fromwcs_unicode_test.c)
if(APPLE)
  function(mf_unicode_copy new_target old_target)
    get_target_property(_srcs "${old_target}" SOURCES)
    set(_csrcs)
    foreach(_src IN LISTS _srcs)
      if(_src MATCHES "\\.(c|m)$")
        # Full path ends in file_libc.c. The default corec_file target is unchanged.
        if(_src MATCHES "/file_libc\\.c$")
          continue()
        endif()
        list(APPEND _csrcs "${_src}")
      endif()
    endforeach()
    add_library("${new_target}" STATIC ${_csrcs})
    set_target_properties("${new_target}" PROPERTIES C_STANDARD 17)
    # corec_bare is headers only. It supplies corec_config.h. WCHAR is
    # defined as well, and confhelper.h prefers it over CONFIG_UNICODE_BEST.
    target_link_libraries("${new_target}" PRIVATE corec_bare)
    target_compile_definitions("${new_target}" PRIVATE CONFIG_UNICODE_WCHAR)
    foreach(_prop IN ITEMS INCLUDE_DIRECTORIES INTERFACE_INCLUDE_DIRECTORIES COMPILE_DEFINITIONS COMPILE_OPTIONS)
      get_target_property(_val "${old_target}" "${_prop}")
      if(_val)
        if(_prop STREQUAL "INTERFACE_INCLUDE_DIRECTORIES")
          target_include_directories("${new_target}" PUBLIC ${_val})
        elseif(_prop STREQUAL "INCLUDE_DIRECTORIES")
          target_include_directories("${new_target}" PRIVATE ${_val})
        elseif(_prop STREQUAL "COMPILE_DEFINITIONS")
          target_compile_definitions("${new_target}" PRIVATE ${_val})
        else()
          target_compile_options("${new_target}" PRIVATE ${_val})
        endif()
      endif()
    endforeach()
  endfunction()

  mf_unicode_copy(corec_array_unicode corec_array)
  mf_unicode_copy(corec_str_unicode corec_str)
  mf_unicode_copy(corec_date_unicode corec_date)
  mf_unicode_copy(corec_file_unicode corec_file)
  mf_unicode_copy(corec_node_unicode corec_node)
  mf_unicode_copy(corec_charconvert_unicode corec_charconvert)
  mf_unicode_copy(corec_parser_unicode corec_parser)

  # Replaces File_Class, FileErase, and PathIsFolder from the omitted file_libc.c.
  target_sources(corec_file_unicode PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/node_fromwcs_file_stub.c")

  # Test-copy only. Default libraries are not built with CONFIG_UNICODE_WCHAR,
  # so these warnings do not fire there. str_osx.c ignores tcsicmp/tcsnicmp
  # parameters in the wchar branch. node.c casts uint8_t* to wchar_t*.
  target_compile_options(corec_str_unicode PRIVATE -Wno-unused-parameter)
  target_compile_options(corec_node_unicode PRIVATE -Wno-cast-align)

  target_link_libraries(corec_charconvert_unicode PUBLIC corec_str_unicode)
  target_link_libraries(corec_charconvert_unicode PRIVATE "-framework CoreFoundation")
  target_compile_definitions("node_fromwcs_unicode_test" PRIVATE CONFIG_UNICODE_WCHAR)
  target_include_directories("node_fromwcs_unicode_test" PRIVATE
    $<TARGET_PROPERTY:corec,INTERFACE_INCLUDE_DIRECTORIES>)
  target_link_libraries("node_fromwcs_unicode_test" PRIVATE
    corec_parser_unicode
    corec_charconvert_unicode
    corec_node_unicode
    corec_file_unicode
    corec_date_unicode
    corec_array_unicode
    corec_str_unicode
  )
else()
  target_link_libraries("node_fromwcs_unicode_test" PUBLIC "corec")
endif()

# add_executable("parser_test" parser_test.c)
# target_link_libraries("parser_test" PUBLIC "corec_parser")
