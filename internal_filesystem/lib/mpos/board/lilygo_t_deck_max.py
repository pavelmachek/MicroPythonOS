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
BUFFER_SIZE = HEIGHT * WIDTH // 8

# === POWER ===
# Every device on the shared SPI bus must be deselected before the bus is used.
tft_cs = Pin(34, Pin.OUT, value=1)
sdcard_cs = Pin(48, Pin.OUT, value=1)
radio_cs = Pin(3, Pin.OUT, value=1)

# spi is needed for sdcard below
try:
    spi_bus = machine.SPI.Bus(host=2, sck=36, mosi=33, miso=47)
except Exception as error:
    logger.error("Error initializing T-Deck SPI bus: %s", error)

# === DISPLAY ===

print("fb: allocating")
_BUFFER_SIZE = BUFFER_SIZE
flags = 0
fb1 = bytearray(_BUFFER_SIZE)
fb2 = bytearray(_BUFFER_SIZE)

import mpos.ui
import lvgl as lv
import display_driver_framework
import drivers.display.gdeq031t10 as gd

class _FakeDisplayBus:
    def __init__(self, usb_dev):
        self._callback = None

    def allocate_framebuffer(self, size, flags):
        return bytearray(size)

    def free_framebuffer(self, fb):
        return None

    def init(self, *args, **kwargs):
        return None

    def tx_param(self, cmd, params=None):
        return None

    def rx_param(self, cmd, params):
        return 0

    def register_callback(self, callback):
        self._callback = callback

    def tx_color(self, cmd, data_view, x1, y1, x2, y2, rotation, last_update):
        w = x2 - x1 + 1
        h = y2 - y1 + 1
        print("tx_color: ", x1, y1, x2, y2)
        for y in range(h):
            for x in range(w):
                i = y*w+x
                if False:
                    v = data_view[i*2+1] & 0x84
                else:
                    j = i % 8
                    i = i // 8
                    v = data_view[i]
                    v = v & (0x80 >> j)
                if v > 0: v = 1
                gd.epd.pixel(x+x1,y+y1,v)
        #gd.epd.run()
	if self._callback is not None:
            self._callback()

class FakeDisplayDriver(display_driver_framework.DisplayDriver):
    def __init__(
        self,
        usb_dev,
        display_width,
        display_height,
        frame_buffer1=None,
        frame_buffer2=None,
        offset_x=0,
        offset_y=0,
        color_space=lv.COLOR_FORMAT.RGB565,  # NOQA
    ):
        super().__init__(
            data_bus=_FakeDisplayBus(usb_dev),
            display_width=display_width,
            display_height=display_height,
            frame_buffer1=frame_buffer1,
            frame_buffer2=frame_buffer2,
            offset_x=offset_x,
            offset_y=offset_y,
            color_space=color_space,  # NOQA
            _init_bus=True
        )

    def init(self, type=None):  # NOQA
        self._initilized = True

    def set_rotation(self, value):
        print("set_rotation: xxx")
        super().set_rotation(value)

    def poll(self):
        print("display: poll")

print("Driver init")
if True:
    mpos.ui.main_display = FakeDisplayDriver(
        None,
        frame_buffer1=fb1,
        frame_buffer2=fb2,
        display_width=240,
        display_height=240,
        color_space=lv.COLOR_FORMAT.I1,
    ) # triggers lv.init()

mpos.ui.main_display.set_power(True)
mpos.ui.main_display.set_backlight(100)
    
    
# === TOUCH + KEYBOARD (shared I2C bus) ===
i2c_bus = i2c.I2C.Bus(host=0, scl=14, sda=13, freq=400000, use_locks=False)
print("Have i2c bus, scan", i2c_bus.scan())

import pointer_framework

class FakePointer(pointer_framework.PointerDriver):
    def __init__(self):
        super().__init__()

    def get_touches(self):
        return []

    def get_touch_count(self):
        return 0

from mpos import InputManager

touch = None
#import drivers.indev.cst328 as cst328

# inline: cst328
# Copyright (c) 2024 - 2025 Kevin G. Schlosser



I2C_ADDR = 0x1A
BITS = 16

# 4 byte read
# PROJECT_ID = byte2 << 8 | byte3
# CHIP_TYPE = byte0 << 8 | byte1
_ID_REG = const(0xD204)

# BYTE 3:FW_MAJOR
# BYTE 2:FW_MINOR
# BYTE 1 ~ BYTE 0:FW_BUILD
# 4 byte read
# MAJOR = byte0
# MINOR = byte1
# MICRO = byte2 << 8 | byte3
_FW_VERSION_REG = const(0xD208)


_MODE_NORMAL_REG = const(0xD109)


# touch information register
# MODE_NORMAL
# BYTE0:
# BITS 0 - 3: Touch state (0x06) == touched
# BITS 4 - 7: N/A

# BYTE1, BYTE2, BYTE3
# BYTE1: BIT 7 ~ BIT 0: X high 8 bits
# BYTE2: BIT 7 ~ BIT 0: Y high 8 bits
# BYTE3: BITS 0 - 3: Y low 4 bits, BITS 4 - 7 X low 4 bits
# x = BYTE1 << 4 | BYTE3 >> 4
# y = BYTE2 << 4 | BYTE3 & 0x0F

# BYTE4:
# BITS 0 - 7: Touch pressure

# BYTE5:
# BITS 0 - 3: Finger count
# BITS 4 - 7: N/A
_TOUCH_DATA_REG = const(0xD000)
_TOUCH_STATE_MASK = const(0x0F)
_TOUCH_STATE_PRESSED = const(0x06)
_TOUCH_COUNT_MASK = const(0x0F)


class CST328(pointer_framework.PointerDriver):

    def _read_reg(self, reg, num_bytes):
        self._tx_buf[0] = reg >> 8
        self._tx_buf[1] = reg & 0xFF

        self._rx_buf[:num_bytes] = bytearray([0x00] * num_bytes)

        self._device.write_readinto(self._tx_mv[:2], self._rx_mv[:num_bytes])

    def _write_reg(self, reg, value=None):
        self._tx_buf[0] = reg >> 8
        self._tx_buf[1] = reg & 0xFF

        if value is None:
            self._device.write(self._tx_mv[:2])
        else:
            self._tx_buf[2] = value
            self._device.write(self._tx_mv[:3])

    def __init__(
        self,
        device,
        reset_pin=None,
        touch_cal=None,
        startup_rotation=pointer_framework.lv.DISPLAY_ROTATION._0,  # NOQA
        debug=False
    ):
        self._tx_buf = bytearray(3)
        self._tx_mv = memoryview(self._tx_buf)
        self._rx_buf = bytearray(6)
        self._rx_mv = memoryview(self._rx_buf)

        self._device = device

        if not isinstance(reset_pin, int):
            self._reset_pin = reset_pin
        else:
            self._reset_pin = machine.Pin(reset_pin, machine.Pin.OUT)

        if self._reset_pin:
            self._reset_pin.value(1)

        self.hw_reset()

        self._read_reg(_ID_REG, 4)
        chip_id = (self._rx_buf[0] << 8) | self._rx_buf[1]
        project_id = (self._rx_buf[2] << 8) | self._rx_buf[3]

        print(f'Chip ID: 0x{hex(chip_id)[2:].upper()}')
        print(f'Proj ID: 0x{hex(project_id)[2:].upper()}')

        self._read_reg(_FW_VERSION_REG, 4)
        version = f'{self._rx_buf[0]}.{self._rx_buf[1]}.{(self._rx_buf[2] << 8) | self._rx_buf[3]}'
        print('FW Version:', version)

        self._write_reg(_MODE_NORMAL_REG)

        self._touch_thresh = 10

        super().__init__(
            touch_cal=touch_cal, startup_rotation=startup_rotation, debug=debug
        )

    @property
    def touch_threshold(self):
        return self._touch_thresh

    @touch_threshold.setter
    def touch_threshold(self, value):
        if value < 1:
            value = 1
        elif value > 255:
            value = 255
        self._touch_thresh = value

    def hw_reset(self):
        if self._reset_pin is None:
            return

        self._reset_pin(0)
        time.sleep_ms(1)  # NOQA
        self._reset_pin(1)
        time.sleep_ms(50)  # NOQA

    def _get_coords(self):
        self._read_reg(_TOUCH_DATA_REG, 6)

        touch_count = self._rx_buf[5] & _TOUCH_COUNT_MASK
        if touch_count:
            if self._rx_buf[0] & _TOUCH_STATE_MASK == _TOUCH_STATE_PRESSED:
                state = self.PRESSED

                if self._rx_buf[4] < self._touch_thresh:
                    return None
            else:
                state = self.RELEASED

            x = (self._rx_buf[1] << 4) | (self._rx_buf[3] >> 4)
            y = (self._rx_buf[2] << 4) | (self._rx_buf[3] & 0x0F)

            return state, x, y

print("Touch init")
if True:
    try:
        print("Touch device: i2c")
        touch_device = i2c.I2C.Device(bus=i2c_bus, dev_id=0x1a, reg_bits=8)
        print("Touch device: cst")
        touch = CST328(device=touch_device, debug=True)
        print("Touch device: register")
        InputManager.register_indev(touch)
        print("Touch device: ok")
    except OSError as error:
        if __debug__: logger.debug("T-Deck CST328 not at 0x%02x: %s", touch_address, error)
if touch is None:
    logger.warning("T-Deck touch unavailable")
    print("T-Deck touch unavailable")
    indev = FakePointer()
    InputManager.register_indev(indev)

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
    
logger.info("LilyGO T-Deck%s initialized", " Max")
