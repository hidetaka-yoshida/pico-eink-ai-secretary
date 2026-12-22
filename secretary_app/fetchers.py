import logging
from datetime import datetime, timedelta

import feedparser
import requests
from bs4 import BeautifulSoup
from icalevents.icalevents import events

from .config import JST

logger = logging.getLogger(__name__)


def get_all_locations_weather(api_key, locations, mode="today", now=None):
    """mode='today' なら現在の天気、'tomorrow' なら明日の正午ごろの予報を取得"""
    now_jst = now or datetime.now(JST)
    target_date = now_jst.date()
    if mode == "tomorrow":
        target_date += timedelta(days=1)

    label = "今日" if mode == "today" else "明日"
    weather_reports = []

    for info in locations.values():
        endpoint = "weather" if mode == "today" else "forecast"
        url = (
            f"https://api.openweathermap.org/data/2.5/{endpoint}"
            f"?lat={info['lat']}&lon={info['lon']}&appid={api_key}&units=metric&lang=ja"
        )

        try:
            response = requests.get(url, timeout=5)
            if response.status_code != 200:
                logger.warning("天気取得HTTPエラー (%s): %s", info["name"], response.status_code)
                weather_reports.append(f"・{info['name']}: 取得エラー({response.status_code})")
                continue

            data = response.json()
            if mode == "today":
                desc = data["weather"][0]["description"]
                temp = int(data["main"]["temp"])
                weather_reports.append(f"・{info['name']}: {desc}、気温{temp}度")
            else:
                selected_entry = None
                for entry in data.get("list", []):
                    dt = datetime.fromtimestamp(entry["dt"], tz=JST)
                    if dt.date() == target_date and 11 <= dt.hour <= 14:
                        selected_entry = entry
                        break

                if selected_entry:
                    desc = selected_entry["weather"][0]["description"]
                    temp = int(selected_entry["main"]["temp"])
                    weather_reports.append(f"・{info['name']}: {desc}、予想気温{temp}度")
                else:
                    weather_reports.append(f"・{info['name']}: 予報データなし")
        except Exception as e:
            logger.warning("天気取得失敗 (%s): %s", info["name"], e)
            weather_reports.append(f"・{info['name']}: 接続失敗")

    return f"【{label}の天気】\n" + "\n".join(weather_reports)


def get_calendar(ical_url, mode="today", now=None):
    """iCalカレンダーから予定を取得（終日予定の重複バグ対策済み）"""
    now_jst = now or datetime.now(JST)
    target_date = now_jst.date()
    if mode == "tomorrow":
        target_date += timedelta(days=1)

    label = "今日" if mode == "today" else "明日"
    search_start = datetime.combine(target_date - timedelta(days=1), datetime.min.time()).replace(tzinfo=JST)
    search_end = datetime.combine(target_date + timedelta(days=1), datetime.max.time()).replace(tzinfo=JST)

    try:
        evts = events(ical_url, start=search_start, end=search_end)
        if not evts:
            return f"{label}の予定は特になし。"

        valid_events = []
        for event in evts:
            if event.all_day:
                start_date = event.start.date()
                end_date = event.end.date() - timedelta(days=1)
                sort_datetime = datetime.combine(start_date, datetime.min.time()).replace(tzinfo=JST)
                event_str = f"・（終日）{event.summary}"
            else:
                e_start_jst = event.start.astimezone(JST)
                e_end_jst = event.end.astimezone(JST)
                start_date = e_start_jst.date()
                end_date = (e_end_jst - timedelta(seconds=1)).date()
                sort_datetime = e_start_jst
                event_str = f"・{e_start_jst.strftime('%H:%M')}：{event.summary}"

            if start_date <= target_date <= end_date:
                valid_events.append((sort_datetime, event_str))

        if not valid_events:
            return f"{label}の予定は特になし。"

        valid_events.sort(key=lambda x: x[0])
        return f"{label}の予定は以下の通りです：\n" + "\n".join(item[1] for item in valid_events)
    except Exception as e:
        logger.warning("カレンダー取得失敗: %s", e)
        return f"カレンダーの取得に失敗しました: {e}"


def get_news_headlines(news_rss_url, limit=1):
    """GoogleニュースRSSから最新の見出しを取得し整形する"""
    try:
        feed = feedparser.parse(news_rss_url)
        headlines = []
        for entry in feed.entries[:limit]:
            title = entry.title.split(" - ")[0]
            headlines.append(f"・{title}")
        return "\n".join(headlines) if headlines else "特筆すべき世相の変化は見当たりません。"
    except Exception as e:
        logger.warning("ニュース取得失敗: %s", e)
        return "新聞の配達が遅れているようです（ニュース取得失敗）。"


def get_jre_all_status():
    """JR東日本の全路線を調査し、遅延路線のみを報告する"""
    url = "https://traininfo.jreast.co.jp/train_info/kanto.aspx"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        )
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        response.encoding = "utf-8"
        soup = BeautifulSoup(response.text, "html.parser")

        items = soup.find_all("li", class_="traininfo-routes__table__item")
        trouble_details = []
        for item in items:
            name_el = item.find("span", class_="traininfo-routes__name")
            info_link = item.find("a", class_="traininfo-routes__info")
            if not name_el or not info_link:
                continue

            status_el = info_link.find("p", class_="traininfo-routes__status")
            if not status_el:
                continue

            line_name = name_el.get_text(strip=True)
            status_text = status_el.get_text(strip=True)
            if "平常" not in status_text and "お知らせ" not in status_text:
                trouble_details.append(f"・{line_name}：{status_text}")

        if not trouble_details:
            return "JR東日本管内、全ての鉄路は平常運転です。"

        return "\n".join(trouble_details)
    except Exception as e:
        logger.warning("鉄道運行情報取得失敗: %s", e)
        return "運行情報を取得できませんでした。"
