import argparse

from weatherapp.config.settings import Settings
from weatherapp.http.client import HttpClient
from weatherapp.services.forecast import ForecastService


def main(argv=None):
    p = argparse.ArgumentParser(prog="weather")
    p.add_argument("city")
    a = p.parse_args(argv)
    s = Settings()
    print(ForecastService(HttpClient(s), s).for_city(a.city))
