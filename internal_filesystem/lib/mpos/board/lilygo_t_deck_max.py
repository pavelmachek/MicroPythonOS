# LilyGO T-Deck Max / T-Deck Pro: ESP32-S3 (16 MB flash, 8 MB octal PSRAM),
#
# Adapted from lilygo_t_deck.py by Pavel Machek.


import logging
import time

import machine
from machine import SPI, Pin
import lcd_bus
import lvgl as lv
import i2c

import mpos.ui
from mpos import AudioManager, BatteryManager, InputManager

print("Hello Pavel, this is T-Deck")

logger = logging.getLogger(__name__)

WIDTH = 240
HEIGHT = 320
# 45 landscape lines (28800 bytes). Both buffers are internal DMA RAM, which app
# threads' stacks also need: a quarter screen each (38400) left too little.
# FIXME
BUFFER_SIZE = HEIGHT * 2

# === POWER ===
# Every device on the shared SPI bus must be deselected before the bus is used.
tft_cs = Pin(34, Pin.OUT, value=1)
# This has a problem...? invalid pin.
sdcard_cs = Pin(48, Pin.OUT, value=1)
radio_cs = Pin(3, Pin.OUT, value=1)

# === DISPLAY ===
if False:
    try:
        spi_bus = machine.SPI.Bus(host=2, sck=36, mosi=33, miso=47)
    except Exception as error:
        logger.error("Error initializing T-Deck SPI bus: %s", error)

    display_bus = lcd_bus.SPIBus(spi_bus=spi_bus, dc=35, cs=34, freq=80000000)
    fb1 = display_bus.allocate_framebuffer(BUFFER_SIZE, lcd_bus.MEMORY_INTERNAL | lcd_bus.MEMORY_DMA)
    fb2 = display_bus.allocate_framebuffer(BUFFER_SIZE, lcd_bus.MEMORY_INTERNAL | lcd_bus.MEMORY_DMA)
    display = None
    mpos.ui.main_display = display
    #display.init(st7789.PROFILE_GENERIC)
    #display.set_power(True)
    #display.set_backlight(100)

# === TOUCH + KEYBOARD (shared I2C bus) ===
i2c_bus = i2c.I2C.Bus(host=0, scl=14, sda=13, freq=400000, use_locks=False)
print("Have i2c bus, scan", i2c_bus.scan())

touch = None
if False:
    try:
        touch_device = i2c.I2C.Device(bus=i2c_bus, dev_id=touch_address, reg_bits=16)
        product_id = bytearray(4)
        touch = gt911.GT911(device=touch_device, startup_rotation=lv.DISPLAY_ROTATION._180, debug=False)
        InputManager.register_indev(touch)
        break
    except OSError as error:
        if __debug__: logger.debug("T-Deck GT911 not at 0x%02x: %s", touch_address, error)
if touch is None:
    logger.warning("T-Deck touch unavailable")

#display.set_rotation(lv.DISPLAY_ROTATION._90)  # landscape, keyboard below the screen

#keyboard.set_group(lv.group_get_default())
#InputManager.register_indev(keyboard, button_keys=(lv.KEY.ENTER, lv.KEY.ESC))


# === SD CARD (shares the display's SPI bus) ===
try:
    from mpos import SDCardManager
    SDCardManager.init(spi_bus=spi_bus, cs_pin=48)
except Exception as error:
    logger.warning("T-Deck SD card init failed: %s", error)

logger.info("LilyGO T-Deck%s initialized", " Max")
