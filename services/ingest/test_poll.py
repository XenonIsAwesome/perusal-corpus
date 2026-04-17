import unittest

from poll import backoff


class BackoffTest(unittest.TestCase):
    def test_cap(self):
        self.assertEqual(backoff(20), 60)
