"""Сторож: часто и бесплатно смотрит канал и будит приватного бота шапки, когда изменилось
число подписчиков или фаза неба (время суток в Москве, sky.py).

Работает в публичном репозитории (минуты Actions бесплатны), только стандартный Python.
Доступ к YouTube только на чтение. В лог не пишет ни канал, ни числа — логи публичные.

Переменные окружения:
  WATCH_CLIENT_ID, WATCH_CLIENT_SECRET, WATCH_REFRESH_TOKEN — OAuth YouTube (youtube.readonly)
  DISPATCH_TOKEN — токен GitHub: Actions read/write и Contents read на приватный репозиторий
  PRIVATE_REPO   — owner/name приватного бота
"""
import base64
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import sky

PRIVATE = os.environ["PRIVATE_REPO"]
GH_API = f"https://api.github.com/repos/{PRIVATE}"
YT_API = "https://www.googleapis.com/youtube/v3"

HOT_VIDEO = dt.timedelta(hours=24)      # ролик моложе суток — горячий режим
HOT_ACTIVITY = dt.timedelta(minutes=60) # шапка менялась за последний час — тоже горячий
HOT_EVERY = 180                         # в горячем режиме проверка раз в 3 минуты
HOT_LOOP = dt.timedelta(minutes=50)     # одна вахта; дальше подхватит следующий запуск
GAP_HOT = dt.timedelta(minutes=5)       # шапку обновлять не чаще
GAP_NORMAL = dt.timedelta(minutes=10)
GAP_SAVING = dt.timedelta(minutes=30)   # если бюджет приватных минут на исходе
MONTH_LIMIT = 1700                      # из 2000 бесплатных минут, с запасом


def now():
    return dt.datetime.now(dt.timezone.utc)


def http(method, url, headers=None, body=None):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        # тело ответа не печатаем: в нём могут быть данные канала, а лог публичный
        sys.exit(f"{method} {urllib.parse.urlparse(url).netloc} → HTTP {e.code}")


def gh(method, path, body=None):
    headers = {"Authorization": f"Bearer {os.environ['DISPATCH_TOKEN']}",
               "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    data = json.dumps(body).encode() if body is not None else None
    return http(method, GH_API + path, headers, data)


def yt_token():
    data = urllib.parse.urlencode({
        "client_id": os.environ["WATCH_CLIENT_ID"], "client_secret": os.environ["WATCH_CLIENT_SECRET"],
        "refresh_token": os.environ["WATCH_REFRESH_TOKEN"], "grant_type": "refresh_token",
    }).encode()
    return http("POST", "https://oauth2.googleapis.com/token",
                {"Content-Type": "application/x-www-form-urlencoded"}, data)["access_token"]


def yt_status(token):
    """(подписчики, когда вышел последний ролик). Обе выборки по 1 единице квоты."""
    h = {"Authorization": f"Bearer {token}"}
    ch = http("GET", f"{YT_API}/channels?part=statistics,contentDetails&mine=true", h)["items"][0]
    subs = int(ch["statistics"].get("subscriberCount", 0))
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = http("GET", f"{YT_API}/playlistItems?part=contentDetails&maxResults=1&playlistId={uploads}", h).get("items")
    published = None
    if items:
        published = dt.datetime.fromisoformat(items[0]["contentDetails"]["videoPublishedAt"].replace("Z", "+00:00"))
    return subs, published


def private_state():
    c = gh("GET", "/contents/state.json")
    st = json.loads(base64.b64decode(c["content"]))
    ts = st.get("updated_at")
    st["updated_at"] = dt.datetime.fromisoformat(ts) if ts else dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)
    return st


def private_busy():
    q = sum(gh("GET", f"/actions/runs?status={s}&per_page=1")["total_count"] for s in ("queued", "in_progress"))
    return q > 0


def month_runs():
    start = now().strftime("%Y-%m-01")
    return gh("GET", f"/actions/runs?created=%3E%3D{start}&per_page=1")["total_count"]


def dispatch():
    gh("POST", "/actions/workflows/banner.yml/dispatches", {"ref": "main"})


def main():
    started = now()
    token, token_at = yt_token(), now()
    saving = month_runs() > MONTH_LIMIT
    if saving:
        print("Бюджет минут приватного бота на исходе: обновляю не чаще раза в 30 минут.")
    while True:
        if now() - token_at > dt.timedelta(minutes=45):
            token, token_at = yt_token(), now()
        subs, published = yt_status(token)
        st = private_state()
        t = now()
        hot = (published is not None and t - published < HOT_VIDEO) or (t - st["updated_at"] < HOT_ACTIVITY)
        sky_changed = sky.phase(sky.now()) != st.get("phase")
        subs_changed = subs != st.get("subs")
        changed = subs_changed or sky_changed
        # смену неба не задерживаем дольше 5 минут; подписчиков — по режиму
        gap = GAP_SAVING if saving else (GAP_HOT if hot or sky_changed else GAP_NORMAL)
        if os.environ.get("FORCE_WAKE") == "true":
            dispatch()
            print("Ручная проверка: бот шапки разбужен.")
            break
        if changed and t - st["updated_at"] >= gap and not private_busy():
            dispatch()
            why = " и ".join(w for w, c in (("число", subs_changed), ("небо", sky_changed)) if c)
            print(f"{t:%H:%M} UTC: изменилось {why} — бот шапки разбужен.")
        elif changed:
            print(f"{t:%H:%M} UTC: есть изменения, но шапка обновлялась недавно — подожду.")
        else:
            print(f"{t:%H:%M} UTC: без изменений{' (горячий режим)' if hot else ''}.")
        if not hot or now() - started + dt.timedelta(seconds=HOT_EVERY) > HOT_LOOP:
            break
        time.sleep(HOT_EVERY)


if __name__ == "__main__":
    main()
