import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wheel_registry import find_top_level_dist_info


class WheelRegistryTests(unittest.TestCase):
    def test_setuptools_vendored_metadata_is_not_top_level_distribution_metadata(self):
        wheel = Path(r"D:\A811\r001\a003\acquisition\pytorch_wheelhouse\setuptools-81.0.0-py3-none-any.whl")
        with zipfile.ZipFile(wheel) as archive:
            metadata, wheel_metadata = find_top_level_dist_info(archive.namelist())
        self.assertEqual(metadata, "setuptools-81.0.0.dist-info/METADATA")
        self.assertEqual(wheel_metadata, "setuptools-81.0.0.dist-info/WHEEL")


if __name__ == "__main__":
    unittest.main()

