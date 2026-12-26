# SPDX-License-Identifier: MIT

# Nordic's own processor files describe several blocks at one address (power@5000 and clock@5000, for example).
# Same setting as Zephyr's nrf5340dk board.
list(APPEND EXTRA_DTC_FLAGS "-Wno-unique_unit_address_if_enabled")
