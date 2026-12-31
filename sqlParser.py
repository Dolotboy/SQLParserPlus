import re
import json

class Column:
    def __init__(self, name, dataType, attributes=None):
        self.name = name.replace("`", "") if name else name
        # Older editor versions could save canvas badges into dataType. Strip
        # those display-only suffixes when loading old JSON/model data.
        self.dataType = re.sub(r'(?:\s*\[(?:PK|NN|AI|UQ|DEFAULT[^\]]*)\])+$', '', dataType or '', flags=re.IGNORECASE) or dataType
        self.attributes = list(attributes or [])
        seen = set()
        self.attributes = [attribute for attribute in self.attributes
                           if not (str(attribute).upper() in seen or seen.add(str(attribute).upper()))]
        self.referenceTable = None
        self.referenceColumn = None

    @staticmethod
    def split_type_and_attributes(value):
        if value is None:
            return None, []

        value = value.strip()
        depth, quote, escaped, attribute_start = 0, None, False, None
        keywords = {"UNSIGNED", "NOT", "NULL", "AUTO_INCREMENT", "PRIMARY", "UNIQUE", "DEFAULT"}
        for match in re.finditer(r'\S+', value):
            token = match.group(0)
            if depth == 0 and quote is None and token.upper() in keywords:
                attribute_start = match.start()
                break
            for char in token:
                if escaped:
                    escaped = False
                elif char == "\\" and quote:
                    escaped = True
                elif quote:
                    if char == quote:
                        quote = None
                elif char in ("'", '"', '`'):
                    quote = char
                elif char == "(":
                    depth += 1
                elif char == ")":
                    depth = max(0, depth - 1)
        data_type = value[:attribute_start].strip() if attribute_start is not None else value
        suffix = value[attribute_start:].strip() if attribute_start is not None else ""
        matches = list(re.finditer(r'\b(UNSIGNED|NOT\s+NULL|NULL|AUTO_INCREMENT|PRIMARY\s+KEY|UNIQUE|DEFAULT)\b', suffix, re.IGNORECASE))
        attributes = []
        for index, match in enumerate(matches):
            keyword = re.sub(r'\s+', ' ', match.group(1).upper())
            if keyword == "NULL" and attributes and attributes[-1].upper() == "DEFAULT NULL":
                continue
            end = matches[index + 1].start() if index + 1 < len(matches) else len(suffix)
            clause = suffix[match.start():end].strip().rstrip(',')
            if keyword == "DEFAULT":
                expression = clause[len(match.group(1)):].strip()
                # NULL belongs to DEFAULT NULL, not a second column attribute.
                if expression.upper() == "NULL":
                    attributes.append("DEFAULT NULL")
                else:
                    attributes.append("DEFAULT" + (" " + expression if expression else ""))
            elif keyword == "NOT NULL":
                attributes.extend(["NOT", "NULL"])
            elif keyword == "PRIMARY KEY":
                attributes.extend(["PRIMARY", "KEY"])
            else:
                attributes.append(keyword)
        return data_type, attributes
    
    def add_reference(self, referenceTable, referenceColumn):
        self.referenceTable = referenceTable
        self.referenceColumn = referenceColumn
    
    def __str__(self):
        attributes_str = " ".join(self.attributes) if self.attributes else ""
        #return f"Column: {self.name} ({self.dataType}) {attributes_str}"
        return f"Column: {self.name} ({self.dataType})"
    
    def to_json(self):
        return json.dumps(self, default=lambda o: o.__dict__, 
            sort_keys=True, indent=4)

    def to_sql(self, omit_primary=False):
        name = self.name.replace("`", "")
        data_type = self.dataType if self.dataType else "VARCHAR(255)"
        attributes = self.attributes
        if omit_primary:
            attributes = [a for a in attributes if a.upper() not in {"PRIMARY", "KEY"}]
        attributes_str = " " + " ".join(attributes) if attributes else ""
        return f"`{name}` {data_type}{attributes_str}"

    @staticmethod
    def from_dict(data):
        col = Column(
            name=data.get('name'),
            dataType=data.get('dataType'),
            attributes=data.get('attributes')
        )
        col.referenceTable = data.get('referenceTable')
        col.referenceColumn = data.get('referenceColumn')
        return col

def sql_columns(names):
    return "(" + ", ".join(f"`{name}`" for name in names) + ")"


def key_columns(text):
    return [name.strip().strip("`") for name in text.split(",")]


def parse_foreign_key(definition):
    match = re.fullmatch(
        r'FOREIGN\s+KEY\s*\(([^)]+)\)\s+REFERENCES\s+`?(\w+)`?\s*\(([^)]+)\)'
        r'((?:\s+ON\s+(?:DELETE|UPDATE)\s+(?:CASCADE|SET\s+NULL|RESTRICT|NO\s+ACTION))*)',
        definition, re.IGNORECASE)
    if match:
        names, target, refs, action = match.groups()
        return key_columns(names), target, key_columns(refs), action.strip()


class Table:
    def __init__(self, name):
        self.name = name.replace("`", "") if name else name
        self.columns = []
        self.primaryKey = []
        self.uniqueKeys = []
        self.foreignKeys = []

    def add_foreign_key(self, names, target, references, action=""):
        if len(names) != len(references):
            return
        key = dict(columns=names, table=target, references=references, action=action)
        if key not in self.foreignKeys:
            self.foreignKeys.append(key)
            self.refresh_references()

    def refresh_references(self):
        # Legacy column fields show one target. Prefer a single-column FK.
        columns = {c.name: c for c in self.columns}
        for col in self.columns:
            col.add_reference(None, None)
        for key in sorted(self.foreignKeys, key=lambda k: len(k["columns"]), reverse=True):
            for name, ref in zip(key["columns"], key["references"]):
                if name in columns:
                    columns[name].add_reference(key["table"], ref)

    def add_column(self, column):
        self.columns.append(column)
    
    def __str__(self):
        return f"Table: {self.name}\nColumns: {', '.join(str(col) for col in self.columns)}"
    
    def to_json(self):
        return json.dumps(self, default=lambda o: o.__dict__, 
            sort_keys=False, indent=4)

    def to_sql(self):
        name = self.name.replace("`", "")
        sql = f"CREATE TABLE `{name}` (\n"
        primary = [c.name for c in self.columns if "PRIMARY" in c.attributes]
        if set(primary) == set(self.primaryKey):
            primary = self.primaryKey
        columns_sql = ["  " + col.to_sql(omit_primary=True) for col in self.columns]
        if primary:
            columns_sql.append("  PRIMARY KEY " + sql_columns(primary))
        for names in self.uniqueKeys:
            columns_sql.append("  UNIQUE " + sql_columns(names))
        sql += ",\n".join(columns_sql)
        sql += "\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;"
        return sql

    @staticmethod
    def from_dict(data):
        table = Table(data.get('name'))
        columns_data = data.get('columns', [])
        for col_data in columns_data:
            table.add_column(Column.from_dict(col_data))
        table.primaryKey = data.get("primaryKey", [])
        table.uniqueKeys = data.get("uniqueKeys", [])
        if "foreignKeys" in data:
            table.foreignKeys = data["foreignKeys"]
            table.refresh_references()
        else:
            legacy = [(c.name, c.referenceTable, c.referenceColumn) for c in table.columns
                      if c.referenceTable and c.referenceColumn]
            for name, target, ref in legacy:
                table.add_foreign_key([name], target, [ref])
        return table

class ViewColumn:
    def __init__(self, name, actualName=None, sourceTable=None):
        self.name = name.replace("`", "") if name else name
        self.actualName = actualName.replace("`", "") if actualName else actualName
        self.sourceTable = sourceTable.replace("`", "") if sourceTable else sourceTable

    def __str__(self):
        if self.sourceTable and self.actualName:
            return f"ViewColumn: {self.name} <- {self.sourceTable}.{self.actualName}"
        return f"ViewColumn: {self.name}"

    @staticmethod
    def from_dict(data):
        return ViewColumn(
            name=data.get('name'),
            actualName=data.get('actualName'),
            sourceTable=data.get('sourceTable')
        )

class View:
    def __init__(self, name):
        self.name = name.replace("`", "") if name else name
        self.columns = []

    def add_column(self, column):
        self.columns.append(column)

    def __str__(self):
        return f"View: {self.name}\nColumns: {', '.join(str(col) for col in self.columns)}"

    def to_json(self):
        return json.dumps(self, default=lambda o: o.__dict__, 
            sort_keys=False, indent=4)

    def to_sql(self):
        if not self.columns:
            return f"CREATE VIEW `{self.name}` AS SELECT *;"

        select_items = []
        source_tables = []
        for col in self.columns:
            actual_name = col.actualName or col.name
            source_table = col.sourceTable
            if source_table:
                source_tables.append(source_table)
                expr = f"`{source_table}`.`{actual_name}`"
            else:
                expr = f"`{actual_name}`"

            if col.name and col.name != actual_name:
                expr += f" AS `{col.name}`"
            select_items.append(expr)

        from_clause = ""
        if source_tables:
            unique_sources = list(dict.fromkeys(source_tables))
            from_clause = " FROM " + ", ".join(f"`{table}`" for table in unique_sources)

        return f"CREATE VIEW `{self.name}` AS\nSELECT {', '.join(select_items)}{from_clause};"

    @staticmethod
    def from_dict(data):
        view = View(data.get('name'))
        columns_data = data.get('columns', [])
        for col_data in columns_data:
            view.add_column(ViewColumn.from_dict(col_data))
        return view

class QueryCreateTable:
    def __init__(self, queryText):
        self.queryText = queryText
        self.table = self.extract_data()

    def extract_data(self):
        createStart = self.queryText.index("(")
        tableName = self.queryText[13:createStart].strip()
        tableInstance = Table(tableName)

        columnText = self.queryText[createStart + 1:self.queryText.rfind(")")]
        constraints = []
        for columnDef in self.extract_column_definitions(columnText):
            definition = re.sub(r'^CONSTRAINT\s+`?\w+`?\s+', '', columnDef, flags=re.I)
            if re.match(r'^(?:PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE)\b', definition, re.I):
                constraints.append(definition)
                continue
            columnParts = columnDef.strip().split(None, 1)
            if len(columnParts) >= 2:
                columnName = columnParts[0]
                columnDefinition = columnParts[1].strip()
                columnType, columnAttributes = Column.split_type_and_attributes(columnDefinition)
                columnInstance = Column(columnName, columnType or columnParts[1], columnAttributes)
                tableInstance.add_column(columnInstance)
        columns = {c.name: c for c in tableInstance.columns}
        for definition in constraints:
            match = re.fullmatch(r'(PRIMARY\s+KEY|UNIQUE(?:\s+(?:KEY|INDEX))?)\s*(?:`?\w+`?\s*)?\(([^)]+)\)', definition, re.I)
            if not match:
                foreign_key = parse_foreign_key(definition)
                if foreign_key:
                    tableInstance.add_foreign_key(*foreign_key)
                continue
            names = key_columns(match.group(2))
            if not all(name in columns for name in names):
                continue
            if match.group(1).upper().startswith("PRIMARY"):
                tableInstance.primaryKey = names
                for name in names:
                    if "PRIMARY" not in columns[name].attributes:
                        columns[name].attributes.extend(["PRIMARY", "KEY"])
            elif len(names) == 1:
                if "UNIQUE" not in columns[names[0]].attributes:
                    columns[names[0]].attributes.append("UNIQUE")
            else:
                tableInstance.uniqueKeys.append(names)
        return tableInstance

    def extract_column_definitions(self, columnText):
        columnDefinitions = []
        currentColumn = ""
        openParentheses = 0
        quote = None
        escaped = False

        for char in columnText:
            if escaped:
                escaped = False
            elif char == "\\" and quote:
                escaped = True
            elif quote:
                if char == quote:
                    quote = None
            elif char in ("'", '"', '`'):
                quote = char
            elif char == '(':
                openParentheses += 1
            elif char == ')':
                openParentheses -= 1
            
            if openParentheses == 0 and quote is None and char == ',':
                columnDefinitions.append(currentColumn.strip())
                currentColumn = ""
            else:
                currentColumn += char

        # Add the last column    
        columnDefinitions.append(currentColumn.strip())

        return columnDefinitions
    
    def __str__(self):
        return f"Query: {self.queryText}"

class QueryCreateView:
    def __init__(self, queryText):
        self.queryText = queryText
        self.view = None
        self.extract_data()

    def extract_data(self):
        view_name_match = re.search(r'CREATE\s+VIEW\s+`?([A-Za-z_][\w]*)`?', self.queryText, re.IGNORECASE)
        if not view_name_match:
            return

        view_name = view_name_match.group(1)
        self.view = View(view_name)

        from_match = re.search(r'FROM\s+`?([A-Za-z_][\w]*)`?(?:\s+AS\s+`?([A-Za-z_][\w]*)`?)?\s*$', self.queryText, re.IGNORECASE)
        default_source_table = from_match.group(1) if from_match else None

        select_match = re.search(r'SELECT\s+(.*?)\s*(?:FROM\b|$)', self.queryText, re.DOTALL | re.IGNORECASE)
        if not select_match:
            return

        select_clause = select_match.group(1).strip()
        if not select_clause:
            return

        for column_string in [part.strip() for part in select_clause.split(',')]:
            if not column_string:
                continue

            field = column_string.strip().rstrip(';')
            field = re.sub(r'\s+', ' ', field)

            alias_match = re.match(
                r'(?:`?([A-Za-z_][\w]*)`?\.)?`?([A-Za-z_][\w]*)`?(?:\s+AS\s+`?([A-Za-z_][\w]*)`?)?$',
                field,
                re.IGNORECASE,
            )
            if not alias_match:
                continue

            source_table, actual_name, alias = alias_match.groups()
            display_name = alias or actual_name or field
            view_column = ViewColumn(
                display_name,
                actualName=actual_name or display_name,
                sourceTable=source_table or default_source_table,
            )
            self.view.add_column(view_column)
    
    def __str__(self):
        return f"Query: {self.queryText}"

class AlterStatement:
    def __init__(self, alterType, alterText):
        self.alterType = alterType
        self.alterText = alterText
        self.concernedColumn = None
        self.columnReferenceTable = None
        self.columnReferenceColumn = None
        self.columnName = None
        self.newColumnName = None
        self.newColumnType = None
        self.newColumnAttributes = []
        self.extract_data()

    @staticmethod
    def normalize_name(value):
        if value is None:
            return None
        return value.strip().strip('`')

    def extract_data(self):
        text = self.alterText.strip()

        if self.alterType == "ADD FOREIGN KEY":
            definition = re.sub(r'^ADD\s+(?:CONSTRAINT\s+`?\w+`?\s+)?', '', text, flags=re.I)
            self.foreignKey = parse_foreign_key(definition)
            if self.foreignKey:
                names, target, refs, _ = self.foreignKey
                self.concernedColumn = ", ".join(names)
                self.columnReferenceTable = target
                self.columnReferenceColumn = ", ".join(refs)
        elif self.alterType in {"ADD PRIMARY KEY", "ADD UNIQUE KEY", "ADD KEY", "ADD INDEX"}:
            return
        elif self.alterType == "ADD":
            match = re.match(r'ADD\s+`?([\w]+)`?\s+(.+)$', text, re.IGNORECASE)
            if match:
                self.columnName = self.normalize_name(match.group(1))
                self.newColumnType, self.newColumnAttributes = Column.split_type_and_attributes(match.group(2).strip())
        elif self.alterType == "DROP COLUMN":
            match = re.match(r'DROP\s+COLUMN\s+`?([\w]+)`?', text, re.IGNORECASE)
            if match:
                self.columnName = self.normalize_name(match.group(1))
        elif self.alterType == "RENAME COLUMN":
            match = re.match(r'RENAME\s+COLUMN\s+`?([\w]+)`?\s+TO\s+`?([\w]+)`?', text, re.IGNORECASE)
            if match:
                self.columnName = self.normalize_name(match.group(1))
                self.newColumnName = self.normalize_name(match.group(2))
        elif self.alterType in {"ALTER COLUMN", "MODIFY COLUMN", "MODIFY"}:
            match = re.match(r'(?:ALTER|MODIFY)\s+COLUMN\s+`?([\w]+)`?\s+(.+)$', text, re.IGNORECASE)
            if not match:
                match = re.match(r'(?:ALTER|MODIFY)\s+`?([\w]+)`?\s+(.+)$', text, re.IGNORECASE)
            if match:
                self.columnName = self.normalize_name(match.group(1))
                self.newColumnType, self.newColumnAttributes = Column.split_type_and_attributes(match.group(2).strip())

class QueryAlterTable:
    def __init__(self, queryText):
        self.queryText = queryText
        self.table = None
        self.alterStatements = self.extract_data()
    
    def extract_data(self):
        # Extract the table name from the queryText.
        table_match = re.match(r'ALTER\s+TABLE\s+`?(\w+)`?\s+', self.queryText, re.IGNORECASE)
        if table_match:
            self.table = table_match.group(1)

        alter_statements = []
        if not self.table:
            return alter_statements

        text = self.queryText.strip()
        text = re.sub(r'^ALTER\s+TABLE\s+`?' + re.escape(self.table) + r'`?\s*', '', text, flags=re.IGNORECASE)
        text = text.strip()

        matches = list(re.finditer(
            r'(?i)(ADD\s+(?:CONSTRAINT\s+`?[A-Za-z_][\w]*`?\s+)?FOREIGN\s+KEY|ADD\s+PRIMARY\s+KEY|ADD\s+UNIQUE\s+KEY|ADD\s+KEY|ADD\s+INDEX|ADD\s+`?[A-Za-z_][\w]*`?|DROP\s+COLUMN|RENAME\s+COLUMN|ALTER\s+COLUMN|MODIFY\s+COLUMN|MODIFY\s+`?[A-Za-z_][\w]*`?|ALTER\s+`?[A-Za-z_][\w]*`?|RENAME\s+`?[A-Za-z_][\w]*`?)',
            text,
        ))

        if not matches:
            if text:
                alter_statements.append(AlterStatement(self.extract_alter_type(text), self.remove_alter_table(text)))
            return alter_statements

        for index, match in enumerate(matches):
            start = match.start(1)
            end = matches[index + 1].start(1) if index + 1 < len(matches) else len(text)
            statement = text[start:end].strip(' ,\n\r')
            if not statement:
                continue
            alter_type = self.extract_alter_type(statement)
            alter_text = self.remove_alter_table(statement)
            alter_statements.append(AlterStatement(alter_type, alter_text))

        return alter_statements

    def remove_alter_table(self, statement):
        # Remove the "ALTER TABLE (table_name)" part from the statement.
        return re.sub(r'^ALTER\s+TABLE\s+`?' + re.escape(self.table) + r'`?\s*', '', statement, flags=re.IGNORECASE).strip()

    def extract_alter_type(self, statement):
        # Define regular expressions to match alter statement types.
        alter_type_patterns = {
            "ADD FOREIGN KEY": r'ADD\s+(?:CONSTRAINT\s+`?[A-Za-z_][\w]*`?\s+)?FOREIGN\s+KEY',
            "ADD PRIMARY KEY": r'ADD\s+PRIMARY\s+KEY',
            "ADD UNIQUE KEY": r'ADD\s+UNIQUE\s+KEY',
            "ADD KEY": r'ADD\s+KEY',
            "ADD INDEX": r'ADD\s+INDEX',
            "ADD": r'ADD(?!\s+(?:CONSTRAINT\s+)?(?:FOREIGN\s+KEY|PRIMARY\s+KEY|UNIQUE\s+KEY|KEY\b|INDEX\b))',
            "DROP COLUMN": r'DROP\s+COLUMN',
            "DROP": r'DROP\b',
            "RENAME COLUMN": r'RENAME\s+COLUMN',
            "ALTER COLUMN": r'ALTER\s+COLUMN',
            "MODIFY COLUMN": r'MODIFY\s+COLUMN',
            "MODIFY": r'MODIFY\b',
            "RENAME": r'RENAME\b'
        }

        for alter_type, pattern in alter_type_patterns.items():
            if re.search(pattern, statement, re.IGNORECASE):
                return alter_type

        return "UNKNOWN"
    
    def __str__(self):
        return f"Query: {self.queryText}"

class Script:
    def __init__(self, scriptPath=None):
        if scriptPath:
            self.scriptText = self.format(scriptPath)
            self.queriesCreateTable = self.extract_queries_create_table()
            self.queriesCreateView = self.extract_queries_create_view()
            self.queriesAlterTable = self.extract_queries_alter_table()
        else:
            self.scriptText = ""
            self.queriesCreateTable = []
            self.queriesCreateView = []
            self.queriesAlterTable = []
            
    @staticmethod
    def from_dict(data):
        script = Script()
        script.scriptText = data.get('scriptText', "")
        # Note: Reconstructing queries objects completely from JSON might be overkill if we just want the model.
        # But for completeness, we could. However, the user request focuses on "Model" (DB/Tables).
        # We'll just load the text. If we need successful re-parsing, we rely on the tables list in DB.
        return script
    
    def format(self, scriptPath):
        with open(scriptPath, "r") as scriptFile:
            return "".join(line for line in scriptFile if not line.startswith("--"))

    def extract_queries_create_table(self):
        queries = self.scriptText.split(';')

        queryInstances = []

        for queryText in queries:
            queryInstance = None
            queryText = queryText.strip()
            if queryText:
                if "CREATE TABLE" in queryText:
                    queryInstance = QueryCreateTable(queryText)

                if queryInstance:
                    queryInstances.append(queryInstance)
        return queryInstances
    
    def extract_queries_create_view(self):
        queries = self.scriptText.split(';')

        queryInstances = []

        for queryText in queries:
            queryInstance = None
            queryText = queryText.strip()
            if queryText:
                if "CREATE VIEW" in queryText:
                    queryInstance = QueryCreateView(queryText)

                if queryInstance:
                    queryInstances.append(queryInstance)
        return queryInstances
    
    def extract_queries_alter_table(self):
        queryInstances = []
        matches = list(re.finditer(r'ALTER\s+TABLE\s+`?[A-Za-z_][\w]*`?', self.scriptText, re.IGNORECASE))

        for index, match in enumerate(matches):
            start = match.start()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(self.scriptText)
            queryText = self.scriptText[start:end].strip()
            if not queryText:
                continue
            queryText = queryText.split(';', 1)[0].strip()
            if queryText and 'ALTER TABLE' in queryText.upper():
                queryInstances.append(QueryAlterTable(queryText))

        return queryInstances
    
    def to_json(self):
        return json.dumps(self, default=lambda o: o.__dict__, 
            sort_keys=False, indent=4)
    
    def to_str(self):
        for table in self.tables:
            print(table.__str__())

class DB:
    def __init__(self, scriptPath=None):
        self.tables = []
        self.views = []
        if scriptPath:
            self.script = Script(scriptPath)
            self.build_model()
        else:
            self.script = Script()

    def remove_links(self, table, name=None):
        for source in self.tables:
            source.foreignKeys = [
                key for key in source.foreignKeys
                if not (source is table and (name is None or name in key["columns"]))
                and not (key["table"] == table.name and (name is None or name in key["references"]))
            ]
            source.refresh_references()

    def drop_column(self, table, name):
        self.remove_links(table, name)
        table.columns = [c for c in table.columns if c.name != name]
        table.primaryKey = [n for n in table.primaryKey if n != name]
        table.uniqueKeys = [names for names in table.uniqueKeys if name not in names]

    def rename_table(self, table, new_name):
        for source in self.tables:
            for key in source.foreignKeys:
                if key["table"] == table.name:
                    key["table"] = new_name
            source.refresh_references()
        table.name = new_name

    def rename_column(self, table, column, new_name):
        old_name = column.name
        column.name = new_name

        def rename(names):
            return [new_name if n == old_name else n for n in names]

        table.primaryKey = rename(table.primaryKey)
        table.uniqueKeys = [rename(names) for names in table.uniqueKeys]
        for source in self.tables:
            for key in source.foreignKeys:
                if source is table:
                    key["columns"] = rename(key["columns"])
                if key["table"] == table.name:
                    key["references"] = rename(key["references"])
            source.refresh_references()

    def build_model(self):
        self.tables = []
        self.views = []

        queriesToProceed = self.script.queriesCreateTable.copy() 
        for query in queriesToProceed[:]: 
            self.tables.append(query.table)

        queriesToProceed = self.script.queriesCreateView.copy() 
        for query in queriesToProceed[:]: 
            if query.view:
                self.views.append(query.view)

        queriesToProceed = self.script.queriesAlterTable.copy() 
        for query in queriesToProceed[:]: 
            for table in self.tables:
                if table.name == query.table:
                    for alterStatement in query.alterStatements:
                        if alterStatement.alterType == "ADD FOREIGN KEY":
                            if alterStatement.foreignKey:
                                table.add_foreign_key(*alterStatement.foreignKey)
                            continue

                        if alterStatement.alterType in {"ADD PRIMARY KEY", "ADD UNIQUE KEY", "ADD KEY", "ADD INDEX"}:
                            continue

                        if alterStatement.alterType == "ADD" and alterStatement.columnName:
                            if not any(column.name == alterStatement.columnName for column in table.columns):
                                table.add_column(Column(
                                    alterStatement.columnName,
                                    alterStatement.newColumnType or "VARCHAR(255)",
                                    alterStatement.newColumnAttributes or [],
                                ))

                        elif alterStatement.alterType in {"DROP COLUMN", "DROP"} and alterStatement.columnName:
                            self.drop_column(table, alterStatement.columnName)

                        elif alterStatement.alterType in {"RENAME COLUMN", "RENAME"} and alterStatement.columnName and alterStatement.newColumnName:
                            for column in table.columns:
                                if column.name == alterStatement.columnName:
                                    self.rename_column(table, column, alterStatement.newColumnName)

                        elif alterStatement.alterType in {"ALTER COLUMN", "MODIFY COLUMN", "MODIFY"} and alterStatement.columnName:
                            for column in table.columns:
                                if column.name == alterStatement.columnName:
                                    column.dataType = alterStatement.newColumnType or column.dataType
                                    if alterStatement.newColumnAttributes:
                                        column.attributes = alterStatement.newColumnAttributes

    def to_json(self):
        return json.dumps(self, default=lambda o: o.__dict__, 
            sort_keys=False, indent=4)

    def to_sql(self):
        sql_parts = []
        for table in self.tables:
            sql_parts.append(table.to_sql())

        for view in self.views:
            sql_parts.append(view.to_sql())

        for table in self.tables:
            table_name = table.name.replace("`", "")
            fks = []
            for key in table.foreignKeys:
                action = " " + key["action"] if key["action"] else ""
                fks.append(f"ALTER TABLE `{table_name}` ADD FOREIGN KEY {sql_columns(key['columns'])} "
                           f"REFERENCES `{key['table']}` {sql_columns(key['references'])}{action};")
            if fks:
                sql_parts.append("\n".join(fks))

        return "\n\n".join(sql_parts)

    @staticmethod
    def from_dict(data):
        db = DB()
        script_data = data.get('script')
        if script_data:
            db.script = Script.from_dict(script_data)

        tables_data = data.get('tables', [])
        for table_data in tables_data:
            db.tables.append(Table.from_dict(table_data))

        views_data = data.get('views', [])
        for view_data in views_data:
            db.views.append(View.from_dict(view_data))

        return db

def Main():
    scriptPath = input('Enter the script path: ')
    db = DB(scriptPath)
    with open(f"output.json", "w+") as outfile:
        outfile.write(db.to_json())
    input()

if __name__ == "__main__":
    Main()
