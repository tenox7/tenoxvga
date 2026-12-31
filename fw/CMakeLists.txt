cmake_minimum_required(VERSION 3.13)
set(PICO_PLATFORM rp2040)
set(PICO_BOARD tenoxvga2)
set(PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/boards)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(tenoxvga2 C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

# FPGA bitstreams (make -C ../fpga), linked into the firmware
set(BITDIR ${CMAKE_CURRENT_LIST_DIR}/../fpga/build)
foreach(m 0 1 2 3 4)
    if(NOT EXISTS ${BITDIR}/top_mode${m}.bit)
        message(FATAL_ERROR "missing ${BITDIR}/top_mode${m}.bit: build the FPGA first (make -C fpga)")
    endif()
    list(APPEND BITS ${BITDIR}/top_mode${m}.bit)
endforeach()
configure_file(src/bitstreams.S.in ${CMAKE_BINARY_DIR}/bitstreams.S @ONLY)
set_source_files_properties(${CMAKE_BINARY_DIR}/bitstreams.S PROPERTIES OBJECT_DEPENDS "${BITS}")

add_executable(tenoxvga2
    src/main.c src/fpga.c src/si5351.c src/genlock.c src/edid.c src/modes.c src/settings.c
    ${CMAKE_BINARY_DIR}/bitstreams.S)
target_compile_options(tenoxvga2 PRIVATE -Wall -Wextra -Wno-unused-parameter)
target_link_libraries(tenoxvga2 pico_stdlib hardware_spi hardware_i2c hardware_adc hardware_flash
    hardware_watchdog)
pico_enable_stdio_usb(tenoxvga2 1)
pico_enable_stdio_uart(tenoxvga2 1)
pico_add_extra_outputs(tenoxvga2)
