from datetime import datetime

from .config import JST
from .fetchers import (
    get_all_locations_weather,
    get_calendar,
    get_jre_all_status,
    get_news_headlines,
)


def format_today(now=None):
    current = now or datetime.now(JST)
    return current.strftime("%Y/%m/%d(%a) %H時")


def judge_time_slot(now=None):
    hour = (now or datetime.now(JST)).hour
    if 5 <= hour < 11:
        return "morning"
    elif 11 <= hour < 16:
        return "afternoon"
    else:
        return "night"


def build_morning_prompt(config, current_loc_name, now=None):
    current = now or datetime.now(JST)
    today_label = format_today(current)
    schedule = get_calendar(config["ical_url"], mode="today", now=current)
    all_weather = get_all_locations_weather(config["owm_api_key"], config["locations"], mode="today", now=current)
    news = get_news_headlines(config["news_rss_url"])
    train = get_jre_all_status()

    return f"""
【朝のブリーフィング】
今日の日付: {today_label}
場所: {current_loc_name}
今日の天気: {all_weather}
今日の家族の予定: {schedule}
鉄道情報: {train}
ニュース: {news}
指示: 今日一日を元気に始められるよう、必要な情報を整理して伝えてください。
"""


def build_afternoon_prompt(config, current_loc_name, now=None):
    current = now or datetime.now(JST)
    today_label = format_today(current)
    train = get_jre_all_status()

    return f"""
【午後の見守り】
現在時刻: {today_label}
現在の鉄道情報: {train}
指示:最初にポケモンの豆知識を1行追加してください。そして学校から帰ってきた子供を温かく迎え、自己肯定感を高める励ましの言葉を伝えてください。
"""


def build_night_prompt(config, current_loc_name, now=None):
    current = now or datetime.now(JST)
    schedule = get_calendar(config["ical_url"], mode="tomorrow", now=current)
    all_weather = get_all_locations_weather(config["owm_api_key"], config["locations"], mode="tomorrow", now=current)

    return f"""
【夜の振り返りと明日への準備】
場所: {current_loc_name}
明日の天気: {all_weather}
明日の家族の予定: {schedule}
指示:最初にかわいい生き物についての豆知識を1行追加してください。そして今日一日を労いつつ、明日のために優しく語りかけてください。
"""
