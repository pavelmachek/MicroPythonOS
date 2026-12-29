import logging

logger = logging.getLogger(__name__)

if __debug__: logger.debug("unihiker_k10.py initialization")

# Hardware initialization for DFRobot UniHiker K10 (ESP32-S3)
# Product page: https://www.dfrobot.com/product-2676.html
# Display: ILI9341 2.0" TFT 240x320 SPI
# IO expander: XL9535 (I2C 0x20) — controls backlight and buttons
# No touchscreen; two physical buttons (BTN_A and BTN_B)

print("FIXME: deleted to save space")
