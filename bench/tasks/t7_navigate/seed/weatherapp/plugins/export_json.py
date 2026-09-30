import json


def to_json(rows):
    return json.dumps(rows, ensure_ascii=False)
