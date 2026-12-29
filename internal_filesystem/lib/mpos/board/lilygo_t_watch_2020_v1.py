# T-Watch-2020 v1 -- esp32 classic watch
#
# Manufacturer's website is no longer available
#
# Hardware is quite similar to lilygo_t_watch_s3_plus (with different
# soc and different pinout). Adapted by Pavel Machek.

import logging

logger = logging.getLogger(__name__)

if __debug__: logger.debug("lilygo_t_watch_2020_v1.py initialization")

print("Hello Pavel, from 2020_v1")

import mpos
from machine import I2C, Pin, SPI
import micropython
from mpos import IRManager
from mpos.imu.constants import IMU_I2C_TIMEOUT_US

# AXP202 configuration
AXP202_ADDRESS = 0x35
AXP202_LDO234_DC23_CTL = 0x12

# Power channel definitions
AXP202_LDO2 = 2
AXP202_DCDC3 = 1

class AXP202:
    def __init__(self, i2c):
        self.i2c = i2c
        self.address = AXP202_ADDRESS

    def read_byte(self, reg):
        return self.i2c.readfrom_mem(self.address, reg, 1)[0]

    def write_byte(self, reg, value):
        self.i2c.writeto_mem(
            self.address,
            reg,
            bytes([value & 0xFF])
        )

    def enablePower(self, channel):
        data = self.read_byte(AXP202_LDO234_DC23_CTL)
        data |= (1 << channel)
        self.write_byte(AXP202_LDO234_DC23_CTL, data)

    def clearIRQ(self):
        # AXP202 interrupt status registers: 0x48–0x4C
        for reg in range(0x48, 0x4D):
            self.write_byte(reg, 0xFF)


# FIXME
#IRManager.txPin = Pin(2, Pin.OUT, value=0) # don't leave default high because it drains current!

from mpos import BatteryManager
# i2c works -- verified by rtc
m_i2c = I2C(0,scl=Pin(22), sda=Pin(21))

# Init power management, enable power to screen
axp = AXP202(m_i2c)

axp.enablePower(AXP202_LDO2)
axp.enablePower(AXP202_DCDC3)

axp.clearIRQ()

# FIXME?
#pmu_int = Pin(21, Pin.IN, Pin.PULL_UP)
#pmu_int.irq(trigger=Pin.IRQ_FALLING, handler=_handle_pmu_irq)





if __debug__: logger.debug("BMA423 IMU init")
from mpos import SensorManager
#SensorManager.init(m_i2c, address=0x19, mounted_position=SensorManager.FACING_EARTH)


spi_bus = SPI.Bus(host=2,mosi=19,sck=18)

import lcd_bus
display_bus = lcd_bus.SPIBus(
    spi_bus=spi_bus,
    freq=40000000,
    dc=27,
    cs=5,
)

print("fb: allocating")
_BUFFER_SIZE = const(28800)
flags = 0
if False:
    flags = lcd_bus.MEMORY_INTERNAL | lcd_bus.MEMORY_DMA
    fb1 = display_bus.allocate_framebuffer(_BUFFER_SIZE, flags)
    fb2 = display_bus.allocate_framebuffer(_BUFFER_SIZE, flags)
fb1 = bytearray(_BUFFER_SIZE)
fb2 = bytearray(_BUFFER_SIZE)

import mpos.ui
import lvgl as lv
import display_driver_framework

STATE_HIGH = display_driver_framework.STATE_HIGH
STATE_LOW = display_driver_framework.STATE_LOW
STATE_PWM = display_driver_framework.STATE_PWM

BYTE_ORDER_RGB = display_driver_framework.BYTE_ORDER_RGB
BYTE_ORDER_BGR = display_driver_framework.BYTE_ORDER_BGR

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
        if color_space != lv.COLOR_FORMAT.RGB565:  # NOQA
            raise ValueError("FakeDisplayDriver only supports RGB565")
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
        color_space=lv.COLOR_FORMAT.RGB565,
    ) # triggers lv.init()
else:
    import drivers.display.st7789 as st7789
    mpos.ui.main_display = st7789.ST7789(
        data_bus=display_bus,
        frame_buffer1=fb1,
        frame_buffer2=fb2,
        display_width=240,
        display_height=240,
        color_space=lv.COLOR_FORMAT.RGB565,
        color_byte_order=st7789.BYTE_ORDER_BGR,
        rgb565_byte_swap=True,
        backlight_pin=12,
        backlight_on_state=st7789.STATE_PWM,
        offset_y=80
    ) # triggers lv.init()
    mpos.ui.main_display.init(st7789.PROFILE_LEGACY)
mpos.ui.main_display.set_power(True)
mpos.ui.main_display.set_backlight(100)

import i2c
import drivers.indev.ft6x36 as ft6x36
touch_i2c_bus = i2c.I2C.Bus(host=1, sda=23, scl=32, freq=400000, use_locks=False)
touch_dev = i2c.I2C.Device(bus=touch_i2c_bus, dev_id=ft6x36.I2C_ADDR, reg_bits=ft6x36.BITS)
import pointer_framework

class FakePointer(pointer_framework.PointerDriver):
    def __init__(self):
        super().__init__()

    def get_touches(self):
        return []

    def get_touch_count(self):
        return 0

if False:
    indev = ft6x36.FT6x36(touch_dev, startup_rotation=pointer_framework.lv.DISPLAY_ROTATION._180)
else:
    indev = FakePointer()
from mpos import InputManager
InputManager.register_indev(indev)

mpos.ui.main_display.set_rotation(lv.DISPLAY_ROTATION._180)

# RTC
import drivers.rtc.pcf8563 as pcf8563
rtc = pcf8563.PCF8563(m_i2c)
dt = rtc.datetime() # Get datetime tuple from PCF8563: (year, month, day, wday, hour, min, sec)
if __debug__: logger.debug("Datetime from RTC chip:", dt)
# machine.RTC expects 8-tuple: (year, month, day, weekday, hour, minute, second, subsecond) so need to set subsecond
rtc_tuple = (dt[0], dt[1], dt[2], dt[3], dt[4], dt[5], dt[6], 0)
from machine import RTC
RTC().datetime(rtc_tuple)
from mpos import TimeZone
TimeZone.rtc = rtc
# Would be good to also do this:
# rtc.setClockOutput(SensorPCF8563::CLK_DISABLE);   //Disable clock output to conserve backup battery power

if __debug__: logger.debug("lilygo_t_watch_2020_v1.py finished")
