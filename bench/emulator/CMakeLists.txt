cmake_minimum_required(VERSION 3.20)

# The real bench.cpp and core, for the emulator. `emulated` is the real
# one. The others are broken on purpose, by emulate.py --sabotage.
set(PICO_BOARD pico)
include(FetchContent)
include(../../safety-controller/firmware/pico_sdk.cmake)
project(emulated_bench C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()

# For its copy of the RP2040's boot ROM. The emulator itself comes from npm.
FetchContent_Declare(rp2040js GIT_REPOSITORY https://github.com/wokwi/rp2040js
  GIT_TAG f51207d8992266da29100434d5bd8d0aee61146d SOURCE_SUBDIR none)
FetchContent_MakeAvailable(rp2040js)

include(../firmware/bench.cmake)
bench_program(emulated ${BENCH_HERE}/bench.cpp)
file(GLOB broken CONFIGURE_DEPENDS ${CMAKE_BINARY_DIR}/broken/*.cpp)
foreach(main IN LISTS broken)
  get_filename_component(name ${main} NAME_WE)
  bench_program(${name} ${main})
endforeach()
