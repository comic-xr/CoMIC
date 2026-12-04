import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import package_dataset as pd  # noqa: E402


class PackageDataset(unittest.TestCase):
    def test_verify_detects_change_missing_and_extra(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "a"))
            for n, t in (("a/x.txt", "1"), ("y.txt", "2")):
                with open(os.path.join(d, n), "w") as fh:
                    fh.write(t)
            pd.write_sums(d)
            self.assertEqual(pd.verify(d), ([], 2))
            with open(os.path.join(d, "y.txt"), "w") as fh:
                fh.write("changed")
            os.remove(os.path.join(d, "a/x.txt"))
            with open(os.path.join(d, "z.txt"), "w") as fh:
                fh.write("new")
            problems, _ = pd.verify(d)
            self.assertEqual(sorted(problems), ["changed y.txt", "extra z.txt", "missing a/x.txt"])


if __name__ == "__main__":
    unittest.main()
