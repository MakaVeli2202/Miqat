import unittest

from location_picker import PickerOption, TypeToFilter


class TypeToFilterTests(unittest.TestCase):
    def setUp(self):
        self.picker = TypeToFilter(
            (
                PickerOption("United States", ("الولايات المتحدة",)),
                PickerOption("Saudi Arabia", ("السعودية",)),
                PickerOption("Austria", ("Österreich",)),
            )
        )

    def test_partial_query_filters_without_committing(self):
        self.assertEqual(self.picker.filter("unit"), ("United States",))
        self.assertIsNone(self.picker.resolve("unit"))

    def test_aliases_and_diacritics_are_searchable(self):
        self.assertEqual(self.picker.filter("oster"), ("Austria",))
        self.assertEqual(self.picker.filter("السعود"), ("Saudi Arabia",))
        self.assertEqual(self.picker.resolve("Österreich").value, "Austria")

    def test_empty_query_preserves_directory_order(self):
        self.assertEqual(
            self.picker.filter(""),
            ("United States", "Saudi Arabia", "Austria"),
        )

    def test_resolution_is_exact_and_whitespace_tolerant(self):
        self.assertEqual(self.picker.resolve("  Saudi Arabia  ").value, "Saudi Arabia")
        self.assertIsNone(self.picker.resolve("Saudi"))


if __name__ == "__main__":
    unittest.main()
