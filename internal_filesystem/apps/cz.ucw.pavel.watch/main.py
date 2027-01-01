
import lvgl as lv
import time
import math

from mpos import Activity, BatteryManager


# --------------------------------
# CONFIGURATION
# --------------------------------

LATITUDE = 50.0755
LONGITUDE = 14.4378

# Display colors
BG = 0x080B10
WHITE = 0xF4F6FA
GREY = 0x8995A5
ORANGE = 0xF6B76A

print("main is being imported")

# --------------------------------
# SOLAR CALCULATIONS
# --------------------------------

def solar_event(year, month, day, sunrise=True):

    # Day of year
    days = [31, 28, 31, 30, 31, 30,
            31, 31, 30, 31, 30, 31]

    if year % 4 == 0:
        days[1] = 29

    n = day
    for i in range(month - 1):
        n += days[i]

    # Fractional year
    gamma = 2 * math.pi / 365 * (n - 1)

    # Equation of time (minutes)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )

    # Solar declination
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )

    lat = math.radians(LATITUDE)

    cos_hour = (
        -math.tan(lat) * math.tan(decl)
    )

    # Polar day/night
    if cos_hour > 1 or cos_hour < -1:
        return None

    hour_angle = math.degrees(math.acos(cos_hour))

    # UTC sunrise or sunset
    if sunrise:
        utc_minutes = (
            720 - 4 * (LONGITUDE + hour_angle) - eqtime
        )
    else:
        utc_minutes = (
            720 - 4 * (LONGITUDE - hour_angle) - eqtime
        )

    # Determine local UTC offset, including DST
    utc_now = time.time()

    local_offset = (
        time.mktime(time.localtime(utc_now))
        - time.mktime(time.gmtime(utc_now))
    ) / 60

    local_minutes = utc_minutes + local_offset

    return int(local_minutes) % 1440


def next_solar_event():

    now = time.localtime()

    sunrise = solar_event(
        now[0], now[1], now[2], True
    )

    sunset = solar_event(
        now[0], now[1], now[2], False
    )

    current = now[3] * 60 + now[4]

    if sunrise is None or sunset is None:
        return "--:--", "NO SUN EVENT"

    if current < sunrise:
        event = sunrise
        name = "SUNRISE"
    elif current < sunset:
        event = sunset
        name = "SUNSET"
    else:
        # Tomorrow's sunrise
        tomorrow = time.localtime(
            time.mktime((
                now[0], now[1], now[2] + 1,
                12, 0, 0, 0, 0
            ))
        )

        event = solar_event(
            tomorrow[0],
            tomorrow[1],
            tomorrow[2],
            True
        )

        name = "SUNRISE"

    if event is None:
        return "--:--", name

    return "{:02d}:{:02d}".format(
        event // 60,
        event % 60
    ), name


# --------------------------------
# CLOCK APPLICATION
# --------------------------------

class Main(Activity):

    def onCreate(self):
        print("Main: on create")
        
        self.ticks = 0

        screen = lv.obj()
        screen.set_style_bg_color(
            lv.color_hex(BG), 0
        )
        screen.set_style_border_width(0, 0)
        screen.set_style_pad_all(0, 0)

        # Large clock
        self.clock = lv.label(screen)
        self.clock.set_text("00:00")
        self.clock.set_style_text_color(
            lv.color_hex(WHITE), 0
        )
        # FIXME: 48?
        self.clock.set_style_text_font(
            lv.font_montserrat_28, 0
        )
        self.clock.set_width(lv.pct(100))
        #self.clock.set_style_text_align(lv.TEXT_ALIGN_CENTER, 0)
        self.clock.align(
            lv.ALIGN.CENTER, 0, -38
        )

        # Date and battery
        self.info = lv.label(screen)
        self.info.set_text("Fri. 1 · --%")
        self.info.set_style_text_color(
            lv.color_hex(GREY), 0
        )
        self.info.set_style_text_font(
            lv.font_montserrat_20, 0
        )
        self.info.set_width(lv.pct(100))
        #self.info.set_style_text_align(lv.TEXT_ALIGN_CENTER, 0)
        self.info.align(
            lv.ALIGN.CENTER, 0, 28
        )

        # Sunrise / sunset time
        self.sun_time = lv.label(screen)
        self.sun_time.set_text("--:--")
        self.sun_time.set_style_text_color(
            lv.color_hex(ORANGE), 0
        )
        # fixme: 32?
        self.sun_time.set_style_text_font(
            lv.font_montserrat_28, 0
        )
        self.sun_time.set_width(lv.pct(100))
        #self.sun_time.set_style_text_align(lv.TEXT_ALIGN_CENTER, 0)
        self.sun_time.align(
            lv.ALIGN.CENTER, 0, 105
        )

        # Event name
        self.sun_label = lv.label(screen)
        self.sun_label.set_text("SUNSET")
        self.sun_label.set_style_text_color(
            lv.color_hex(GREY), 0
        )
        self.sun_label.set_style_text_font(
            lv.font_montserrat_14, 0
        )
        self.sun_label.set_width(lv.pct(100))
        #self.sun_label.set_style_text_align(lv.TEXT_ALIGN_CENTER, 0)
        self.sun_label.align(
            lv.ALIGN.CENTER, 0, 145
        )

        self.setContentView(screen)

        self.update_display()

    def update_display(self):

        now = time.localtime()

        # Clock
        self.clock.set_text(
            "{:02d}:{:02d}".format(
                now[3], now[4]
            )
        )

        # Weekday
        weekdays = [
            "Mon.", "Tue.", "Wed.",
            "Thu.", "Fri.", "Sat.", "Sun."
        ]

        weekday = weekdays[now[6]]

        # Battery
        try:
            battery = int(
                BatteryManager.get_battery_percentage()
            )
            battery_text = "{}%".format(battery)
        except Exception:
            battery_text = "--%"

        self.info.set_text(
            "{} {} · {}".format(
                weekday,
                now[2],
                battery_text
            )
        )

        # Sunrise / sunset
        sun, event = next_solar_event()

        self.sun_time.set_text(sun)
        self.sun_label.set_text(event)

    def onResume(self, screen):

        super().onResume(screen)

        def tick(timer):
            self.ticks += 1

            # Update once per second
            self.update_display()

        self.timer = lv.timer_create(
            tick, 1000, None
        )

    def onPause(self):

        if hasattr(self, "timer"):
            lv.timer_del(self.timer)

        super().onPause()

