from weatherapp.cache.memory import MemoryCache


class ForecastService:
    def __init__(self, client, settings):
        self.client, self.cache = client, MemoryCache(settings.cache_ttl)

    def for_city(self, city):
        hit = self.cache.get(city)
        if hit is None:
            hit = self.client.get(f"/forecast?city={city}")
            self.cache.put(city, hit)
        return hit
