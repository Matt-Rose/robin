# The bench Pico's program. Shared by the firmware and the emulator, which run the same chip.
set(BENCH_HERE ${CMAKE_CURRENT_LIST_DIR})

function(bench_program name main)
  add_executable(${name} ${main} ${BENCH_HERE}/../core/bench.cpp ${BENCH_HERE}/../../safety-controller/core/protocol.cpp)
  target_compile_options(${name} PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-Wall -Wextra>)
  target_include_directories(${name} PRIVATE ${BENCH_HERE})
  target_link_libraries(${name} pico_stdlib hardware_adc hardware_dma hardware_uart hardware_watchdog)
  robin_usb_settings(${name} 32768)  # a third of a second of readings, for a Mac that's busy
  pico_add_extra_outputs(${name})
endfunction()
