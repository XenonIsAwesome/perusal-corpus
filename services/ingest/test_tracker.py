import unittest

from tracker import Scan, is_stuck, latest, normalise


class TrackerTest(unittest.TestCase):
    def test_latest_wins_by_time(self):
        scans = [Scan("A1", "created", 1), Scan("A1", "in_transit", 5)]
        self.assertEqual(latest(scans)["A1"].state, "in_transit")

    def test_normalise_upper_cases_parcel(self):
        scan = normalise({"parcel": "a1", "state": "In Transit", "at": "7"})
        self.assertEqual((scan.parcel, scan.state, scan.at), ("A1", "in_transit", 7))

    def test_delivered_is_never_stuck(self):
        self.assertFalse(is_stuck(Scan("A1", "delivered", 0), now=10**9))

    def test_stuck_at_the_limit(self):
        self.assertTrue(is_stuck(Scan("A1", "in_transit", 0), now=72 * 3600))


if __name__ == "__main__":
    unittest.main()
