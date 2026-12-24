cmake_minimum_required(VERSION 3.20)

# Two programs for the head's RP2350-Zero. Fetches the Pico SDK. Needs arm-none-eabi-gcc.
#   pixi run head-firmware      ->  build/head.uf2
#   pixi run neck-firmware      ->  build/neck_test.uf2
set(PICO_BOARD waveshare_rp2350_zero CACHE STRING "")
set(PICO_PLATFORM rp2350-arm-s CACHE STRING "")

include(FetchContent)
set(FETCHCONTENT_QUIET OFF)
include(../../safety-controller/firmware/pico_sdk.cmake)  # one SDK version for every board

project(head_controller C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()

add_executable(neck_test main.cpp ../core/dynamixel.cpp ../core/neck_test.cpp ../core/number.cpp)
set_source_files_properties(main.cpp ../core/dynamixel.cpp ../core/neck_test.cpp ../core/number.cpp
  PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra")
target_link_libraries(neck_test pico_stdlib hardware_uart hardware_watchdog)
robin_usb_settings(neck_test)
pico_add_extra_outputs(neck_test)

include(head.cmake)
head_program(head head.cpp)
