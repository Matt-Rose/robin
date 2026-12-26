cmake_minimum_required(VERSION 3.20)

# The bench Pico's program. Fetches the Pico SDK. Needs arm-none-eabi-gcc.
#   pixi run bench-firmware      ->  build/bench.uf2
set(PICO_BOARD pico)

include(FetchContent)
set(FETCHCONTENT_QUIET OFF)
include(../../safety-controller/firmware/pico_sdk.cmake)  # one SDK version for every board

project(bench_pico C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()

include(bench.cmake)
bench_program(bench bench.cpp)
