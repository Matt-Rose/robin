cmake_minimum_required(VERSION 3.20)

# The real main.cpp and core, built for the older RP2040 that the emulator understands.
set(PICO_BOARD pico)
include(FetchContent)
include(../firmware/pico_sdk.cmake)
project(emulated C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()

# For its copy of the RP2040's boot ROM. The emulator itself comes from npm.
FetchContent_Declare(rp2040js GIT_REPOSITORY https://github.com/wokwi/rp2040js
  GIT_TAG f51207d8992266da29100434d5bd8d0aee61146d SOURCE_SUBDIR none)
FetchContent_MakeAvailable(rp2040js)

add_executable(emulated ../firmware/main.cpp fake_sensors.cpp
  ../core/controller.cpp ../core/protocol.cpp ../core/lights.cpp ../core/memory.cpp ../core/ahead.cpp ../core/relay.cpp)
target_include_directories(emulated PRIVATE ../firmware)
target_link_libraries(emulated pico_stdlib pico_multicore pico_rand hardware_adc hardware_uart hardware_watchdog hardware_pio)
pico_generate_pio_header(emulated ${CMAKE_CURRENT_LIST_DIR}/../firmware/lights.pio)
robin_usb_settings(emulated)
pico_add_bin_output(emulated)
