# Pico 2 W 用 E-ink 秘書クライアント（省電力・取りこぼし対策版）
import machine
import network
import ntptime
import time
import urequests
import epaper4in2
from secrets import secrets

# --- 1. 設定項目（secrets.py で上書き可能） ---
# ラズパイ4B側の更新開始時刻: 6:30, 7:30, 8:30, 16:30
# 生成完了を見込んで30分後に取得する
DEFAULT_SCHEDULES = [(7, 0), (8, 0), (9, 0), (17, 0)]
DEFAULT_SERVER_URL = "http://192.168.11.50:8000/eink/display.raw"

SCHEDULES = secrets.get("schedules", DEFAULT_SCHEDULES)
SERVER_URL = secrets.get("server_url", DEFAULT_SERVER_URL)

JST_OFFSET = 9 * 60 * 60
IMAGE_SIZE = 15000  # 400 x 300 / 8 bytes
MAX_SLEEP_SEC = 3600  # LPOSC誤差対策で最大1時間ごとに分割スリープ
EARLY_WAKE_SEC = 180  # 予定時刻の3分前から早起きとみなす
UPDATE_WINDOW_SEC = 600  # 予定時刻から10分以内を更新対象とする
WIFI_TIMEOUT_SEC = 20
HTTP_TIMEOUT_SEC = 15
NTP_HOST = "ntp.nict.jp"

LAST_SLOT_FILE = "last_slot.txt"
LAST_ETAG_FILE = "last_etag.txt"
SLEEP_FLAG_FILE = "sleep_flag.txt"

# ピンアサイン (Waveshare 4.2inch Rev2.1)
PIN_SCK = 10
PIN_MOSI = 11
PIN_CS = 9
PIN_DC = 8
PIN_RST = 12
PIN_BUSY = 13


def read_state(path):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except OSError:
        return ""


def write_state(path, value):
    try:
        with open(path, "w") as f:
            f.write(value)
    except OSError as e:
        print("状態保存エラー:", path, e)


def set_eink_pins_low_power():
    """E-ink未初期化時のリーク電流を抑える"""
    for pin_no in (PIN_CS, PIN_DC, PIN_RST):
        machine.Pin(pin_no, machine.Pin.OUT, value=0)
    machine.Pin(PIN_BUSY, machine.Pin.IN, None)


def shutdown_wifi(wlan):
    """Pico 2 W (CYW43439) の消費電流を確実に下げる完全終了シーケンス"""
    if wlan is None:
        return
    try:
        if wlan.active():
            try:
                wlan.disconnect()
            except Exception:
                pass
            wlan.active(False)
    except Exception:
        pass
    try:
        wlan.deinit()
    except (AttributeError, Exception):
        pass
    time.sleep_ms(100)


def enter_deepsleep(sleep_ms, wlan=None, led=None):
    """周辺回路とWi-Fiを完全に落としてからディープスリープへ移行"""
    write_state(SLEEP_FLAG_FILE, "1")
    if led is not None:
        try:
            led.value(0)
        except Exception:
            pass
    set_eink_pins_low_power()
    shutdown_wifi(wlan)

    safe_ms = max(1000, int(sleep_ms))
    print(f"ディープスリープ開始: {safe_ms // 1000}秒")
    machine.deepsleep(safe_ms)


def connect_wifi(ssid, password, timeout_sec=WIFI_TIMEOUT_SEC):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.connect(ssid, password)

    for _ in range(timeout_sec):
        if wlan.isconnected():
            print("Wi-Fi接続成功:", wlan.ifconfig()[0])
            return wlan
        time.sleep(1)

    print("Wi-Fi接続失敗")
    return wlan


def sync_time():
    """NTPで時刻同期し、JSTのlocaltimeタプルを返す"""
    ntptime.host = NTP_HOST
    if hasattr(ntptime, "timeout"):
        ntptime.timeout = 5
    ntptime.settime()
    return time.localtime(time.time() + JST_OFFSET)


def http_get_with_timeout(url, headers=None):
    kwargs = {"stream": True, "timeout": HTTP_TIMEOUT_SEC}
    if headers:
        kwargs["headers"] = headers
    try:
        return urequests.get(url, **kwargs)
    except TypeError:
        # timeout非対応ビルド向けフォールバック
        kwargs.pop("timeout", None)
        return urequests.get(url, **kwargs)


def fetch_image(url, force_update=False):
    """
    1bit RAW画像(15000バイト)を分割受信を考慮して全量読み込む。
    戻り値: (bytes/bytearray or None, etag_str, not_modified_bool)
    """
    headers = {}
    last_etag = read_state(LAST_ETAG_FILE)
    if not force_update and last_etag:
        headers["If-None-Match"] = last_etag

    response = None
    try:
        response = http_get_with_timeout(url, headers=headers)
        if response.status_code == 304:
            print("画像未更新 (304 Not Modified)")
            return None, last_etag, True

        if response.status_code != 200:
            print("HTTPエラー:", response.status_code)
            return None, "", False

        etag = ""
        resp_headers = getattr(response, "headers", None) or {}
        for k, v in resp_headers.items():
            if k.lower() == "etag":
                etag = str(v).strip()
                break

        if not force_update and etag and etag == last_etag:
            print("画像同一のため描画スキップ (ETag一致)")
            return None, etag, True

        buf = bytearray(IMAGE_SIZE)
        mv = memoryview(buf)
        total = 0
        while total < IMAGE_SIZE:
            read_len = min(1024, IMAGE_SIZE - total)
            chunk = response.raw.read(read_len)
            if not chunk:
                break
            chunk_len = len(chunk)
            mv[total:total + chunk_len] = chunk
            total += chunk_len

        if total != IMAGE_SIZE:
            print(f"受信サイズ不足: {total}/{IMAGE_SIZE} bytes")
            return None, "", False

        return buf, etag, False
    except Exception as e:
        print("画像取得エラー:", e)
        return None, "", False
    finally:
        if response is not None:
            try:
                response.close()
            except Exception:
                pass


def render_eink(img_data):
    """画像取得成功後のみ E-ink を初期化して描画し、すぐスリープさせる"""
    spi = machine.SPI(
        1,
        baudrate=1000000,
        polarity=0,
        phase=0,
        sck=machine.Pin(PIN_SCK),
        mosi=machine.Pin(PIN_MOSI),
    )
    eink = epaper4in2.EPD(spi, PIN_CS, PIN_DC, PIN_RST, PIN_BUSY)
    try:
        eink.init()
        eink.display(img_data)
        print("E-ink 描画完了")
    finally:
        eink.sleep()
        eink.power_off_pins()
        spi.deinit()


def evaluate_schedule(tm, schedules):
    """
    現在時刻とスケジュールから取るべきアクションを返す。
    戻り値: (action, slot_key, wait_sec)
      - action="update": 今すぐ更新（slot_keyが一致済みならスキップ）
      - action="wait_early": 早起きのため少し待ってから再起動
      - action="sleep": 更新対象外
    """
    current_sec = (tm[3] * 3600) + (tm[4] * 60) + tm[5]
    date_prefix = f"{tm[0]:04d}-{tm[1]:02d}-{tm[2]:02d}"

    for h, m in schedules:
        sched_sec = (h * 3600) + (m * 60)
        diff = current_sec - sched_sec
        if 0 <= diff <= UPDATE_WINDOW_SEC:
            return "update", f"{date_prefix} {h:02d}:{m:02d}", 0
        if -EARLY_WAKE_SEC <= diff < 0:
            return "wait_early", f"{date_prefix} {h:02d}:{m:02d}", -diff

    return "sleep", "", 0


def calc_next_sleep_sec(tm, schedules):
    current_sec = (tm[3] * 3600) + (tm[4] * 60) + tm[5]
    next_target_sec = None

    for h, m in schedules:
        sched_sec = (h * 3600) + (m * 60)
        if sched_sec > current_sec + 15:
            next_target_sec = sched_sec
            break

    if next_target_sec is None:
        first_sched_sec = (schedules[0][0] * 3600) + (schedules[0][1] * 60)
        sleep_sec = (86400 - current_sec) + first_sched_sec
    else:
        sleep_sec = next_target_sec - current_sec

    if sleep_sec > MAX_SLEEP_SEC:
        print(f"待機が長いため {MAX_SLEEP_SEC}秒 で一旦起きます（残り {sleep_sec}秒）")
        return MAX_SLEEP_SEC
    return sleep_sec


def main():
    led = machine.Pin("LED", machine.Pin.OUT)
    # 起動確認用に一瞬だけ点灯（通電しているか目視判別できるようにする）
    led.value(1)
    time.sleep_ms(100)
    led.value(0)

    cause = machine.reset_cause()
    pwron_const = getattr(machine, "PWRON_RESET", 1)
    woke_from_flag = read_state(SLEEP_FLAG_FILE) == "1"
    if woke_from_flag:
        write_state(SLEEP_FLAG_FILE, "0")

    # 電源の抜き差し(PWRON_RESET)なら sleep_flag.txt が残っていても必ずコールドブート扱い
    is_cold_boot = (cause == pwron_const) or (not woke_from_flag)
    print(f"reset_cause={cause} woke_from_flag={woke_from_flag} is_cold_boot={is_cold_boot}")

    if is_cold_boot:
        print("コールドブート起動！ 5秒以内にStopを押せば中断できます...")
        for _ in range(10):
            led.toggle()
            time.sleep(0.5)
        led.value(0)
    else:
        led.value(0)
        print("ディープスリープ復帰")

    # 1. Wi-Fi接続
    wlan = connect_wifi(secrets["ssid"], secrets["password"])
    if not wlan.isconnected():
        enter_deepsleep(600 * 1000, wlan=wlan, led=led)

    # 2. 時刻同期
    try:
        tm = sync_time()
        print(f"現在時刻(JST): {tm[0]:04d}/{tm[1]:02d}/{tm[2]:02d} {tm[3]:02d}:{tm[4]:02d}:{tm[5]:02d}")
    except Exception as e:
        print("時刻同期失敗:", e)
        enter_deepsleep(300 * 1000, wlan=wlan, led=led)

    # 3. 更新判定
    action, slot_key, wait_sec = evaluate_schedule(tm, SCHEDULES)

    if is_cold_boot:
        print("初回起動/リセットのため強制更新を実行します")
        should_update = True
        force_update = True
    elif action == "wait_early":
        if wait_sec <= 10:
            print(f"予定時刻まで {wait_sec}秒 待機して更新します")
            time.sleep(wait_sec)
            should_update = True
            force_update = False
        else:
            # Wi-Fiを切って目標時刻の2秒後まで再スリープ（電力節約）
            enter_deepsleep((wait_sec + 2) * 1000, wlan=wlan, led=led)
    elif action == "update":
        last_slot = read_state(LAST_SLOT_FILE)
        if slot_key and slot_key == last_slot:
            print(f"スロット {slot_key} は更新済みのためスキップします")
            should_update = False
            force_update = False
        else:
            should_update = True
            force_update = False
    else:
        should_update = False
        force_update = False

    # 4. 画像取得と描画（取得成功時のみE-inkを初期化）
    if should_update:
        img_data, etag, not_modified = fetch_image(SERVER_URL, force_update=force_update)
        if img_data is not None:
            try:
                render_eink(img_data)
                if slot_key:
                    write_state(LAST_SLOT_FILE, slot_key)
                if etag:
                    write_state(LAST_ETAG_FILE, etag)
            except Exception as e:
                print("E-ink 描画エラー:", e)
        elif not_modified and slot_key:
            write_state(LAST_SLOT_FILE, slot_key)

    # 5. 次回スリープ計算と完全シャットダウン
    sleep_sec = calc_next_sleep_sec(tm, SCHEDULES)
    enter_deepsleep(sleep_sec * 1000, wlan=wlan, led=led)


if __name__ == "__main__":
    main()
