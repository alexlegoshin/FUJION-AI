from dataclasses import dataclass


@dataclass
class Alert:
    level: object
    text: object
    until: object
