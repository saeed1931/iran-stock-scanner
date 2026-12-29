import unittest
from unittest import mock
import market_watch_worker as worker

class FeedParserTests(unittest.TestCase):
    def test_envelope(self):
        self.assertEqual(worker.split_envelope("m@s@p@b@7"), ["m","s","p","b","7"])
        with self.assertRaises(worker.FeedError):
            worker.split_envelope("bad")

    def test_price_row(self):
        row="12345,IRTEST,TEST,Test Company,14021230120000,1010,1000,1005,12,3456,789000,990,1020,980,0,100,20,1,A,1020,980,1,Y"
        q=worker.parse_price_row(row)
        self.assertEqual(q.ins_code,"12345")
        self.assertEqual(q.pl,1005)
        self.assertEqual(q.tval,789000)

    def test_reject_bad_price_rows(self):
        self.assertIsNone(worker.parse_price_row("1,2,3"))
        self.assertIsNone(worker.parse_price_row(",".join(["x"]*23)))

    def test_update_row(self):
        code, values=worker.parse_update_row("12345,14021230120000,1010,1000,1005,12,3456,789000,990,1020")
        self.assertEqual(code,"12345")
        self.assertEqual(values["pl"],1005)

    def test_best_limits(self):
        rows=worker.parse_best_limits("12345,1,2,3,4,5,6,7;bad")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["number"],1)

    def test_bootstrap_with_retry(self):
        expected=({"123": object()},7,12.5)
        with mock.patch.object(worker,"bootstrap",side_effect=[worker.FeedError("temporary"),expected]) as bootstrap, mock.patch.object(worker.time,"sleep") as sleep, mock.patch.object(worker.log,"exception"):
            result=worker.bootstrap_with_retry(object(),mock.Mock(),retry_seconds=3)
        self.assertEqual(result,expected)
        self.assertEqual(bootstrap.call_count,2)
        sleep.assert_called_once_with(3)

if __name__ == "__main__":
    unittest.main()
