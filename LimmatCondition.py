"""
Limmat condition
Luca Bosetti
v1 March 2019
v2 April 2022
v3 September 2023
v4 October 2024
v5 March 2025 --> https://github.com/bosettil/LimmatCondition.git
"""
# %%
from bs4 import BeautifulSoup as bs
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import requests
import json
from ForecastModel import get_weekly_forecast
import datetime as dt
import time
from zoneinfo import ZoneInfo


CANTON_URL = "https://hydroproweb.zh.ch/Listen/AktuelleWerte/AktWassertemp.html"
LAKE_URL = "https://tecdottir.metaodi.ch/measurements/tiefenbrunnen?limit=1&sort=timestamp_cet%20desc"
TIMEOUT = 20  # seconds; without it a stalled server blocks the workflow for hours


def get_limmat_temperature():
    """Water temperature of the Limmat at KW Letten (Canton of Zurich)."""
    response = requests.get(CANTON_URL, timeout=TIMEOUT)
    response.raise_for_status()
    table = bs(response.content, features='html.parser').find('table')
    if table is None:
        raise ValueError("no table on the canton page")
    for row in table.find_all('tr'):
        cells = row.find_all('td')
        # first cell: Gewässer/See, fourth cell: Aktueller Wert
        if len(cells) >= 4 and "Limmat-Zch. KW Letten" in cells[0].text:
            return float(cells[3].text.replace('\xa0', ''))
    raise ValueError("KW Letten not found on the canton page")


def get_lake_temperature():
    """Water temperature of Lake Zurich at Tiefenbrunnen, just upstream of the Limmat."""
    response = requests.get(LAKE_URL, timeout=TIMEOUT)
    response.raise_for_status()
    latest = response.json()['result'][0]
    age = pd.Timestamp.now(tz='UTC') - pd.to_datetime(latest['timestamp'], utc=True)
    if age > pd.Timedelta(days=1):
        raise ValueError(f"latest lake measurement is too old ({latest['timestamp']})")
    return float(latest['values']['water_temperature']['value'])


def get_water_temperature(attempts=3, wait=5):
    """Return (temperature, source). Use the lake only if the canton site does not deliver."""
    for attempt in range(1, attempts + 1):
        try:
            return get_limmat_temperature(), "Limmat, KW Letten"
        except (requests.RequestException, ValueError) as error:
            print(f"Limmat temperature, attempt {attempt}/{attempts} failed: {error}")
            if attempt < attempts:
                time.sleep(wait)
    print("Falling back to the lake temperature at Tiefenbrunnen")
    return get_lake_temperature(), "Lake Zurich, Tiefenbrunnen"


def check_limmat_condition(fig_path=None):
    pd.set_option('display.max_colwidth', 500)

    # get water Temperature
    wasserTemp, water_source = get_water_temperature()

    # several forecast metrics are returned for today and the next six days, always at 12:00.
    forecast = get_weekly_forecast().reset_index(drop=True)
    luftTemp = forecast.loc[0, 'apparent_temperature']
    luftTemp_forecast = forecast.loc[1:, 'apparent_temperature']
    air_temp_deviation = [[max(0, luftTemp - min(luftTemp_forecast))], [max(max(luftTemp_forecast) - luftTemp, 0)]]
    air_temp_uncertainty = np.std(forecast.loc[1:, 'apparent_temperature'])

    print(f"Water temperature is: {wasserTemp:.1f}°C ({water_source})")
    print(f"Air temperature is: {luftTemp:.1f}°C")

    limmatCon = 2.5 * wasserTemp + luftTemp

    # plot the Limmat Condition
    wT = np.arange(0, 30, 1)
    lTu = 50 - 2.5 * wT
    lTb = ((20 - wT) * 50 ** (1 / 2.4) / 20) ** 2.4
    plt.figure(figsize=(7.5, 5), layout='constrained')
    plt.plot(wT, lTu, linewidth=2, color='black')
    plt.plot(wT, lTb, linewidth=2, color='black')
    plt.fill_between(wT, lTb, min(lTb), alpha=0.2, color='coral')
    plt.fill_between(wT, lTu, max(lTu), alpha=0.2, color='limegreen')
    # rest
    plt.xlabel(f'water temperature [°C] ({water_source})')
    plt.ylabel('air temperature [°C]')
    plt.xlim(min(wT), max(wT))
    plt.ylim(0, max(lTu))
    plt.grid()

    if limmatCon >= 50:
        color = 'limegreen'
        message = "It's time to Limmaaaaat!"
        cmap = plt.get_cmap('Greens')
    elif limmatCon < 50 and luftTemp >= ((20 - wasserTemp) * 50 ** (1 / 2.4) / 20) ** 2.4:
        message = "It's not going to be fun, but you can do it!"
        color = 'black'
        cmap = plt.get_cmap('Greys')
    else:
        message = "Why going to Limmat when it's ski time?!?!"
        color = 'coral'
        cmap = plt.get_cmap('Reds')

    print(message)
    plt.plot(wasserTemp, luftTemp, 'X', markersize=15, color=color, label="Today's conditions")
    plt.errorbar(wasserTemp, luftTemp, yerr=air_temp_deviation, color=cmap(0.4), alpha=0.8, capsize=5,
                 fmt='', markersize=8, ecolor=cmap(0.6), label="Forecast for next week")
    plt.text(10, 45, message)
    # add timestamp in Zurich time (handles summer and winter time)
    time_now = dt.datetime.now(ZoneInfo("Europe/Zurich"))
    plt.title(f"Last updated: {time_now.strftime("%d.%m.%y, %H:%M")}")
    # legend below the plot, so that it never covers today's marker
    plt.gcf().legend(loc='outside lower center', ncols=2)
    if fig_path:
        plt.savefig(fig_path)
    else:
        plt.show()


if __name__ == '__main__':
    check_limmat_condition()
