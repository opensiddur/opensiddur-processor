import json
import tempfile
import unittest
from pathlib import Path

from opensiddur.importer.opensiddur_org.contributors import (
    Contributors,
    Credit,
    candidate_line,
    load_not_credited,
    post_credits,
    registered_contributors,
    role_key,
    undecided_credits,
    unregistered,
)
from opensiddur.importer.opensiddur_org.parse_post import parse_post
from opensiddur.tests.importer.opensiddur_org.support import (
    EDITOR,
    FIXTURES,
    LATE_TRANSLATOR,
    NEW_PERSON,
    POET,
    PRINT_TRANSCRIBER,
    PRINT_TRANSLATOR,
    TRANSCRIBER,
    TRANSLATOR,
    UNKNOWN_TRANSLATOR,
    make_post,
)


class TestContributors(unittest.TestCase):
    def setUp(self) -> None:
        self.contributors = Contributors.load(FIXTURES / "contributors_by_id.json")

    def credits(self, coauthors, kinds=None):
        return post_credits(
            parse_post(make_post(coauthors=coauthors)), self.contributors, kinds
        )

    def undecided(self, coauthors, kinds=None):
        return undecided_credits(
            parse_post(make_post(coauthors=coauthors)), self.contributors, kinds
        )

    def test_role_users_are_one_person(self) -> None:
        self.assertEqual(
            self.contributors.person_slug("rivka-translator-translation"),
            "rivka-translator",
        )
        self.assertEqual(
            self.contributors.person_slug("rivka-translator-transcription"),
            "rivka-translator",
        )

    def test_role_keys(self) -> None:
        self.assertEqual(role_key("translation")[0], "trl")
        self.assertEqual(role_key("transcription & naqdanut")[0], "trc")
        self.assertIsNone(role_key("Charleston, South Carolina"))

    def test_digitising_in_the_header_making_in_the_bibl(self) -> None:
        credits = self.credits([TRANSLATOR, TRANSCRIBER, POET])
        # Transcription digitised a document that existed; the translation is a new one.
        self.assertEqual(
            [(c.key, c.slug) for c in credits.responsibilities],
            [("trc", "rivka-translator")],
        )
        self.assertEqual(
            [(c.key, c.slug) for c in credits.source_responsibilities],
            [("trl", "rivka-translator")],
        )
        self.assertEqual([c.name for c in credits.authors], ["Yehudah Poet"])

    def test_everyone_with_a_profile_has_its_urn(self) -> None:
        credits = self.credits([TRANSLATOR, TRANSCRIBER, POET, PRINT_TRANSLATOR])
        self.assertEqual(
            sorted({c.urn for c in credits.everyone()}),
            [
                "urn:x-opensiddur:contributor:opensiddur.org/old-print-translator",
                "urn:x-opensiddur:contributor:opensiddur.org/rivka-translator",
                "urn:x-opensiddur:contributor:opensiddur.org/yehudah-poet",
            ],
        )

    def test_credits_follow_the_column(self) -> None:
        credits = self.credits([TRANSLATOR, TRANSCRIBER])
        self.assertEqual([c.key for c in credits.for_column_role("translation")], [])
        self.assertEqual([c.key for c in credits.for_column_role("source")], ["trc"])

    def test_a_translator_is_credited_in_the_bibl_whatever_their_account(self) -> None:
        for translator in (TRANSLATOR, PRINT_TRANSLATOR):
            credits = self.credits([translator, POET])
            self.assertEqual(credits.responsibilities, ())
            self.assertEqual([c.key for c in credits.source_responsibilities], ["trl"])

    def test_a_translator_who_has_died_is_still_the_translator(self) -> None:
        credits = self.credits([LATE_TRANSLATOR, POET])
        self.assertEqual([c.name for c in credits.authors], ["Yehudah Poet"])
        self.assertEqual(
            [(c.key, c.slug) for c in credits.source_responsibilities],
            [("trl", "late-translator-translation")],
        )
        # On translation columns only: the original's bibl does not name them.
        self.assertEqual(
            credits.source_for_column_role("source").source_responsibilities, ()
        )

    def test_a_transcriber_is_credited_in_the_header_whoever_they_are(self) -> None:
        # A transcription is always of another source, even a scholar's printed one; a
        # decision does not change that.
        for kinds in (None, {"print-transcriber": "source"}):
            credits = self.credits([PRINT_TRANSCRIBER, POET], kinds)
            self.assertEqual(
                [c.slug for c in credits.responsibilities], ["print-transcriber"]
            )
            self.assertEqual(credits.source_responsibilities, ())

    def test_a_decision_says_what_an_editors_work_was(self) -> None:
        credits = self.credits([EDITOR], {"an-editor": "source"})
        self.assertEqual(credits.responsibilities, ())
        self.assertEqual([c.key for c in credits.source_responsibilities], ["edt"])
        credits = self.credits([EDITOR], {"an-editor": "digitization"})
        self.assertEqual([c.key for c in credits.responsibilities], ["edt"])

    def test_editors_without_a_decision_are_reported(self) -> None:
        coauthors = [TRANSLATOR, TRANSCRIBER, POET, PRINT_TRANSCRIBER, EDITOR]
        # Only editors: never a translator, an author or a transcriber.
        self.assertEqual(self.undecided(coauthors), ["an-editor"])
        self.assertEqual(self.undecided(coauthors, {"an-editor": "source"}), [])
        # Until decided, an editor is credited as digitising the text.
        credits = self.credits([EDITOR])
        self.assertEqual([c.key for c in credits.responsibilities], ["edt"])

    def test_placeholder_is_credited_with_nothing(self) -> None:
        credits = self.credits([UNKNOWN_TRANSLATOR])
        self.assertEqual(
            (credits.responsibilities, credits.source_responsibilities), ((), ())
        )

    def test_unregistered_people_are_reported_once(self) -> None:
        registered = registered_contributors(FIXTURES)
        self.assertIn(
            "urn:x-opensiddur:contributor:opensiddur.org/rivka-translator", registered
        )
        credits = self.credits([TRANSLATOR, TRANSCRIBER, NEW_PERSON, POET])
        missing = unregistered(credits, registered)
        self.assertEqual([c.slug for c in missing], ["new-person-transcription"])
        self.assertEqual(
            json.loads(candidate_line(missing[0]))["label_en"], "New Person"
        )

    def test_an_unregistered_author_is_reported(self) -> None:
        credits = self.credits([POET])
        self.assertEqual(
            [c.slug for c in unregistered(credits, set())], ["yehudah-poet"]
        )


class TestNotCredited(unittest.TestCase):
    def test_a_profile_that_is_no_agent_is_credited_with_nothing(self) -> None:
        contributors = Contributors.load(
            FIXTURES / "contributors_by_id.json", frozenset({"yehudah-poet"})
        )
        credits = post_credits(
            parse_post(make_post(coauthors=[TRANSLATOR, POET])), contributors
        )
        self.assertEqual(credits.authors, ())
        self.assertEqual(
            [c.slug for c in credits.source_responsibilities], ["rivka-translator"]
        )

    def test_the_list_is_read_from_its_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.yaml"
            path.write_text(
                "not_credited:\n  a-text-tradition: not an agent\n", encoding="utf-8"
            )
            self.assertEqual(load_not_credited(path), frozenset({"a-text-tradition"}))


class TestDisplayNames(unittest.TestCase):
    def test_entities_in_a_name_are_decoded(self) -> None:
        contributors = Contributors(
            {"1": {"display_name": "&#x250;&#x324;matai", "author_slug": "ematai"}}
        )
        self.assertEqual(contributors.display_name("ematai", ""), "\u0250\u0324matai")


class TestCandidateLines(unittest.TestCase):
    def test_directional_marks_are_dropped_from_the_label(self) -> None:
        line = candidate_line(
            Credit(key="trc", resp="Transcribed by", name="أحمد\u200e", slug="achmed")
        )
        self.assertEqual(json.loads(line)["label_en"], "أحمد")


class TestPlaceholderAuthor(unittest.TestCase):
    def test_unknown_is_not_an_author(self) -> None:
        contributors = Contributors.load(FIXTURES / "contributors_by_id.json")
        unknown = {
            "name": "Unknown",
            "profile_link": "https://opensiddur.org/profile/unknown",
        }
        credits = post_credits(
            parse_post(make_post(coauthors=[unknown, POET])), contributors
        )
        self.assertEqual([c.name for c in credits.authors], ["Yehudah Poet"])


if __name__ == "__main__":
    unittest.main()
