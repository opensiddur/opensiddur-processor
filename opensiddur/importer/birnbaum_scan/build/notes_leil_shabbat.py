"""Commentary and source notes read from printed 283–298."""

from .leil_shabbat import ROOT, URNS
from .notes_minchah import note

NOTES = [
    note(
        URNS["shalom_aleikhem"],
        'was introduced by the Kabbalists some three hundred years ago. This song of peace is based on the talmudic passage concerning a good angel and an evil angel accompanying every man home from the synagogue on Friday evening. If they find the house in good order, the good angel says: “May the next Sabbath be as this one.” If, on the other hand, they find the house neglected, the evil angel says: “May the next Sabbath be as this one.” The reading <tei:foreign xml:lang="he">מֶלֶךְ</tei:foreign>, instead of <tei:foreign xml:lang="he">מִמֶּלֶךְ</tei:foreign>, is preferred by Rabbi Jacob Emden and others.',
        lemma="שלום עליכם",
    ),
    note(URNS["guard"], "Psalms 91:11; 121:8.", kind="source", n="1"),
    note(
        URNS["ribbon"],
        "is attributed to Rabbi Joseph of Rashkow, Posen, who lived towards the end of the eighteenth century. The adjectives in the first paragraph are in alphabetic order.",
        lemma="רבון כל העולמים",
    ),
    note(
        URNS["eshet"],
        "is an acrostic poem in which the verses begin with the letters of the alphabet in regular order. It describes the perfect housewife, trusted by her husband, obeyed by her servants, and admired by the people. She is kind to the poor and gentle to all; she is self-respecting and dignified. Husband and children praise her as the source of their happiness.",
        lemma="אשת חיל",
    ),
    note(
        ROOT + "/kiddush",
        'recited at home over wine, the symbol of joy, is attributed to the men of the Great Assembly who flourished during the early period of the Second Temple. It is referred to as <tei:foreign xml:lang="he">קידוש היום</tei:foreign>, “the sanctification of the day” (Pesaḥim 105a). When wine is not available, the <tei:hi rend="italic">Kiddush</tei:hi> is pronounced over two loaves of bread which are in memory of the double portion of manna that was gathered on Fridays.',
        lemma="קידוש",
    ),
    note(ROOT + "/kiddush/opening", "Genesis 1:31; 2:1–3.", kind="source", n="1"),
    note(
        ROOT + "/zemirot",
        'became particularly popular during the sixteenth century through kabbalistic influence. These songs, composed at a much earlier date, are not a mere glorification of food and drink, but an appreciation of God’s continual vigilance. They sum up the very essence of holy joyousness which has been the keynote of Judaism. The love for song gave rise to many Hebrew poets, whose hymns were frequently collected and published by various congregations. Only a small number of the hundreds of <tei:hi rend="italic">Zemiroth</tei:hi> by many medieval poets may be found in the current editions of the <tei:hi rend="italic">Siddur</tei:hi>.',
        lemma="זמירות",
    ),
    note(
        URNS["kol_meqaddesh"],
        'was probably composed by Rabbi Moses ben Kalonymus who lived in Mayence towards the end of the tenth century. His name <tei:foreign xml:lang="he">משה</tei:foreign> is given as an acrostic in the first stanza, and is formed from the initial letters of the words <tei:foreign xml:lang="he">מקדש</tei:foreign>, <tei:foreign xml:lang="he">שומר</tei:foreign> and <tei:foreign xml:lang="he">הרבה</tei:foreign>. Each stanza of the poem <tei:foreign xml:lang="he">כל מקדש</tei:foreign> consists of four verses, the last of which being a quotation from the Bible. The quotations are taken from Numbers 1:52; I Kings 8:56; Psalm 118:24; Genesis 2:2; Exodus 12:47; Psalm 36:9; I Samuel 14:41. Beginning with the second stanza, the poem is alphabetically arranged. The last stanza, which completes the alphabet, may be supplied from Maḥzor Vitry (page 147) where the entire poem is cited. The last stanza, according to Maḥzor Vitry, reads:\n\n<tei:foreign xml:lang="he">קַדְּשֵׁם בְּמִצְוֹתֶיךָ וְטַהֲרֵם כְּעֶצֶם הַשָּׁמַיִם לָטֹהַר<tei:lb/>רוּחֲךָ תְּנִיחֵמוֹ כַּבְּהֵמָה תֵּרֵד בַּבִּקְעָה מִן הָהָר</tei:foreign> (Isaiah 63:14)<tei:lb/><tei:foreign xml:lang="he">שַׁבָּתָם תְּשַׁכְּנֵם בְּנַחֲלַת הַסַּהַר<tei:lb/>כִּנְחָלִים נִטָּיוּ עֲלֵי נָהָר</tei:foreign> (Numbers 24:6).',
        lemma="כל מקדש",
    ),
    note(
        URNS["menuchah_vesimchah"],
        'is an acrostic, the initial letters of the first three stanzas forming the author’s name, <tei:foreign xml:lang="he">משה</tei:foreign>. The unidentified poet speaks of the Sabbath as a day of rest and joy to those who recite the <tei:hi rend="italic">Kiddush</tei:hi>, proclaiming that God created the universe in six days. He concludes with a wish for a speedy deliverance of those who observe the Sabbath properly.',
        lemma="מנוחה ושמחה",
    ),
    note(
        URNS["yah_ribbon"],
        'was written in Aramaic by Rabbi Israel Najara, one of the most prolific Hebrew writers of the sixteenth century. His signature is seen in the initials of the five stanzas of this beautiful poem. At the end of the sixteenth century, he published a second and enlarged edition of his <tei:hi rend="italic">Zemiroth Yisrael</tei:hi>, comprising three hundred and forty-six poems, which soon became the most popular songbook among the Jewish communities in the Orient. He was familiar with several languages and was inspired by the kabbalistic school of Rabbi Isaac Luria at Safed, Palestine. His song <tei:hi rend="italic">Yah Ribbon</tei:hi>, which contains no allusion to the Sabbath, is chanted on Friday evenings all over the world. After describing the wonders of God’s creation, the poet concludes with a prayer that God may redeem Israel and restore Jerusalem, the city of beauty. The phrase <tei:foreign xml:lang="he">שפר קדמי להחויה</tei:foreign> is borrowed from Daniel 3:32.',
        lemma="יה רבון",
    ),
    note(
        URNS["tzur_mishello"],
        'is of unknown authorship. This poem is an introduction to the grace recited after the meal. Its four stanzas contain the substance of that prayer. The first stanza is based on the first paragraph of the grace; the second stanza relates to the second paragraph of the grace (<tei:foreign xml:lang="he">נודה</tei:foreign>); the third stanza corresponds to the third paragraph of the grace (<tei:foreign xml:lang="he">רחם... על ישראל...ועל ירושלים</tei:foreign>); and the fourth stanza has reference to the grace recited over a cup of wine. This poem, though it has no bearing on the Sabbath, is not used on the busy weekdays.',
        lemma="צור משלו",
    ),
    note(
        URNS["tzur_mishello"] + "/refrain",
        'corresponds to the introductory phrase <tei:foreign xml:lang="he">רבותי נברך</tei:foreign>, inviting the table companions to recite the grace. <tei:foreign xml:lang="he">אמוני</tei:foreign> my faithful friends. <tei:foreign xml:lang="he">כדבר ה׳</tei:foreign> refers to II Kings 4:43 (<tei:foreign xml:lang="he">כה אמר ה׳ אכול והותר</tei:foreign>). Other biblical references are: I Samuel 2:2; Jeremiah 3:19; 33:15; Lamentations 4:20; Isaiah 63:15; 33:5. <tei:foreign xml:lang="he">חסדו גבר עלינו</tei:foreign> is Psalm 117:2 transposed, which reads: <tei:foreign xml:lang="he">גבר עלינו חסדו, ואמת ה׳ לעולם</tei:foreign>.',
        lemma="ברכו אמוני",
    ),
]
