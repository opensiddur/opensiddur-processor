"""Commentary and citations directly read on printed pages 361–390."""

from .notes_minchah import note
from .shabbat_torah import BIBLE, ROOT, URNS

NOTES = [
    note(
        URNS["ein_kamokha"],
        "the public reading from the Torah at the synagogue, has been one of the most powerful factors of education. Formerly, the reading was accompanied by interpretation so that the Torah became the property of all Israel. Josephus, writing in the first century, says that Moses “showed the Torah to be the best and the most necessary means of instruction by enjoining the people to assemble not once or twice or frequently, but every week while abstaining from all other work, in order to hear the Torah and learn it in a thorough manner—a thing which all other lawgivers seem to have neglected.” The custom of reading from the Torah on Sabbath afternoon, when people have leisure, and on Mondays and Thursdays, the market days in early times, is attributed to Ezra the Scribe who organized Jewish life in Palestine after Israel’s return from the Babylonian Captivity.\n\nAt one time it was the practice in Palestine to read the Torah in triennial cycles; the Torah was thus divided into about one hundred and seventy-five weekly portions. The universal custom today is to complete the reading of the Torah each year and to divide the Torah into fifty-four larger portions. Since, however, the ordinary year does not contain fifty-four Sabbaths it was found necessary, in order to complete the annual cycle, to have two portions read on some Sabbaths. Festivals frequently coincide with Sabbaths, in which case not the portion of the week but one which has some bearing on the festival is read.",
        lemma="קריאת התורה",
    ),
    note(URNS["ein_kamokha"], "Psalms 86:8; 145:13; 29:11.", kind="source", n="1"),
    note(
        URNS["ribbono"],
        'appeared for the first time in <tei:foreign xml:lang="he">שערי ציון</tei:foreign>, a collection of prayers and customs by Rabbi Nathan Hannover of the seventeenth century.',
        lemma="רבונו של עולם",
    ),
    note(URNS["attributes"], "Exodus 34:6–7.", kind="source", n="2"),
    note(URNS["ribbono"], "Psalms 32:10; 19:15; 69:14.", kind="source", n="3"),
    note(
        URNS["al_hakol"],
        'quoted in <tei:hi rend="italic">Sofrim</tei:hi> 14:12, is omitted on the busy weekdays.',
        lemma="על הכל",
    ),
    note(URNS["al_hakol"], "Psalms 68:5; Isaiah 52:8; 40:5.", kind="source", n="2"),
    note(
        ROOT + "/reading/blessings",
        "the two blessings pronounced over the Torah, contain forty words which are said to allude to the forty days spent by Moses on Mount Sinai. These benedictions are quoted in the Talmud (Berakhoth 11b; 49b).",
        lemma="ברכות התורה",
    ),
    note(
        ROOT + "/reading/hagomel",
        "is based on a talmudic statement to the effect that all who escape serious danger arising from illness, imprisonment or a perilous voyage, must offer thanks to God (Berakhoth 54b). This is derived from Psalm 107, where thanksgiving is offered on occasions such as these.",
        lemma="ברכת הגומל",
    ),
    note(
        URNS["bar_mitzvah"],
        '“man of duty,” is applied in the Talmud (Baba Metsia 96a) to every adult Israelite. Since the fourteenth century the term <tei:hi rend="italic">Bar-Mitzvah</tei:hi> has been applied to a boy attaining the age of thirteen, at which time he enters manhood and becomes personally responsible for his religious behavior. Henceforth the boy is regarded as an adult, being counted as one of the ten men necessary for a <tei:hi rend="italic">minyan</tei:hi>.',
        lemma="בר מצוה",
    ),
]
NOTES += [
    note(
        URNS["haftarah_before"],
        'signifying completion, includes those portions of the Prophets recited immediately after the reading of the Torah. Usually, though not always, the <tei:hi rend="italic">Haftarah</tei:hi> passage contains some reference to an occasion described in the section read from the Torah. On the three Sabbaths preceding <tei:hi rend="italic">Tish‘ah b’Av</tei:hi>, passages of rebuke are recited; on the seven Sabbaths after <tei:hi rend="italic">Tish‘ah b’Av</tei:hi> prophetic consolations are read. Abudarham (fourteenth century) traces the <tei:hi rend="italic">Haftarah</tei:hi> back to the period of persecution preceding the Maccabean revolt, when the reading from the Torah was prohibited and sections from the Prophets were substituted. At any rate, the custom of concluding the Torah reading by a supplementary portion from the Prophets is very old. <tei:hi rend="italic">Haftarah</tei:hi> is mentioned in the Mishnah and the Tosefta. At least three verses from the end of the weekly portion are repeated when the <tei:hi rend="italic">Maftir</tei:hi>, reader of the <tei:hi rend="italic">Haftarah</tei:hi>, is called to the Torah. The blessings before and after the <tei:hi rend="italic">Haftarah</tei:hi> are from the tractate <tei:hi rend="italic">Sofrim</tei:hi> (seventh century).',
        lemma="הפטרה",
    ),
    note(
        URNS["yequm_scholars"],
        'the prayer in Aramaic, was composed in Babylonia where Aramaic remained the daily language of the Jews for more than a thousand years, until the ninth century when Arabic became the popular language. The first <tei:hi rend="italic">Yekum Purkan</tei:hi>, recited in behalf of Babylonian and Palestinian scholars and leaders, was of late amplified by the addition of <tei:foreign xml:lang="he">ודי בכל ארעת גלותנא</tei:foreign> (“and that are in all the lands of our diaspora”) in order to make the whole passage applicable to our own times (Baer’s edition, page 229). Curiously enough, <tei:hi rend="italic">Yekum Purkan</tei:hi> is not included in the Babylonian <tei:hi rend="italic">Siddurim</tei:hi> of Amram Gaon and Saadyah Gaon, but is mentioned in Maḥzor Vitry which has come down to us from France. <tei:foreign xml:lang="he">רישי כלה</tei:foreign> refers to the heads of the semi-annual conventions of the Babylonian scholars which were held during the months of <tei:hi rend="italic">Adar</tei:hi> and <tei:hi rend="italic">Elul</tei:hi>. The second <tei:hi rend="italic">Yekum Purkan</tei:hi>, phrased like the first, is a prayer for the congregation, similar in content to the Hebrew paragraph <tei:foreign xml:lang="he">מי שברך</tei:foreign>, which singles out those who contribute toward the maintenance of the synagogue as well as to charity.',
        lemma="יקום פורקן",
    ),
    note(
        URNS["government"],
        "has undergone some verbal variations in the course of time. The custom to pray for the welfare of the government is based on Jeremiah 29:7 (“Seek the welfare of the country where I have sent you into exile; pray to the Lord for it, for your welfare depends on its welfare”). This prayer is composed of excerpts from Psalms 145:13; 144:10; Isaiah 43:16; Jeremiah 23:6; Isaiah 59:20. Abudarham wrote in the fourteenth century: “It is the custom to bless the king and to pray to God that he may give him victory.”",
        lemma="הנותן תשועה",
    ),
]
NOTES += [
    note(
        URNS["month_yehi"],
        'is reminiscent of the Temple period when the arrival of a new month was solemnly announced by the Sanhedrin after examining the witnesses who had noticed the appearance of the new moon. The thirtieth day of the expiring month was proclaimed as the first day of the new month if the statement of the witnesses was found to be correct. The proclamation of the new month was signaled from mountain top to mountain top throughout Palestine by lighting flares. In the middle of the fourth century, Hillel II published scientific rules for the computation of the calendar, making the months to alternate between 30 and 29 days. <tei:hi rend="italic">Nisan, Sivan, Av, Tishri, Kislev</tei:hi> and <tei:hi rend="italic">Shevat</tei:hi> have each 30 days; the other six months have 29 days each. In leap year, the first <tei:hi rend="italic">Adar</tei:hi> has 30 days, the second 29. <tei:hi rend="italic">Heshvan</tei:hi> is occasionally lengthened to 30 days. When the preceding month has 30 days, its last day is celebrated as the first day of <tei:hi rend="italic">Rosh Ḥodesh</tei:hi>, while the second day of <tei:hi rend="italic">Rosh Ḥodesh</tei:hi> marks the first day of the new month.',
        lemma="ברכת החודש",
    ),
    note(
        URNS["month_yehi"],
        'is cited in the Talmud (Berakhoth 16b) as the daily private prayer of Rav, the founder of the Babylonian academy of Sura (third century). It was adopted in the eighteenth century as a prayer for the coming of a happy month by adding the words <tei:foreign xml:lang="he">שתחדש עלינו את החדש הזה לטובה ולברכה</tei:foreign>. The phrase <tei:foreign xml:lang="he">יראת שמים</tei:foreign> is not repeated in the talmudic source of this prayer.',
        lemma="יהי רצון",
    ),
    note(
        URNS["month_mi"],
        'is similar to the biblical expression <tei:foreign xml:lang="he">ויאסף כל איש ישראל ... כאיש אחד חברים</tei:foreign> (Judges 20:11), which is rendered “all the men of Israel were knit together as one man”; see Ezekiel 37:16–22; Ḥagigah 26a.',
        lemma="ויקבץ ... חברים כל ישראל",
    ),
    note(
        URNS["av_memorial"],
        "was probably composed during the first Crusade in 1096, when many Jewish communities were destroyed. Speaking of the Hebrew elegies occasioned by the medieval persecutions, Zunz writes: “If there are ranks in suffering, Israel takes precedence of all the nations . . . if a literature is called rich in the possession of a few classic tragedies, what shall we say to a national tragedy . . . in which the poets and the actors were also the heroes?”",
        lemma="אב הרחמים",
    ),
    note(
        BIBLE + "psalms/110/7",
        "describes the victor in hot pursuit of the enemy. Wearied from the toil of battle, he halts for a moment to drink from the brook which he crosses. Refreshed, he presses forward to complete his victory.",
        lemma="מנחל בדרך ישתה",
    ),
    note(BIBLE + "deuteronomy/32/43", "Deuteronomy 32:43.", kind="source", n="1"),
    note(BIBLE + "joel/4/21", "Joel 4:21.", kind="source", n="2"),
    note(BIBLE + "psalms/110/7", "Psalms 79:10; 9:13; 110:6–7.", kind="source", n="3"),
    note(ROOT + "/ashrei", "Psalms 84:5; 144:15.", kind="source", n="4"),
    note(
        ROOT + "/return/psalm24",
        "The ancient gates of Zion are poetically called on to raise their heads, in token of reverence to God. Different parts of this psalm were sung by different choirs at the time when David brought the ark to Mount Zion.",
        lemma="שאו שערים ראשיכם",
    ),
    note(
        ROOT + "/return/psalm24",
        "marks a pause or a transition between one thought and another. It calls forth changes in the orchestral music corresponding to the ideas, and cessation of music or hushed music. The last four verses of Psalm 24 describe the holy ark, “which is called by the name of the Lord,” as standing outside the gates. The gatekeepers are summoned to open the gates high and wide in order that the holy ark, the symbol of God’s majesty, may enter.",
        lemma="סלה",
    ),
]

# The changed Numbers reference is local; identical citations remain inherited
# from the shared weekday passages and must not be printed twice.
NOTES += [
    note(ROOT + "/opening/vayehi", "Numbers 10:35; Isaiah 2:3.", kind="source", n="1"),
]
