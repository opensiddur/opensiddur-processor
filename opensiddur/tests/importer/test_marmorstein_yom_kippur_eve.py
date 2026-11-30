import unittest

from opensiddur.importer.marmorstein_yom_kippur_eve import (
    IDENTIFIER,
    PROJECTS,
    ROOT_URN,
)
from opensiddur.importer.marmorstein_yom_kippur_eve.build import opening_document

TEI = 'http://www.tei-c.org/ns/1.0'
J = 'http://jewishliturgy.org/ns/jlptei/2'
NS = {'tei': TEI, 'j': J}


class TestOpeningWitness(unittest.TestCase):
    def test_both_editions_keep_the_physical_front_in_order(self):
        pages = [
            {'scan_page': 1, 'kind': 'cover', 'language': 'en',
             'lines': ['Cover', 'כותרת'], 'line_languages': {'1': 'he'}},
            {'scan_page': 2, 'kind': 'title', 'language': 'he',
             'lines': ['כותרת', 'עורך', 'דפוס']},
            {'scan_page': 3, 'kind': 'copyright', 'language': 'en',
             'lines': ['Imprint line one', 'Imprint line two']},
        ]
        layout = {'2': {'main': [0], 'bylines': [[1]], 'imprint': [2]}}
        for lang, project in PROJECTS.items():
            with self.subTest(lang=lang):
                root = opening_document(lang, pages, layout)
                self.assertEqual(root.xpath('//tei:pb/@facs', namespaces=NS),
                                 [f'https://archive.org/download/{IDENTIFIER}/page/n{i}_medium.jpg'
                                  for i in range(3)])
                self.assertEqual(root.xpath('//tei:pb/@n', namespaces=NS), [])
                self.assertEqual(root.xpath('//tei:foreign/@xml:lang', namespaces=NS), ['he'])
                self.assertEqual(root.xpath('//tei:idno[@type="urn"]/text()', namespaces=NS),
                                 [f'{ROOT_URN}@{project}'])
                self.assertEqual(root.xpath('//tei:body//tei:p', namespaces=NS), [])
                self.assertEqual(root.xpath('//j:endConditional/@target', namespaces=NS),
                                 ['#eve_front_s1', '#eve_front_s2', '#eve_front_s3'])

    def test_layout_cannot_drop_or_duplicate_printed_lines(self):
        page = {'scan_page': 1, 'kind': 'title', 'language': 'en',
                'lines': ['Title', 'Credit', 'Imprint']}
        layout = {'1': {'main': [0], 'bylines': [[0]], 'imprint': [2]}}
        with self.assertRaisesRegex(ValueError, 'cover each printed line once'):
            opening_document('en', [page], layout)
