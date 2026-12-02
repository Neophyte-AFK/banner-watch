"""Солнце над Москвой и фаза неба для шапки. Только стандартный Python: этот же файл использует сторож.

sun(t)   → (высота, азимут) в градусах (формулы NOAA, точность ~1°, для неба хватает с запасом).
phase(t) → короткая метка неба; когда она меняется, шапку пора перерисовать.
"""
import datetime as dt
import math

MSK = dt.timezone(dt.timedelta(hours=3))
LAT, LON = 55.7558, 37.6173

# границы фаз по высоте солнца: на закате и рассвете ступеньки чаще, днём и глубокой ночью — редко
EDGES = [-18, -12, -9, -6, -4, -2, 0, 2, 4, 7, 11, 16, 24]


def sun(t):
    t = t.astimezone(dt.timezone.utc)
    n = t.timetuple().tm_yday
    hour = t.hour + t.minute / 60 + t.second / 3600
    g = 2 * math.pi / 365 * (n - 1 + (hour - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    tst = hour * 60 + eqt + 4 * LON
    ha = math.radians(tst / 4 - 180)
    lat = math.radians(LAT)
    cz = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1.0, min(1.0, cz)))
    elev = 90 - math.degrees(zen)
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(lat) - math.tan(decl) * math.cos(lat))) + 180
    return elev, az % 360


def phase(t):
    elev, az = sun(t)
    step = sum(1 for e in EDGES if elev >= e)
    # утро и вечер различаются только в сумерках (цвет зари); глубокой ночью и днём это одна картинка
    half = "" if step == 0 or elev >= 11 else ("m" if az < 180 else "e")
    return f"{half}{step}"


def now():
    return dt.datetime.now(MSK)
