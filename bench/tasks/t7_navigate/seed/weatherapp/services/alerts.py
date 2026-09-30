class AlertService:
    FEED = "https://alerts.example.invalid/feed.json"

    def __init__(self, client):
        self.client = client

    def latest(self):
        return self.client.get_raw(self.FEED)
