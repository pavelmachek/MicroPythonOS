# LilyGO T-Deck Max / T-Deck Pro: ESP32-S3 (16 MB flash, 8 MB octal PSRAM),
#
# Adapted from lilygo_t_deck.py by Pavel Machek.

"""
import drivers.display.gdeq031t10 as gd
gd.epd.run()
"""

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
USE_I1 = False
if USE_I1:
    BUFFER_SIZE = HEIGHT * WIDTH // 8
else: # rgb565
    BUFFER_SIZE = HEIGHT * WIDTH * 2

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
import random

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
                if USE_I1: # i1
                    j = i % 8
                    i = i // 8
                    v = data_view[i]
                    v = v & (0x80 >> j)
                elif False: # rgb565
                    v = data_view[i*2+1] >> 3
                    if random.random() * 32 > v:
                        v = 0
                else:
                    v = data_view[i*2+1] & 7
                    if random.random() * 6 > v:
                        v = 0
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
    cs = color_space=lv.COLOR_FORMAT.RGB565
    if USE_I1:
        cs = color_space=lv.COLOR_FORMAT.I1
    mpos.ui.main_display = FakeDisplayDriver(
        None,
        frame_buffer1=fb1,
        frame_buffer2=fb2,
        display_width=WIDTH,
        display_height=HEIGHT,
        color_space=cs,
    ) # triggers lv.init()

mpos.ui.main_display.set_power(True)
mpos.ui.main_display.set_backlight(100)
    
    
# === TOUCH + KEYBOARD (shared I2C bus) ===
i2c_bus = i2c.I2C.Bus(host=0, scl=14, sda=13, freq=400000, use_locks=False)
print("Have i2c bus, scan", i2c_bus.scan())

class XL9555:
    INPUT_PORT_0  = 0x00
    INPUT_PORT_1  = 0x01
    OUTPUT_PORT_0 = 0x02
    OUTPUT_PORT_1 = 0x03
    POLARITY_0    = 0x04
    POLARITY_1    = 0x05
    CONFIG_0      = 0x06
    CONFIG_1      = 0x07

    def __init__(self, bus, addr=0x20):
        self.dev = i2c.I2C.Device(bus=bus, dev_id=addr, reg_bits=8)

    def read_reg(self, reg):
        return self.dev.read_mem(reg, 1)[0]

    def write_reg(self, reg, value):
        self.dev.write_mem(reg, bytes([value & 0xFF]))

    def pin_mode(self, pin, mode):
        reg = self.CONFIG_0 if pin < 8 else self.CONFIG_1
        bit = pin % 8

        value = self.read_reg(reg)

        if mode == "input":
            value |= (1 << bit)
        else:
            value &= ~(1 << bit)

        self.write_reg(reg, value)

    def digital_write(self, pin, value):
        reg = self.OUTPUT_PORT_0 if pin < 8 else self.OUTPUT_PORT_1
        bit = pin % 8

        current = self.read_reg(reg)

        if value:
            current |= (1 << bit)
        else:
            current &= ~(1 << bit)

        self.write_reg(reg, current)

    def digital_read(self, pin):
        reg = self.INPUT_PORT_0 if pin < 8 else self.INPUT_PORT_1
        bit = pin % 8

        return (self.read_reg(reg) >> bit) & 1

xl = XL9555(i2c_bus)
# Disable reset for touchscreen
i2c_bus.writeto_mem(0x20, 6, b'\0\0')
i2c_bus.writeto_mem(0x20, 2, b'\x80\x02')

print("XL9555 CONFIG0:", hex(xl.read_reg(0x06)))
print("XL9555 CONFIG1:", hex(xl.read_reg(0x07)))
print("XL9555 OUTPUT0:", hex(xl.read_reg(0x02)))

    
import pointer_framework

class FakePointer(pointer_framework.PointerDriver):
    def __init__(self):
        super().__init__()

    def get_touches(self):
        return []

    def get_touch_count(self):
        return 0

from mpos import InputManager

class CST3530(pointer_framework.PointerDriver):

    _TOUCH_DATA_REG = 0xD0070000

    def __init__(
        self,
        device,
        bus, # FIXME: this is a hack
        reset_pin=None,
        touch_cal=None,
        startup_rotation=pointer_framework.lv.DISPLAY_ROTATION._0,
        debug=False
    ):
        super().__init__(
            touch_cal=touch_cal,
            startup_rotation=startup_rotation,
            debug=debug
        )

        self.device = device
        self.bus = bus
        self._rx_buf = bytearray(9)
        self.debug = debug

    def _read_reg(self, command, length):
        cmd = bytes([
            (command >> 24) & 0xFF,
            (command >> 16) & 0xFF,
            (command >> 8) & 0xFF,
            command & 0xFF
        ])

        self.bus.writeto(0x1A, cmd)
        time.sleep_ms(5)

        return self.bus.readfrom(0x1A, length)

    def _get_coords(self):
        nothing = self.RELEASED, 0, 0
        try:
            d = self._read_reg(self._TOUCH_DATA_REG, 9)

            checksum = (0x55 + sum(d[4:9])) & 0xFFFF
            received = d[0] | (d[1] << 8)

            ok = checksum == received
            if not ok:
                return nothing

            if d[2] != 0xff:
                return nothing

            if d[3] != 0x01:
                return nothing

            if d[8] != 0x20:
                return nothing

            x = d[4] | ((d[7] & 0x0F) << 8)
            y = d[5] | ((d[7] & 0xF0) << 4)

            if self.debug:
                print(
                    " ".join("%02X" % b for b in d),
                    "%-3s" % ("ok" if ok else "BAD"),
                    "%5d %5d" % (x, y)
                )

            return self.PRESSED, x, y

        except Exception as e:
            if self.debug:
                print("CST3530:", e)
            return nothing

touch = None
print("Touch init")
if True:
    try:
        print("Touch device: i2c")
        touch_device = i2c.I2C.Device(bus=i2c_bus, dev_id=0x1a, reg_bits=16)
        print("Touch device: cst")
        touch = CST3530(device=touch_device, bus=i2c_bus, debug=True)
        print("Touch device: register")
        InputManager.register_indev(touch)
        print("Touch device: ok")
    except OSError as error:
        if __debug__: logger.debug("T-Deck CST3530 not at 0x%02x: %s", touch_address, error)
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
CST3530 / CST328	0x1A	Capacitive touchscreen			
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
