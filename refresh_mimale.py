"""Локальная выгрузка Mimale Baby по вчерашний день включительно (Москва)."""
import argparse
from datetime import date, datetime, timedelta

from access import MSK, START
from connect import window


def parse_end(argv=None):
    yesterday = datetime.now(MSK).date() - timedelta(days=1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", type=date.fromisoformat, default=yesterday,
                        metavar="YYYY-MM-DD", help="Последний день выгрузки включительно")
    end = parser.parse_args(argv).end
    if not START <= end <= yesterday:
        parser.error(f"Укажите дату с {START} по {yesterday}. Проверьте часы компьютера.")
    return end


if __name__ == "__main__":
    window(end=parse_end()).mainloop()
