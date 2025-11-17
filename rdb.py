#======================================================
#   РСУБД
#   
#   добавить:
#   - тесты
#   - маркеръ неактуальности записи
#   - разбиение на страницы
#   - вакуумизатор
#   - диспетчер очереди для предотвращения гонки данных
#   - отключаемое логгирование
#======================================================

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
РСУБД - объединение лучших черт двух движков
Поддерживает:
  - СОЗДАТЬ_ТАБЛИЦУ_ЕСЛИ_НЕ_СУЩЕСТВУЕТ
  - ВСТАВИТЬ В таблица (поля) ЗНАЧЕНИЯ (значения)
  - ВСТАВИТЬ В таблица ЗНАЧЕНИЯ 'JSON'
  - ВЫБРАТЬ * ИЛИ поля ИЗ таблица [ГДЕ условие] [УПОРЯДОЧИТЬ_ПО поле ВОЗРАСТАНИЕ/УБЫВАНИЕ]
  - Условия WHERE: =, !=, >, <, >=, <=, ПОДОБНО, МЕЖДУ, И, ИЛИ
"""

import os
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional, Union, Dict, Tuple
from datetime import datetime
from enum import Enum

# ======================
# АСТ
# ======================

class OpType(Enum):
    EQUALS      = "РАВНО"
    NOT_EQUALS  = "НЕ_РАВНО" 
    GREATER     = "БОЛЬШЕ"
    LESS        = "МЕНЬШЕ"
    GREATER_EQ  = "БОЛЬШЕ_ИЛИ_РАВНО"
    LESS_EQ     = "МЕНЬШЕ_ИЛИ_РАВНО"
    LIKE        = "ПОДОБНО"
    BETWEEN     = "МЕЖДУ"

class OrderDirection(Enum):
    ASC  = "ВОЗРАСТАНИЕ"
    DESC = "УБЫВАНИЕ"

@dataclass
class ASTNode:
    pass

@dataclass
class ColumnDef(ASTNode):
    name: str
    type_name: str
    constraints: List[str] = field(default_factory=list)

@dataclass
class CreateTable(ASTNode):
    table_name: str
    columns: List[ColumnDef]
    if_not_exists: bool = False

@dataclass
class Insert(ASTNode):
    table_name: str
    columns: Optional[List[str]] = None  # None означает JSON режим
    values: Union[List[Any], Dict[str, Any]] = field(default_factory=list)

@dataclass
class Select(ASTNode):
    table_name: str
    fields: List[str]
    where: Optional['Expression'] = None
    order_by: List['OrderBy'] = field(default_factory=list)

@dataclass
class OrderBy(ASTNode):
    column: str
    direction: OrderDirection

@dataclass
class BinaryExpression(ASTNode):
    left: 'Expression'
    operator: OpType
    right: 'Expression'

@dataclass
class Comparison(ASTNode):
    left: str
    operator: OpType
    right: Any

@dataclass
class LikeExpression(ASTNode):
    left: str
    pattern: str

@dataclass
class BetweenExpression(ASTNode):
    left: str
    start: Any
    end: Any

@dataclass
class LogicalExpression(ASTNode):
    left: 'Expression'
    operator: str  # "AND" or "OR"
    right: 'Expression'

@dataclass
class Identifier(ASTNode):
    name: str

@dataclass
class Value(ASTNode):
    value: Any

Expression = Union[BinaryExpression, Comparison, LikeExpression, BetweenExpression, LogicalExpression, Identifier, Value]

# ======================
# ЛЕКСЕРЪ
# ======================

class Token:
    def __init__(self, type_: str, value: str, pos: int):
        self.type = type_
        self.value = value
        self.pos = pos

    def __repr__(self):
        return f"Token({self.type}, {self.value!r})"

class Лексер:
    """Объединенный лексер с поддержкой русских ключевых слов и операторов"""
    # нижнее подчеркивание нормально прижилось, нет смысла менять на пробелы
    
    КЛЮЧЕВЫЕ_СЛОВА = {
        "СОЗДАТЬ_ТАБЛИЦУ"                   : "CREATE_TABLE",
        "СОЗДАТЬ_ТАБЛИЦУ_ЕСЛИ_НЕ_СУЩЕСТВУЕТ": "CREATE_TABLE_IF_NOT_EXISTS",
        "ВСТАВИТЬ"                          : "INSERT",
        "ВЫБРАТЬ"                           : "SELECT", 
        "ИЗ"                                : "FROM",
        "ГДЕ"                               : "WHERE",
        "УПОРЯДОЧИТЬ_ПО"                    : "ORDER_BY",
        "ВОЗРАСТАНИЕ"                       : "ASC",
        "УБЫВАНИЕ"                          : "DESC",
        "ЗНАЧЕНИЯ"                          : "VALUES",
        "В"                                 : "INTO",
        "И"                                 : "AND",
        "ИЛИ"                               : "OR",
        "НЕ"                                : "NOT",
        "ПЕРВИЧНЫЙ_КЛЮЧ"                    : "PRIMARY_KEY",
        "АВТОУВЕЛИЧЕНИЕ"                    : "AUTOINCREMENT",
        "ТЕКСТ"                             : "TEXT_TYPE",
        "ЧИСЛОВОЙ"                          : "NUMERIC_TYPE",
        "ПОДОБНО"                           : "LIKE",
        "МЕЖДУ"                             : "BETWEEN",
        "ПУСТО"                             : "NULL",
        "НЕ_ПУСТО"                          : "NOT_NULL"
    }
    
    ОПЕРАТОРЫ = {
        '='  : 'РАВНО',
        '!=' : 'НЕ_РАВНО', 
        '>'  : 'БОЛЬШЕ',
        '<'  : 'МЕНЬШЕ',
        '>=' : 'БОЛЬШЕ_ИЛИ_РАВНО',
        '<=' : 'МЕНЬШЕ_ИЛИ_РАВНО'
    }

    def __init__(self, text: str):
        self.text = text
        self.pos = 0
        self.tokens = []

    def tokenize(self) -> List[Token]:
        while self.pos < len(self.text):
            if self.text[self.pos].isspace():
                self.pos += 1
                continue

            # Обработка строк
            if self.text[self.pos] in ('"', "'"):
                self._process_string()
            # Обработка чисел
            elif self.text[self.pos].isdigit():
                self._process_number()
            # Обработка идентификаторов и ключевых слов
            elif self.text[self.pos].isalpha() or self.text[self.pos] == '_':
                self._process_identifier()
            # Обработка операторов
            elif self.text[self.pos] in '=!><':
                self._process_operator()
            # Обработка одиночных символов
            else:
                self._process_single_char()

        return self.tokens

    def _process_string(self):
        delimiter = self.text[self.pos]
        start = self.pos
        self.pos += 1
        
        while self.pos < len(self.text) and self.text[self.pos] != delimiter:
            self.pos += 1
            
        if self.pos >= len(self.text):
            raise SyntaxError(f"Незакрытая строка в позиции {start}")
            
        value = self.text[start+1:self.pos]
        self.tokens.append(Token("STRING", value, start))
        self.pos += 1

    def _process_number(self):
        start = self.pos
        while self.pos < len(self.text) and (self.text[self.pos].isdigit() or self.text[self.pos] == '.'):
            self.pos += 1
        value = self.text[start:self.pos]
        self.tokens.append(Token("NUMBER", value, start))

    def _process_identifier(self):
        start = self.pos
        while (self.pos < len(self.text) and 
               (self.text[self.pos].isalnum() or self.text[self.pos] in '_')):
            self.pos += 1
            
        ident_raw = self.text[start:self.pos]
        ident_upper = ident_raw.upper()
        
        # Проверяем ключевые слова (регистронезависимо)
        if ident_upper in self.КЛЮЧЕВЫЕ_СЛОВА:
            token_type = self.КЛЮЧЕВЫЕ_СЛОВА[ident_upper]
            self.tokens.append(Token(token_type, ident_upper, start))
        else:
            # Сохраняем оригинальный регистр для имён колонок/таблиц
            self.tokens.append(Token("IDENT", ident_raw, start))

    def _process_operator(self):
        start = self.pos
        current_char = self.text[self.pos]
        next_char = self.text[self.pos + 1] if self.pos + 1 < len(self.text) else None
        
        # Многосимвольные операторы
        if current_char == '!' and next_char == '=':
            self.tokens.append(Token("OP", "НЕ_РАВНО", start))
            self.pos += 2
        elif current_char == '>' and next_char == '=':
            self.tokens.append(Token("OP", "БОЛЬШЕ_ИЛИ_РАВНО", start))
            self.pos += 2
        elif current_char == '<' and next_char == '=':
            self.tokens.append(Token("OP", "МЕНЬШЕ_ИЛИ_РАВНО", start))
            self.pos += 2
        else:
            # Одиночные операторы
            if current_char in self.ОПЕРАТОРЫ:
                self.tokens.append(Token("OP", self.ОПЕРАТОРЫ[current_char], start))
            else:
                self.tokens.append(Token("OP", current_char, start))
            self.pos += 1

    def _process_single_char(self):
        char = self.text[self.pos]
        if char in '(),*;':
            self.tokens.append(Token(char, char, self.pos))
        self.pos += 1

# ======================
# ПАРСЕРЪ
# ======================

class Парсер:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Token:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else Token("EOF", "", self.pos)

    def consume(self, expected_type: str = None, expected_value: str = None) -> Token:
        tok = self.peek()
        if expected_type and tok.type != expected_type:
            raise SyntaxError(f"Ожидался токен {expected_type}, получен {tok.type} ({tok.value})")
        if expected_value and tok.value != expected_value:
            raise SyntaxError(f"Ожидалось значение {expected_value}, получено {tok.value}")
        self.pos += 1
        return tok

    def parse(self) -> ASTNode:
        first = self.peek().type
        if first in ("CREATE_TABLE", "CREATE_TABLE_IF_NOT_EXISTS"):
            return self._parse_create_table()
        elif first == "INSERT":
            return self._parse_insert()
        elif first == "SELECT":
            return self._parse_select()
        else:
            raise SyntaxError(f"Неизвестная команда: {self.peek().value}")

    def _parse_create_table(self) -> CreateTable:
        if_not_exists = self.peek().type == "CREATE_TABLE_IF_NOT_EXISTS"
        self.consume()
        table_name = self.consume("IDENT").value
        self.consume("(")
        
        columns = []
        while self.peek().type != ")":
            col_name = self.consume("IDENT").value
            col_type_token = self.consume()
            if col_type_token.type not in ("TEXT_TYPE", "NUMERIC_TYPE"):
                raise SyntaxError(f"Ожидался тип (ТЕКСТ или ЧИСЛОВОЙ), получен: {col_type_token.value}")
            col_type = col_type_token.value
            constraints = []
            
            # Парсим ограничения
            while self.peek().type in ("PRIMARY_KEY", "AUTOINCREMENT", "NOT_NULL", "UNIQUE"):
                constraints.append(self.consume().value)
                
            columns.append(ColumnDef(col_name, col_type, constraints))
            
            if self.peek().type == ",":
                self.consume(",")
            else:
                break
                
        self.consume(")")
        return CreateTable(table_name, columns, if_not_exists)

    def _parse_insert(self) -> Insert:
        self.consume("INSERT")
        self.consume("INTO")
        table_name = self.consume("IDENT").value

        # Проверяем режим вставки: классический или JSON
        if self.peek().type == "(":
            # Классический режим: ВСТАВИТЬ В таблица (колонки) ЗНАЧЕНИЯ (значения)
            self.consume("(")
            
            columns = []
            while self.peek().type != ")":
                columns.append(self.consume("IDENT").value)
                if self.peek().type == ",":
                    self.consume(",")
                else:
                    break
                    
            self.consume(")")
            self.consume("VALUES")
            self.consume("(")
            
            values = []
            while self.peek().type != ")":
                token = self.consume()
                if token.type == "STRING":
                    values.append(token.value)
                elif token.type == "NUMBER":
                    # Преобразуем к числу
                    if '.' in token.value:
                        values.append(float(token.value))
                    else:
                        values.append(int(token.value))
                elif token.type == "NULL":
                    values.append(None)
                else:
                    raise SyntaxError(f"Неожиданный тип значения: {token.type}")
                    
                if self.peek().type == ",":
                    self.consume(",")
                else:
                    break
                    
            self.consume(")")
            return Insert(table_name, columns, values)
        else:
            # JSON режим: ВСТАВИТЬ В таблица ЗНАЧЕНИЯ 'JSON'
            self.consume("VALUES")
            json_str = self.consume("STRING").value
            try:
                values_dict = json.loads(json_str)
                if not isinstance(values_dict, dict):
                    raise SyntaxError("JSON должен быть объектом (словарем)")
                return Insert(table_name, None, values_dict)
            except json.JSONDecodeError as e:
                raise SyntaxError(f"Неверный JSON в ЗНАЧЕНИЯ: {e}")

    def _parse_select(self) -> Select:
        self.consume("SELECT")
        
        fields = []
        if self.peek().value == "*":
            fields = ["*"]
            self.consume()
        else:
            while True:
                fields.append(self.consume("IDENT").value)
                if self.peek().type != ",":
                    break
                self.consume(",")
                
        self.consume("FROM")
        table_name = self.consume("IDENT").value

        where_clause = None
        if self.peek().type == "WHERE":
            self.consume("WHERE")
            where_clause = self._parse_expression()

        order_by = []
        if self.peek().type == "ORDER_BY":
            self.consume("ORDER_BY")
            order_by = self._parse_order_by()

        return Select(table_name, fields, where_clause, order_by)

    def _parse_order_by(self) -> List[OrderBy]:
        order_list = []
        while True:
            column = self.consume("IDENT").value
            direction = OrderDirection.ASC  # по умолчанию
            
            if self.peek().type in ("ASC", "DESC"):
                dir_token = self.consume()
                direction = OrderDirection.ASC if dir_token.value == "ВОЗРАСТАНИЕ" else OrderDirection.DESC
                
            order_list.append(OrderBy(column, direction))
            
            if self.peek().type != ",":
                break
            self.consume(",")
            
        return order_list

    def _parse_expression(self) -> Expression:
        return self._parse_or_expression()

    def _parse_or_expression(self) -> Expression:
        left = self._parse_and_expression()
        while self.peek().type == "OR":
            self.consume("OR")
            right = self._parse_and_expression()
            left = LogicalExpression(left, "OR", right)
        return left

    def _parse_and_expression(self) -> Expression:
        left = self._parse_comparison()
        while self.peek().type == "AND":
            self.consume("AND")
            right = self._parse_comparison()
            left = LogicalExpression(left, "AND", right)
        return left

    def _parse_comparison(self) -> Expression:
        # Поддержка скобок
        if self.peek().type == "(":
            self.consume("(")
            expr = self._parse_expression()
            self.consume(")")
            return expr

        left_token = self.consume("IDENT")
        left = left_token.value

        if self.peek().type == "OP":
            operator_token = self.consume("OP")
            operator_map = {
                "РАВНО"             : OpType.EQUALS,
                "НЕ_РАВНО"          : OpType.NOT_EQUALS,
                "БОЛЬШЕ"            : OpType.GREATER,
                "МЕНЬШЕ"            : OpType.LESS,
                "БОЛЬШЕ_ИЛИ_РАВНО"  : OpType.GREATER_EQ,
                "МЕНЬШЕ_ИЛИ_РАВНО"  : OpType.LESS_EQ
            }
            op_type = operator_map.get(operator_token.value)
            if op_type is None:
                raise SyntaxError(f"Неизвестный оператор: {operator_token.value}")

            right_token = self.consume()
            right_val = self._convert_token_value(right_token)
            return Comparison(left, op_type, right_val)

        elif self.peek().type == "LIKE":
            self.consume("LIKE")
            pattern = self.consume("STRING").value
            return LikeExpression(left, pattern)

        elif self.peek().type == "BETWEEN":
            self.consume("BETWEEN")
            start_tok = self.consume()
            self.consume("AND")
            end_tok = self.consume()
            return BetweenExpression(left, self._convert_token_value(start_tok), self._convert_token_value(end_tok))

        else:
            return Identifier(left)

    def _convert_token_value(self, token: Token) -> Any:
        """Конвертирует токен в значение"""
        if token.type == "STRING":
            return token.value
        elif token.type == "NUMBER":
            if '.' in token.value:
                return float(token.value)
            else:
                return int(token.value)
        elif token.type == "NULL":
            return None
        else:
            raise SyntaxError(f"Неожиданный тип значения: {token.type}")

# ======================
# ДВИЖОКЪ БАЗЫ 
# ======================

class РусскаяБД:
    """Объединенная СУБД с лучшими функциями обоих движков"""
    
    def __init__(self, data_dir: str = "db"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(exist_ok=True)
        self.schema_file = self.data_dir / "tables.json"
        self.schemas = self._load_schemas()

    def _load_schemas(self) -> Dict[str, Any]:
        if self.schema_file.exists():
            try:
                return json.loads(self.schema_file.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_schemas(self):
        self.schema_file.write_text(
            json.dumps(self.schemas, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def выполнить(self, запрос: str) -> Union[bool, List[Dict], str]:
        """Основной метод выполнения запроса"""
        try:
            лексер = Лексер(запрос)
            токены = лексер.tokenize()
            парсер = Парсер(токены)
            ast = парсер.parse()
            return self._интерпретировать(ast)
        except Exception as e:
            return f"[ОШИБКА] {e}"

    def _интерпретировать(self, node: ASTNode) -> Union[bool, List[Dict], str]:
        try:
            if isinstance(node, CreateTable):
                return self._создать_таблицу(node)
            elif isinstance(node, Insert):
                return self._вставить(node)
            elif isinstance(node, Select):
                return self._выбрать(node)
            else:
                return "[ОШИБКА] Неизвестный тип запроса"
        except Exception as e:
            return f"[ОШИБКА ВЫПОЛНЕНИЯ] {e}"

    def _создать_таблицу(self, node: CreateTable) -> bool:
        if node.if_not_exists and node.table_name in self.schemas:
            return True
            
        if node.table_name in self.schemas:
            return f"[ОШИБКА] Таблица {node.table_name} уже существует"

        # Сохраняем схему таблицы
        columns_info = {}
        pk_column = None
        
        for col in node.columns:
            columns_info[col.name] = {
                "type": col.type_name,
                "constraints": col.constraints
            }
            if "ПЕРВИЧНЫЙ_КЛЮЧ" in col.constraints:
                pk_column = col.name

        self.schemas[node.table_name] = {
            "columns": columns_info,
            "primary_key": pk_column
        }
        
        self._save_schemas()
        # Создаем файл для данных
        (self.data_dir / f"{node.table_name}.jsonl").touch(exist_ok=True)
        return True

    def _вставить(self, node: Insert) -> bool:
        if node.table_name not in self.schemas:
            return f"[ОШИБКА] Таблица {node.table_name} не существует"

        schema = self.schemas[node.table_name]
        pk_col = schema.get("primary_key")
        columns = schema["columns"]

        # Создаем запись
        record = {}
        
        # Обрабатываем автоинкремент
        if pk_col and "АВТОУВЕЛИЧЕНИЕ" in columns[pk_col].get("constraints", []):
            next_id = self._получить_следующий_id(node.table_name, pk_col)
            record[pk_col] = next_id

        # Заполняем поля в зависимости от режима вставки
        if node.columns is None:
            # JSON режим
            for col, value in node.values.items():
                # Не перезаписываем автоинкрементное поле
                if col == pk_col and "АВТОУВЕЛИЧЕНИЕ" in columns.get(col, {}).get("constraints", []):
                    continue
                record[col] = value
        else:
            # Классический режим
            if len(node.columns) != len(node.values):
                return "[ОШИБКА] Число колонок не совпадает с числом значений"
            for col, value in zip(node.columns, node.values):
                # Не перезаписываем автоинкрементное поле
                if col == pk_col and "АВТОУВЕЛИЧЕНИЕ" in columns.get(col, {}).get("constraints", []):
                    continue
                record[col] = value

        # Добавляем временную метку
        record['_создано_в'] = datetime.now().isoformat()

        # Записываем в файл
        try:
            with open(self.data_dir / f"{node.table_name}.jsonl", "a", encoding="utf-8") as f:
                json.dump(record, f, ensure_ascii=False)
                f.write("\n")
            return True
        except Exception as e:
            return f"[ОШИБКА ЗАПИСИ] {e}"

    def _получить_следующий_id(self, table_name: str, pk_col: str) -> int:
        """Получить следующий ID для автоинкремента"""
        data_file = self.data_dir / f"{table_name}.jsonl"
        if not data_file.exists():
            return 1
            
        max_id = 0
        try:
            with open(data_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        record = json.loads(line)
                        current_id = record.get(pk_col, 0)
                        if isinstance(current_id, int) and current_id > max_id:
                            max_id = current_id
        except:
            pass
            
        return max_id + 1

    def _выбрать(self, node: Select) -> List[Dict]:
        if node.table_name not in self.schemas:
            return [{"ошибка": f"Таблица {node.table_name} не существует"}]

        # Определяем поля для выборки
        if node.fields == ["*"]:
            fields = list(self.schemas[node.table_name]["columns"].keys())
        else:
            fields = node.fields

        # Читаем данные
        results = []
        data_file = self.data_dir / f"{node.table_name}.jsonl"
        
        if not data_file.exists():
            return results

        # Фильтрация и чтение
        with open(data_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                    
                try:
                    record = json.loads(line)
                    
                    # Применяем условие WHERE
                    if node.where is None or self._вычислить_условие(record, node.where):
                        # Выбираем только нужные поля
                        selected_record = {field: record.get(field) for field in fields}
                        results.append(selected_record)
                except:
                    continue

        # Сортировка
        if node.order_by:
            for order in reversed(node.order_by):
                results.sort(
                    key=lambda x: x.get(order.column, ''),
                    reverse=(order.direction == OrderDirection.DESC)
                )

        return results

    def _вычислить_условие(self, record: Dict, condition: Expression) -> bool:
        """Вычисляет условие WHERE для записи"""
        if isinstance(condition, LogicalExpression):
            left_val = self._вычислить_условие(record, condition.left)
            right_val = self._вычислить_условие(record, condition.right)
            if condition.operator == "AND":
                return left_val and right_val
            elif condition.operator == "OR":
                return left_val or right_val
            else:
                return False

        elif isinstance(condition, Comparison):
            left_val = record.get(condition.left)
            right_val = condition.right

            # Обработка None (NULL)
            if left_val is None or right_val is None:
                return False  # упрощённая логика: NULL не равен ничему

            if condition.operator == OpType.EQUALS:
                return left_val == right_val
            elif condition.operator == OpType.NOT_EQUALS:
                return left_val != right_val
            elif condition.operator == OpType.GREATER:
                return left_val > right_val
            elif condition.operator == OpType.LESS:
                return left_val < right_val
            elif condition.operator == OpType.GREATER_EQ:
                return left_val >= right_val
            elif condition.operator == OpType.LESS_EQ:
                return left_val <= right_val

        elif isinstance(condition, LikeExpression):
            left_val = str(record.get(condition.left, ""))
            pattern = condition.pattern
            # Преобразуем SQL LIKE в regex: % → .*, _ → .
            regex_pattern = pattern.replace('%', '.*').replace('_', '.')
            regex_pattern = '^' + regex_pattern + '$'
            try:
                return bool(re.match(regex_pattern, left_val, re.IGNORECASE))
            except re.error:
                return False

        elif isinstance(condition, BetweenExpression):
            left_val = record.get(condition.left)
            if left_val is None:
                return False
            try:
                left_num = float(left_val)
                start_num = float(condition.start)
                end_num = float(condition.end)
                return start_num <= left_num <= end_num
            except (ValueError, TypeError):
                left_str = str(left_val)
                start_str = str(condition.start)
                end_str = str(condition.end)
                return start_str <= left_str <= end_str

        elif isinstance(condition, Identifier):
            return bool(record.get(condition.name))

        elif isinstance(condition, Value):
            return bool(condition.value)

        return True

# ======================
# CLI Interface
# ======================

def main():
    db = РусскаяБД("db")
    print("🚀 Улучшенная русская SQL-СУБД")
    print("Команды: СОЗДАТЬ_ТАБЛИЦУ, ВСТАВИТЬ, ВЫБРАТЬ, ВЫЙТИ")
    print("Примеры:")
    print("  СОЗДАТЬ_ТАБЛИЦУ_ЕСЛИ_НЕ_СУЩЕСТВУЕТ users (id ЧИСЛОВОЙ ПЕРВИЧНЫЙ_КЛЮЧ АВТОУВЕЛИЧЕНИЕ, name ТЕКСТ)")
    print("  ВСТАВИТЬ В users (name) ЗНАЧЕНИЯ ('Алиса')")
    print("  ВСТАВИТЬ В users ЗНАЧЕНИЯ '{\"name\": \"Боб\"}'")
    print("  ВЫБРАТЬ * ИЗ users ГДЕ name ПОДОБНО 'А%'")
    print("  ВЫБРАТЬ * ИЗ users ГДЕ id МЕЖДУ 1 И 10")
    print("  ВЫБРАТЬ * ИЗ users ГДЕ name = 'Алиса' И id > 1")
    print()
    
    while True:
        try:
            query = input("SQL> ").strip()
            if query.upper() in ("ВЫЙТИ", "EXIT", "QUIT"):
                break
            if not query:
                continue
                
            result = db.выполнить(query)
            
            if isinstance(result, list):
                if result:
                    print(json.dumps(result, ensure_ascii=False, indent=2))
                else:
                    print("Нет данных")
            else:
                print(result)
                
        except KeyboardInterrupt:
            break
        except EOFError:
            break



if __name__ == "__main__":
    if len(sys.argv) > 1:
        # Выполнение одиночного запроса
        db = РусскаяБД("db")
        result = db.выполнить(" ".join(sys.argv[1:]))
        if isinstance(result, list):
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(result)
    else:
        main()


        """
        MiniSQLEngine - мини SQL движок на Python, 
        поддерживающий базовые операции 
        (Project, Aggregate functions, Group by, Distinct) 

        Mini-SQL-Engine от chaitanya100100 - еще один 
        учебный SQL движок с парсером и исполнителем запросов

        learndb-py - проект, цель которого - понять 
        внутреннее устройство баз данных путем реализации 
        RDBMS (клон SQLite) с нуля на Python


        | Проект          | Язык DSL     | Типы данных | Агрегаты    | GROUP BY | Постоянное хранилище | Индексы  | Код (строк) | Сложность     |
        | --------------- | ------------ | ----------- | ----------- | -------- | -------------------- | -------- | ----------- | ------------- |
        | РСУБД           |  Русский     |  Да         |  Нет        |  Нет     |  JSONL               |  Нет     | ~400        | Низкая        |
        | MiniSQLEngine   |  Английский  |  Частично   |  Да         |  Да      |  В памяти            |  Нет     | ~500        | Средняя       |
        | chaitanya100100 |  Английский  |  Нет        |  Частично   |  Нет     |  В памяти            |  Нет     | ~300        | Низкая        |
        | learndb-py      |  Английский  |  Да         |  Да         |  Да      |  Бинарный            |  B-tree  | ~2000       | Очень высокая |

        """