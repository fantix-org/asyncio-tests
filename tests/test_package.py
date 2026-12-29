import unittest


class PackageTests(unittest.TestCase):

    def test_import(self):
        import asyncio_tests

        self.assertEqual(asyncio_tests.__name__, 'asyncio_tests')


if __name__ == '__main__':
    unittest.main()
