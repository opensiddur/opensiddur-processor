"""The weekday Kaddish files transclude their parts from this edition only.

Other projects (the Heidenheim, Marmorstein and Asher books, and the opensiddur.org Kaddish
texts) define the same Kaddish part URNs, so an unqualified target would resolve by the
caller's project priorities and could splice another book's words into Birnbaum's Kaddish.
Only the targets are checked here, not the prayer texts.
"""

import re
import unittest

from opensiddur.importer.birnbaum_scan.build import common, en_pesukei, he_pesukei

PART_TARGET = re.compile(r'target="urn:x-opensiddur:text:prayer:kaddish/([^"]+)"')


class TestKaddishPartsAreBoundToTheEdition(unittest.TestCase):
    def test_half_and_mourners_kaddish_name_their_project(self):
        for module, project in (
            (he_pesukei, common.PROJECT_HE),
            (en_pesukei, common.PROJECT_EN),
        ):
            for name in ("kaddish_chatzi", "kaddish_yatom"):
                with self.subTest(project=project, name=name):
                    (entry,) = [p for p in module.PRAYERS if p["name"] == name]
                    targets = PART_TARGET.findall(entry["body"])
                    self.assertEqual(
                        targets,
                        [
                            f"{part}@{project}"
                            for part in ("yitgaddal", "yehe_shemeh", "yitbarakh")
                        ],
                    )


if __name__ == "__main__":
    unittest.main()
