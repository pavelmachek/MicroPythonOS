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
time.sleep(5)
print("Boot delay, prints should now work")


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

"""
ES8311			0x18	Audio codec (ADC/DAC)
CST3530 / CST328	0x1A	Capacitive touchscreen			lvgl_micropython/api_drivers/common_api_drivers/indev/cst328.py
XL9555			0x20	16-bit GPIO expander
BHI260AP		0x28	AI IMU (accelerometer/gyroscope)
TCA8418			0x34	Keyboard matrix controller
BQ27220			0x55	Battery fuel gauge
DRV2605			0x5A	Haptic motor controller			./internal_filesystem/lib/drivers/haptic/drv2605.py
SY6970			0x6A	Battery charger / power management
"""

# Battery

b = i2c.I2C.Device(bus=i2c_bus, dev_id=0x55, reg_bits=8)
print(b.read_mem(6, 2))
print(b.read_mem(8, 2))

class Bq27220:
    def __init__(self, bus):
        self.dev = i2c.I2C.Device(bus=bus, dev_id=0x55, reg_bits=8)

    def reg(self, a):
        d = self.dev.read_mem(a, 2)
        return d[0] + 256*d[1]

    def get_voltage(self): return self.reg(8) / 1000.
    def get_temperature(self): return (self.reg(6) - 2730) / 10.

    def summary(self):
        print("Voltage", self.get_voltage())
        print("Temperature", self.get_temperature())

Bq27220(i2c_bus).summary()

class Tca8418:
    ADDR = 0x34

    CFG = 0x01
    INT_STAT = 0x02
    KEY_LCK_EC = 0x03
    KP_GPIO1 = 0x1D
    KP_GPIO2 = 0x1E
    KP_GPIO3 = 0x1F
    KEY_EVENT_A = 0x04

    def __init__(self, bus):
        self.dev = i2c.I2C.Device(bus=bus, dev_id=self.ADDR, reg_bits=8)

    def reg(self, a):
        return self.dev.read_mem(a, 1)[0]

    def set_reg(self, a, v):
        self.dev.write_mem(a, bytes([v]))

    def get_cfg(self):
        return self.reg(self.CFG)

    def get_int_stat(self):
        return self.reg(self.INT_STAT)

    def get_key_count(self):
        return self.reg(self.KEY_LCK_EC) & 0x0F

    def get_key_event(self):
        return self.reg(self.KEY_EVENT_A)

    def get_gpio(self):
        return [
            self.reg(self.KP_GPIO1),
            self.reg(self.KP_GPIO2),
            self.reg(self.KP_GPIO3)
        ]

    def init(self):
        # Select R0-R3 and C0-C9
        self.set_reg(self.KP_GPIO1, 0x0F)
        self.set_reg(self.KP_GPIO2, 0xFF)
        self.set_reg(self.KP_GPIO3, 0x03)

        # Enable keypad events
        self.set_reg(self.CFG, self.get_cfg() | 0x01)

        # Clear pending interrupts (write 1 to clear)
        self.set_reg(self.INT_STAT, 0x03)

    def summary(self):
        print("CFG:", hex(self.get_cfg()))
        print("INT_STAT:", hex(self.get_int_stat()))
        print("KEY_COUNT:", self.get_key_count())
        print("KP_GPIO:", [hex(v) for v in self.get_gpio()])

    def run(self):
        while True:
            v = self.reg(4)
            if v == 0:
                return
            print("Have key down", v&128, "key", v&127)

d = Tca8418(i2c_bus)
d.init()
d.summary()
d.run()
print("You can now try typing")
time.sleep(10)
d.run()

import drivers.display.gdeq031t10
    
logger.info("LilyGO T-Deck%s initialized", " Max")
