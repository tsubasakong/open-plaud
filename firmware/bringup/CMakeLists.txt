# SPDX-License-Identifier: MIT

cmake_minimum_required(VERSION 3.28.0)

# The card's board definition lives here, in boards/voxcard, and not in Zephyr.
list(APPEND BOARD_ROOT ${CMAKE_CURRENT_SOURCE_DIR})

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(voxcard_bringup)

target_sources(app PRIVATE src/main.c)
