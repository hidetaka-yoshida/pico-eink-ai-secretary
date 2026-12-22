# secrets.py としてPicoに保存する
secrets = {
    'ssid': 'YOUR_WIFI_SSID',
    'password': 'YOUR_WIFI_PASSWORD',
    # 任意: 省略時は main.py のデフォルト値を使用
    'server_url': 'http://192.168.11.50:8000/eink/display.raw',
    # ラズパイ4B側の更新開始時刻(6:30, 7:30, 8:30, 16:30)の30分後
    'schedules': [(7, 0), (8, 0), (9, 0), (17, 0)],
}
