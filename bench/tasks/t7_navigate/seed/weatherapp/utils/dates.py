from datetime import datetime, timedelta


def in_minutes(m):
    return datetime.now() + timedelta(minutes=m)
