import os
import tempfile
import unittest

import pandas as pd

from main import Business, BusinessList, extract_coordinates_from_url


class TestBusinessModels(unittest.TestCase):
    def test_duplicate_business_is_ignored(self):
        bl = BusinessList()
        b1 = Business(name="Cafe Aroma", phone_number="555-0100", website="https://aroma.example")
        b2 = Business(name="Cafe Aroma", phone_number="555-0100", website="https://aroma.example")
        b3 = Business(name="Cafe Aroma", phone_number="555-0199", website="https://aroma.example")

        bl.add_business(b1)
        bl.add_business(b2)
        bl.add_business(b3)

        self.assertEqual(len(bl.business_list), 2)

    def test_export_csv_and_excel(self):
        bl = BusinessList()
        bl.add_business(
            Business(
                name="Indore Coffee House",
                address="MG Road, Indore",
                domain="coffee.example",
                website="https://coffee.example",
                phone_number="+91-731-000000",
                category="cafe",
                location="Indore",
                reviews_count=120,
                reviews_average=4.5,
                latitude=22.7196,
                longitude=75.8577,
            )
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            bl.save_at = tmpdir
            bl.save_to_csv("sample")
            bl.save_to_excel("sample")

            csv_path = os.path.join(tmpdir, "sample.csv")
            xlsx_path = os.path.join(tmpdir, "sample.xlsx")
            self.assertTrue(os.path.exists(csv_path))
            self.assertTrue(os.path.exists(xlsx_path))

            df = pd.read_csv(csv_path)
            self.assertEqual(len(df), 1)
            self.assertEqual(df.loc[0, "name"], "Indore Coffee House")
            self.assertAlmostEqual(df.loc[0, "reviews_average"], 4.5)

    def test_extract_coordinates_from_url(self):
        url = "https://www.google.com/maps/place/Test/@22.7195687,75.8577258,15z/data=!4m6"
        lat, lon = extract_coordinates_from_url(url)
        self.assertAlmostEqual(lat, 22.7195687)
        self.assertAlmostEqual(lon, 75.8577258)

    def test_extract_coordinates_invalid_url_returns_none(self):
        lat, lon = extract_coordinates_from_url("https://www.google.com/maps")
        self.assertIsNone(lat)
        self.assertIsNone(lon)


if __name__ == "__main__":
    unittest.main()
