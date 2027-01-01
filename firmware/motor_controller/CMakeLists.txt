# ESP32 motor controller firmware for the robot-update project.
cmake_minimum_required(VERSION 3.16)

# Firmware version. The update agent reads this to know what is installed.
set(PROJECT_VER "1.0.0")

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(motor_controller)
