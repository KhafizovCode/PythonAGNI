"""Билет 14: статистика сделок с недвижимостью."""

import json
import sys
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from statistics import mean


PROPERTY_TYPES = ("Apartment", "House", "Office", "Commercial")
STATUSES = ("Active", "Completed", "Terminated")


class Contract:
    """Общие сведения о договоре аренды или продажи."""

    def __init__(self, contract_data):
        self.__contract_id = contract_data["contract_id"]
        self.property_type = contract_data["property_type"]
        self.status = contract_data["status"]
        self.deal_type = contract_data["deal_type"]
        self.client_name = contract_data["client_name"]
        self.agent_name = contract_data["agent_name"]
        self.start_date = contract_data["start_date"]
        self.area_sqm = Decimal(str(contract_data["area_sqm"]))
        if not self.area_sqm.is_finite() or self.area_sqm <= 0:
            raise ValueError(f"{self} — area_sqm должна быть больше нуля")
        self.price = Decimal(str(contract_data["price"]))

    def __str__(self):
        return f"{self.__contract_id}: {self.deal_type}, {self.status}"

    def __eq__(self, other):
        # При изменении статуса номер договора остаётся прежним.
        if not isinstance(other, Contract):
            return NotImplemented
        return self.__contract_id == other.__contract_id


class SaleContract(Contract):
    def price_per_square_meter(self):
        return self.price / self.area_sqm


class RentalContract(Contract):
    def __init__(self, contract_data):
        super().__init__(contract_data)
        # Срок аренды обязателен. Для продажи дата окончания не нужна.
        self.end_date = contract_data["end_date"]
        if not self.end_date:
            raise ValueError(f"{self} — для аренды нужна дата end_date")

    def total_rent(self):
        return self.price * rental_months(self.start_date, self.end_date)


def rental_months(start_text, end_text):
    """Считает начатый месяц аренды полным."""
    start = datetime.strptime(start_text, "%d.%m.%Y").date()
    end = datetime.strptime(end_text, "%d.%m.%Y").date()
    if end < start:
        raise ValueError("Дата окончания аренды предшествует дате начала")
    months = (end.year - start.year) * 12 + end.month - start.month
    # Если аренда началась 31 января, в феврале берём последний день.
    last_day = monthrange(end.year, end.month)[1]
    billing_day = min(start.day, last_day)
    if end.day > billing_day:
        months += 1
    return max(1, months)


def as_money(value):
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def find_leader(totals_by_name, name_key, value_key):
    """Выбирает участника с наибольшей суммой по всем договорам."""
    if not totals_by_name:
        return None
    # При равных суммах выбираем первое имя по алфавиту.
    highest_total = max(totals_by_name.values())
    leader_name = min(
        person_name
        for person_name, total in totals_by_name.items()
        if total == highest_total
    )
    return {name_key: leader_name, value_key: as_money(highest_total)}


def solve(contracts_data):
    """Собирает статистику для записи в result.json."""
    # Показываем и те категории, в которых нет ни одной сделки.
    property_type_counts = Counter(dict.fromkeys(PROPERTY_TYPES, 0))
    status_counts = Counter(dict.fromkeys(STATUSES, 0))
    sales_by_agent = defaultdict(Decimal)
    rents_by_client = defaultdict(Decimal)
    sqm_prices_by_type = defaultdict(list)

    contract_types = {"Sale": SaleContract, "Rental": RentalContract}
    for contract_data in contracts_data:
        deal_type = contract_data["deal_type"]
        if deal_type not in contract_types:
            raise ValueError(f"Неизвестный тип сделки deal_type={deal_type!r}")
        contract_class = contract_types[deal_type]
        contract = contract_class(contract_data)
        property_type = contract.property_type
        property_type_counts[property_type] += 1
        status_counts[contract.status] += 1

        # В счётчики входят все сделки, в суммы и средние — завершённые.
        if contract.status != "Completed":
            continue

        if isinstance(contract, SaleContract):
            sales_by_agent[contract.agent_name] += contract.price
            sqm_prices_by_type[property_type].append(
                contract.price_per_square_meter()
            )
        elif isinstance(contract, RentalContract):
            # В договоре указана месячная ставка, учитываем весь срок.
            rents_by_client[contract.client_name] += contract.total_rent()

    # Округляем только среднее. Без продаж в JSON будет null.
    average_prices = {}
    for property_type in property_type_counts:
        sqm_prices = sqm_prices_by_type[property_type]
        average_prices[property_type] = (
            as_money(mean(sqm_prices)) if sqm_prices else None
        )

    return {
        "property_type_counts": dict(property_type_counts),
        "status_counts": dict(status_counts),
        "top_sales_agent": find_leader(
            sales_by_agent, "agent_name", "sales_total"
        ),
        "top_rental_client": find_leader(
            rents_by_client, "client_name", "rental_total"
        ),
        "average_sale_price_per_sqm": average_prices,
    }


def main():
    script_folder = Path(__file__).resolve().parent
    input_path = script_folder / "V_14_data.json"
    if not input_path.is_file():
        input_path = script_folder / "data.json"
    output_path = script_folder / "result.json"

    try:
        with open(input_path, encoding="utf-8-sig") as input_file:
            contracts_data = json.load(input_file, parse_float=Decimal)
        result = solve(contracts_data)
    except FileNotFoundError:
        print("Не найдены V_14_data.json и data.json", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Ошибка чтения {input_path.name}: {error}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as error:
        print(f"Некорректный JSON: строка {error.lineno}.", file=sys.stderr)
        return 1
    except KeyError as error:
        missing_field = error.args[0]
        print(f"Отсутствует поле: {missing_field}", file=sys.stderr)
        return 1
    except (TypeError, ValueError, ArithmeticError) as error:
        print(f"Некорректные данные: {error}", file=sys.stderr)
        return 1

    try:
        # Используем одинаковые переводы строк в Windows и Linux.
        with open(output_path, "w", encoding="utf-8", newline="\n") as file:
            json.dump(result, file, ensure_ascii=False, indent=4,
                      allow_nan=False)
            file.write("\n")
    except (OSError, ValueError, TypeError) as error:
        print(f"Ошибка записи {output_path.name}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
