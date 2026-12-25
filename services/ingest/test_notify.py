import unittest

from notify import message


class NotifyTest(unittest.TestCase):
    def test_message(self):
        self.assertEqual(message("A1", "lost"), "A1 is lost")
