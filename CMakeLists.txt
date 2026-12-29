cmake_minimum_required(VERSION 3.21)

project("foundation sources" LANGUAGES C)

set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)

option(CONFIG_MATROSKA2 "Build libmatroska2 and tools" ON)
option(DEV_MODE "Developer mode with extra compilation checks" OFF)

if(NOT DEFINED CMAKE_OSX_DEPLOYMENT_TARGET)
  set(CMAKE_OSX_DEPLOYMENT_TARGET "10.11" CACHE STRING "macOS deployment target")
endif()

include(CheckCCompilerFlag)
include(CMakeParseArguments)
function(add_c_flag_if_supported)
  foreach(flagname ${ARGN})
    string(REPLACE "-" "_" TEST_RESULT ${flagname})
    string(REPLACE "=" "_" TEST_RESULT ${TEST_RESULT})
    check_c_compiler_flag(${flagname} HAVE_FLAG_${TEST_RESULT})
    # message(STATUS "supported ${flagname}: ${HAVE_FLAG_${TEST_RESULT}}")

    if (HAVE_FLAG_${TEST_RESULT})
      add_compile_options(${flagname})
    endif()
  endforeach()
endfunction()

if(DEV_MODE)
  message(STATUS "Using developer mode for ${CMAKE_C_COMPILER_ID} ${CMAKE_C_COMPILER_VERSION}")
  set(CMAKE_C_EXTENSIONS OFF)
  add_c_flag_if_supported(-Wno-error=unused-command-line-argument
                          -Wall -Wextra -Wpedantic -Wfatal-errors -fstack-protector-strong
                          -Wcast-align
                          -Werror=missing-field-initializers
                          -Werror=excess-initializers
                          -Werror=strict-aliasing
                          -Werror=array-bounds
                          -Werror=format
                          -Werror=incompatible-pointer-types
                          -Werror=restrict
                          -Werror=int-conversion
                          -Werror=implicit-int
                          -Werror=return-mismatch
                          -Werror=declaration-missing-parameter-type
                          -Werror=switch
                          -Werror=return-type
                          -Werror=strict-prototypes
                          -Werror=implicit-function-declaration
                          # MSVC
                          -W4
                          -we4013 # undefined; assuming extern returning int
                          -we4005 # macro redefinition
                          -wd4100 # unreferenced formal parameter
                          -wd4200 # nonstandard extension used: zero-sized array in struct/union
                          )
  # MinGW gcc links libssp only when a stack-protector flag is on the link
  # line. add_compile_options does not pass this flag through, so DEV_MODE
  # builds fail with undefined __stack_chk_fail unless the linker sees it too.
  # HAVE_FLAG__fstack_protector_strong is the cache result from the check above.
  if(MINGW AND HAVE_FLAG__fstack_protector_strong)
    add_link_options(-fstack-protector-strong)
  endif()
endif()

option(ENABLE_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
if(ENABLE_SANITIZERS)
  if(MSVC)
    message(WARNING "ENABLE_SANITIZERS: ASan/UBSan GCC/Clang flags are not used with MSVC; sanitizers not enabled")
  else()
    # The flag string contains spaces and commas, so it is not a valid
    # check_c_compiler_flag result identifier. try_compile links by default and
    # the sanitizer runtime is resolved only at link time, so the same flags
    # have to be in CMAKE_REQUIRED_FLAGS and CMAKE_REQUIRED_LINK_OPTIONS or the
    # check fails with unresolved __asan/__ubsan symbols.
    set(_saved_cmake_required_flags "${CMAKE_REQUIRED_FLAGS}")
    set(_saved_cmake_required_link_options "${CMAKE_REQUIRED_LINK_OPTIONS}")
    set(CMAKE_REQUIRED_FLAGS "-fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer")
    set(CMAKE_REQUIRED_LINK_OPTIONS
      -fsanitize=address,undefined
      -fno-sanitize-recover=undefined
      -fno-omit-frame-pointer)
    check_c_compiler_flag("-fsanitize=address,undefined" HAVE_SANITIZE_ADDRESS_UNDEFINED)
    if(_saved_cmake_required_flags STREQUAL "")
      unset(CMAKE_REQUIRED_FLAGS)
    else()
      set(CMAKE_REQUIRED_FLAGS "${_saved_cmake_required_flags}")
    endif()
    if(_saved_cmake_required_link_options STREQUAL "")
      unset(CMAKE_REQUIRED_LINK_OPTIONS)
    else()
      set(CMAKE_REQUIRED_LINK_OPTIONS "${_saved_cmake_required_link_options}")
    endif()
    unset(_saved_cmake_required_flags)
    unset(_saved_cmake_required_link_options)
    if(HAVE_SANITIZE_ADDRESS_UNDEFINED)
      add_compile_options(
        -fsanitize=address,undefined
        -fno-sanitize-recover=undefined
        -fno-omit-frame-pointer)
      add_link_options(
        -fsanitize=address,undefined
        -fno-sanitize-recover=undefined
        -fno-omit-frame-pointer)
    else()
      message(WARNING "ENABLE_SANITIZERS: compiler does not support -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer; sanitizers not enabled")
    endif()
  endif()
endif()

# Scoped strict warnings for fork translation units only: Unity tests and
# mf_* sidecar libraries. Do not link this interface onto corec, libebml2,
# libmatroska2, vendored Unity, or an upstream CLI executable. Each flag is
# added only when this compiler accepts it.
add_library(mf_strict_warnings INTERFACE)
set(_mf_strict_c_flags
    -Wall
    -Wextra
    -Wpedantic
    -Wshadow
    -Wformat=2
    -Wundef
    -Wcast-align
    -Wwrite-strings
    -Wstrict-prototypes
    -Werror=implicit-function-declaration
    -Werror=incompatible-pointer-types)
foreach(flagname ${_mf_strict_c_flags})
  string(REPLACE "-" "_" TEST_RESULT ${flagname})
  string(REPLACE "=" "_" TEST_RESULT ${TEST_RESULT})
  check_c_compiler_flag(${flagname} MF_STRICT_${TEST_RESULT})
  if(MF_STRICT_${TEST_RESULT})
    target_compile_options(mf_strict_warnings INTERFACE ${flagname})
  endif()
endforeach()
if(MSVC)
  foreach(flagname /W4 /we4013 /we4133)
    string(REPLACE "/" "_" TEST_RESULT ${flagname})
    check_c_compiler_flag(${flagname} MF_STRICT_${TEST_RESULT})
    if(MF_STRICT_${TEST_RESULT})
      target_compile_options(mf_strict_warnings INTERFACE ${flagname})
    endif()
  endforeach()
endif()
unset(_mf_strict_c_flags)

# mf_apply_strict_warnings(target) links the interface onto one fork target.
# mf_add_sidecar_library(name sources...) builds an mf_* static library with
# those flags. Link that library into the CLI target so the upstream CLI
# objects are not compiled with the extra warnings.
function(mf_apply_strict_warnings target)
  if(NOT TARGET "${target}")
    message(FATAL_ERROR "mf_apply_strict_warnings: no target ${target}")
  endif()
  target_link_libraries("${target}" PRIVATE mf_strict_warnings)
endfunction()

function(mf_add_sidecar_library name)
  add_library("${name}" STATIC ${ARGN})
  mf_apply_strict_warnings("${name}")
endfunction()

add_subdirectory("corec")
add_subdirectory("libebml2")
if(CONFIG_MATROSKA2)
    add_subdirectory("libmatroska2")
    add_subdirectory("mkvalidator")
    add_subdirectory("mkclean")
    add_subdirectory("mkparts")
endif(CONFIG_MATROSKA2)

# include(CTest) defines BUILD_TESTING (default ON) and calls enable_testing()
# when that option is ON. The tools exist only when CONFIG_MATROSKA2 is ON.
include(CTest)
if(CONFIG_MATROSKA2 AND BUILD_TESTING)
    enable_testing()
    add_subdirectory("tests")
endif()
