cmake_minimum_required(VERSION 3.20)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(roadvision_native)
set(core ${CMAKE_CURRENT_SOURCE_DIR}/../firmware_c)
set(proto ${CMAKE_CURRENT_SOURCE_DIR}/../../protocol)
target_include_directories(app PRIVATE ${core}/include ${proto})
target_sources(app PRIVATE src/main.c ${proto}/hazard_packet.c
  ${core}/src/hud_renderer.c ${core}/src/thermal_guard.c ${core}/src/als_dimmer.c
  ${core}/src/sotif_fsm.c ${core}/src/watchdog.c ${core}/src/ota.c ${core}/src/crash_sos.c)
