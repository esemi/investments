from enum import Enum


class CountryOfResidence(Enum):
    RU = 'ru'
    CZ = 'cz'

    def __str__(self):
        return self.value
