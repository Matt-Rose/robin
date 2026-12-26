# The Pico SDK at a fixed version, and the USB settings. Shared by the firmware and the emulator.
if(NOT PICO_SDK_PATH AND DEFINED ENV{PICO_SDK_PATH})
  set(PICO_SDK_PATH $ENV{PICO_SDK_PATH})
endif()
if(NOT PICO_SDK_PATH)
  FetchContent_Declare(pico_sdk GIT_REPOSITORY https://github.com/raspberrypi/pico-sdk
    GIT_TAG 2.3.1 GIT_SHALLOW TRUE GIT_SUBMODULES lib/tinyusb SOURCE_SUBDIR none)
  FetchContent_MakeAvailable(pico_sdk)
  set(PICO_SDK_PATH ${pico_sdk_SOURCE_DIR})
endif()
include(${PICO_SDK_PATH}/pico_sdk_init.cmake)

# Another number after the target: how many bytes can wait for the USB host.
function(robin_usb_settings target)
  set(waiting 256)  # the default, 64, can't hold one status message
  if(ARGC GREATER 1)
    set(waiting ${ARGV1})
  endif()
  pico_enable_stdio_usb(${target} 1)
  pico_enable_stdio_uart(${target} 0)
  target_compile_definitions(${target} PRIVATE
    PICO_STDIO_USB_STDOUT_TIMEOUT_US=1000      # default is 500 ms, ten times the watchdog
    PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS=0
    CFG_TUD_CDC_TX_BUFSIZE=${waiting}
    CFG_TUD_CDC_RX_BUFSIZE=256
    PICO_STACK_SIZE=0x1000
    PICO_CORE1_STACK_SIZE=0x1000)
endfunction()
