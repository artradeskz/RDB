#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import secrets
import tkinter as tk
from tkinter import messagebox
import os
import shutil
import uuid
import random
from pathlib import Path
from datetime import datetime

# Импортируем вашу СУБД
try:
    from rdb import РусскаяБД
except ImportError:
    messagebox.showerror("Ошибка", "Не найден модуль rdb.py в текущей директории!")
    exit(1)

# Список имён для генерации
RU_NAMES = ["Анна", "Борис", "Вера", "Глеб", "Дарья", "Евгений", "Зоя", "Иван", "Кира", "Лев", "Мария", "Никита"]

class RDBTesterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Тестер СУБД")
        self.root.geometry("900x650")
        self.root.resizable(True, True)

        self.db = РусскаяБД("db")
        self.tables_by_scenario = {}

        self.сгенерированные_ячейки = []

        # Фрейм для кнопок
        self.button_frame = tk.Frame(root)
        self.button_frame.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        # Создаём 33 кнопки
        self.scenario_buttons = []
        for i in range(1, 34):
            btn = tk.Button(
                self.button_frame,
                text=f"{i} сценарий",
                command=lambda idx=i: self.run_scenario(idx),
                width=15,
                height=2
            )
            row = (i - 1) // 6
            col = (i - 1) % 6
            btn.grid(row=row, column=col, padx=5, pady=5)
            self.scenario_buttons.append(btn)

        # Кнопка 34: удалить всё
        self.clear_button = tk.Button(
            self.button_frame,
            text="УДАЛИТЬ ВСЁ",
            command=self.clear_database,
            width=15,
            height=2,
            bg="red",
            fg="white",
            activebackground="darkred"
        )
        self.clear_button.grid(row=6, column=0, columnspan=6, pady=20)

        # Лог — СОЗДАЁМ ДО вызова _restore_known_tables
        self.log_text = tk.Text(root, height=10, state=tk.DISABLED)
        self.log_text.pack(padx=10, pady=(0, 10), fill=tk.BOTH, expand=False)

        # 🔁 Теперь можно безопасно логировать
        self._restore_known_tables()

        
    def _restore_known_tables(self):
        """Восстанавливает информацию о таблицах, созданных в прошлых сессиях"""
        # Проверяем наличие таблицы "история" (сценарий 10)
        if "история" in self.db.schemas:
            self.tables_by_scenario[10] = "история"
            self.log("ℹ️ Обнаружена существующая таблица 'история' (сценарий 10)") 

        # Опционально: можно добавить другие фиксированные таблицы здесь
        # Например: if "пользователи" in self.db.schemas: ...

    def log(self, message):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        print(message)

    def run_scenario(self, num):
        try:
            # ========== СОЗДАНИЕ ТАБЛИЦ ==========
            if num == 1:
                table_name = f"таблица_1_{uuid.uuid4().hex[:6]}"
                query = f"СОЗДАТЬ_ТАБЛИЦУ {table_name} (id ЧИСЛОВОЙ ПЕРВИЧНЫЙ_КЛЮЧ АВТОУВЕЛИЧЕНИЕ, имя ТЕКСТ)"
                result = self.db.выполнить(query)
                self._handle_result(num, result, f"создана таблица '{table_name}'")

            elif num == 2:
                table_name = f"пользователи_{uuid.uuid4().hex[:6]}"
                query = (
                    f"СОЗДАТЬ_ТАБЛИЦУ {table_name} ("
                    "id ЧИСЛОВОЙ ПЕРВИЧНЫЙ_КЛЮЧ АВТОУВЕЛИЧЕНИЕ, "
                    "логин ТЕКСТ НЕ_ПУСТО, "
                    "возраст ЧИСЛОВОЙ, "
                    "email ТЕКСТ"
                    ")"
                )
                result = self.db.выполнить(query)
                if isinstance(result, bool) and result:
                    self.tables_by_scenario[2] = table_name
                self._handle_result(num, result, f"создана таблица '{table_name}'")

            elif num == 3:
                table_name = f"категории_{uuid.uuid4().hex[:6]}"
                query = (
                    f"СОЗДАТЬ_ТАБЛИЦУ {table_name} ("
                    "код ТЕКСТ ПЕРВИЧНЫЙ_КЛЮЧ, "
                    "название ТЕКСТ НЕ_ПУСТО"
                    ")"
                )
                result = self.db.выполнить(query)
                if isinstance(result, bool) and result:
                    self.tables_by_scenario[3] = table_name
                self._handle_result(num, result, f"создана таблица '{table_name}'")

            elif num == 4:
                table_name = f"логи_{uuid.uuid4().hex[:6]}"
                query = (
                    f"СОЗДАТЬ_ТАБЛИЦУ {table_name} ("
                    "сообщение ТЕКСТ, "
                    "уровень ТЕКСТ, "
                    "время_сек ЧИСЛОВОЙ"
                    ")"
                )
                result = self.db.выполнить(query)
                if isinstance(result, bool) and result:
                    self.tables_by_scenario[4] = table_name
                self._handle_result(num, result, f"создана таблица '{table_name}'")

            elif num == 5:
                # Повторное создание таблицы из сценария 2
                if 2 in self.tables_by_scenario:
                    table_name = self.tables_by_scenario[2]
                    query = (
                        f"СОЗДАТЬ_ТАБЛИЦУ {table_name} ("
                        "id ЧИСЛОВОЙ ПЕРВИЧНЫЙ_КЛЮЧ АВТОУВЕЛИЧЕНИЕ, "
                        "логин ТЕКСТ НЕ_ПУСТО"
                        ")"
                    )
                    result = self.db.выполнить(query)
                    self._handle_result(num, result, f"попытка повторного создания '{table_name}'")
                else:
                    msg = "⚠️ Сценарий 5: таблица из сценария 2 ещё не создана"
                    self.log(msg)
                    messagebox.showwarning("Предупреждение", msg)

            # ========== ВСТАВКА ДАННЫХ ==========
            elif num == 6:
                if 2 not in self.tables_by_scenario:
                    raise ValueError("Таблица из сценария 2 не создана")
                table = self.tables_by_scenario[2]
                suffix = random.randint(1000, 9999)
                login = f"user_{suffix}"
                age = random.randint(18, 99)
                email = f"{login}@example.com"
                json_data = {"логин": login, "возраст": age, "email": email}
                query = f"ВСТАВИТЬ В {table} ЗНАЧЕНИЯ '{json.dumps(json_data, ensure_ascii=False)}'"
                result = self.db.выполнить(query)
                self._handle_result(num, result, f"вставлено в '{table}': {json_data}")

            elif num == 7:
                if 3 not in self.tables_by_scenario:
                    raise ValueError("Таблица из сценария 3 не создана")
                table = self.tables_by_scenario[3]
                code = f"CAT-{random.randint(100, 999)}"
                title = f"Категория {random.choice(RU_NAMES)}"
                query = f"ВСТАВИТЬ В {table} (код, название) ЗНАЧЕНИЯ ('{code}', '{title}')"
                result = self.db.выполнить(query)
                self._handle_result(num, result, f"вставлено в '{table}': {code}, {title}")

            elif num == 8:
                if 4 not in self.tables_by_scenario:
                    raise ValueError("Таблица из сценария 4 не создана")
                table = self.tables_by_scenario[4]
                msg = f"Событие №{random.randint(1, 1000)}"
                level = random.choice(["INFO", "WARN", "ERROR"])
                timestamp = int(datetime.now().timestamp()) + random.randint(-3600, 3600)
                json_data = {"сообщение": msg, "уровень": level, "время_сек": timestamp}
                query = f"ВСТАВИТЬ В {table} ЗНАЧЕНИЯ '{json.dumps(json_data, ensure_ascii=False)}'"
                result = self.db.выполнить(query)
                self._handle_result(num, result, f"вставлено в '{table}': {json_data}")

            elif num == 9:
                if 2 not in self.tables_by_scenario:
                    raise ValueError("Таблица из сценария 2 не создана")
                table = self.tables_by_scenario[2]
                suffix = random.randint(1000, 9999)
                query = f"ВСТАВИТЬ В {table} (логин, возраст, email) ЗНАЧЕНИЯ ('user2_{suffix}', {random.randint(20, 40)}, 'user2_{suffix}@test.ru')"
                result = self.db.выполнить(query)
                self._handle_result(num, result, f"вставлено (классически) в '{table}'")

            # --- СЦЕНАРИЙ 10: таблица "история" ---
            elif num == 10:
                table_name = "история"
                query = (
                    f"СОЗДАТЬ_ТАБЛИЦУ {table_name} ("
                    "идентификатор_документа ТЕКСТ, "
                    "владелец_документа ТЕКСТ, "
                    "имя_файла ТЕКСТ, "
                    "название_листа ТЕКСТ, "
                    "ячейка ТЕКСТ, "
                    "содержимое ТЕКСТ, "
                    "дата_и_время_изменения ТЕКСТ, "
                    "дата_и_время_получения_уведомления ТЕКСТ, "
                    "имя_пользователя_внесшего_изменение ТЕКСТ"
                    ")"
                )
                result = self.db.выполнить(query)
                if isinstance(result, bool) and result:
                    self.tables_by_scenario[10] = table_name
                self._handle_result(num, result, f"создана таблица '{table_name}'")

            # --- СЦЕНАРИЙ 11: заполнение таблицы "история" ---
            elif num == 11:
                # ✅ Теперь проверяем ТОЛЬКО наличие таблицы "история" в схеме СУБД
                if "история" not in self.db.schemas:
                    msg = "⚠️ Сценарий 11: таблица 'история' не создана. Выполните сценарий 10 сначала."
                    self.log(msg)
                    messagebox.showwarning("Предупреждение", msg)
                    return

                # Мини-окно для ввода количества строк
                count_window = tk.Toplevel(self.root)
                count_window.title("Сколько строк вставить?")
                count_window.geometry("300x120")
                count_window.transient(self.root)
                count_window.grab_set()

                tk.Label(count_window, text="Количество строк (1–1000000):").pack(pady=10)
                entry = tk.Entry(count_window, width=10)
                entry.pack()
                entry.insert(0, "10")

                result_container = [None]

                def submit():
                    try:
                        n = int(entry.get())
                        if 1 <= n <= 1000000:
                            result_container[0] = n
                            count_window.destroy()
                        else:
                            messagebox.showerror("Ошибка", "Введите число от 1 до 1000")
                    except ValueError:
                        messagebox.showerror("Ошибка", "Некорректное число")

                tk.Button(count_window, text="OK", command=submit).pack(pady=10)
                self.root.wait_window(count_window)

                n_rows = result_container[0]
                if n_rows is None:
                    return

                def num_to_col(n):
                    if n < 0:
                        return "A"
                    col = ""
                    while n >= 0:
                        col = chr(ord('A') + (n % 26)) + col
                        n = n // 26 - 1
                    return col

                file_ids = [str(random.randint(1000, 9999)) for _ in range(7)]
                user_names = [
                    "Александр", "Мария", "Дмитрий", "Елена", "Сергей", "Ольга", "Андрей",
                    "Наталья", "Игорь", "Татьяна", "Павел", "Юлия", "Владимир", "Анна", "Константин"
                ]

                table = "история"
                success_count = 0

                for _ in range(n_rows):
                    col_idx = random.randint(0, 200)
                    row_idx = random.randint(0, 27000)
                    cell = f"{num_to_col(col_idx)}{row_idx + 1}"
                    self.сгенерированные_ячейки.append(cell)

                    if random.choice([True, False]):
                        content = secrets.token_hex(8)
                    else:
                        f_col = num_to_col(random.randint(0, 200))
                        f_row = random.randint(1, 27001)
                        content = f"={f_col}{f_row}"

                    record = {
                        "идентификатор_документа": random.choice(file_ids),
                        "владелец_документа": random.choice(user_names),
                        "имя_файла": f"документ_{random.randint(1, 50)}.xlsx",
                        "название_листа": f"Лист{random.randint(1, 10)}",
                        "ячейка": cell,
                        "содержимое": content,
                        "дата_и_время_изменения": datetime.now().isoformat(),
                        "дата_и_время_получения_уведомления": datetime.now().isoformat(),
                        "имя_пользователя_внесшего_изменение": random.choice(user_names)
                    }

                    query = f"ВСТАВИТЬ В {table} ЗНАЧЕНИЯ '{json.dumps(record, ensure_ascii=False)}'"
                    result = self.db.выполнить(query)
                    if isinstance(result, bool) and result:
                        success_count += 1

                msg = f"✅ Сценарий 11: вставлено {success_count} из {n_rows} строк в таблицу 'история'"
                self.log(msg)
                messagebox.showinfo("Сценарий 11", msg)


            # --- СЦЕНАРИЙ 12: выборка по случайной ячейке из сгенерированных ---
            elif num == 12:
                if not self.сгенерированные_ячейки:
                    msg = "⚠️ Сценарий 12: нет сгенерированных ячеек. Выполните сценарий 11 сначала."
                    self.log(msg)
                    return

                if "история" not in self.db.schemas:
                    msg = "⚠️ Сценарий 12: таблица 'история' не существует."
                    self.log(msg)
                    return

                # Выбираем случайную ячейку
                целевая_ячейка = random.choice(self.сгенерированные_ячейки)
                query = f"ВЫБРАТЬ * ИЗ история ГДЕ ячейка = '{целевая_ячейка}'"
                result = self.db.выполнить(query)

                if isinstance(result, list):
                    if result:
                        output = json.dumps(result, ensure_ascii=False, indent=2)
                        self.log(f"✅ Сценарий 12: найдено {len(result)} записей для ячейки '{целевая_ячейка}'")
                        self.log("Результат запроса:")
                        self.log(output)
                    else:
                        self.log(f"ℹ️ Сценарий 12: записей для ячейки '{целевая_ячейка}' не найдено")
                else:
                    self.log(f"❌ Сценарий 12: ошибка выполнения — {result}")


            else:
                msg = f"ℹ️ Сценарий {num}: ещё не реализован"
                self.log(msg)
                messagebox.showinfo(f"Сценарий {num}", msg)    

        except Exception as e:
            error_msg = f"💥 Сценарий {num}: исключение — {e}"
            self.log(error_msg)
            messagebox.showerror("Ошибка", error_msg)

    def _handle_result(self, num, result, success_msg):
        if isinstance(result, bool) and result is True:
            msg = f"✅ Сценарий {num}: {success_msg}"
            self.log(msg)
            messagebox.showinfo(f"Сценарий {num}", msg)
        else:
            msg = f"❌ Сценарий {num}: ошибка — {result}"
            self.log(msg)
            messagebox.showerror(f"Сценарий {num}", msg)

    def clear_database(self):
        if messagebox.askyesno("Подтверждение", "Вы уверены, что хотите УДАЛИТЬ ВСЮ БАЗУ ДАННЫХ? Это действие необратимо!"):
            try:
                db_path = Path("db")
                if db_path.exists() and db_path.is_dir():
                    shutil.rmtree(db_path)
                self.log("🗑️ База данных полностью удалена.")
                messagebox.showinfo("Успех", "Папка 'db' удалена. База очищена.")
                self.db = РусскаяБД("db")
                self.tables_by_scenario.clear()
            except Exception as e:
                error_msg = f"❌ Ошибка при удалении базы: {e}"
                self.log(error_msg)
                messagebox.showerror("Ошибка", error_msg)

if __name__ == "__main__":
    root = tk.Tk()
    app = RDBTesterApp(root)
    root.mainloop()