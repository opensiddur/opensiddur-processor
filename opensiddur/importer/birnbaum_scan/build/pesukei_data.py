"""Read from IA n75–n82 (printed 51–58), Hodu up to but not including Ashrei.

Each row gives a biblical reference, Hebrew, and English. Curly-braced page markers
record the exact page turn, including the split English word for-ever. Reader
markers belong only to the Hebrew page. See scan_reading/readings/51–58.md.
"""

PASSAGES = {
    "hodu": [
        (
            "chronicles_1/16/8",
            "הוֹדוּ לַייָ, קִרְאוֹ בִשְׁמוֹ, הוֹדִֽיעוּ בָעַמִּים עֲלִילוֹתָיו.",
            "Give thanks to the Lord, call upon his name; make known his deeds among the peoples.",
        ),
        (
            "chronicles_1/16/9",
            "שִֽׁירוּ לוֹ, זַמְּרוּ לוֹ, שִֽׂיחוּ בְּכָל נִפְלְאוֹתָיו.",
            "Sing to him, sing praises to him; speak of all his wonders.",
        ),
        (
            "chronicles_1/16/10",
            "הִתְהַלְלוּ בְּשֵׁם קָדְשׁוֹ; יִשְׂמַח לֵב מְבַקְשֵׁי יְיָ.",
            "Take pride in his holy name; let the heart of those who seek the Lord rejoice.",
        ),
        (
            "chronicles_1/16/11",
            "דִּרְשׁוּ יְיָ וְעֻזּוֹ, בַּקְּשׁוּ פָנָיו תָּמִיד.",
            "Inquire of the Lord and his might; seek his presence continually.",
        ),
        (
            "chronicles_1/16/12",
            "זִכְרוּ נִפְלְאֹתָיו אֲשֶׁר עָשָׂה, מֹפְתָיו וּמִשְׁפְּטֵי פִֽיהוּ.",
            "Remember the wonders he has done, his marvels, and the judgments of his mouth,",
        ),
        (
            "chronicles_1/16/13",
            "זֶֽרַע יִשְׂרָאֵל עַבְדּוֹ, בְּנֵי יַעֲקֹב בְּחִירָיו.",
            "O descendants of Israel his servant, children of Jacob, his chosen.",
        ),
        (
            "chronicles_1/16/14",
            "הוּא יְיָ אֱלֹהֵֽינוּ; בְּכָל הָאָֽרֶץ מִשְׁפָּטָיו.",
            "He is the Lord our God; his judgments are over all the earth.",
        ),
        (
            "chronicles_1/16/15",
            "זִכְרוּ לְעוֹלָם בְּרִיתוֹ, דָּבָר צִוָּה לְאֶֽלֶף דּוֹר.",
            "Remember his covenant forever, the word which he pledged for a thousand generations,",
        ),
        (
            "chronicles_1/16/16",
            "אֲשֶׁר כָּרַת אֶת אַבְרָהָם, {pb:53}וּשְׁבוּעָתוֹ לְיִצְחָק.",
            "the covenant he made with Abraham, and his oath to {pb:54}Isaac.",
        ),
        (
            "chronicles_1/16/17",
            "וַיַּעֲמִידֶֽהָ לְיַעֲקֹב לְחֹק, לְיִשְׂרָאֵל בְּרִית עוֹלָם.",
            "He confirmed the same to Jacob as a statute, to Israel as an everlasting covenant,",
        ),
        (
            "chronicles_1/16/18",
            "לֵאמֹר, לְךָ אֶתֵּן אֶֽרֶץ כְּנָעַן, חֶֽבֶל נַחֲלַתְכֶם.",
            "saying: “To you I give the land of Canaan as the portion of your possession.”",
        ),
        (
            "chronicles_1/16/19",
            "בִּהְיוֹתְכֶם מְתֵי מִסְפָּר, כִּמְעַט וְגָרִים בָּהּ.",
            "While they were but a few men, very few, and strangers in it;",
        ),
        (
            "chronicles_1/16/20",
            "וַיִּתְהַלְּכוּ מִגּוֹי אֶל גּוֹי, וּמִמַּמְלָכָה אֶל עַם אַחֵר.",
            "when they went about from nation to nation and from realm to realm,",
        ),
        (
            "chronicles_1/16/21",
            "לֹא הִנִּֽיחַ לְאִישׁ לְעָשְׁקָם, וַיּֽוֹכַח עֲלֵיהֶם מְלָכִים.",
            "he permitted no man to oppress them, and warned kings concerning them:",
        ),
        (
            "chronicles_1/16/22",
            "אַל תִּגְּעוּ בִמְשִׁיחָי, וּבִנְבִיאַי אַל תָּרֵֽעוּ.",
            "“Touch not my anointed, and do my prophets no harm!”",
        ),
        (
            "chronicles_1/16/23",
            "שִֽׁירוּ לַייָ כָּל הָאָֽרֶץ, בַּשְּׂרוּ מִיּוֹם אֶל יוֹם יְשׁוּעָתוֹ.",
            "Sing to the Lord, all the earth; proclaim his salvation day after day.",
        ),
        (
            "chronicles_1/16/24",
            "סַפְּרוּ בַגּוֹיִם אֶת כְּבוֹדוֹ, בְּכָל הָעַמִּים נִפְלְאוֹתָיו.",
            "Recount his glory among the nations, and his wonders among all the peoples.",
        ),
        (
            "chronicles_1/16/25",
            "כִּי גָדוֹל יְיָ וּמְהֻלָּל מְאֹד, וְנוֹרָא הוּא עַל כָּל אֱלֹהִים.",
            "For great is the Lord and most worthy of praise; he is to be feared above all gods.",
        ),
        (
            "chronicles_1/16/26",
            "כִּי כָּל אֱלֹהֵי הָעַמִּים אֱלִילִים, וַייָ שָׁמַֽיִם עָשָׂה.",
            "For all the gods of the peoples are mere idols, but the Lord made the heavens.",
        ),
        (
            "chronicles_1/16/27",
            "הוֹד וְהָדָר לְפָנָיו, עֹז וְחֶדְוָה בִּמְקוֹמוֹ.",
            "Majesty and beauty are in his presence; strength and joy are in his sanctuary.",
        ),
        (
            "chronicles_1/16/28",
            "הָבוּ לַייָ מִשְׁפְּחוֹת עַמִּים, הָבוּ לַייָ כָּבוֹד וָעֹז.",
            "Ascribe to the Lord, O families of peoples, ascribe to the Lord glory and strength.",
        ),
        (
            "chronicles_1/16/29",
            "הָבוּ לַייָ כְּבוֹד שְׁמוֹ, שְׂאוּ מִנְחָה וּבֹֽאוּ לְפָנָיו, הִשְׁתַּחֲווּ לַייָ בְּהַדְרַת קֹֽדֶשׁ.",
            "Give to the Lord the honor due to his name; bring an offering and come before him; worship the "
            "Lord in holy array.",
        ),
        (
            "chronicles_1/16/30",
            "חִֽילוּ מִלְּפָנָיו כָּל הָאָֽרֶץ, אַף תִּכּוֹן תֵּבֵל בַּל תִּמּוֹט.",
            "Tremble before him, all the earth; indeed, the world is firm that it cannot be shaken.",
        ),
        (
            "chronicles_1/16/31",
            "יִשְׂמְחוּ הַשָּׁמַֽיִם וְתָגֵל הָאָֽרֶץ, וְיֹאמְרוּ בַגּוֹיִם יְיָ מָלָךְ.",
            "Let the heavens rejoice, let the earth exult, and let them say among the nations: “The Lord is "
            "King!”",
        ),
        (
            "chronicles_1/16/32",
            "יִרְעַם הַיָּם וּמְלֹאוֹ, יַעֲלֹץ הַשָּׂדֶה וְכָל אֲשֶׁר בּוֹ.",
            "Let the sea and its fulness roar; let the field and all that is therein rejoice.",
        ),
        (
            "chronicles_1/16/33",
            "אָז יְרַנְּנוּ עֲצֵי הַיָּֽעַר, מִלִּפְנֵי יְיָ, כִּי בָא לִשְׁפּוֹט אֶת הָאָֽרֶץ.",
            "Then let the trees of the forest sing before the Lord, for he comes to rule the world.",
        ),
        (
            "chronicles_1/16/34",
            "הוֹדוּ לַייָ כִּי טוֹב, כִּי לְעוֹלָם חַסְדּוֹ.",
            "Praise the Lord, for he is good; for his kindness endures forever.",
        ),
        (
            "chronicles_1/16/35",
            "וְאִמְרוּ, הוֹשִׁיעֵֽנוּ אֱלֹהֵי יִשְׁעֵֽנוּ, וְקַבְּצֵֽנוּ וְהַצִּילֵֽנוּ מִן הַגּוֹיִם, "
            "לְהוֹדוֹת לְשֵׁם קָדְשֶֽׁךָ, לְהִשְׁתַּבֵּֽחַ בִּתְהִלָּתֶֽךָ.",
            "And say: “Save us, O God of our salvation, gather us and deliver us from the nations, to give "
            "thanks to thy holy name, to glory in thy praise.”",
        ),
        (
            "chronicles_1/16/36",
            "בָּרוּךְ יְיָ אֱלֹהֵי יִשְׂרָאֵל מִן הָעוֹלָם וְעַד הָעֹלָם; וַיֹּאמְרוּ כָל הָעָם אָמֵן וְהַלֵּל לַייָ.",
            "Blessed be the Lord, the God of Israel, from eternity to eternity. Then all the people said "
            "“Amen” and praised the Lord.",
        ),
    ],
    "romemu": [
        (
            "psalms/99/5",
            "רוֹמְמוּ יְיָ אֱלֹהֵֽינוּ, וְהִשְׁתַּחֲווּ לַהֲדֹם רַגְלָיו, קָדוֹשׁ הוּא.",
            "Exalt the Lord our God, and worship at his footstool—holy is he.",
        ),
        (
            "psalms/99/9",
            "{reader}רוֹמְמוּ יְיָ אֱלֹהֵֽינוּ, וְהִשְׁתַּחֲווּ לְהַר קָדְשׁוֹ, כִּי קָדוֹשׁ יְיָ אֱלֹהֵֽינוּ.",
            "Exalt the Lord our God, and worship at his holy mountain, for holy is the Lord our God.",
        ),
    ],
    "vehu_rachum": [
        (
            "psalms/78/38",
            "וְהוּא רַחוּם, יְכַפֵּר עָוֹן וְלֹא יַשְׁחִית, וְהִרְבָּה לְהָשִׁיב אַפּוֹ, וְלֹא יָעִיר כָּל חֲמָתוֹ.",
            "He, being merciful, forgives iniquity, and does not destroy; frequently he turns his anger "
            "away, and does not stir up all his wrath.",
        ),
        (
            "psalms/40/12",
            "אַתָּה, יְיָ, לֹא תִכְלָא רַחֲמֶֽיךָ מִמֶּֽנִּי, חַסְדְּךָ וַאֲמִתְּךָ תָּמִיד יִצְּרֽוּנִי.",
            "Thou, O Lord, wilt not hold back thy mercy from me; thy kindness and thy faithfulness will "
            "always protect me.",
        ),
        (
            "psalms/25/6",
            "זְכֹר רַחֲמֶֽיךָ, יְיָ, וַחֲסָדֶֽיךָ, כִּי מֵעוֹלָם {pb:55}הֵֽמָּה.",
            "Remember thy mercy, O Lord, and thy kindness, for {pb:56}they have been since eternity.",
        ),
        (
            "psalms/68/35",
            "תְּנוּ עֹז לֵאלֹהִים, עַל יִשְׂרָאֵל גַּאֲוָתוֹ, וְעֻזּוֹ בַּשְּׁחָקִים.",
            "Give honor to God, whose majesty is over Israel, whose glory is in the skies.",
        ),
        (
            "psalms/68/36",
            "נוֹרָא אֱלֹהִים מִמִּקְדָּשֶֽׁיךָ; אֵל יִשְׂרָאֵל, הוּא נֹתֵן עֹז וְתַעֲצֻמוֹת לָעָם; בָּרוּךְ אֱלֹהִים.",
            "Feared art thou, O Lord, from thy sanctuary; the God of Israel gives strength and power to "
            "his people. Blessed be God!",
        ),
        (
            "psalms/94/1",
            "אֵל נְקָמוֹת, יְיָ, אֵל נְקָמוֹת, הוֹפִֽיעַ.",
            "God of vengeance, O Lord, God of vengeance, appear!",
        ),
        (
            "psalms/94/2",
            "הִנָּשֵׂא, שֹׁפֵט הָאָֽרֶץ, הָשֵׁב גְּמוּל עַל גֵּאִים.",
            "Arise, O Ruler of the world, and render to the arrogant what they deserve.",
        ),
        (
            "psalms/3/9",
            "לַייָ הַיְשׁוּעָה, עַל עַמְּךָ בִרְכָתֶֽךָ סֶּֽלָה.",
            "Salvation belongs to the Lord; thy blessing be upon thy people.",
        ),
        (
            "psalms/46/8",
            "יְיָ צְבָאוֹת עִמָּֽנוּ, מִשְׂגָּב לָֽנוּ אֱלֹהֵי יַעֲקֹב, סֶֽלָה.",
            "The Lord of hosts is with us; the God of Jacob is our Stronghold.",
        ),
        (
            "psalms/84/13",
            "{reader}יְיָ צְבָאוֹת, אַשְׁרֵי אָדָם בֹּטֵֽחַ בָּךְ.",
            "O Lord of hosts, happy is the man who trusts in thee.",
        ),
        (
            "psalms/20/10",
            "יְיָ, הוֹשִֽׁיעָה; הַמֶּלֶךְ יַעֲנֵֽנוּ בְיוֹם קָרְאֵֽנוּ.",
            "O Lord, save us; may the King answer us when we call.",
        ),
    ],
    "hoshiah_et_ammekha": [
        (
            "psalms/28/9",
            "הוֹשִֽׁיעָה אֶת עַמֶּֽךָ, וּבָרֵךְ אֶת נַחֲלָתֶֽךָ, וּרְעֵם וְנַשְּׂאֵם עַד הָעוֹלָם.",
            "Save thy people and bless thy heritage; tend them and sustain them forever.",
        ),
        (
            "psalms/33/20",
            "נַפְשֵֽׁנוּ חִכְּתָה לַייָ, עֶזְרֵֽנוּ וּמָגִנֵּֽנוּ הוּא.",
            "Our soul waits for the Lord; he is our help and our shield.",
        ),
        (
            "psalms/33/21",
            "כִּי בוֹ יִשְׂמַח לִבֵּֽנוּ, כִּי בְשֵׁם קָדְשׁוֹ בָטָֽחְנוּ.",
            "Indeed, our heart rejoices in him, for in his holy name we trust.",
        ),
        (
            "psalms/33/22",
            "יְהִי חַסְדְּךָ יְיָ עָלֵֽינוּ, כַּאֲשֶׁר יִחַֽלְנוּ לָךְ.",
            "May thy kindness, O Lord, rest on us, as our hope rests on thee.",
        ),
        (
            "psalms/85/8",
            "הַרְאֵֽנוּ יְיָ חַסְדֶּֽךָ, וְיֶשְׁעֲךָ תִּתֶּן־לָֽנוּ.",
            "Show us thy kindness, O Lord, and grant us thy salvation.",
        ),
        (
            "psalms/44/27",
            "קוּמָה עֶזְרָֽתָה לָּֽנוּ, וּפְדֵֽנוּ לְמַֽעַן חַסְדֶּֽךָ.",
            "Arise for our help, and set us free for thy goodness’ sake.",
        ),
        (
            "psalms/81/11",
            "אָנֹכִי יְיָ אֱלֹהֶֽיךָ הַמַּעַלְךָ מֵאֶֽרֶץ מִצְרָֽיִם, הַרְחֶב־פִּֽיךָ וַאֲמַלְאֵֽהוּ.",
            "I am the Lord your God, who brought you up from the land of Egypt; open your mouth "
            "and I will fill it.",
        ),
        (
            "psalms/144/15",
            "אַשְׁרֵי הָעָם שֶׁכָּֽכָה לוֹ, אַשְׁרֵי הָעָם שֶׁיְיָ אֱלֹהָיו.",
            "Happy the people that is so situated; happy the people whose God is the Lord.",
        ),
        (
            "psalms/13/6",
            "{reader}וַאֲנִי בְּחַסְדְּךָ בָטַֽחְתִּי; יָגֵל לִבִּי בִּישׁוּעָתֶֽךָ; אָשִֽׁירָה לַּייָ, כִּי גָמַל עָלָי.",
            "I have trusted in thy kindness; may my heart rejoice in thy salvation; I will sing "
            "to the Lord, because he has treated me kindly.",
        ),
    ],
    "mizmor_letodah": [
        (
            "psalms/100/1",
            "מִזְמוֹר לְתוֹדָה; הָרִֽיעוּ לַייָ כָּל הָאָֽרֶץ.",
            "A psalm for the thank-offering. Shout praise to the Lord, all the earth.",
        ),
        (
            "psalms/100/2",
            "עִבְדוּ אֶת יְיָ בְּשִׂמְחָה, בֹּֽאוּ לְפָנָיו בִּרְנָנָה.",
            "Serve the Lord with joy; come before him with singing.",
        ),
        (
            "psalms/100/3",
            "דְּעוּ כִּי יְיָ הוּא אֱלֹהִים; הוּא עָשָֽׂנוּ וְלוֹ אֲנַֽחְנוּ, עַמּוֹ וְצֹאן מַרְעִיתוֹ.",
            "Know that the Lord is God; he has made us, and we are his, his people and the flock of "
            "his pasture.",
        ),
        (
            "psalms/100/4",
            "בֹּֽאוּ שְׁעָרָיו בְּתוֹדָה, חֲצֵרוֹתָיו בִּתְהִלָּה; הֽוֹדוּ לוֹ, בָּרְכוּ שְׁמוֹ.",
            "Enter into his gates with thanksgiving, and into his courts with praise; give thanks "
            "to him, bless his name.",
        ),
        (
            "psalms/100/5",
            "{reader}כִּי טוֹב יְיָ, לְעוֹלָם חַסְדּוֹ, וְעַד דֹּר וָדֹר אֱמוּנָתוֹ.",
            "For the Lord is good; his kindness is forever; his faithfulness endures to all "
            "generations.",
        ),
    ],
    "yehi_khevod": [
        (
            "psalms/104/31",
            "יְהִי כְבוֹד יְיָ לְעוֹלָם; יִשְׂמַח יְיָ בְּמַעֲשָׂיו.",
            "May the glory of the Lord be forever; may the Lord rejoice in his works.",
        ),
        (
            "psalms/113/2",
            "יְהִי שֵׁם יְיָ מְבֹרָךְ, {pb:57}מֵעַתָּה וְעַד עוֹלָם.",
            "Blessed be the name of the Lord henceforth and for{pb:58}ever.",
        ),
        (
            "psalms/113/3",
            "מִמִּזְרַח שֶֽׁמֶשׁ עַד מְבוֹאוֹ, מְהֻלָּל שֵׁם יְיָ.",
            "From the rising of the sun to its setting let the Lord’s name be praised.",
        ),
        (
            "psalms/113/4",
            "רָם עַל כָּל גּוֹיִם יְיָ, עַל הַשָּׁמַֽיִם כְּבוֹדוֹ.",
            "High above all nations is the Lord; above the heavens is his glory.",
        ),
        (
            "psalms/135/13",
            "יְיָ, שִׁמְךָ לְעֹלָם; יְיָ, זִכְרְךָ לְדֹר וָדֹר.",
            "O Lord, thy name is forever; O Lord, thy fame is through all generations.",
        ),
        (
            "psalms/103/19",
            "יְיָ בַּשָּׁמַֽיִם הֵכִין כִּסְאוֹ, וּמַלְכוּתוֹ בַּכֹּל מָשָֽׁלָה.",
            "The Lord has set up his throne in the heavens, and his kingdom rules over all.",
        ),
        (
            "chronicles_1/16/31",
            "יִשְׂמְחוּ הַשָּׁמַֽיִם וְתָגֵל הָאָֽרֶץ, וְיֹאמְרוּ בַגּוֹיִם יְיָ מָלָךְ.",
            "Let the heavens rejoice, let the earth exult, and let them say among the nations, “The "
            "Lord is King!”",
        ),
        (
            "siddur:adonai_melekh",
            "יְיָ מֶֽלֶךְ, יְיָ מָלָךְ,",
            "The Lord is King, the Lord was King,",
        ),
        (
            "exodus/15/18",
            "יְיָ יִמְלֹךְ לְעֹלָם וָעֶד.",
            "the Lord shall be King forever and ever.",
        ),
        (
            "psalms/10/16",
            "יְיָ מֶֽלֶךְ עוֹלָם וָעֶד, אָבְדוּ גוֹיִם מֵאַרְצוֹ.",
            "The Lord is King for evermore; the heathen have vanished from his land.",
        ),
        (
            "psalms/33/10",
            "יְיָ הֵפִיר עֲצַת גּוֹיִם, הֵנִיא מַחְשְׁבוֹת עַמִּים.",
            "The Lord annuls the counsel of nations; he foils the plans of peoples.",
        ),
        (
            "proverbs/19/21",
            "רַבּוֹת מַחֲשָׁבוֹת בְּלֶב־אִישׁ, וַעֲצַת יְיָ הִיא תָקוּם.",
            "Many are the plans in a man’s heart, but it is the Lord’s purpose that shall stand.",
        ),
        (
            "psalms/33/11",
            "עֲצַת יְיָ לְעֹלָם תַּעֲמֹד, מַחְשְׁבוֹת לִבּוֹ לְדֹר וָדֹר.",
            "The Lord’s purpose stands forever; his plans are through all generations.",
        ),
        (
            "psalms/33/9",
            "כִּי הוּא אָמַר וַיֶּֽהִי, הוּא צִוָּה וַיַּעֲמֹד.",
            "For he spoke, and the world came into being; he commanded, and it stood firm.",
        ),
        (
            "psalms/132/13",
            "כִּי בָחַר יְיָ בְּצִיּוֹן, אִוָּהּ לְמוֹשָׁב לוֹ.",
            "Surely, the Lord has chosen Zion; he has desired it for his habitation.",
        ),
        (
            "psalms/135/4",
            "כִּי יַעֲקֹב בָּחַר לוֹ יָהּ, יִשְׂרָאֵל לִסְגֻלָּתוֹ.",
            "Surely, the Lord has chosen Jacob to be his, and Israel as his prized possession.",
        ),
        (
            "psalms/94/14",
            "כִּי לֹא יִטֹּשׁ יְיָ עַמּוֹ, וְנַחֲלָתוֹ לֹא יַעֲזֹב.",
            "Surely, the Lord will not abandon his people, nor forsake his heritage.",
        ),
        (
            "psalms/78/38",
            "{reader}וְהוּא רַחוּם, יְכַפֵּר עָוֹן וְלֹא יַשְׁחִית, וְהִרְבָּה לְהָשִׁיב אַפּוֹ, וְלֹא יָעִיר כָּל חֲמָתוֹ.",
            "He, being merciful, forgives iniquity, and does not destroy; frequently he turns his "
            "anger away, and does not stir up all his wrath.",
        ),
        (
            "psalms/20/10",
            "יְיָ, הוֹשִֽׁיעָה; הַמֶּֽלֶךְ יַעֲנֵֽנוּ בְיוֹם קָרְאֵֽנוּ.",
            "O Lord, save us; may the King answer us when we call.",
        ),
    ],
}
