#
# Driver for gdeq031t10, eink in T-Deck Max.


import time
from machine import Pin, SPI
import machine
import random


class GDeq:

    WIDTH = 240
    HEIGHT = 320
    BUFFER_SIZE = WIDTH * HEIGHT // 8

    def __init__(
        self,
        spi,
        cs=34,
        dc=35,
        rst=9,
        busy=37,
        manual_cs=True
    ):
        self.spi = spi
        self.manual_cs = manual_cs

        self.cs = Pin(cs, Pin.OUT, value=1)
        self.dc = Pin(dc, Pin.OUT)
        self.rst = Pin(rst, Pin.OUT)
        self.busy = Pin(busy, Pin.IN)

        self.fb = bytearray([0xFF] * self.BUFFER_SIZE)

    # --------------------------------------------------
    # Chip select
    # Comment out / disable manual CS if managed by SPI
    # --------------------------------------------------

    def _select(self):
        if self.manual_cs:
            self.cs.value(0)

    def _deselect(self):
        if self.manual_cs:
            self.cs.value(1)

    # --------------------------------------------------
    # SPI communication
    # --------------------------------------------------

    def command(self, cmd):
        self._select()
        try:
            self.dc.value(0)
            self.spi.write(bytes([cmd]))
        finally:
            self._deselect()

    def data(self, value):
        self._select()
        try:
            self.dc.value(1)
            self.spi.write(bytes([value]))
        finally:
            self._deselect()

    def data_buffer(self, buf):
        self._select()
        try:
            self.dc.value(1)
            self.spi.write(buf)
        finally:
            self._deselect()

    # --------------------------------------------------
    # Hardware
    # --------------------------------------------------

    def reset(self):
        self.rst.value(1)
        time.sleep_ms(20)
        self.rst.value(0)
        time.sleep_ms(10)
        self.rst.value(1)
        time.sleep_ms(20)

    def wait_busy(self, timeout=10):
        start = time.ticks_ms()

        while self.busy.value() == 1:
            if time.ticks_diff(time.ticks_ms(), start) > timeout * 1000:
                raise RuntimeError("EPD BUSY timeout")

            time.sleep_ms(10)

    # --------------------------------------------------
    # Initialization
    # --------------------------------------------------

    def init(self):
        self.reset()

        self.command(0x00)
        self.data(0x1E)
        self.data(0x0D)

        time.sleep_ms(1)

        self.command(0x00)
        self.data(0x1F)
        self.data(0x0D)

        print("EPD initialized")

    # --------------------------------------------------
    # Display controller
    # --------------------------------------------------

    def write_screen_buffer(self, command, value=0xFF):
        self.command(command)

        buf = bytes([value]) * self.BUFFER_SIZE
        self.data_buffer(buf)

    def power_on(self):
        self.command(0x04)
        self.wait_busy(10)

    def power_off(self):
        self.command(0x02)
        self.wait_busy(10)
        print("EPD powered off")

    def hibernate(self):
        self.power_off()

        self.command(0x07)
        self.data(0xA5)

        print("EPD in deep sleep")

    def wake(self):
        self.rst.value(0)
        time.sleep_ms(200)
        self.rst.value(1)
        time.sleep_ms(200)

        self.init()
        print("EPD awake and initialized")

    def refresh(self):
        self.command(0x50)
        self.data(0x97)

        self.power_on()

        self.command(0x12)
        self.wait_busy(30)

    def clear(self, value=0xFF):
        self.write_screen_buffer(0x10, value)
        self.write_screen_buffer(0x13, value)

        self.refresh()
        print("Display cleared")

    # --------------------------------------------------
    # Framebuffer
    # 1 bit per pixel
    # 1 = white, 0 = black
    # --------------------------------------------------

    def pixel(self, x, y, color):
        if x < 0 or x >= self.WIDTH:
            return

        if y < 0 or y >= self.HEIGHT:
            return

        index = y * (self.WIDTH // 8) + x // 8
        mask = 0x80 >> (x & 7)

        if color:
            self.fb[index] |= mask
        else:
            self.fb[index] &= ~mask

    def fill(self, color):
        value = 0xFF if color else 0x00
        self.fb[:] = bytes([value]) * len(self.fb)

    def rect(self, x, y, w, h, color):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.pixel(xx, yy, color)

    def random_rect(self, x, y, w, h):
        for yy in range(y, y + h):
            white_chance = 1.0 - (yy - y) / max(1, h - 1)

            for xx in range(x, x + w):
                color = 1 if random.random() < white_chance else 0
                self.pixel(xx, yy, color)
    # --------------------------------------------------
    # Framebuffer transfer
    # --------------------------------------------------

    def display(self):
        self.write_screen_buffer(0x10, 0xFF)

        self.command(0x13)
        self.data_buffer(self.fb)

        self.refresh()
        print("Framebuffer displayed")

    # --------------------------------------------------
    # Convenience methods
    # --------------------------------------------------

    def begin(self):
        self.wake()

    def end(self):
        self.power_off()

    def run(self):
        self.wake()
        self.display()
        self.power_off()


# ======================================================
# Hardware setup
# ======================================================

sd_cs = Pin(48, Pin.OUT, value=1)
lora_cs = Pin(3, Pin.OUT, value=1)

spi_bus = machine.SPI.Bus(host=2, sck=36, mosi=33, miso=47)
spi = SPI.Device(spi_bus=spi_bus, cs=34, freq=10_000_000)

epd = GDeq(spi)

# ======================================================
# Example
# ======================================================

if False:
    epd.fill(1)
    epd.rect(140, 30, 40, 180, 0)
    epd.rect(60, 100, 200, 40, 0)
else:
    epd.random_rect(0, 0, 240, 320)

epd.run()

