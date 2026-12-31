import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlParser import DB


class CreateConstraintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = DB('Demo/example-script10.sql')
        cls.columns = {t.name: {c.name: c for c in t.columns} for t in cls.db.tables}

    def test_columns_and_types(self):
        columns = [c for t in self.db.tables for c in t.columns]
        self.assertEqual(len(columns), 139)
        for c in columns:
            self.assertNotIn(c.name.upper(), {'PRIMARY', 'UNIQUE', 'FOREIGN'})
            self.assertFalse(c.dataType.endswith(','))
        self.assertEqual(self.columns['catalog_products']['name_en'].dataType, 'VARCHAR(60)')
        self.assertEqual(self.columns['provider_products']['price'].dataType, 'DECIMAL(8,2)')
        self.assertEqual(self.columns['providers']['payment_methods'].dataType, "SET('cash','interac','card')")

    def test_keys(self):
        for name, columns in self.columns.items():
            primary = [c.name for c in columns.values() if 'PRIMARY' in c.attributes]
            expected = {'favorites': ['user_id', 'provider_id'], 'provider_private': ['provider_id']}
            self.assertEqual(primary, expected.get(name, ['id']), name)
        self.assertIn('UNIQUE', self.columns['catalog_products']['name_key'].attributes)
        self.assertNotIn('UNIQUE', self.columns['providers']['name_key'].attributes)
        prices = self.columns['sales_point_prices']
        self.assertEqual(prices['provider_id'].referenceTable, 'providers')
        self.assertEqual(prices['sales_point_id'].referenceTable, 'sales_points')
        self.assertEqual(prices['sales_point_id'].referenceColumn, 'id')

    def test_round_trip(self):
        sql = DB.from_dict(json.loads(self.db.to_json())).to_sql()
        self.assertEqual(sql.count('PRIMARY KEY'), 17)
        self.assertEqual(sql.count('UNIQUE'), 11)
        self.assertEqual(sql.count('FOREIGN KEY'), 29)
        self.assertIn('PRIMARY KEY (`user_id`, `provider_id`)', sql)
        self.assertIn('UNIQUE (`name_key`, `town_key`)', sql)
        self.assertIn('FOREIGN KEY (`provider_product_id`, `provider_id`) REFERENCES `provider_products` (`id`, `provider_id`) ON DELETE CASCADE', sql)
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'export.sql'
            path.write_text(sql)
            self.assertEqual(DB(path).to_sql(), sql)

    def test_edit_shared_foreign_keys(self):
        db = DB.from_dict(json.loads(self.db.to_json()))
        tables = {t.name: t for t in db.tables}
        prices = tables['sales_point_prices']
        points = tables['sales_points']
        db.rename_table(points, 'locations')
        db.rename_column(points, points.columns[0], 'location_id')
        self.assertIn('REFERENCES `locations` (`location_id`, `provider_id`)', db.to_sql())
        db.drop_column(prices, 'sales_point_id')
        self.assertEqual(prices.uniqueKeys, [])
        self.assertEqual([key['table'] for key in prices.foreignKeys], ['providers', 'provider_products'])
