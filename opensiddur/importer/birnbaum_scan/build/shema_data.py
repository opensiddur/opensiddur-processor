"""Paired readings from printed 71–82 (IA n95–n106), ending before the Amidah.

Page and Reader markers belong to the printed occurrence. Scripture identifiers
are attached to individual verses, without replacing Birnbaum's punctuation.
"""

# key, Hebrew, English. Paragraph keys are prayer incipits; bible: keys are verses.
ROWS = [
    (
        "barekhu/call",
        "{pb:71}{reader}בָּרְכוּ אֶת יְיָ הַמְבֹרָךְ.",
        "{pb:72}{reader}Bless the Lord who is blessed.",
    ),
    (
        "barekhu/response",
        "{congregation}בָּרוּךְ יְיָ הַמְבֹרָךְ לְעוֹלָם וָעֶד.",
        "{congregation}Blessed be the Lord who is blessed forever and ever.",
    ),
    (
        "barekhu/yitbarakh",
        "{silent}יִתְבָּרַךְ וְיִשְׁתַּבַּח, וְיִתְפָּאַר וְיִתְרוֹמַם וְיִתְנַשֵּׂא שְׁמוֹ שֶׁל מֶלֶךְ מַלְכֵי הַמְּלָכִים, הַקָּדוֹשׁ בָּרוּךְ הוּא, שֶׁהוּא רִאשׁוֹן וְהוּא אַחֲרוֹן, וּמִבַּלְעָדָיו אֵין אֱלֹהִים. סֹֽלּוּ לָרֹכֵב בָּעֲרָבוֹת, בְּיָהּ שְׁמוֹ, וְעִלְזוּ לְפָנָיו; וּשְׁמוֹ מְרוֹמָם עַל כָּל בְּרָכָה וּתְהִלָּה. בָּרוּךְ שֵׁם כְּבוֹד מַלְכוּתוֹ לְעוֹלָם וָעֶד. יְהִי שֵׁם יְיָ מְבֹרָךְ מֵעַתָּה וְעַד עוֹלָם.",
        "{silent}Blessed, praised, glorified, extolled and exalted be the name of the supreme King of kings, the Holy One, blessed be he, who is the first and the last, and besides him there is no God. Extol him who is in the heavens—Lord is his name, and rejoice before him. His name is exalted above all blessing and praise. Blessed be the name of his glorious majesty forever and ever. Let the name of the Lord be blessed henceforth and forever.",
    ),
    (
        "yotzer_or/opening",
        "בָּרוּךְ אַתָּה, יְיָ אֱלֹהֵֽינוּ, מֶֽלֶךְ הָעוֹלָם, יוֹצֵר אוֹר וּבוֹרֵא חֹֽשֶׁךְ, עֹשֶׂה שָׁלוֹם, וּבוֹרֵא אֶת הַכֹּל.",
        "Blessed art thou, Lord our God, King of the universe, who formest light and createst darkness, who makest peace and createst all things.",
    ),
    (
        "yotzer_or/hameir",
        "הַמֵּאִיר לָאָֽרֶץ וְלַדָּרִים עָלֶֽיהָ בְּרַחֲמִים, וּבְטוּבוֹ מְחַדֵּשׁ בְּכָל יוֹם תָּמִיד מַעֲשֵׂה בְרֵאשִׁית. מָה רַבּוּ מַעֲשֶֽׂיךָ, יְיָ; כֻּלָּם בְּחָכְמָה עָשִֽׂיתָ; מָלְאָה הָאָֽרֶץ קִנְיָנֶֽךָ. הַמֶּֽלֶךְ הַמְּרוֹמָם לְבַדּוֹ מֵאָז, הַמְּשֻׁבָּח וְהַמְּפֹאָר וְהַמִּתְנַשֵּׂא מִימוֹת עוֹלָם. אֱלֹהֵי עוֹלָם, בְּרַחֲמֶֽיךָ הָרַבִּים רַחֵם עָלֵֽינוּ, אֲדוֹן עֻזֵּֽנוּ, צוּר מִשְׂגַּבֵּֽנוּ, מָגֵן יִשְׁעֵֽנוּ, מִשְׂגָּב בַּעֲדֵֽנוּ.",
        "In mercy thou givest light to the earth and to those who dwell on it; in thy goodness thou renewest the work of creation every day, constantly. How great are thy works, O Lord! In wisdom hast thou made them all; the earth is full of thy creations. Thou alone, O King, hast ever been exalted, lauded and glorified and extolled from days of old. Eternal God, show us thy great mercy! Thou art Lord of our strength, our defending Stronghold, our saving Shield, our Protector.",
    ),
    (
        "yotzer_or/el_barukh",
        "אֵל בָּרוּךְ גְּדוֹל דֵּעָה, הֵכִין וּפָעַל זָהֳרֵי חַמָּה, טוֹב יָצַר כָּבוֹד לִשְׁמוֹ, מְאוֹרוֹת נָתַן סְבִיבוֹת עֻזּוֹ, פִּנּוֹת צְבָאָיו קְדוֹשִׁים, רוֹמְמֵי שַׁדַּי, תָּמִיד מְסַפְּרִים כְּבוֹד אֵל וּקְדֻשָּׁתוֹ. תִּתְבָּרַךְ, יְיָ אֱלֹהֵֽינוּ, עַל שֶֽׁבַח מַעֲשֵׂה יָדֶֽיךָ, וְעַל מְאֽוֹרֵי אוֹר שֶׁעָשִֽׂיתָ; יְפָאֲרֽוּךָ סֶּֽלָה.",
        "The blessed God, great in knowledge, designed and made the brilliant sun. The Beneficent One created glory for his name. He placed luminaries round about his majesty. His chief hosts are holy beings that extol the Almighty. They constantly recount God’s glory and holiness. Be thou blessed, Lord our God, for thy excellent handiwork and for the luminaries which thou hast made; they ever render thee glory.",
    ),
    (
        "yotzer_or/titbarakh",
        "תִּתְבָּרַךְ צוּרֵֽנוּ, מַלְכֵּֽנוּ וְגוֹאֲלֵֽנוּ, בּוֹרֵא קְדוֹשִׁים; יִשְׁתַּבַּח שִׁמְךָ לָעַד מַלְכֵּֽנוּ, יוֹצֵר מְשָׁרְתִים, וַאֲשֶׁר מְשָׁרְתָיו כֻּלָּם עוֹמְדִים בְּרוּם עוֹלָם, וּמַשְׁמִיעִים בְּיִרְאָה, יַֽחַד בְּקוֹל, דִּבְרֵי אֱלֹהִים חַיִּים וּמֶֽלֶךְ עוֹלָם. כֻּלָם אֲהוּבִים, כֻּלָּם בְּרוּרִים, כֻּלָּם {pb:73}גִּבּוֹרִים, וְכֻלָּם עֹשִׂים בְּאֵימָה וּבְיִרְאָה רְצוֹן קוֹנָם. {reader}וְכֻלָּם פּוֹתְחִים אֶת פִּיהֶם בִּקְדֻשָּׁה וּבְטָהֳרָה, בְּשִׁירָה וּבְזִמְרָה, וּמְבָרְכִים וּמְשַׁבְּחִים, וּמְפָאֲרִים וּמַעֲרִיצִים, וּמַקְדִּישִׁים וּמַמְלִיכִים—",
        "Be thou blessed, our Stronghold, our King and Redeemer, Creator of holy beings; praised be thy name forever, our King, Creator of ministering angels, all of whom stand in the heights of the universe and reverently proclaim in unison, aloud, the {pb:74}words of the living God and everlasting King. All of them are beloved, all of them are pure, all of them are mighty; they all perform with awe and reverence the will of their Creator; they all open their mouth with holiness and purity, with song and melody, while they bless and praise, glorify and reverence, sanctify and acclaim—",
    ),
    (
        "yotzer_or/et_shem",
        "אֶת שֵׁם הָאֵל הַמֶּֽלֶךְ הַגָּדוֹל, הַגִּבּוֹר וְהַנּוֹרָא, קָדוֹשׁ הוּא. וְכֻלָּם מְקַבְּלִים עֲלֵיהֶם עֹל מַלְכוּת שָׁמַֽיִם זֶה מִזֶּה, וְנוֹתְנִים רְשׁוּת זֶה לָזֶה {reader}לְהַקְדִּישׁ לְיוֹצְרָם. בְּנַֽחַת רֽוּחַ, בְּשָׂפָה בְרוּרָה וּבִנְעִימָה קְדֹשָׁה, כֻּלָּם כְּאֶחָד עוֹנִים וְאוֹמְרִים בְּיִרְאָה:",
        "The name of the great, mighty and revered God and King; holy is he. They all accept the rule of the kingdom of heaven, one from the other, granting permission to one another to hallow their Creator. In serene spirit, with pure speech and sacred melody, they all exclaim in unison and with reverence:",
    ),
    (
        "yotzer_or/qadosh",
        "קָדוֹשׁ, קָדוֹשׁ, קָדוֹשׁ יְיָ צְבָאוֹת;{lb}מְלֹא כָל הָאָֽרֶץ כְּבוֹדוֹ.",
        "Holy, holy, holy is the Lord of hosts;{lb}The whole earth is full of his glory.",
    ),
    (
        "yotzer_or/vehaofannim",
        "וְהָאוֹפַנִּים וְחַיּוֹת הַקֹּֽדֶשׁ, בְּרַֽעַשׁ גָּדוֹל מִתְנַשְּׂאִים לְעֻמַּת שְׂרָפִים. {reader}לְעֻמָּתָם מְשַׁבְּחִים וְאוֹמְרִים:",
        "Then the celestial ofanim and the holy beings, rising with a loud sound toward the seraphim, respond with praise and say:",
    ),
    (
        "yotzer_or/barukh_kevod",
        "בָּרוּךְ כְּבוֹד יְיָ מִמְּקוֹמוֹ.",
        "Blessed be the glory of the Lord from his abode.",
    ),
    (
        "yotzer_or/lael_barukh",
        "לָאֵל בָּרוּךְ נְעִימוֹת יִתֵּֽנוּ; לַמֶּֽלֶךְ, אֵל חַי וְקַיָּם, זְמִרוֹת יֹאמֵֽרוּ, וְתִשְׁבָּחוֹת יַשְׁמִֽיעוּ; כִּי הוּא לְבַדּוֹ פּוֹעֵל גְּבוּרוֹת, עֹשֶׂה חֲדָשׁוֹת, בַּֽעַל מִלְחָמוֹת, זוֹרֵֽעַ צְדָקוֹת, מַצְמִֽיחַ יְשׁוּעוֹת, בּוֹרֵא רְפוּאוֹת, נוֹרָא תְהִלּוֹת, אֲדוֹן הַנִּפְלָאוֹת, הַמְחַדֵּשׁ בְּטוּבוֹ בְּכָל יוֹם תָּמִיד מַעֲשֵׂה בְרֵאשִׁית, כָּאָמוּר: לְעֹשֵׂה אוֹרִים גְּדֹלִים, כִּי לְעוֹלָם חַסְדּוֹ.",
        "To the blessed God they offer melodies; to the King, the living and eternal God, they utter hymns and praises. Truly, he alone performs mighty acts and creates new things; he is a warrior who sows justice, produces triumphs, and creates healing. Revered in renown, Lord of wonders, in his goodness he renews the creation every day, constantly, as it is said: “He makes the great lights; truly, his mercy endures forever.”",
    ),
    (
        "yotzer_or/or_chadash",
        "{reader}אוֹר חָדָשׁ עַל צִיּוֹן תָּאִיר, וְנִזְכֶּה כֻלָּֽנוּ מְהֵרָה לְאוֹרוֹ. בָּרוּךְ אַתָּה, יְיָ, יוֹצֵר הַמְּאוֹרוֹת.",
        "O cause a new light to shine upon Zion, and may we all be worthy soon to enjoy its brightness. Blessed art thou, O Lord, Creator of the lights.",
    ),
    (
        "ahavah_rabbah/ahavah",
        "אַהֲבָה רַבָּה אֲהַבְתָּֽנוּ, יְיָ אֱלֹהֵֽינוּ; חֶמְלָה גְדוֹלָה וִיתֵרָה חָמַֽלְתָּ עָלֵֽינוּ. אָבִֽינוּ מַלְכֵּֽנוּ, בַּעֲבוּר אֲבוֹתֵֽינוּ שֶׁבָּטְחוּ בְךָ, וַתְּלַמְּדֵם חֻקֵּי חַיִּים, כֵּן תְּחָנֵּֽנוּ וּתְלַמְּדֵֽנוּ. אָבִֽינוּ, הָאָב הָרַחֲמָן, {pb:75}הַמְרַחֵם, רַחֵם עָלֵֽינוּ וְתֵן בְּלִבֵּֽנוּ לְהָבִין וּלְהַשְׂכִּיל, לִשְׁמֹֽעַ לִלְמֹד וּלְלַמֵּד, לִשְׁמֹר וְלַעֲשׂוֹת וּלְקַיֵּם אֶת כָּל דִּבְרֵי תַלְמוּד תּוֹרָתֶֽךָ, בְּאַהֲבָה. וְהָאֵר עֵינֵֽינוּ בְּתוֹרָתֶֽךָ, וְדַבֵּק לִבֵּֽנוּ בְּמִצְוֹתֶֽיךָ, וְיַחֵד לְבָבֵֽנוּ לְאַהֲבָה וּלְיִרְאָה אֶת שְׁמֶֽךָ, וְלֹא נֵבוֹשׁ לְעוֹלָם וָעֶד. כִּי בְשֵׁם קָדְשְׁךָ הַגָּדוֹל וְהַנּוֹרָא בָּטָֽחְנוּ, נָגִֽילָה וְנִשְׂמְחָה בִּישׁוּעָתֶֽךָ.",
        "With a great love hast thou loved us, Lord our God; great and abundant mercy hast thou bestowed upon us. Our Father, our King, for the sake of our forebears who trusted in thee, whom thou didst teach laws of life, be gracious to us and teach us likewise. Our Father, merciful Father, thou who art ever compas{pb:76}sionate, have pity on us and inspire us to understand and discern, to perceive, learn and teach, to observe, do and fulfill gladly all the teachings of thy Torah. Enlighten our eyes in thy Torah; attach our heart to thy commandments; unite our heart to love and reverence thy name, so that we may never be put to shame. In thy holy, great and revered name we trust—may we thrill with joy over thy salvation.",
    ),
    (
        "ahavah_rabbah/vahavienu",
        "{reader}וַהֲבִיאֵֽנוּ לְשָׁלוֹם מֵאַרְבַּע כַּנְפוֹת הָאָֽרֶץ, וְתוֹלִיכֵֽנוּ קוֹמְמִיּוּת לְאַרְצֵֽנוּ. כִּי אֵל פּוֹעֵל יְשׁוּעוֹת אָֽתָּה, וּבָֽנוּ בָחַֽרְתָּ מִכָּל עַם וְלָשׁוֹן, וְקֵרַבְתָּֽנוּ לְשִׁמְךָ הַגָּדוֹל סֶֽלָה בֶּאֱמֶת, לְהוֹדוֹת לְךָ וּלְיַחֶדְךָ בְּאַהֲבָה. בָּרוּךְ אַתָּה, יְיָ, הַבּוֹחֵר בְּעַמּוֹ יִשְׂרָאֵל בְּאַהֲבָה.",
        "O bring us home in peace from the four corners of the earth, and make us walk upright to our land, for thou art the God who performs triumphs. Thou hast chosen us from all peoples and nations, and hast forever brought us near to thy truly great name, that we may eagerly praise thee and acclaim thy Oneness. Blessed art thou, O Lord, who hast graciously chosen thy people Israel.",
    ),
    ("shema/el_melekh_neeman", "אֵל מֶֽלֶךְ נֶאֱמָן", "God is a faithful King."),
    (
        "bible:deuteronomy/6/4",
        "שְׁמַע יִשְׂרָאֵל, יְיָ אֱלֹהֵֽינוּ, יְיָ אֶחָד.",
        "Hear, O Israel, the Lord is our God, the Lord is One.",
    ),
    (
        "shema/barukh_shem",
        "בָּרוּךְ שֵׁם כְּבוֹד מַלְכוּתוֹ לְעוֹלָם וָעֶד.",
        "Blessed be the name of his glorious majesty forever and ever.",
    ),
    (
        "bible:deuteronomy/6/5",
        "וְאָהַבְתָּ אֵת יְיָ אֱלֹהֶֽיךָ בְּכָל לְבָבְךָ וּבְכָל נַפְשְׁךָ וּבְכָל מְאֹדֶֽךָ.",
        "You shall love the Lord your God with all your heart, and with all your soul, and with all your might.",
    ),
    (
        "bible:deuteronomy/6/6",
        "וְהָיוּ הַדְּבָרִים הָאֵֽלֶּה, אֲשֶׁר אָנֹכִי מְצַוְּךָ הַיּוֹם, עַל לְבָבֶֽךָ.",
        "And these words which I command you today shall be in your heart.",
    ),
    (
        "bible:deuteronomy/6/7",
        "וְשִׁנַּנְתָּם לְבָנֶֽיךָ, וְדִבַּרְתָּ בָּם בְּשִׁבְתְּךָ בְּבֵיתֶֽךָ, וּבְלֶכְתְּךָ בַדֶּֽרֶךְ, וּבְשָׁכְבְּךָ וּבְקוּמֶֽךָ.",
        "You shall teach them diligently to your children, and you shall speak of them when you are sitting at home and when you go on a journey, when you lie down and when you rise up.",
    ),
    (
        "bible:deuteronomy/6/8",
        "וּקְשַׁרְתָּם לְאוֹת עַל יָדֶֽךָ, וְהָיוּ לְטֹטָפֹת בֵּין עֵינֶֽיךָ.",
        "You shall bind them for a sign on your hand, and they shall be for frontlets between your eyes.",
    ),
    (
        "bible:deuteronomy/6/9",
        "וּכְתַבְתָּם עַל מְזֻזוֹת בֵּיתֶֽךָ וּבִשְׁעָרֶֽיךָ.",
        "You shall inscribe them on the doorposts of your house and on your gates.",
    ),
    (
        "bible:deuteronomy/11/13",
        "{pb:77}וְהָיָה אִם שָׁמֹֽעַ תִּשְׁמְעוּ אֶל מִצְוֹתַי, אֲשֶׁר אָנֹכִי מְצַוֶּה אֶתְכֶם הַיּוֹם, לְאַהֲבָה אֶת יְיָ אֱלֹהֵיכֶם, וּלְעָבְדוֹ בְּכָל לְבַבְכֶם וּבְכָל נַפְשְׁכֶם.",
        "{pb:78}And if you will carefully obey my commands which I give you today, to love the Lord your God and to serve him with all your heart and with all your soul,",
    ),
    (
        "bible:deuteronomy/11/14",
        "וְנָתַתִּי מְטַר אַרְצְכֶם בְּעִתּוֹ, יוֹרֶה וּמַלְקוֹשׁ; וְאָסַפְתָּ דְגָנֶֽךָ, וְתִירֹשְׁךָ וְיִצְהָרֶֽךָ.",
        "I will give rain for your land at the right season, the autumn rains and the spring rains, that you may gather in your grain, your wine and your oil.",
    ),
    (
        "bible:deuteronomy/11/15",
        "וְנָתַתִּי עֵֽשֶׂב בְּשָׂדְךָ לִבְהֶמְתֶּֽךָ; וְאָכַלְתָּ וְשָׂבָֽעְתָּ.",
        "And I will produce grass in your fields for your cattle, and you will eat and be satisfied.",
    ),
    (
        "bible:deuteronomy/11/16",
        "הִשָּֽׁמְרוּ לָכֶם פֶּן יִפְתֶּה לְבַבְכֶם, וְסַרְתֶּם וַעֲבַדְתֶּם אֱלֹהִים אֲחֵרִים, וְהִשְׁתַּחֲוִיתֶם לָהֶם.",
        "Beware lest your heart be deceived, and you turn and serve other gods and worship them;",
    ),
    (
        "bible:deuteronomy/11/17",
        "וְחָרָה אַף יְיָ בָּכֶם, וְעָצַר אֶת הַשָּׁמַֽיִם וְלֹא יִהְיֶה מָטָר, וְהָאֲדָמָה לֹא תִתֵּן אֶת יְבוּלָהּ; וַאֲבַדְתֶּם מְהֵרָה מֵעַל הָאָֽרֶץ הַטֹּבָה אֲשֶׁר יְיָ נֹתֵן לָכֶם.",
        "for then the Lord’s anger will blaze against you, and he will shut up the skies so that there will be no rain, and the land will yield no produce, and you will quickly perish from the good land which the Lord gives you.",
    ),
    (
        "bible:deuteronomy/11/18",
        "וְשַׂמְתֶּם אֶת דְּבָרַי אֵֽלֶּה עַל לְבַבְכֶם וְעַל נַפְשְׁכֶם; וּקְשַׁרְתֶּם אֹתָם לְאוֹת עַל יֶדְכֶם, וְהָיוּ לְטוֹטָפֹת בֵּין עֵינֵיכֶם.",
        "So you shall place these words of mine in your heart and in your soul, and you shall bind them for a sign on your hand, and they shall be for frontlets between your eyes.",
    ),
    (
        "bible:deuteronomy/11/19",
        "וְלִמַּדְתֶּם אֹתָם אֶת בְּנֵיכֶם לְדַבֵּר בָּם, בְּשִׁבְתְּךָ בְּבֵיתֶֽךָ, וּבְלֶכְתְּךָ בַדֶּֽרֶךְ, וּבְשָׁכְבְּךָ וּבְקוּמֶֽךָ.",
        "You shall teach them to your children, speaking of them when you are sitting at home and when you go on a journey, when you lie down and when you rise up.",
    ),
    (
        "bible:deuteronomy/11/20",
        "וּכְתַבְתָּם עַל מְזוּזוֹת בֵּיתֶֽךָ וּבִשְׁעָרֶֽיךָ.",
        "You shall inscribe them on the doorposts of your house and on your gates—",
    ),
    (
        "bible:deuteronomy/11/21",
        "לְמַֽעַן יִרְבּוּ יְמֵיכֶם וִימֵי בְנֵיכֶם, עַל הָאֲדָמָה אֲשֶׁר נִשְׁבַּע יְיָ לַאֲבֹתֵיכֶם לָתֵת לָהֶם, כִּימֵי הַשָּׁמַֽיִם עַל הָאָֽרֶץ.",
        "that your life and the life of your children may be prolonged in the land, which the Lord promised he would give to your fathers, for as long as the sky remains over the earth.",
    ),
    (
        "bible:numbers/15/37",
        "וַיֹּֽאמֶר יְיָ אֶל מֹשֶׁה לֵּאמֹר:",
        "The Lord spoke to Moses, saying:",
    ),
    (
        "bible:numbers/15/38",
        "דַּבֵּר אֶל בְּנֵי יִשְׂרָאֵל וְאָמַרְתָּ אֲלֵהֶם, וְעָשׂוּ לָהֶם צִיצִת עַל כַּנְפֵי בִגְדֵיהֶם לְדֹרֹתָם; וְנָתְנוּ עַל צִיצִת הַכָּנָף פְּתִיל תְּכֵֽלֶת.",
        "Speak to the children of Israel and tell them to make for themselves fringes on the corners of their garments throughout their generations, and to put on the fringe of each corner a blue thread.",
    ),
    (
        "bible:numbers/15/39",
        "וְהָיָה לָכֶם לְצִיצִת, וּרְאִיתֶם אֹתוֹ וּזְכַרְתֶּם אֶת כָּל מִצְוֹת יְיָ, וַעֲשִׂיתֶם אֹתָם; וְלֹא תָתֽוּרוּ אַחֲרֵי לְבַבְכֶם וְאַחֲרֵי עֵינֵיכֶם, אֲשֶׁר אַתֶּם זֹנִים אַחֲרֵיהֶם.",
        "You shall have it as a fringe, so that when you look upon it you will remember to do all the commands of the Lord, and you will not follow the desires of your heart and your eyes which lead you astray.",
    ),
    (
        "bible:numbers/15/40",
        "לְמַֽעַן תִּזְכְּרוּ וַעֲשִׂיתֶם אֶת כָּל מִצְוֹתָי; וִהְיִיתֶם קְדֹשִׁים לֵאלֹהֵיכֶם.",
        "It is for you to remember and do all my commands and be holy for your God.",
    ),
    (
        "bible:numbers/15/41",
        "אֲנִי יְיָ אֱלֹהֵיכֶם, אֲשֶׁר הוֹצֵֽאתִי אֶתְכֶם מֵאֶֽרֶץ מִצְרַֽיִם לִהְיוֹת לָכֶם לֵאלֹהִים; {reader}אֲנִי יְיָ אֱלֹהֵיכֶם—",
        "I am the Lord your God who brought you out of the land of Egypt to be your God; I am the Lord your God.",
    ),
    (
        "emet_veyatziv/emet",
        "אֱמֶת וְיַצִּיב, וְנָכוֹן וְקַיָּם, וְיָשָׁר וְנֶאֱמָן, וְאָהוּב וְחָבִיב, וְנֶחְמָד {pb:79}וְנָעִים, וְנוֹרָא וְאַדִּיר, וּמְתֻקָּן וּמְקֻבָּל, וְטוֹב וְיָפֶה הַדָּבָר הַזֶּה עָלֵֽינוּ לְעוֹלָם וָעֶד. אֱמֶת, אֱלֹהֵי עוֹלָם מַלְכֵּֽנוּ, צוּר יַעֲקֹב מָגֵן יִשְׁעֵֽנוּ. {reader}לְדֹר וָדֹר הוּא קַיָּם, וּשְׁמוֹ קַיָּם, וְכִסְאוֹ נָכוֹן, וּמַלְכוּתוֹ וֶאֱמוּנָתוֹ לָעַד קַיָּֽמֶת. וּדְבָרָיו חָיִים וְקַיָּמִים, נֶאֱמָנִים וְנֶחֱמָדִים, לָעַד וּלְעוֹלְמֵי עוֹלָמִים, עַל אֲבוֹתֵֽינוּ וְעָלֵֽינוּ, עַל בָּנֵֽינוּ וְעַל דּוֹרוֹתֵֽינוּ, וְעַל כָּל דּוֹרוֹת זֶֽרַע יִשְׂרָאֵל עֲבָדֶֽיךָ.",
        "True and certain, established and enduring, right and steadfast, beloved and precious, pleasant and sweet, revered and glorious, {pb:80}correct and acceptable, good and beautiful is this faith to us forever and ever. True it is that the eternal God is our King, the Stronghold of Jacob and our saving Shield. He exists throughout all generations; his name endures; his throne is firm; his kingship and his truth are forever established. His words are living and enduring, faithful and precious, forever and to all eternity, as for our fathers so also for us, for our children and future generations, and for all generations of the seed of Israel his servants.",
    ),
    (
        "emet_veyatziv/al_harishonim",
        "עַל הָרִאשׁוֹנִים וְעַל הָאַחֲרוֹנִים דָּבָר טוֹב וְקַיָּם לְעוֹלָם וָעֶד, אֱמֶת וֶאֱמוּנָה, חֹק וְלֹא יַעֲבֹר. {reader}אֱמֶת, שָׁאַתָּה הוּא יְיָ אֱלֹהֵֽינוּ וֵאלֹהֵי אֲבוֹתֵֽינוּ, מַלְכֵּֽנוּ מֶֽלֶךְ אֲבוֹתֵֽינוּ, גֹּאֲלֵֽנוּ גֹּאֵל אֲבוֹתֵֽינוּ, יוֹצְרֵֽנוּ צוּר יְשׁוּעָתֵֽנוּ, פּוֹדֵֽנוּ וּמַצִּילֵֽנוּ; מֵעוֹלָם שְׁמֶֽךָ, אֵין אֱלֹהִים זוּלָתֶֽךָ.",
        "Alike for the first and the last generations this faith is good and valid forever and ever; it is true and trustworthy, a law that will not pass away. True it is that thou art the Lord our God and the God of our fathers, our King and the King of our fathers, our Redeemer and the Redeemer of our fathers, our Maker and saving Stronghold, our Deliverer and Rescuer. Thou art eternal; there is no God besides thee.",
    ),
    (
        "emet_veyatziv/ezrat",
        "עֶזְרַת אֲבוֹתֵֽינוּ אַתָּה הוּא מֵעוֹלָם, מָגֵן וּמוֹשִֽׁיעַ לִבְנֵיהֶם אַחֲרֵיהֶם בְּכָל דּוֹר וָדוֹר. בְּרוּם עוֹלָם מוֹשָׁבֶֽךָ, וּמִשְׁפָּטֶֽיךָ וְצִדְקָתְךָ עַד אַפְסֵי אָֽרֶץ. אַשְׁרֵי אִישׁ שֶׁיִּשְׁמַע לְמִצְוֹתֶֽיךָ, וְתוֹרָתְךָ וּדְבָרְךָ יָשִׂים עַל לִבּוֹ. אֱמֶת, אַתָּה הוּא אָדוֹן לְעַמֶּֽךָ, וּמֶֽלֶךְ גִּבּוֹר לָרִיב רִיבָם. אֱמֶת, אַתָּה הוּא רִאשׁוֹן וְאַתָּה הוּא אַחֲרוֹן, וּמִבַּלְעָדֶֽיךָ אֵין לָֽנוּ מֶֽלֶךְ גּוֹאֵל וּמוֹשִֽׁיעַ. מִמִּצְרַֽיִם גְּאַלְתָּֽנוּ, יְיָ אֱלֹהֵֽינוּ, וּמִבֵּית עֲבָדִים פְּדִיתָֽנוּ. כָּל בְּכוֹרֵיהֶם הָרָֽגְתָּ, וּבְכוֹרְךָ גָּאָֽלְתָּ, וְיַם סוּף בָּקַֽעְתָּ, וְזֵדִים טִבַּֽעְתָּ, וִידִידִים הֶעֱבַֽרְתָּ; וַיְכַסּוּ מַֽיִם צָרֵיהֶם, אֶחָד מֵהֶם לֹא נוֹתָר.",
        "Thou wast the help of our fathers from of old, and hast been a Shield and Savior to their children after them in every generation. In the heights of the universe is thy habitation, and thy justice and righteousness reach to the furthest ends of the earth. Happy is the man who obeys thy commands and takes thy Torah and thy word to heart. True it is that thou art the Lord of thy people, and a mighty King to champion their cause. True it is that thou art the first and thou art the last, and besides thee we have no King who redeems and saves. From Egypt thou didst redeem us, Lord our God; and from the house of slavery thou didst deliver us; all their first-born thou didst slay, but thy first-born thou didst redeem; thou didst divide the Red Sea, and drown the arrogant, but thy beloved people thou didst take across; the water covered their enemies, not one of them was left.",
    ),
    (
        "emet_veyatziv/al_zot",
        "עַל זֹאת שִׁבְּחוּ אֲהוּבִים וְרוֹמְמוּ אֵל, וְנָתְנוּ יְדִידִים זְמִירוֹת, שִׁירוֹת וְתִשְׁבָּחוֹת, בְּרָכוֹת וְהוֹדָאוֹת לַמֶּֽלֶךְ, אֵל חַי וְקַיָּם. רָם וְנִשָּׂא, גָּדוֹל וְנוֹרָא, מַשְׁפִּיל גֵּאִים וּמַגְבִּֽיהַּ שְׁפָלִים, מוֹצִיא אֲסִירִים {pb:81}וּפוֹדֶה עֲנָוִים, וְעוֹזֵר דַּלִּים, וְעוֹנֶה לְעַמּוֹ בְּעֵת שַׁוְּעָם אֵלָיו. תְּהִלּוֹת לְאֵל עֶלְיוֹן, בָּרוּךְ הוּא וּמְבֹרָךְ.",
        "For this, the beloved people praised and extolled God; they offered hymns, blessings and thanksgivings to the King, the living and eternal God. He is high and exalted, great and revered; he brings low the arrogant, and raises up the lowly; he frees the {pb:82}captives, and delivers the afflicted; he helps the poor, and answers his people whenever they cry to him. Praised be the supreme God; be he ever blessed.",
    ),
    (
        "emet_veyatziv/mosheh",
        "מֹשֶׁה וּבְנֵי יִשְׂרָאֵל לְךָ עָנוּ שִׁירָה בְּשִׂמְחָה רַבָּה, וְאָמְרוּ כֻלָּם:",
        "Moses and the children of Israel sang a song to thee with great joy; all of them said:",
    ),
    (
        "bible:exodus/15/11",
        "מִי כָמֹֽכָה בָּאֵלִם, יְיָ; מִי כָּמֹֽכָה נֶאְדָּר בַּקֹּֽדֶשׁ, נוֹרָא תְהִלֹּת, עֹֽשֵׂה פֶֽלֶא.",
        "“Who is like thee, O Lord, among the mighty?{lb}Who is like thee, glorious in holiness,{lb}Awe-inspiring in renown, doing wonders?”",
    ),
    (
        "emet_veyatziv/shirah",
        "שִׁירָה חֲדָשָׁה שִׁבְּחוּ גְאוּלִים לְשִׁמְךָ עַל שְׂפַת הַיָּם; יַֽחַד כֻּלָּם הוֹדוּ וְהִמְלִֽיכוּ וְאָמְרוּ:",
        "The redeemed people sang a new song of praise to thy name at the seashore; they all, in unison, gave thanks and proclaimed thy sovereignty, and said:",
    ),
    (
        "bible:exodus/15/18",
        "יְיָ יִמְלֹךְ לְעוֹלָם וָעֶד.",
        "“The Lord shall reign forever and ever.”",
    ),
    (
        "emet_veyatziv/tzur_yisrael",
        "צוּר יִשְׂרָאֵל, קֽוּמָה בְּעֶזְרַת יִשְׂרָאֵל, וּפְדֵה כִנְאֻמֶֽךָ יְהוּדָה וְיִשְׂרָאֵל. {reader}גֹּאֲלֵֽנוּ יְיָ צְבָאוֹת שְׁמוֹ, קְדוֹשׁ יִשְׂרָאֵל. בָּרוּךְ אַתָּה, יְיָ, גָּאַל יִשְׂרָאֵל.",
        "Stronghold of Israel, arise to the help of Israel; deliver Judah and Israel, as thou hast promised. Our Redeemer, thou art the Lord of hosts, the Holy One of Israel. Blessed art thou, O Lord, who hast redeemed Israel.",
    ),
]
