import csv
import json
import uuid
from datetime import datetime
from pathlib import Path

import requests

from kivy.app import App
from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.recycleview import RecycleView
from kivy.storage.jsonstore import JsonStore
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.metrics import dp

from matplotlib.figure import Figure
from kivy_garden.matplotlib.backend_kivyagg import FigureCanvasKivyAgg


# ---------------------------------------------------------
# FIREBASE CONFIGURATION
# ---------------------------------------------------------
# Create firebase_config.json beside main.py.
# Example:
# {
#   "api_key": "YOUR_FIREBASE_WEB_API_KEY",
#   "database_url": "https://YOUR-PROJECT-default-rtdb.firebaseio.com"
# }
#
# Enable Authentication -> Sign-in method -> Anonymous.
# Create a Realtime Database and apply the security rules
# described after this code in the setup instructions.

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "expenses.json"
CONFIG_FILE = BASE_DIR / "firebase_config.json"
SESSION_FILE = BASE_DIR / "firebase_session.json"


KV = """
<TransactionRow>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(48)
    spacing: dp(5)
    padding: dp(5)

    Label:
        text: root.kind
        color: (0.1, 0.45, 0.2, 1) if root.kind == "Доход" else (0.7, 0.15, 0.15, 1)
        size_hint_x: 0.17
        font_size: "12sp"

    Label:
        text: root.category
        color: 0.15, 0.2, 0.3, 1
        size_hint_x: 0.23
        font_size: "12sp"

    Label:
        text: root.description
        color: 0.15, 0.2, 0.3, 1
        size_hint_x: 0.36
        font_size: "12sp"

    Label:
        text: root.amount + " ₽"
        color: 0.1, 0.25, 0.3, 1
        size_hint_x: 0.24
        font_size: "12sp"


<TransactionList>:
    viewclass: "TransactionRow"
    RecycleBoxLayout:
        default_size: None, dp(48)
        default_size_hint: 1, None
        size_hint_y: None
        height: self.minimum_height
        orientation: "vertical"


<MainScreen>:
    orientation: "vertical"
    padding: dp(12)
    spacing: dp(7)

    canvas.before:
        Color:
            rgba: 0.95, 0.96, 0.98, 1
        Rectangle:
            pos: self.pos
            size: self.size

    Label:
        text: "EXPENSE TRACKER"
        font_size: "23sp"
        bold: True
        color: 0.1, 0.2, 0.35, 1
        size_hint_y: None
        height: dp(38)

    GridLayout:
        cols: 3
        size_hint_y: None
        height: dp(65)
        spacing: dp(5)

        BoxLayout:
            orientation: "vertical"
            Label:
                text: "Доходы"
                color: 0.1, 0.45, 0.2, 1
                font_size: "13sp"
            Label:
                id: income_label
                text: "0.00 ₽"
                bold: True
                color: 0.1, 0.45, 0.2, 1
                font_size: "16sp"

        BoxLayout:
            orientation: "vertical"
            Label:
                text: "Расходы"
                color: 0.7, 0.15, 0.15, 1
                font_size: "13sp"
            Label:
                id: expense_total_label
                text: "0.00 ₽"
                bold: True
                color: 0.7, 0.15, 0.15, 1
                font_size: "16sp"

        BoxLayout:
            orientation: "vertical"
            Label:
                text: "Баланс"
                color: 0.1, 0.25, 0.55, 1
                font_size: "13sp"
            Label:
                id: balance_label
                text: "0.00 ₽"
                bold: True
                color: 0.1, 0.25, 0.55, 1
                font_size: "16sp"

    Spinner:
        id: transaction_type
        text: "Расход"
        values: ["Расход", "Доход"]
        size_hint_y: None
        height: dp(42)

    Spinner:
        id: category
        text: "Офис"
        values: ["Офис", "Зарплаты", "Маркетинг", "Логистика", "Налоги", "Другое", "Зарплата", "Подработка", "Продажи", "Подарок", "Другой доход"]
        size_hint_y: None
        height: dp(42)

    TextInput:
        id: description
        hint_text: "Описание операции"
        multiline: False
        size_hint_y: None
        height: dp(42)

    TextInput:
        id: amount
        hint_text: "Сумма в рублях"
        multiline: False
        input_filter: "float"
        size_hint_y: None
        height: dp(42)

    Button:
        text: "Добавить операцию"
        size_hint_y: None
        height: dp(44)
        background_color: 0.15, 0.45, 0.75, 1
        on_release: app.add_transaction()

    Label:
        text: "История операций"
        font_size: "17sp"
        bold: True
        color: 0.1, 0.2, 0.35, 1
        size_hint_y: None
        height: dp(27)

    TransactionList:
        id: transaction_list

    GridLayout:
        cols: 2
        size_hint_y: None
        height: dp(43)
        spacing: dp(6)

        Button:
            text: "Графики"
            on_release: app.show_charts()

        Button:
            text: "Экспорт CSV"
            on_release: app.export_csv()

    Button:
        text: "Синхронизировать с Firebase"
        size_hint_y: None
        height: dp(43)
        background_color: 0.15, 0.55, 0.35, 1
        on_release: app.sync_with_firebase()

    Label:
        id: status
        text: "Данные сохраняются на этом устройстве"
        color: 0.3, 0.35, 0.4, 1
        size_hint_y: None
        height: dp(24)
        font_size: "12sp"
"""


class TransactionRow(BoxLayout):
    kind = StringProperty("")
    category = StringProperty("")
    description = StringProperty("")
    amount = StringProperty("0")


class TransactionList(RecycleView):
    pass


class MainScreen(BoxLayout):
    pass


class ExpenseTrackerApp(App):

    def build(self):
        self.title = "Expense Tracker"
        self.store = JsonStore(str(DATA_FILE))

        Builder.load_string(KV)
        self.screen = MainScreen()
        self.transactions = []

        if self.store.exists("transactions"):
            self.transactions = self.store.get("transactions")["items"]
        elif self.store.exists("expenses"):
            # Перенос данных из предыдущей версии программы.
            old_items = self.store.get("expenses")["items"]
            for item in old_items:
                item.setdefault("id", str(uuid.uuid4()))
                item.setdefault("type", "Расход")
                item.setdefault("date", datetime.now().strftime("%d.%m.%Y %H:%M"))
                item.setdefault("category", "Другое")
                item.setdefault("description", "")
                item["amount"] = float(item["amount"])
                self.transactions.append(item)
            self.save_transactions()

        # Гарантируем, что у старых записей есть идентификаторы и тип.
        changed = False
        for item in self.transactions:
            if "id" not in item:
                item["id"] = str(uuid.uuid4())
                changed = True
            if "type" not in item:
                item["type"] = "Расход"
                changed = True
        if changed:
            self.save_transactions()

        self.refresh_screen()
        return self.screen

    def save_transactions(self):
        self.store.put("transactions", items=self.transactions)

    def add_transaction(self):
        description = self.screen.ids.description.text.strip()
        amount_text = self.screen.ids.amount.text.strip()
        kind = self.screen.ids.transaction_type.text
        category = self.screen.ids.category.text

        if not description or not amount_text:
            self.screen.ids.status.text = "Заполни описание и сумму."
            return

        try:
            amount = float(amount_text.replace(",", "."))
            if amount <= 0:
                raise ValueError
        except ValueError:
            self.screen.ids.status.text = "Введи корректную сумму больше нуля."
            return

        transaction = {
            "id": str(uuid.uuid4()),
            "type": kind,
            "description": description,
            "amount": amount,
            "category": category,
            "date": datetime.now().strftime("%d.%m.%Y %H:%M")
        }

        self.transactions.append(transaction)
        self.save_transactions()

        self.screen.ids.description.text = ""
        self.screen.ids.amount.text = ""

        self.refresh_screen()
        self.screen.ids.status.text = f"{kind} успешно добавлен."

    def refresh_screen(self):
        self.screen.ids.transaction_list.data = [
            {
                "kind": item.get("type", "Расход"),
                "category": item.get("category", "Другое"),
                "description": item.get("description", ""),
                "amount": f'{float(item.get("amount", 0)):.2f}'
            }
            for item in reversed(self.transactions)
        ]

        income = sum(
            float(item["amount"]) for item in self.transactions
            if item.get("type") == "Доход"
        )
        expenses = sum(
            float(item["amount"]) for item in self.transactions
            if item.get("type", "Расход") == "Расход"
        )
        balance = income - expenses

        self.screen.ids.income_label.text = f"{income:.2f} ₽"
        self.screen.ids.expense_total_label.text = f"{expenses:.2f} ₽"
        self.screen.ids.balance_label.text = f"{balance:.2f} ₽"

    def show_charts(self):
        if not self.transactions:
            Popup(
                title="Аналитика",
                content=Label(text="Пока нет операций для построения графика."),
                size_hint=(0.8, 0.4)
            ).open()
            return

        expense_totals = {}
        income_totals = {}

        for item in self.transactions:
            category = item.get("category", "Другое")
            amount = float(item.get("amount", 0))
            if item.get("type", "Расход") == "Доход":
                income_totals[category] = income_totals.get(category, 0) + amount
            else:
                expense_totals[category] = expense_totals.get(category, 0) + amount

        categories = sorted(set(expense_totals) | set(income_totals))
        expenses = [expense_totals.get(c, 0) for c in categories]
        incomes = [income_totals.get(c, 0) for c in categories]

        figure = Figure(figsize=(8, 4), dpi=100)
        axis = figure.add_subplot(111)

        positions = list(range(len(categories)))
        bar_width = 0.38

        axis.bar(
            [p - bar_width / 2 for p in positions],
            expenses,
            bar_width,
            label="Расходы"
        )
        axis.bar(
            [p + bar_width / 2 for p in positions],
            incomes,
            bar_width,
            label="Доходы"
        )

        axis.set_title("Доходы и расходы по категориям")
        axis.set_ylabel("Сумма, ₽")
        axis.set_xticks(positions)
        axis.set_xticklabels(categories, rotation=25, ha="right")
        axis.legend()
        axis.grid(axis="y", alpha=0.25)
        figure.subplots_adjust(
    left=0.12, right=0.96, top=0.88, bottom=0.25
)

        income_total = sum(incomes)
        expense_total = sum(expenses)
        balance = income_total - expense_total

        content = BoxLayout(
            orientation="vertical",
            padding=dp(8),
            spacing=dp(6)
        )
        content.add_widget(FigureCanvasKivyAgg(figure))

        summary = Label(
            text=(
                f"Доходы: {income_total:.2f} ₽    "
                f"Расходы: {expense_total:.2f} ₽\n"
                f"ИТОГОВЫЙ БАЛАНС: {balance:.2f} ₽"
            ),
            size_hint_y=None,
            height=dp(55),
            bold=True
        )
        content.add_widget(summary)

        Popup(
            title="Финансовая аналитика",
            content=content,
            size_hint=(0.95, 0.85)
        ).open()

    def export_csv(self):
        filename = BASE_DIR / "transactions.csv"

        with open(filename, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow([
                "Дата", "Тип операции", "Категория", "Описание", "Сумма"
            ])

            for item in self.transactions:
                writer.writerow([
                    item.get("date", ""),
                    item.get("type", "Расход"),
                    item.get("category", "Другое"),
                    item.get("description", ""),
                    item.get("amount", 0)
                ])

        self.screen.ids.status.text = f"CSV сохранён: {filename.name}"

    # -----------------------------------------------------
    # FIREBASE REST API: anonymous authentication + sync
    # -----------------------------------------------------

    def load_firebase_config(self):
        if not CONFIG_FILE.exists():
            raise RuntimeError(
                "Не найден firebase_config.json. Создай его рядом с main.py."
            )

        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            config = json.load(file)

        api_key = config.get("api_key", "").strip()
        database_url = config.get("database_url", "").strip().rstrip("/")

        if not api_key or not database_url:
            raise RuntimeError(
                "В firebase_config.json должны быть api_key и database_url."
            )

        return api_key, database_url

    def get_firebase_token(self, api_key):
        # Сначала пробуем обновить ранее сохранённую сессию.
        if SESSION_FILE.exists():
            try:
                with open(SESSION_FILE, "r", encoding="utf-8") as file:
                    session = json.load(file)

                refresh_token = session.get("refresh_token")
                if refresh_token:
                    response = requests.post(
                        "https://securetoken.googleapis.com/v1/token",
                        params={"key": api_key},
                        data={
                            "grant_type": "refresh_token",
                            "refresh_token": refresh_token
                        },
                        timeout=20
                    )
                    response.raise_for_status()
                    result = response.json()

                    new_session = {
                        "id_token": result["id_token"],
                        "refresh_token": result["refresh_token"],
                        "local_id": result.get("user_id", session.get("local_id"))
                    }
                    with open(SESSION_FILE, "w", encoding="utf-8") as file:
                        json.dump(new_session, file, ensure_ascii=False, indent=2)
                    return new_session["id_token"], new_session["local_id"]
            except Exception:
                # Если сессия истекла или файл повреждён — создадим новую.
                pass

        # Создаём анонимного пользователя Firebase.
        response = requests.post(
            "https://identitytoolkit.googleapis.com/v1/accounts:signUp",
            params={"key": api_key},
            json={"returnSecureToken": True},
            timeout=20
        )
        response.raise_for_status()
        result = response.json()

        session = {
            "id_token": result["idToken"],
            "refresh_token": result["refreshToken"],
            "local_id": result["localId"]
        }

        with open(SESSION_FILE, "w", encoding="utf-8") as file:
            json.dump(session, file, ensure_ascii=False, indent=2)

        return session["id_token"], session["local_id"]

    def sync_with_firebase(self):
        self.screen.ids.status.text = "Подключение к Firebase..."

        try:
            api_key, database_url = self.load_firebase_config()
            token, user_id = self.get_firebase_token(api_key)

            # У каждого пользователя своя ветка в Realtime Database.
            url = f"{database_url}/users/{user_id}/transactions.json"

            # Получаем облачные операции.
            response = requests.get(
                url,
                params={"auth": token},
                timeout=20
            )
            response.raise_for_status()
            cloud_data = response.json() or {}

            cloud_items = list(cloud_data.values()) if isinstance(cloud_data, dict) else []

            # Объединяем локальные и облачные записи по уникальному id.
            merged = {}
            for item in cloud_items + self.transactions:
                if isinstance(item, dict) and item.get("id"):
                    merged[item["id"]] = item

            self.transactions = list(merged.values())
            self.save_transactions()

            # Отправляем объединённый список в облако.
            payload = {
                item["id"]: item for item in self.transactions
            }

            response = requests.put(
                url,
                params={"auth": token},
                json=payload,
                timeout=20
            )
            response.raise_for_status()

            self.refresh_screen()
            self.screen.ids.status.text = (
                f"Синхронизация завершена. Операций: {len(self.transactions)}"
            )

        except requests.exceptions.RequestException as error:
            self.screen.ids.status.text = "Ошибка сети или Firebase."
            Popup(
                title="Ошибка синхронизации",
                content=Label(
                    text=f"Не удалось связаться с Firebase.\n{error}",
                    halign="center"
                ),
                size_hint=(0.85, 0.5)
            ).open()

        except Exception as error:
            self.screen.ids.status.text = "Не удалось выполнить синхронизацию."
            Popup(
                title="Настройка Firebase",
                content=Label(
                    text=str(error),
                    halign="center"
                ),
                size_hint=(0.85, 0.5)
            ).open()


if __name__ == "__main__":
    ExpenseTrackerApp().run()
