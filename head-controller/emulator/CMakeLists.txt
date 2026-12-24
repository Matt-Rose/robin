cmake_minimum_required(VERSION 3.20)

# The real head.cpp and core, built for the older RP2040 that the emulator understands. `emulated` is the real
# one. The others are broken on purpose, by emulate.py --sabotage.
set(PICO_BOARD pico)
include(FetchContent)
include(../../safety-controller/firmware/pico_sdk.cmake)
project(emulated_head C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(HEAD_SUPPLY_WIRED=1)
pico_sdk_init()

# For its copy of the RP2040's boot ROM. The emulator itself comes from npm.
FetchContent_Declare(rp2040js GIT_REPOSITORY https://github.com/wokwi/rp2040js
  GIT_TAG f51207d8992266da29100434d5bd8d0aee61146d SOURCE_SUBDIR none)
FetchContent_MakeAvailable(rp2040js)

include(../firmware/head.cmake)
head_program(emulated ${HEAD_HERE}/head.cpp)
file(GLOB broken CONFIGURE_DEPENDS ${CMAKE_BINARY_DIR}/broken/*.cpp)
foreach(main IN LISTS broken)
  get_filename_component(name ${main} NAME_WE)
  head_program(${name} ${main})
endforeach()
