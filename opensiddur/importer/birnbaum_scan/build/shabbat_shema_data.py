"""Direct readings from printed 335–350 (IA n359–n374), before the Amidah.

Common texts are recorded in shema_data; these are the new Sabbath passages and
translation variants. | is a poetic line break, {pb:N} a printed page turn.
"""

HAMEIR_FESTIVAL_EN = "In mercy thou givest light to the earth and to those who dwell on it; in thy goodness thou renewest the work of creation every day, constantly. How great are thy works, O Lord! In wisdom hast thou made them all; the earth is full of thy creations. Thou alone, O King, art ever exalted! Thou art lauded, glorified and extolled from days of old. Eternal God, show us thy great mercy! Lord of our strength, thou art our secure Stronghold, our saving Shield, our Refuge."
OPENING = [
    (
        "hakol_yodukha",
        """הַכֹּל יוֹדוּךָ וְהַכֹּל יְשַׁבְּחוּךָ, וְהַכֹּל יֹאמְרוּ אֵין קָדוֹשׁ כַּייָ. הַכֹּל יְרוֹמְמוּךָ סֶּלָה, יוֹצֵר הַכֹּל, הָאֵל הַפּוֹתֵחַ בְּכָל יוֹם דַּלְתוֹת שַׁעֲרֵי מִזְרָח, וּבוֹקֵעַ חַלּוֹנֵי רָקִיעַ, מוֹצִיא חַמָּה מִמְּקוֹמָהּ, וּלְבָנָה מִמְּכוֹן שִׁבְתָּהּ, וּמֵאִיר לָעוֹלָם כֻּלּוֹ וּלְיוֹשְׁבָיו שֶׁבָּרָא בְּמִדַּת הָרַחֲמִים.""",
        """All shall thank thee; all shall praise thee; all shall declare There is none holy like the Lord! All shall forever extol thee, Creator of all. Thou, O God, openest daily the gates of the east, and cleavest the windows of the sky; thou bringest forth the sun from its place, and the moon from its abode, and givest light to the whole world and to its inhabitants whom thou hast created in thy mercy.""",
    ),
    (
        "hameir",
        """הַמֵּאִיר לָאָרֶץ וְלַדָּרִים עָלֶיהָ בְּרַחֲמִים, וּבְטוּבוֹ מְחַדֵּשׁ בְּכָל יוֹם תָּמִיד מַעֲשֵׂה בְרֵאשִׁית. הַמֶּלֶךְ הַמְּרוֹמָם לְבַדּוֹ מֵאָז, הַמְּשֻׁבָּח וְהַמְּפֹאָר וְהַמִּתְנַשֵּׂא מִימוֹת עוֹלָם. אֱלֹהֵי עוֹלָם, בְּרַחֲמֶיךָ הָרַבִּים רַחֵם עָלֵינוּ, אֲדוֹן עֻזֵּנוּ, צוּר מִשְׂגַּבֵּנוּ, מָגֵן יִשְׁעֵנוּ, מִשְׂגָּב בַּעֲדֵנוּ.""",
        """In mercy thou givest light to the earth and to those who dwell on it; in thy goodness thou renewest the work of creation every day, constantly. Thou alone, O King, art ever exalted! Thou art lauded, glorified and extolled from days of old. Eternal God, show us thy great mercy! Lord of our strength, thou art our secure Stronghold, our saving Shield, our Refuge.""",
    ),
    (
        "ein_kearkekha",
        """אֵין כְּעֶרְכְּךָ וְאֵין זוּלָתֶךָ; אֶפֶס בִּלְתֶּךָ, וּמִי דּוֹמֶה לָּךְ. {reader}אֵין כְּעֶרְכְּךָ, יְיָ {pb:339}אֱלֹהֵינוּ, בָּעוֹלָם הַזֶּה; וְאֵין זוּלָתְךָ, מַלְכֵּנוּ, לְחַיֵּי הָעוֹלָם הַבָּא. אֶפֶס בִּלְתְּךָ, גּוֹאֲלֵנוּ, לִימוֹת הַמָּשִׁיחַ; וְאֵין דּוֹמֶה לְּךָ, מוֹשִׁיעֵנוּ, לִתְחִיַּת הַמֵּתִים.""",
        """There is none to be compared to thee, and there is none besides thee; there is none but thee. Who is like thee? {i}There is none to be compared to thee{/i}, Lord our God, in this world, {i}and there is none {pb:340}besides thee{/i}, our King, in the life of the world to come; {i}there is none but thee{/i}, our Redeemer, in the days of the Messiah; {i}and there is none like thee{/i}, our Deliverer, during the revival of the dead.""",
    ),
]
EL_ADON = [
    (
        """אֵל אָדוֹן עַל כָּל הַמַּעֲשִׂים|בָּרוּךְ וּמְבֹרָךְ בְּפִי כָּל נְשָׁמָה;|גָּדְלוֹ וְטוּבוֹ מָלֵא עוֹלָם|דַּעַת וּתְבוּנָה סוֹבְבִים אוֹתוֹ.""",
        """God is the Lord of all creation;|Blessed and praised is he by every soul.|His greatness and goodness fill the universe;|Knowledge and wisdom surround him.""",
    ),
    (
        """הַמִּתְגָּאֶה עַל חַיּוֹת הַקֹּדֶשׁ|וְנֶהְדָּר בְּכָבוֹד עַל הַמֶּרְכָּבָה;|זְכוּת וּמִישׁוֹר לִפְנֵי כִסְאוֹ|חֶסֶד וְרַחֲמִים לִפְנֵי כְבוֹדוֹ.""",
        """He is exalted above the celestial beings,|And adorned in glory above the chariot.|Purity and justice stand before his throne;|Kindness and mercy are in his glorious presence.""",
    ),
    (
        """טוֹבִים מְאוֹרוֹת שֶׁבָּרָא אֱלֹהֵינוּ|יְצָרָם בְּדַעַת בְּבִינָה וּבְהַשְׂכֵּל;|כֹּחַ וּגְבוּרָה נָתַן בָּהֶם|לִהְיוֹת מוֹשְׁלִים בְּקֶרֶב תֵּבֵל.""",
        """Good are the luminaries which our God has created;|He made them with knowledge, wisdom and insight;|He placed in them energy and power|To have dominion over the world.""",
    ),
    (
        """מְלֵאִים זִיו וּמְפִיקִים נֹגַהּ|נָאֶה זִיוָם בְּכָל הָעוֹלָם;|שְׂמֵחִים בְּצֵאתָם וְשָׂשִׂים בְּבוֹאָם|עוֹשִׂים בְּאֵימָה רְצוֹן קוֹנָם.""",
        """Full of splendor, they radiate brightness;|Beautiful is their brilliance throughout the world.|They rejoice in their rising and exult in their setting,|Performing with reverence the will of their Creator.""",
    ),
    (
        """פְּאֵר וְכָבוֹד נוֹתְנִים לִשְׁמוֹ|צָהֳלָה וְרִנָּה לְזֵכֶר מַלְכוּתוֹ;|קָרָא לַשֶּׁמֶשׁ וַיִּזְרַח אוֹר|רָאָה וְהִתְקִין צוּרַת הַלְּבָנָה.""",
        """Glory and honor do they give to his name,|And joyous song to his majestic fame.|He called forth the sun, and it shone;|He saw fit to regulate the form of the moon.""",
    ),
    (
        """שֶׁבַח נוֹתְנִים לוֹ כָּל צְבָא מָרוֹם, תִּפְאֶרֶת וּגְדֻלָּה,|שְׂרָפִים וְאוֹפַנִּים וְחַיּוֹת הַקֹּדֶשׁ—""",
        """All the hosts of heaven give him praise;|All the celestial beings attribute glory and grandeur—""",
    ),
]
LAEL_ASHER_SHAVAT = (
    """לָאֵל אֲשֶׁר שָׁבַת מִכָּל הַמַּעֲשִׂים בַּיּוֹם הַשְּׁבִיעִי; הִתְעַלָּה וְיָשַׁב עַל כִּסֵּא כְבוֹדוֹ; תִּפְאֶרֶת עָטָה לְיוֹם הַמְּנוּחָה, עֹנֶג קָרָא לְיוֹם הַשַּׁבָּת. זֶה שֶׁבַח שֶׁל יוֹם הַשְּׁבִיעִי, שֶׁבּוֹ שָׁבַת אֵל מִכָּל {pb:341}מְלַאכְתּוֹ. וְיוֹם הַשְּׁבִיעִי מְשַׁבֵּחַ וְאוֹמֵר: מִזְמוֹר שִׁיר לְיוֹם הַשַּׁבָּת, טוֹב לְהוֹדוֹת לַייָ. לְפִיכָךְ יְפָאֲרוּ וִיבָרְכוּ לָאֵל כָּל יְצוּרָיו; שֶׁבַח, יְקָר וּגְדֻלָּה יִתְּנוּ לָאֵל מֶלֶךְ, יוֹצֵר כֹּל, הַמַּנְחִיל מְנוּחָה לְעַמּוֹ יִשְׂרָאֵל בִּקְדֻשָּׁתוֹ בְּיוֹם שַׁבַּת קֹדֶשׁ. שִׁמְךָ יְיָ אֱלֹהֵינוּ יִתְקַדָּשׁ, וְזִכְרְךָ מַלְכֵּנוּ יִתְפָּאַר, בַּשָּׁמַיִם מִמַּעַל וְעַל הָאָרֶץ מִתָּחַת. תִּתְבָּרַךְ, מוֹשִׁיעֵנוּ, עַל שֶׁבַח מַעֲשֵׂה יָדֶיךָ, וְעַל מְאוֹרֵי אוֹר שֶׁעָשִׂיתָ; יְפָאֲרוּךָ סֶּלָה.""",
    """To God who rested from all the work of creation on the seventh day, and ascended to sit upon his throne of glory. He vested the day of rest with beauty, and called the Sabbath a delight. Such is the distinction of the seventh day, on which God rested from {pb:342}all his work. The seventh day itself utters praise, saying: “A song of the Sabbath day—It is good to give thanks to the Lord.” Therefore, let all God’s creatures glorify and bless him; let them attribute excellence, glory and grandeur to God, the King and Creator of all, who in his holiness bestows rest upon his people Israel on the holy Sabbath day. Thy name, Lord our God, shall be hallowed; thy fame, our King, shall be glorified in heaven above and on earth beneath. Be thou blessed, our Deliverer, for thy excellent handiwork, and for the bright luminaries which thou hast made; they ever render thee glory.""",
)
AHAVAH_END_EN = "O bring us home in peace from the four corners of the earth, and make us walk upright to our land, for thou art the God who performs triumphs. Thou hast chosen us from all peoples and nations, and hast truly brought us near to thy great name forever, that we may eagerly praise thee and acclaim thy Oneness. Blessed art thou, O Lord, who hast graciously chosen thy people Israel."
