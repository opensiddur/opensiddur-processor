"""Shabbat Mincha readings, checked directly against printed 437–476 (IA n461–n500)."""

PSALMS = {
    104: [
        (
            "בָּרְכִי נַפְשִׁי אֶת יְיָ; יְיָ אֱלֹהַי, גָּדַלְתָּ מְּאֹד; הוֹד וְהָדָר לָבָשְׁתָּ.",
            "Bless the Lord, my soul! Lord my God, thou art very great; thou art robed in glory and majesty.",
        ),
        (
            "עֹטֶה אוֹר כַּשַּׂלְמָה, נוֹטֶה שָׁמַיִם כַּיְרִיעָה.",
            "Thou wrappest thyself in light as in a garment; thou spreadest the heavens like a curtain.",
        ),
        (
            "הַמְקָרֶה בַמַּיִם עֲלִיּוֹתָיו, הַשָּׂם עָבִים רְכוּבוֹ, הַמְהַלֵּךְ עַל כַּנְפֵי רוּחַ.",
            "Thou buildest thy upper chambers on the waters; thou makest clouds thy chariot, and ridest on the wings of the wind.",
        ),
        (
            "עֹשֶׂה מַלְאָכָיו רוּחוֹת, מְשָׁרְתָיו אֵשׁ לֹהֵט.",
            "Thou makest winds thy messengers, the flaming fire thy servant.",
        ),
        (
            "יָסַד אֶרֶץ עַל מְכוֹנֶיהָ, בַּל תִּמּוֹט עוֹלָם וָעֶד.",
            "{p}Thou didst establish the earth upon its pillars, that it might never be shaken.",
        ),
        (
            "תְּהוֹם כַּלְּבוּשׁ כִּסִּיתוֹ; עַל הָרִים יַעַמְדוּ מָיִם.",
            "Thou hadst covered it with the deep as with a garment; the waters stood above the mountains.",
        ),
        (
            "מִן גַּעֲרָתְךָ יְנוּסוּן, מִן קוֹל רַעַמְךָ יֵחָפֵזוּן.",
            "At thy rebuke they fled; at the sound of thy thunder they hastened away.",
        ),
        (
            "יַעֲלוּ הָרִים, יֵרְדוּ בְקָעוֹת, אֶל מְקוֹם זֶה יָסַדְתָּ לָהֶם.",
            "The mountains rose, the valleys sank down, to the place which thou hadst founded for them.",
        ),
        (
            "גְּבוּל שַׂמְתָּ בַּל יַעֲבֹרוּן, בַּל יְשֻׁבוּן לְכַסּוֹת הָאָרֶץ.",
            "Thou didst set a limit which they should not cross over; so that they should not again cover the earth.",
        ),
        (
            "הַמְשַׁלֵּחַ מַעְיָנִים בַּנְּחָלִים; בֵּין הָרִים יְהַלֵּכוּן.",
            "{p}Thou sendest forth streams into the valleys; they run between the mountains.",
        ),
        (
            "יַשְׁקוּ כָּל חַיְתוֹ שָׂדָי; יִשְׁבְּרוּ פְרָאִים צְמָאָם.",
            "They furnish drink for all the beasts of the field; the wild asses quench their thirst there.",
        ),
        (
            "עֲלֵיהֶם עוֹף הַשָּׁמַיִם יִשְׁכּוֹן; מִבֵּין עֳפָאיִם יִתְּנוּ קוֹל.",
            "Beside them the birds of the sky dwell; from among the branches they sing.",
        ),
        (
            "מַשְׁקֶה הָרִים מֵעֲלִיּוֹתָיו; מִפְּרִי מַעֲשֶׂיךָ תִּשְׂבַּע הָאָרֶץ.",
            "Thou waterest the mountains from thy upper chambers; the earth is full of the fruit of thy works.",
        ),
        (
            "מַצְמִיחַ חָצִיר לַבְּהֵמָה, וְעֵשֶׂב לַעֲבֹדַת הָאָדָם, לְהוֹצִיא לֶחֶם מִן הָאָרֶץ.",
            "{p}Thou makest grass grow for the cattle, and fodder for the working animals of man, to bring forth bread from the earth,",
        ),
        (
            "וְיַיִן יְשַׂמַּח לְבַב אֱנוֹשׁ, לְהַצְהִיל פָּנִים מִשָּׁמֶן; וְלֶחֶם לְבַב אֱנוֹשׁ יִסְעָד.",
            "and wine that cheers man’s heart, making his face brighter than oil, and bread that stays man’s heart.",
        ),
        (
            "יִשְׂבְּעוּ עֲצֵי יְיָ, אַרְזֵי לְבָנוֹן אֲשֶׁר נָטָע.",
            "The trees of the Lord drink their fill, the cedars of Lebanon which he has planted,",
        ),
        (
            "אֲשֶׁר שָׁם צִפֳּרִים יְקַנֵּנוּ; חֲסִידָה, בְּרוֹשִׁים בֵּיתָהּ.",
            "wherein the birds make their nests; the stork with her home in the cypress.",
        ),
        (
            "הָרִים הַגְּבֹהִים לַיְּעֵלִים, סְלָעִים מַחְסֶה לַשְׁפַנִּים.",
            "The high mountains are for the wild goats; the rocks are a refuge for the rabbits.",
        ),
        (
            "עָשָׂה יָרֵחַ לְמוֹעֲדִים; שֶׁמֶשׁ יָדַע מְבוֹאוֹ.",
            "{p}Thou hast made the moon for marking the seasons; the sun knows its time of setting.",
        ),
        (
            "תָּשֶׁת חֹשֶׁךְ וִיהִי לָיְלָה; בּוֹ תִרְמֹשׂ כָּל חַיְתוֹ יָעַר.",
            "Thou makest darkness, and it is night, wherein all the beasts of the forest creep forth.",
        ),
        (
            "הַכְּפִירִים שֹׁאֲגִים לַטָּרֶף, וּלְבַקֵּשׁ מֵאֵל אָכְלָם.",
            "The young lions roar after their prey, and seek their food from God.",
        ),
        (
            "תִּזְרַח הַשֶּׁמֶשׁ יֵאָסֵפוּן, וְאֶל מְעוֹנֹתָם יִרְבָּצוּן.",
            "When the sun rises, they slink away and couch in their dens.",
        ),
        (
            "יֵצֵא אָדָם לְפָעֳלוֹ, וְלַעֲבֹדָתוֹ {pb:467}עֲדֵי עָרֶב.",
            "Man goes forth to his work, to his labor until evening.",
        ),
        (
            "מָה רַבּוּ מַעֲשֶׂיךָ, יְיָ; כֻּלָּם בְּחָכְמָה עָשִׂיתָ; מָלְאָה הָאָרֶץ קִנְיָנֶךָ.",
            "{pb:468}{p}How manifold are thy works, O Lord! In wisdom hast thou made them all; the earth is full of thy creations.",
        ),
        (
            "זֶה הַיָּם גָּדוֹל וּרְחַב יָדָיִם, שָׁם רֶמֶשׂ וְאֵין מִסְפָּר, חַיּוֹת קְטַנּוֹת עִם גְּדֹלוֹת.",
            "There is the sea, vast and broad, wherein are creeping things innumerable, creatures small and great.",
        ),
        (
            "שָׁם אֳנִיּוֹת יְהַלֵּכוּן, לִוְיָתָן זֶה יָצַרְתָּ לְשַׂחֶק בּוֹ.",
            "There go the ships; there is the leviathan, which thou hast created to frolic therein.",
        ),
        (
            "כֻּלָּם אֵלֶיךָ יְשַׂבֵּרוּן, לָתֵת אָכְלָם בְּעִתּוֹ.",
            "All of them wait for thee to give them their food at the right time.",
        ),
        (
            "תִּתֵּן לָהֶם יִלְקֹטוּן, תִּפְתַּח יָדְךָ יִשְׂבְּעוּן טוֹב.",
            "What thou givest them, they gather up; when thou openest thy hand, they are satisfied with good things.",
        ),
        (
            "תַּסְתִּיר פָּנֶיךָ יִבָּהֵלוּן; תּוֹסֵף רוּחָם יִגְוָעוּן, וְאֶל עֲפָרָם יְשׁוּבוּן.",
            "When thou hidest thy face, they vanish; when thou takest away their breath, they die and turn again to dust.",
        ),
        (
            "תְּשַׁלַּח רוּחֲךָ יִבָּרֵאוּן, וּתְחַדֵּשׁ פְּנֵי אֲדָמָה.",
            "When thou sendest forth thy spirit they are created, and thou renewest the face of the earth.",
        ),
        (
            "יְהִי כְבוֹד יְיָ לְעוֹלָם; יִשְׂמַח יְיָ בְּמַעֲשָׂיו.",
            "{p}May the glory of the Lord be forever; may the Lord rejoice in his works!",
        ),
        (
            "הַמַּבִּיט לָאָרֶץ וַתִּרְעָד, יִגַּע בֶּהָרִים וְיֶעֱשָׁנוּ.",
            "He looks on the earth, and it trembles; he touches the mountains, and they smoke.",
        ),
        (
            "אָשִׁירָה לַיְיָ בְּחַיָּי, אֲזַמְּרָה לֵאלֹהַי בְּעוֹדִי.",
            "I will sing to the Lord as long as I live; I will sing praise to my God while I exist.",
        ),
        (
            "יֶעֱרַב עָלָיו שִׂיחִי; אָנֹכִי אֶשְׂמַח בַּיְיָ.",
            "May my meditation please him; I will rejoice in the Lord.",
        ),
        (
            "יִתַּמּוּ חַטָּאִים מִן הָאָרֶץ, וּרְשָׁעִים עוֹד אֵינָם; בָּרְכִי נַפְשִׁי אֶת יְיָ; הַלְלוּיָהּ.",
            "Sinners shall vanish from the earth, and the wicked shall be no more. Bless the Lord, my soul! Praise the Lord!",
        ),
    ],
    120: [
        (
            "שִׁיר הַמַּעֲלוֹת. אֶל יְיָ, בַּצָּרָתָה לִּי, קָרָאתִי וַיַּעֲנֵנִי.",
            "A Pilgrim Song. In my distress I called to the Lord, and he answered me.",
        ),
        (
            "יְיָ, הַצִּילָה נַפְשִׁי מִשְּׂפַת שֶׁקֶר, מִלָּשׁוֹן רְמִיָּה.",
            "O Lord, save me from lying lips, from a deceitful tongue.",
        ),
        (
            "מַה יִּתֵּן לְךָ, וּמַה יֹּסִיף לָךְ, לָשׁוֹן רְמִיָּה.",
            "What will a deceitful tongue give you, what will it profit you?",
        ),
        (
            "חִצֵּי גִבּוֹר שְׁנוּנִים, עִם גַּחֲלֵי רְתָמִים.",
            "Sharp arrows of a warrior with burning coals of broom!",
        ),
        (
            "אוֹיָה־לִּי, כִּי גַרְתִּי מֶשֶׁךְ; שָׁכַנְתִּי עִם אָהֳלֵי קֵדָר.",
            "Woe is me that I dwell in Meshek, that I reside amid the tents of Kedar.",
        ),
        (
            "רַבַּת שָׁכְנָה לָּהּ נַפְשִׁי עִם שׂוֹנֵא שָׁלוֹם.",
            "Too long have I been living where men hate peace.",
        ),
        (
            "אֲנִי שָׁלוֹם, וְכִי אֲדַבֵּר הֵמָּה לַמִּלְחָמָה.",
            "I am all for peace; but when I speak, they are for war.",
        ),
    ],
    121: [
        (
            "שִׁיר לַמַּעֲלוֹת. אֶשָּׂא עֵינַי אֶל הֶהָרִים, מֵאַיִן יָבֹא עֶזְרִי.",
            "A Pilgrim Song. I lift my eyes to the hills; whence will my help come?",
        ),
        (
            "עֶזְרִי מֵעִם יְיָ, עֹשֵׂה שָׁמַיִם וָאָרֶץ.",
            "My help comes from the Lord, who made heaven and earth.",
        ),
        (
            "אַל־יִתֵּן לַמּוֹט רַגְלֶךָ, אַל יָנוּם {pb:469}שֹׁמְרֶךָ.",
            "He will not let your foot slip; he who guards you will not slumber.",
        ),
        (
            "הִנֵּה לֹא יָנוּם וְלֹא יִישָׁן, שׁוֹמֵר יִשְׂרָאֵל.",
            "{pb:470}Behold, the guardian of Israel neither slumbers nor sleeps.",
        ),
        (
            "יְיָ שֹׁמְרֶךָ, יְיָ צִלְּךָ, עַל יַד יְמִינֶךָ.",
            "The Lord is your guardian; the Lord is your shelter upon your right hand.",
        ),
        (
            "יוֹמָם הַשֶּׁמֶשׁ לֹא יַכֶּכָּה, וְיָרֵחַ בַּלָּיְלָה.",
            "The sun shall never hurt you in the day, nor the moon by night.",
        ),
        (
            "יְיָ יִשְׁמָרְךָ מִכָּל רָע, יִשְׁמֹר אֶת נַפְשֶׁךָ.",
            "The Lord will guard you from all evil; the Lord will guard your life.",
        ),
        (
            "יְיָ יִשְׁמָר־צֵאתְךָ וּבוֹאֶךָ, מֵעַתָּה וְעַד עוֹלָם.",
            "The Lord will guard you as you come and go, henceforth and forever.",
        ),
    ],
    122: [
        (
            "שִׁיר הַמַּעֲלוֹת לְדָוִד. שָׂמַחְתִּי בְּאֹמְרִים לִי, בֵּית יְיָ נֵלֵךְ.",
            "A Pilgrim Song by David. I was glad when they said to me: “Let us go to the house of the Lord.”",
        ),
        (
            "עֹמְדוֹת הָיוּ רַגְלֵינוּ בִּשְׁעָרַיִךְ, יְרוּשָׁלָיִם.",
            "Our feet are standing within your gates, O Jerusalem;",
        ),
        (
            "יְרוּשָׁלַיִם הַבְּנוּיָה כְּעִיר שֶׁחֻבְּרָה-לָּהּ יַחְדָּו.",
            "Jerusalem that is built like a city that is compact altogether;",
        ),
        (
            "שֶׁשָּׁם עָלוּ שְׁבָטִים, שִׁבְטֵי יָהּ, עֵדוּת לְיִשְׂרָאֵל, לְהֹדוֹת לְשֵׁם יְיָ.",
            "whither the tribes went on pilgrimage, the tribes of the Lord, as a testimony of Israel, to offer praise to the name of the Lord.",
        ),
        (
            "כִּי שָׁמָּה יָשְׁבוּ כִסְאוֹת לְמִשְׁפָּט, כִּסְאוֹת לְבֵית דָּוִד.",
            "There, indeed, were set the seats of justice, the thrones of the house of David.",
        ),
        (
            "שַׁאֲלוּ שְׁלוֹם יְרוּשָׁלָיִם; יִשְׁלָיוּ אֹהֲבָיִךְ.",
            "Pray for the welfare of Jerusalem; they will prosper who love you.",
        ),
        (
            "יְהִי שָׁלוֹם בְּחֵילֵךְ, שַׁלְוָה בְּאַרְמְנוֹתָיִךְ.",
            "May all go well within your walls, within your palaces.",
        ),
        (
            "לְמַעַן אַחַי וְרֵעָי, אֲדַבְּרָה נָּא שָׁלוֹם בָּךְ.",
            "For the sake of my brethren and friends I pray: “May all be well with you!”",
        ),
        (
            "לְמַעַן בֵּית יְיָ אֱלֹהֵינוּ, אֲבַקְשָׁה טוֹב לָךְ.",
            "For the sake of the house of the Lord our God I seek your good.",
        ),
    ],
    123: [
        (
            "שִׁיר הַמַּעֲלוֹת. אֵלֶיךָ נָשָׂאתִי אֶת עֵינַי, הַיֹּשְׁבִי בַּשָּׁמָיִם.",
            "A Pilgrim Song. To thee I lift my eyes, O thou who dwellest in heaven.",
        ),
        (
            "הִנֵּה כְעֵינֵי עֲבָדִים אֶל יַד אֲדוֹנֵיהֶם, כְּעֵינֵי שִׁפְחָה אֶל יַד גְּבִרְתָּהּ, כֵּן עֵינֵינוּ אֶל יְיָ אֱלֹהֵינוּ, עַד שֶׁיְּחָנֵּנוּ.",
            "Lo, as the eyes of servants look to the hand of their master, and as a maid’s eyes to the hand of her mistress, so our eyes look to the Lord our God, till he take pity on us.",
        ),
        (
            "חָנֵּנוּ יְיָ חָנֵּנוּ, כִּי רַב שָׂבַעְנוּ בוּז.",
            "Have pity on us, O Lord, have pity on us, for we are full sated with contempt.",
        ),
        (
            "רַבַּת שָׂבְעָה לָּהּ נַפְשֵׁנוּ הַלַּעַג הַשַּׁאֲנַנִּים, הַבּוּז לִגְאֵי־יוֹנִים.",
            "We are full sated with the sneering of those who live at ease, with the contempt of the arrogant.",
        ),
    ],
    124: [
        (
            "שִׁיר הַמַּעֲלוֹת לְדָוִד. לוּלֵי יְיָ שֶׁהָיָה לָנוּ, יֹאמַר נָא יִשְׂרָאֵל.",
            "A Pilgrim Song by David. “Had not the Lord been on our side,” let Israel say,",
        ),
        (
            "לוּלֵי יְיָ שֶׁהָיָה לָנוּ, בְּקוּם עָלֵינוּ אָדָם.",
            "“had not the Lord been on our side when men rose up against us,",
        ),
        (
            "אֲזַי חַיִּים בְּלָעוּנוּ, בַּחֲרוֹת אַפָּם בָּנוּ.",
            "they would have swallowed us alive when their anger blazed forth against us;",
        ),
        (
            "אֲזַי הַמַּיִם שְׁטָפוּנוּ, נַחְלָה עָבַר עַל נַפְשֵׁנוּ.",
            "the floods would have swept us away, the torrent would have surged over us,",
        ),
        (
            "אֲזַי עָבַר עַל נַפְשֵׁנוּ, הַמַּיִם הַזֵּידוֹנִים.",
            "the impetuous waters would have gone over us.”",
        ),
        (
            "בָּרוּךְ יְיָ, שֶׁלֹּא נְתָנָנוּ טֶרֶף לְשִׁנֵּיהֶם.",
            "Blessed be the Lord, who did not give us as a prey to their teeth.",
        ),
        (
            "נַפְשֵׁנוּ כְּצִפּוֹר נִמְלְטָה מִפַּח יוֹקְשִׁים; הַפַּח נִשְׁבָּר, וַאֲנַחְנוּ נִמְלָטְנוּ.",
            "We are like a bird escaped from a fowler’s snare; the snare is broken and we have escaped.",
        ),
        (
            "עֶזְרֵנוּ בְּשֵׁם יְיָ, עֹשֵׂה שָׁמַיִם וָאָרֶץ.",
            "Our help is in the name of the Lord, who made heaven and earth.",
        ),
    ],
    125: [
        (
            "שִׁיר הַמַּעֲלוֹת. הַבֹּטְחִים בַּיְיָ כְּהַר צִיּוֹן לֹא יִמּוֹט, לְעוֹלָם יֵשֵׁב.",
            "A Pilgrim Song. Those who trust in the Lord are like Mount Zion which cannot be shaken, but abides forever.",
        ),
        (
            "יְרוּשָׁלַיִם הָרִים סָבִיב לָהּ, וַיְיָ סָבִיב לְעַמּוֹ, מֵעַתָּה וְעַד עוֹלָם.",
            "The mountains are round about Jerusalem, and the Lord is round about his people, henceforth and forever.",
        ),
        (
            "כִּי לֹא יָנוּחַ שֵׁבֶט הָרֶשַׁע עַל גּוֹרַל הַצַּדִּיקִים, לְמַעַן לֹא יִשְׁלְחוּ הַצַּדִּיקִים בְּעַוְלָתָה יְדֵיהֶם.",
            "Verily, the wicked scepter shall not stay in the land of the righteous, or else the righteous themselves might take to evil.",
        ),
        (
            "הֵיטִיבָה, יְיָ, לַטּוֹבִים, וְלִישָׁרִים בְּלִבּוֹתָם.",
            "Do good, O Lord, to those who are good, to those who are upright in heart.",
        ),
        (
            "וְהַמַּטִּים עֲקַלְקַלּוֹתָם, יוֹלִיכֵם יְיָ אֶת פֹּעֲלֵי הָאָוֶן; שָׁלוֹם עַל יִשְׂרָאֵל.",
            "But as for those who turn to their crooked ways, may the Lord lead them [to destruction] together with the evildoers. Peace be on Israel!",
        ),
    ],
    126: [
        (
            "שִׁיר הַמַּעֲלוֹת. בְּשׁוּב יְיָ אֶת שִׁיבַת צִיּוֹן הָיִינוּ כְּחֹלְמִים.",
            "A Pilgrim Song. When the Lord brought the exiles back to Zion, we were like those who dream.",
        ),
        (
            "אָז יִמָּלֵא שְׂחוֹק פִּינוּ, וּלְשׁוֹנֵנוּ רִנָּה; אָז יֹאמְרוּ בַגּוֹיִם, הִגְדִּיל יְיָ לַעֲשׂוֹת עִם אֵלֶּה.",
            "Our mouth was filled with laughter, and our tongue with ringing song; then it was said among the nations: “The Lord has done great things for them.”",
        ),
        (
            "הִגְדִּיל יְיָ לַעֲשׂוֹת עִמָּנוּ, הָיִינוּ שְׂמֵחִים.",
            "The Lord had done great things for us, and we rejoiced.",
        ),
        (
            "שׁוּבָה יְיָ אֶת שְׁבִיתֵנוּ, כַּאֲפִיקִים בַּנֶּגֶב.",
            "Restore our fortunes O Lord, like streams in the Negev.",
        ),
        (
            "הַזֹּרְעִים בְּדִמְעָה, בְּרִנָּה יִקְצֹרוּ.",
            "Those who are sowing in tears shall reap in joy.",
        ),
        (
            "הָלוֹךְ יֵלֵךְ וּבָכֹה נֹשֵׂא מֶשֶׁךְ הַזָּרַע; בֹּא יָבֹא בְרִנָּה נֹשֵׂא אֲלֻמֹּתָיו.",
            "Sadly the farmer bears the bag of seed to the field; he shall come home with joy, bearing his sheaves.",
        ),
    ],
    127: [
        (
            "שִׁיר הַמַּעֲלוֹת לִשְׁלֹמֹה. אִם יְיָ לֹא יִבְנֶה בַיִת, שָׁוְא עָמְלוּ בוֹנָיו בּוֹ; אִם יְיָ לֹא יִשְׁמָר־עִיר, שָׁוְא שָׁקַד שׁוֹמֵר.",
            "A Pilgrim Song by Solomon. Unless the Lord builds a house, its builders toil on it in vain; unless the Lord guards a city, the watchman wakes in vain.",
        ),
        (
            "שָׁוְא לָכֶם, מַשְׁכִּימֵי קוּם, מְאַחֲרֵי שֶׁבֶת אֹכְלֵי לֶחֶם הָעֲצָבִים; כֵּן יִתֵּן לִידִידוֹ שֵׁנָא.",
            "It is vain for you to rise early and sit up late, gaining your bread with anxious toil! God’s gifts come to his loved ones during sleep.",
        ),
        (
            "הִנֵּה נַחֲלַת יְיָ בָּנִים, שָׂכָר פְּרִי הַבָּטֶן.",
            "Lo, children are a gift of the Lord; offspring is a reward from him.",
        ),
        (
            "כְּחִצִּים בְּיַד גִּבּוֹר, כֵּן בְּנֵי הַנְּעוּרִים.",
            "Like arrows in the hand of a warrior, so are the children of one’s youth.",
        ),
        (
            "אַשְׁרֵי הַגֶּבֶר אֲשֶׁר מִלֵּא אֶת אַשְׁפָּתוֹ מֵהֶם; לֹא יֵבֹשׁוּ כִּי יְדַבְּרוּ אֶת אוֹיְבִים בַּשָּׁעַר.",
            "Happy is the man whose quiver is filled with them! They will not be put to shame when they speak with their enemies in the gate.",
        ),
    ],
    128: [
        (
            "שִׁיר הַמַּעֲלוֹת. אַשְׁרֵי כָּל יְרֵא יְיָ, הַהֹלֵךְ בִּדְרָכָיו.",
            "A Pilgrim Song. Happy is everyone who reveres the Lord, who walks in his ways.",
        ),
        (
            "יְגִיעַ כַּפֶּיךָ כִּי תֹאכֵל, אַשְׁרֶיךָ וְטוֹב לָךְ.",
            "When you eat the toil of your hands, you shall be happy and at ease.",
        ),
        (
            "אֶשְׁתְּךָ כְּגֶפֶן פֹּרִיָּה בְּיַרְכְּתֵי {pb:473}בֵיתֶךָ, בָּנֶיךָ כִּשְׁתִילֵי זֵיתִים סָבִיב לְשֻׁלְחָנֶךָ.",
            "Your wife shall be like a fruitful vine {pb:474}in the interior of your house; your children like olive plants, around your table.",
        ),
        (
            "הִנֵּה כִי כֵן יְבֹרַךְ גָּבֶר, יְרֵא יְיָ.",
            "Behold, thus indeed shall the man be blessed who reveres the Lord.",
        ),
        (
            "יְבָרֶכְךָ יְיָ מִצִּיּוֹן, וּרְאֵה בְּטוּב יְרוּשָׁלַיִם, כֹּל יְמֵי חַיֶּיךָ.",
            "The Lord bless you from Zion; may you see the welfare of Jerusalem all the days of your life;",
        ),
        (
            "וּרְאֵה בָנִים לְבָנֶיךָ; שָׁלוֹם עַל יִשְׂרָאֵל.",
            "may you live to see your children’s children. Peace be upon Israel!",
        ),
    ],
    129: [
        (
            "שִׁיר הַמַּעֲלוֹת. רַבַּת צְרָרוּנִי מִנְּעוּרַי, יֹאמַר נָא יִשְׂרָאֵל.",
            "A Pilgrim Song. “Much have they afflicted me from my youth up,” let Israel say,",
        ),
        (
            "רַבַּת צְרָרוּנִי מִנְּעוּרָי, גַּם לֹא יָכְלוּ לִי.",
            "“much have they afflicted me from my youth up, but they have never overcome me.",
        ),
        (
            "עַל גַּבִּי חָרְשׁוּ חֹרְשִׁים, הֶאֱרִיכוּ לְמַעֲנִיתָם.",
            "The plowers plowed upon my back; they made their furrows long.",
        ),
        (
            "יְיָ צַדִּיק, קִצֵּץ עֲבוֹת רְשָׁעִים.",
            "The Lord is righteous; he has cut the cords of the wicked.”",
        ),
        (
            "יֵבֹשׁוּ וְיִסֹּגוּ אָחוֹר כֹּל שֹׂנְאֵי צִיּוֹן.",
            "May all who hate Zion be shamed and routed.",
        ),
        (
            "יִהְיוּ כַּחֲצִיר גַּגּוֹת, שֶׁקַּדְמַת שָׁלַף יָבֵשׁ.",
            "Let them be like the grass on the roofs, that fades ere ever it flourishes,",
        ),
        (
            "שֶׁלֹּא מִלֵּא כַפּוֹ קוֹצֵר, וְחִצְנוֹ מְעַמֵּר.",
            "with which the reaper does not fill his hands, nor the binder of sheaves his bosom.",
        ),
        (
            "וְלֹא אָמְרוּ הָעֹבְרִים בִּרְכַּת יְיָ אֲלֵיכֶם, בֵּרַכְנוּ אֶתְכֶם בְּשֵׁם יְיָ.",
            "Those passing by will not say: “The blessing of the Lord be upon you; we bless you in the name of the Lord!”",
        ),
    ],
    130: [
        (
            "שִׁיר הַמַּעֲלוֹת. מִמַּעֲמַקִּים קְרָאתִיךָ, יְיָ.",
            "A Pilgrim Song. Out of the depths I call to thee, O Lord.",
        ),
        (
            "אֲדֹנָי, שִׁמְעָה בְקוֹלִי, תִּהְיֶינָה אָזְנֶיךָ קַשֻּׁבוֹת לְקוֹל תַּחֲנוּנָי.",
            "O Lord, hear my voice; let thy ears be attentive to my supplicating voice.",
        ),
        (
            "אִם עֲוֹנוֹת תִּשְׁמָר־יָהּ, אֲדֹנָי, מִי יַעֲמֹד.",
            "If thou, O Lord, shouldst keep strict account of iniquities, O Lord, who could live on?",
        ),
        (
            "כִּי עִמְּךָ הַסְּלִיחָה, לְמַעַן תִּוָּרֵא.",
            "But with thee there is forgiveness, that thou mayest be revered.",
        ),
        (
            "קִוִּיתִי יְיָ, קִוְּתָה נַפְשִׁי, וְלִדְבָרוֹ הוֹחָלְתִּי.",
            "I look for the Lord, my whole being hopes; I wait for his word.",
        ),
        (
            "נַפְשִׁי לַאדֹנָי, מִשֹּׁמְרִים לַבֹּקֶר, שֹׁמְרִים לַבֹּקֶר.",
            "My soul waits for the Lord more eagerly than watchmen for the dawn, than watchmen for the dawn.",
        ),
        (
            "יַחֵל יִשְׂרָאֵל אֶל יְיָ; כִּי עִם יְיָ הַחֶסֶד, וְהַרְבֵּה עִמּוֹ פְדוּת.",
            "O Israel, put your hope in the Lord; for with the Lord there is kindness; with him there is great saving power.",
        ),
        (
            "וְהוּא יִפְדֶּה אֶת יִשְׂרָאֵל מִכֹּל עֲוֹנֹתָיו.",
            "It is he who will redeem Israel from all its iniquities.",
        ),
    ],
    131: [
        (
            "שִׁיר הַמַּעֲלוֹת לְדָוִד. יְיָ, לֹא גָבַהּ לִבִּי, וְלֹא רָמוּ עֵינַי, וְלֹא הִלַּכְתִּי בִּגְדֹלוֹת וּבְנִפְלָאוֹת מִמֶּנִּי.",
            "A Pilgrim Song by David. O Lord, my heart is not haughty, nor are my eyes lofty; neither do I concern myself with matters too great and too wonderful for me.",
        ),
        (
            "אִם לֹא שִׁוִּיתִי וְדוֹמַמְתִּי, נַפְשִׁי כְּגָמֻל עֲלֵי אִמּוֹ, כַּגָּמֻל עָלַי נַפְשִׁי.",
            "Surely I have soothed and stilled my soul, like a weaned child with its mother; my soul is with me like a weaned child.",
        ),
        (
            "יַחֵל יִשְׂרָאֵל אֶל יְיָ, מֵעַתָּה וְעַד עוֹלָם.",
            "O Israel, put your hope in the Lord, henceforth and forever.",
        ),
    ],
    132: [
        (
            "שִׁיר הַמַּעֲלוֹת. זְכוֹר יְיָ לְדָוִד אֵת כָּל עֻנּוֹתוֹ.",
            "A Pilgrim Song. O Lord, remember David and all his affliction;",
        ),
        (
            "אֲשֶׁר נִשְׁבַּע לַיְיָ, נָדַר לַאֲבִיר יַעֲקֹב.",
            "how he swore to the Lord, and vowed to the Mighty One of Jacob:",
        ),
        (
            "אִם אָבֹא בְּאֹהֶל בֵּיתִי, אִם אֶעֱלֶה עַל עֶרֶשׂ יְצוּעָי.",
            "“I will not enter my house, I will not lie on my bed,",
        ),
        (
            "אִם אֶתֵּן שְׁנַת לְעֵינָי, לְעַפְעַפַּי תְּנוּמָה.",
            "I will not give sleep to my eyes, nor slumber to my eyelids,",
        ),
        (
            "עַד אֶמְצָא מָקוֹם לַיְיָ, מִשְׁכָּנוֹת לַאֲבִיר יַעֲקֹב.",
            "until I find a place for the Lord, a residence for the Mighty One of Jacob.”",
        ),
        (
            "הִנֵּה שְׁמַעֲנוּהָ בְאֶפְרָתָה, מְצָאנוּהָ בִּשְׂדֵי יָעַר.",
            "We heard of the ark in Ephrath; we found it in the fields of Yaar.",
        ),
        (
            "נָבוֹאָה לְמִשְׁכְּנוֹתָיו, נִשְׁתַּחֲוֶה לַהֲדֹם רַגְלָיו.",
            "Let us enter his dwelling; let us worship at his footstool.",
        ),
        (
            "קוּמָה יְיָ לִמְנוּחָתֶךָ, אַתָּה וַאֲרוֹן עֻזֶּךָ.",
            "Arise, O Lord, to thy resting-place, thou and thy glorious ark.",
        ),
        (
            "כֹּהֲנֶיךָ יִלְבְּשׁוּ צֶדֶק, וַחֲסִידֶיךָ יְרַנֵּנוּ.",
            "May thy priests be clothed in righteousness, and let thy faithful followers sing for joy.",
        ),
        (
            "בַּעֲבוּר דָּוִד עַבְדֶּךָ, אַל תָּשֵׁב פְּנֵי מְשִׁיחֶךָ.",
            "For the sake of thy servant David, reject not thy own anointed.",
        ),
        (
            "נִשְׁבַּע יְיָ לְדָוִד, אֱמֶת לֹא יָשׁוּב מִמֶּנָּה; מִפְּרִי בִטְנְךָ אָשִׁית לְכִסֵּא לָךְ.",
            "The Lord swore an oath to David, from which he will not swerve: “I will set one of your offspring on your throne.",
        ),
        (
            "אִם יִשְׁמְרוּ בָנֶיךָ בְּרִיתִי, וְעֵדֹתִי זוֹ אֲלַמְּדֵם, גַּם בְּנֵיהֶם עֲדֵי עַד יֵשְׁבוּ לְכִסֵּא לָךְ.",
            "If your children will keep my covenant and the laws which I teach them, their children also shall sit on your throne forever.”",
        ),
        (
            "כִּי בָחַר יְיָ בְּצִיּוֹן, אִוָּהּ לְמוֹשָׁב לוֹ.",
            "For the Lord has chosen Zion; he has desired it for his habitation.",
        ),
        (
            "זֹאת מְנוּחָתִי עֲדֵי עַד; פֹּה אֵשֵׁב, כִּי אִוִּתִיהָ.",
            "“This is my resting-place forever; here will I dwell, for I have desired it.",
        ),
        (
            "צֵידָהּ בָּרֵךְ אֲבָרֵךְ, אֶבְיוֹנֶיהָ אַשְׂבִּיעַ לָחֶם.",
            "I will richly bless its food supply; its needy I will satisfy with bread.",
        ),
        (
            "וְכֹהֲנֶיהָ אַלְבִּישׁ יֶשַׁע, וַחֲסִידֶיהָ רַנֵּן יְרַנֵּנוּ.",
            "Its priests will I clothe with triumph, and its godly shall sing for joy.",
        ),
        (
            "שָׁם אַצְמִיחַ קֶרֶן לְדָוִד, עָרַכְתִּי נֵר לִמְשִׁיחִי.",
            "There will I make David’s dynasty flourish; there have I prepared a lamp for my anointed.",
        ),
        (
            "אוֹיְבָיו אַלְבִּישׁ בֹּשֶׁת, וְעָלָיו יָצִיץ נִזְרוֹ.",
            "His foes I will clothe with shame, but his own crown shall shine.”",
        ),
    ],
    133: [
        (
            "שִׁיר הַמַּעֲלוֹת לְדָוִד. הִנֵּה מַה טּוֹב וּמַה נָּעִים שֶׁבֶת אַחִים גַּם יָחַד.",
            "A Pilgrim Song by David. Behold, how good and pleasant it is for brethren to dwell in unity!",
        ),
        (
            "כַּשֶּׁמֶן הַטּוֹב עַל הָרֹאשׁ, יֹרֵד עַל הַזָּקָן, זְקַן אַהֲרֹן, שֶׁיֹּרֵד עַל פִּי מִדּוֹתָיו.",
            "It is like the precious oil upon the head, flowing down the beard, Aaron’s beard, that comes down upon the edge of his robes.",
        ),
        (
            "כְּטַל חֶרְמוֹן שֶׁיֹּרֵד עַל הַרְרֵי צִיּוֹן; כִּי שָׁם צִוָּה יְיָ אֶת הַבְּרָכָה, חַיִּים עַד הָעוֹלָם.",
            "It is like the dew of Mount Hermon, that comes down upon the hills of Zion; for there the Lord commanded the blessing, life for evermore.",
        ),
    ],
    134: [
        (
            "שִׁיר הַמַּעֲלוֹת. הִנֵּה בָּרְכוּ אֶת יְיָ, כָּל עַבְדֵי יְיָ, הָעֹמְדִים בְּבֵית יְיָ בַּלֵּילוֹת.",
            "A Pilgrim Song. Come bless the Lord, all you servants of the Lord, who nightly stand in the house of the Lord.",
        ),
        (
            "שְׂאוּ יְדֵכֶם קֹדֶשׁ וּבָרְכוּ אֶת יְיָ.",
            "Lift up your hands in holiness, and bless the Lord.",
        ),
        (
            "יְבָרֶכְךָ יְיָ מִצִּיּוֹן, עֹשֵׂה שָׁמַיִם וָאָרֶץ.",
            "May the Lord, who made heaven and earth, bless you from Zion.",
        ),
    ],
}

ATAH_ECHAD = (
    "אַתָּה אֶחָד וְשִׁמְךָ אֶחָד, וּמִי כְעַמְּךָ יִשְׂרָאֵל גּוֹי אֶחָד בָּאָרֶץ. תִּפְאֶרֶת גְּדֻלָּה, וַעֲטֶרֶת יְשׁוּעָה, יוֹם מְנוּחָה וּקְדֻשָּׁה לְעַמְּךָ נָתָתָּ. אַבְרָהָם יָגֵל, יִצְחָק יְרַנֵּן, יַעֲקֹב וּבָנָיו יָנוּחוּ בוֹ. מְנוּחַת אַהֲבָה וּנְדָבָה, מְנוּחַת אֱמֶת וֶאֱמוּנָה, מְנוּחַת שָׁלוֹם וְשַׁלְוָה וְהַשְׁקֵט וָבֶטַח, מְנוּחָה שְׁלֵמָה שָׁאַתָּה רוֹצֶה בָּהּ. יַכִּירוּ בָנֶיךָ וְיֵדְעוּ כִּי מֵאִתְּךָ הִיא מְנוּחָתָם, וְעַל מְנוּחָתָם יַקְדִּישׁוּ אֶת שְׁמֶךָ.",
    "Thou art One and thy name is One; and who is like thy people Israel unique on earth? Thou gavest thy people a crown of distinction, a crown of triumph—a day of rest and holiness. Abraham and Isaac rejoiced on the Sabbath; Jacob and his children found rest in it. It is a rest granted in gracious love, a true and genuine rest, a rest that yields peace and tranquility, serenity and confidence, a perfect rest with which thou art pleased. May thy children realize and know that their rest comes from thee, and by keeping the Sabbath they hallow thy name.",
)
VAANI = (
    "וַאֲנִי תְפִלָּתִי לְךָ יְיָ עֵת רָצוֹן; אֱלֹהִים, בְּרָב חַסְדֶּךָ, עֲנֵנִי בֶּאֱמֶת יִשְׁעֶךָ.",
    "I offer my prayer to thee, O Lord, at a time of grace. O God, in thy abundant kindness, answer me with thy saving truth.",
)
TZIDKATKHA = [
    (
        "psalms/119/142",
        "צִדְקָתְךָ צֶדֶק לְעוֹלָם, וְתוֹרָתְךָ אֱמֶת.",
        "Thy righteousness is an everlasting righteousness, and thy Torah is truth.",
    ),
    (
        "psalms/71/19",
        "וְצִדְקָתְךָ אֱלֹהִים עַד מָרוֹם, אֲשֶׁר עָשִׂיתָ גְדֹלוֹת; אֱלֹהִים, מִי כָמוֹךָ.",
        "Thy righteousness, O God, is most high; thou who hast done great things, O God, who is like thee?",
    ),
    (
        "psalms/36/7",
        "צִדְקָתְךָ כְּהַרְרֵי אֵל, מִשְׁפָּטֶךָ תְּהוֹם רַבָּה; אָדָם וּבְהֵמָה תוֹשִׁיעַ יְיָ.",
        "Thy righteousness is like the mighty mountains; thy judgments are like the vast sea; man and beast dost thou save, O Lord.",
    ),
]
PSALM_PAGES = {
    104: (465, 467),
    120: (467, 467),
    121: (467, 469),
    122: (469, 469),
    123: (469, 469),
    124: (469, 469),
    125: (471, 471),
    126: (471, 471),
    127: (471, 471),
    128: (471, 473),
    129: (473, 473),
    130: (473, 473),
    131: (473, 473),
    132: (475, 475),
    133: (475, 475),
    134: (475, 475),
}
