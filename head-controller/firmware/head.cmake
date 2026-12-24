# The head's program. Shared by the firmware and the emulator.
set(HEAD_CORE ${CMAKE_CURRENT_LIST_DIR}/../core)
set(HEAD_HERE ${CMAKE_CURRENT_LIST_DIR})
file(GLOB HEAD_SOURCES ${HEAD_CORE}/*.cpp)
list(REMOVE_ITEM HEAD_SOURCES ${HEAD_CORE}/neck_test.cpp ${HEAD_CORE}/number.cpp)

function(head_program name main)
  add_executable(${name} ${main} ${HEAD_SOURCES})
  target_compile_options(${name} PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-Wall -Wextra>)
  target_include_directories(${name} PRIVATE ${HEAD_HERE})
  target_link_libraries(${name} pico_stdlib hardware_adc hardware_dma hardware_pio hardware_pwm hardware_uart
    hardware_watchdog)
  pico_generate_pio_header(${name} ${HEAD_HERE}/../../safety-controller/firmware/lights.pio)
  robin_usb_settings(${name})
  pico_add_extra_outputs(${name})
endfunction()
