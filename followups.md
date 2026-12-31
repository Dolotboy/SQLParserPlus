# SQLParserPlus implementation notes

## Table constraints in example-script10.sql

[The MySQL example](Demo/example-script10.sql) declares keys inside `CREATE TABLE`.
The parser used to read every entry in the table body as a column. That produced
196 columns, including 57 named `PRIMARY`, `FOREIGN` or `UNIQUE`. The schema
actually contains 139 columns across 17 tables.

### How the parser separates columns and constraints

In [sqlParser.py](sqlParser.py), `QueryCreateTable.extract_column_definitions()`
checks each comma before appending it to the current definition. A comma outside
quotes and parentheses ends the definition. This removes the trailing comma from
`name_en VARCHAR(60),` while preserving the commas in `DECIMAL(8,2)` and
`SET('cash','interac','card')`. With the split handled here, `Script.format()`
no longer needs to rewrite commas or strip spaces from selected types.

`QueryCreateTable.extract_data()` collects table constraints while creating the
columns. It then resolves the constraints against the complete set of columns.
This also handles a key declared before one of its columns.

### Why a primary key needs both column flags and an ordered list

The `favorites` table declares one key across two columns.

```sql
PRIMARY KEY (user_id, provider_id)
```

Both columns receive the `PRIMARY` and `KEY` attributes. The existing diagram
code already uses these attributes to draw a `[PK]` badge on each column.
`Table.primaryKey` stores `["user_id", "provider_id"]` so the parser remembers
the declared key order even when it differs from the column order.

During export, `Table.to_sql()` suppresses inline primary key declarations and
emits one table constraint. It uses the saved order while the same columns are
marked as primary. If the user changes the membership, export uses the current
column order. This prevents two checked columns from producing two separate
primary key declarations.

### Why composite uniqueness stays at table level

In `providers`, `UNIQUE (name_key, town_key)` allows two providers to share a
name if they operate in different towns. Marking each column as individually
unique would reject valid rows. `Table.uniqueKeys` stores each such group as an
ordered list. A single-column constraint such as `UNIQUE (name_key)` in
`catalog_products` still uses the column's `UNIQUE` attribute.

### How a column can participate in several foreign keys

The most useful example is `sales_point_prices`. Its `provider_id` column
participates in all three constraints below.

```sql
FOREIGN KEY (provider_id)
    REFERENCES providers(id) ON DELETE CASCADE,
FOREIGN KEY (sales_point_id, provider_id)
    REFERENCES sales_points(id, provider_id) ON DELETE CASCADE,
FOREIGN KEY (provider_product_id, provider_id)
    REFERENCES provider_products(id, provider_id) ON DELETE CASCADE
```

The old `Column.referenceTable` and `Column.referenceColumn` fields could hold
only one target. Assigning another target overwrote the previous one.
`Table.foreignKeys` now stores one record per constraint. The second constraint
above becomes the following record.

```json
{
  "columns": ["sales_point_id", "provider_id"],
  "table": "sales_points",
  "references": ["id", "provider_id"],
  "action": "ON DELETE CASCADE"
}
```

The two lists pair by position. Together they require the sales point and
provider to match **the same row** in `sales_points`. Two independent foreign
keys could match different rows and lose that guarantee.

`parse_foreign_key()` handles the definition in both `CREATE TABLE` and
`ALTER TABLE … ADD FOREIGN KEY`. On export, `DB.to_sql()` writes each group
as one `ALTER TABLE` statement after creating the tables, including the saved
referential actions.

For older JSON saves, `Table.from_dict()` reconstructs single-column keys from
the legacy fields. `Table.refresh_references()` keeps one target in those fields,
giving priority to a single-column key. Use `Table.foreignKeys` whenever all
relationships matter. Older saves cannot recover relationships they never stored.

### Why the diagram editor changed

Parsing and primary key badges alone required no changes to [app.pyw](app.pyw).
The old `draw_links()` read one target per column, so it could draw only one of
the three links from `sales_point_prices.provider_id`. It now iterates over
`Table.foreignKeys` and uses `zip(columns, references)` to draw each pair.
All lines belonging to one constraint share its index in the canvas tag.

The editing commands also need to update the data that drawing and export read.

| Editor action | Effect on the model |
| --- | --- |
| Draw a link | `Table.add_foreign_key()` adds a single-column constraint. |
| Delete a line | Removes the entire foreign key, including the other line of a composite key. |
| Delete links from a column | `DB.remove_links()` removes all incoming and outgoing foreign keys involving that column. |
| Rename a table or column | `DB.rename_table()` and `DB.rename_column()` update the names stored in affected constraints. |
| Drop a column | `DB.drop_column()` removes affected foreign keys and unique groups and removes the column from the primary key. |

The editor can display imported composite foreign keys. Drawing a link still
creates a single-column key, and the diagram has no group badge for composite
`UNIQUE` constraints.

### How to verify the change

Run the suite from the repository root with a graphical display available for
the Tkinter tests.

```sh
python3 -m unittest discover -s "Unit Test" -v
```

- [Parser tests](Unit%20Test/test_create_constraints.py) check column types,
  key membership, edits to shared keys, JSON reload and SQL reimport. The
  exported schema contains 17 primary keys, 29 foreign keys and 11 unique constraints.
- [Diagram test](Unit%20Test/test_create_constraints_ui.py) opens the SQL file
  through the File menu. It expects 18 primary key badges because `favorites`
  has a two-column primary key, and 33 lines because four of the 29 foreign
  keys each connect two pairs of columns.
