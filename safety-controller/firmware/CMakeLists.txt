cmake_minimum_required(VERSION 3.20)

# Fetches the Pico SDK and ST's sensor drivers at fixed versions. Needs arm-none-eabi-gcc.
#   cmake -B build -G Ninja && cmake --build build      ->  build/safety_controller.uf2
set(PICO_BOARD pico2 CACHE STRING "")
set(PICO_PLATFORM rp2350-arm-s CACHE STRING "")

include(FetchContent)
set(FETCHCONTENT_QUIET OFF)
include(pico_sdk.cmake)

project(safety_controller C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()

# SOURCE_SUBDIR names nothing on purpose: we want the files, not their Arduino build.
FetchContent_Declare(vl53l5cx GIT_REPOSITORY https://github.com/stm32duino/VL53L5CX
  GIT_TAG e904f764c1bdd2c35032cb4e9f9bbfdd94329865 SOURCE_SUBDIR none)
FetchContent_Declare(vl53l4cd GIT_REPOSITORY https://github.com/stm32duino/VL53L4CD
  GIT_TAG b6ed0e21735ccd0f220cd8f35cf896f9e11d463d SOURCE_SUBDIR none)
FetchContent_MakeAvailable(vl53l5cx vl53l4cd)

add_executable(safety_controller
  main.cpp sensors.cpp port/st_port.cpp
  ../core/controller.cpp ../core/protocol.cpp ../core/lights.cpp ../core/memory.cpp ../core/ahead.cpp ../core/relay.cpp
  ${vl53l5cx_SOURCE_DIR}/src/vl53l5cx_api.cpp
  ${vl53l4cd_SOURCE_DIR}/src/vl53l4cd_api.cpp)
target_include_directories(safety_controller PRIVATE port)
target_include_directories(safety_controller SYSTEM PRIVATE
  ${vl53l5cx_SOURCE_DIR}/src ${vl53l4cd_SOURCE_DIR}/src)
set_source_files_properties(main.cpp sensors.cpp PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra")
# As strict as `check`, because this is GCC: it warns of things that a Mac's Clang doesn't.
set_source_files_properties(../core/controller.cpp ../core/protocol.cpp ../core/lights.cpp ../core/memory.cpp ../core/ahead.cpp ../core/relay.cpp
  PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra;-Wconversion;-Wno-sign-conversion;-Werror")

target_link_libraries(safety_controller pico_stdlib pico_multicore pico_rand hardware_adc hardware_i2c hardware_uart hardware_watchdog hardware_pio)
pico_generate_pio_header(safety_controller ${CMAKE_CURRENT_LIST_DIR}/lights.pio)
robin_usb_settings(safety_controller)

# Off: new firmware needs a hand on the BOOTSEL button, so the Pi can't replace the thing that
# limits it. Turn on while developing at the bench.
option(FLASH_OVER_USB "Let the USB host reboot the Pico into its bootloader" OFF)
if(NOT FLASH_OVER_USB)
  target_compile_definitions(safety_controller PRIVATE
    PICO_STDIO_USB_ENABLE_RESET_VIA_BAUD_RATE=0
    PICO_STDIO_USB_ENABLE_RESET_VIA_VENDOR_INTERFACE=0)
endif()
pico_add_extra_outputs(safety_controller)
