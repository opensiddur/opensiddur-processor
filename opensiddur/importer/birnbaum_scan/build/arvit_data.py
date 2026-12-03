"""Distinct weekday Arvit readings, read from printed pages 189–202."""

# Keys are correspondence locations, independent of printed paragraph boundaries.
PSALM134 = [
    (
        "psalms/134/1",
        "שִׁיר הַמַּעֲלוֹת, הִנֵּה בָרְכוּ אֶת יְיָ כָּל עַבְדֵי יְיָ, הָעֹמְדִים בְּבֵית יְיָ בַּלֵּילוֹת.",
        "A Pilgrim Song. Come, bless the Lord, all you servants of the Lord, who nightly stand in the house of the Lord.",
    ),
    (
        "psalms/134/2",
        "שְׂאוּ יְדֵכֶם קֹֽדֶשׁ, וּבָרְכוּ אֶת יְיָ.",
        "Lift your hands in holiness, and bless the Lord.",
    ),
    (
        "psalms/134/3",
        "יְבָרֶכְךָ יְיָ מִצִּיּוֹן, עֹשֵׂה שָׁמַֽיִם וָאָֽרֶץ.",
        "May the Lord, who made heaven and earth, bless you from Zion.",
    ),
]
OPENING_VERSES = [
    (
        "psalms/46/8",
        "יְיָ צְבָאוֹת עִמָּֽנוּ, מִשְׂגָּב לָֽנוּ אֱלֹהֵי יַעֲקֹב, סֶֽלָה.",
        "The Lord of hosts is with us; the God of Jacob is our fortress.",
    ),
    (
        "psalms/84/13",
        "יְיָ צְבָאוֹת, אַשְׁרֵי אָדָם בֹּטֵֽחַ בָּךְ.",
        "Lord of hosts, happy is the man who trusts in thee.",
    ),
    (
        "psalms/20/10",
        "יְיָ הוֹשִֽׁיעָה; הַמֶּֽלֶךְ יַעֲנֵֽנוּ בְיוֹם קָרְאֵֽנוּ.",
        "Save us, O Lord; may the King answer us when we call.",
    ),
]
VEHU = [
    (
        "psalms/78/38",
        "וְהוּא רַחוּם, יְכַפֵּר עָוֹן וְלֹא יַשְׁחִית; וְהִרְבָּה לְהָשִׁיב אַפּוֹ, וְלֹא יָעִיר כָּל חֲמָתוֹ.",
        "He, being merciful, forgives iniquity, and does not destroy; frequently he turns his anger away, and does not stir up all his wrath.",
    ),
    (
        "psalms/20/10",
        "יְיָ הוֹשִֽׁיעָה; הַמֶּֽלֶךְ יַעֲנֵֽנוּ בְיוֹם קָרְאֵֽנוּ.",
        "O Lord, save us; may the King answer us when we call.",
    ),
]
MAARIV = [
    (
        "opening",
        "בָּרוּךְ אַתָּה, יְיָ אֱלֹהֵֽינוּ, מֶֽלֶךְ הָעוֹלָם, אֲשֶׁר בִּדְבָרוֹ מַעֲרִיב עֲרָבִים. בְּחָכְמָה פּוֹתֵֽחַ שְׁעָרִים, וּבִתְבוּנָה מְשַׁנֶּה עִתִּים, וּמַחֲלִיף אֶת הַזְּמַנִּים, וּמְסַדֵּר אֶת הַכּוֹכָבִים בְּמִשְׁמְרוֹתֵיהֶם בָּרָקִֽיעַ כִּרְצוֹנוֹ. בּוֹרֵא יוֹם וָלָֽיְלָה, גּוֹלֵל אוֹר מִפְּנֵי חֹֽשֶׁךְ וְחֹֽשֶׁךְ מִפְּנֵי אוֹר, וּמַעֲבִיר יוֹם וּמֵבִיא לָֽיְלָה, וּמַבְדִּיל בֵּין יוֹם וּבֵין לָֽיְלָה. יְיָ צְבָאוֹת שְׁמוֹ.",
        "Blessed art thou, Lord our God, King of the universe, who at thy word bringest on the evenings. With wisdom thou openest the gates of heaven, and with understanding thou changest the times and causest the seasons to alternate. Thou arrangest the stars in their courses in the sky according to thy will. Thou createst day and night; thou rollest away light before darkness, and darkness before light; thou causest the day to pass and the night to come, and makest the distinction between day and night—Lord of hosts is thy name.",
    ),
    (
        "seal",
        "{reader}אֵל חַי וְקַיָּם, תָּמִיד יִמְלֹךְ עָלֵֽינוּ, לְעוֹלָם וָעֶד. בָּרוּךְ אַתָּה, יְיָ, הַמַּעֲרִיב עֲרָבִים.",
        "Eternal God, mayest thou reign over us forever and ever. Blessed art thou, O Lord, who bringest on the evenings.",
    ),
]
AHAVAT = [
    (
        "opening",
        "אַהֲבַת עוֹלָם בֵּית יִשְׂרָאֵל עַמְּךָ אָהָֽבְתָּ; תּוֹרָה וּמִצְוֹת, חֻקִּים וּמִשְׁפָּטִים, אוֹתָֽנוּ לִמַּֽדְתָּ; עַל כֵּן, יְיָ אֱלֹהֵֽינוּ, בְּשָׁכְבֵֽנוּ וּבְקוּמֵֽנוּ נָשִֽׂיחַ בְּחֻקֶּֽיךָ, וְנִשְׂמַח בְּדִבְרֵי תוֹרָתֶֽךָ וּבְמִצְוֹתֶֽיךָ לְעוֹלָם וָעֶד. כִּי הֵם חַיֵּֽינוּ וְאֹֽרֶךְ יָמֵֽינוּ, וּבָהֶם נֶהְגֶּה יוֹמָם וָלָֽיְלָה.",
        "Thou hast loved the house of Israel thy people with everlasting love; thou hast taught us Torah and precepts, laws and judgments. Therefore, Lord our God, when we lie down and when we rise up we will speak of thy laws, and rejoice in the words of thy Torah and in thy precepts for evermore. Indeed, they are our life and the length of our days; we will meditate on them day and night.",
    ),
    (
        "seal",
        "{reader}וְאַהֲבָתְךָ אַל תָּסִיר מִמֶּֽנּוּ לְעוֹלָמִים. בָּרוּךְ אַתָּה, יְיָ, אוֹהֵב עַמּוֹ יִשְׂרָאֵל.",
        "Mayest thou never take away thy love from us. Blessed art thou, O Lord, who lovest thy people Israel.",
    ),
]
EMET = [
    (
        "opening",
        "אֱמֶת וֶאֱמוּנָה כָּל זֹאת, וְקַיָּם עָלֵֽינוּ כִּי הוּא יְיָ אֱלֹהֵֽינוּ וְאֵין זוּלָתוֹ, וַאֲנַֽחְנוּ יִשְׂרָאֵל עַמּוֹ. הַפּוֹדֵֽנוּ מִיַּד מְלָכִים, מַלְכֵּֽנוּ הַגּוֹאֲלֵֽנוּ מִכַּף כָּל הֶעָרִיצִים; הָאֵל הַנִּפְרָע לָֽנוּ מִצָּרֵֽינוּ, וְהַמְשַׁלֵּם גְּמוּל לְכָל אֹיְבֵי נַפְשֵֽׁנוּ; הָעֹשֶׂה גְדֹלוֹת עַד אֵין חֵֽקֶר, וְנִפְלָאוֹת עַד אֵין מִסְפָּר; הַשָּׂם נַפְשֵֽׁנוּ בַּחַיִּים, וְלֹא נָתַן לַמּוֹט רַגְלֵֽנוּ; הַמַּדְרִיכֵֽנוּ עַל בָּמוֹת אֹיְבֵֽינוּ, וַיָּֽרֶם קַרְנֵֽנוּ עַל כָּל שֹׂנְאֵֽינוּ; הָעֹשֶׂה לָֽנוּ נִסִּים וּנְקָמָה בְּפַרְעֹה, אוֹתוֹת וּמוֹפְתִים בְּאַדְמַת בְּנֵי חָם; הַמַּכֶּה בְעֶבְרָתוֹ כָּל בְּכוֹרֵי מִצְרָֽיִם, וַיּוֹצֵא אֶת עַמּוֹ יִשְׂרָאֵל מִתּוֹכָם לְחֵרוּת עוֹלָם. הַמַּעֲבִיר בָּנָיו בֵּין גִּזְרֵי יַם סוּף; אֶת רוֹדְפֵיהֶם וְאֶת שׂוֹנְאֵיהֶם בִּתְהוֹמוֹת טִבַּע. וְרָאוּ בָנָיו גְּבוּרָתוֹ; שִׁבְּחוּ וְהוֹדוּ לִשְׁמוֹ, וּמַלְכוּתוֹ בְרָצוֹן קִבְּלוּ עֲלֵיהֶם.",
        "True and trustworthy is all this. We are certain that he is the Lord our God, and no one else, and that we Israel are his people. It is he, our King, who redeemed us from the power of despots, delivered us from the grasp of all the tyrants, avenged us upon our oppressors, and requited all our mortal enemies. He did great, incomprehensible acts and countless wonders; he kept us alive, and did not let us slip. He made us tread upon the high places of our enemies, and raised our strength over all our foes. He performed for us miracles and vengeance upon Pharaoh, signs and wonders in the land of the Hamites; he smote in his wrath all the first-born of Egypt, and brought his people Israel from their midst to enduring freedom. He made his children pass between the divided parts of the Red Sea, and engulfed their pursuers and their enemies in the depths. His children beheld his might; they gave praise and thanks to his name, and willingly accepted his sovereignty.",
    ),
    (
        "mosheh",
        "{p}מֹשֶׁה וּבְנֵי יִשְׂרָאֵל לְךָ עָנוּ שִׁירָה בְּשִׂמְחָה רַבָּה, וְאָמְרוּ כֻלָּם:",
        "{p}Moses and the children of Israel sang a song to thee with great rejoicing; all of them said:",
    ),
    (
        "mi_khamokhah",
        "{p}מִי כָמֹֽכָה בָּאֵלִם, יְיָ; מִי כָּמֹֽכָה נֶאְדָּר בַּקֹּֽדֶשׁ, נוֹרָא תְהִלֹּת, עֹֽשֵׂה פֶֽלֶא.",
        "{p}“Who is like thee, O Lord, among the mighty? Who is like thee, glorious in holiness, awe-inspiring in renown, doing wonders!”",
    ),
    (
        "malkhutekha",
        "{p}מַלְכוּתְךָ רָאוּ בָנֶֽיךָ, בּוֹקֵֽעַ יָם לִפְנֵי מֹשֶׁה; זֶה אֵלִי עָנוּ וְאָמְרוּ:",
        "{p}Thy children saw thy majesty as thou didst part the sea before Moses. “This is my God!” they shouted, and they said:",
    ),
    ("yimlokh", "{p}יְיָ יִמְלֹךְ לְעוֹלָם וָעֶד.", "{p}“The Lord shall reign forever and ever.”"),
    (
        "seal",
        "{p}וְנֶאֱמַר: כִּי פָדָה יְיָ אֶת יַעֲקֹב, וּגְאָלוֹ מִיַּד חָזָק מִמֶּֽנּוּ. בָּרוּךְ אַתָּה, יְיָ, גָּאַל יִשְׂרָאֵל.",
        "{p}And it is said: “Indeed, the Lord has delivered Jacob, and rescued him from a stronger power.” Blessed art thou, O Lord, who hast redeemed Israel.",
    ),
]
HASHKIVENU = [
    (
        "opening",
        "הַשְׁכִּיבֵֽנוּ יְיָ אֱלֹהֵֽינוּ, לְשָׁלוֹם; וְהַעֲמִידֵֽנוּ, מַלְכֵּֽנוּ, לְחַיִּים; וּפְרוֹשׂ עָלֵֽינוּ סֻכַּת שְׁלוֹמֶֽךָ, וְתַקְּנֵֽנוּ בְּעֵצָה טוֹבָה מִלְּפָנֶֽיךָ, וְהוֹשִׁיעֵֽנוּ לְמַֽעַן שְׁמֶֽךָ; וְהָגֵן בַּעֲדֵֽנוּ, וְהָסֵר מֵעָלֵֽינוּ אוֹיֵב, דֶּֽבֶר וְחֶֽרֶב וְרָעָב וְיָגוֹן; וְהָסֵר שָׂטָן מִלְּפָנֵֽינוּ וּמֵאַחֲרֵֽינוּ, וּבְצֵל כְּנָפֶֽיךָ תַּסְתִּירֵֽנוּ; כִּי אֵל שׁוֹמְרֵֽנוּ וּמַצִּילֵֽנוּ אָֽתָּה, כִּי אֵל מֶֽלֶךְ חַנּוּן וְרַחוּם אָֽתָּה.",
        "Grant, Lord our God, that we lie down in peace, and that we rise again, O our King, to life. Spread over us thy shelter of peace, and direct us with good counsel of thy own. Save us for thy name’s sake; shield us, and remove from us every enemy and pestilence, sword and famine and grief; remove the adversary from before us and from behind us; shelter us in the shadow of thy wings; for thou art our protecting and saving God; thou art indeed a gracious and merciful God and King.",
    ),
    (
        "seal",
        "{reader}וּשְׁמוֹר צֵאתֵֽנוּ וּבוֹאֵֽנוּ לְחַיִּים וּלְשָׁלוֹם, מֵעַתָּה וְעַד עוֹלָם. בָּרוּךְ אַתָּה, יְיָ, שׁוֹמֵר עַמּוֹ יִשְׂרָאֵל לָעַד.",
        "Guard thou our going out and our coming in, for life and peace, henceforth and forever. Blessed art thou, O Lord, who guardest thy people Israel forever.",
    ),
]
BARUKH_VERSES = [
    (
        "psalms/89/53",
        "בָּרוּךְ יְיָ לְעוֹלָם, אָמֵן וְאָמֵן.",
        "Blessed be the Lord forever—Amen, Amen.",
    ),
    (
        "psalms/135/21",
        "בָּרוּךְ יְיָ מִצִּיּוֹן, שֹׁכֵן יְרוּשָׁלָֽיִם; הַלְלוּיָהּ.",
        "Blessed from Zion be the Lord who dwells in Jerusalem. Praise the Lord!",
    ),
    (
        "psalms/72/18",
        "בָּרוּךְ יְיָ אֱלֹהִים, אֱלֹהֵי יִשְׂרָאֵל, עֹשֵׂה נִפְלָאוֹת לְבַדּוֹ.",
        "Blessed be the Lord God, the God of Israel, who alone does wonders.",
    ),
    (
        "psalms/72/19",
        "וּבָרוּךְ שֵׁם כְּבוֹדוֹ לְעוֹלָם, וְיִמָּלֵא כְבוֹדוֹ אֶת כָּל הָאָֽרֶץ; אָמֵן וְאָמֵן.",
        "Blessed be his glorious name forever, and may the whole earth be filled with his glory—Amen, Amen.",
    ),
    (
        "psalms/104/31",
        "יְהִי כְבוֹד יְיָ לְעוֹלָם; יִשְׂמַח יְיָ בְּמַעֲשָׂיו.",
        "May the glory of the Lord be forever; may the Lord rejoice in his works.",
    ),
    (
        "psalms/113/2",
        "יְהִי שֵׁם יְיָ מְבֹרָךְ, מֵעַתָּה וְעַד עוֹלָם.",
        "Blessed be the name of the Lord henceforth and forever.",
    ),
    (
        "samuel_1/12/22",
        "כִּי לֹא יִטֹּשׁ יְיָ אֶת עַמּוֹ בַּעֲבוּר שְׁמוֹ הַגָּדוֹל; כִּי הוֹאִיל יְיָ לַעֲשׂוֹת אֶתְכֶם לוֹ לְעָם.",
        "Surely, the Lord will not forsake his people by virtue of his great name, for the Lord has determined to make you into a people of his own.",
    ),
    (
        "kings_1/18/39",
        "וַיַּרְא כָּל הָעָם וַיִּפְּלוּ עַל פְּנֵיהֶם, וַיֹּאמְרוּ: יְיָ הוּא הָאֱלֹהִים, יְיָ הוּא הָאֱלֹהִים.",
        "When all the people saw it, they fell on their faces and exclaimed: “The Lord is God! The Lord is God!”",
    ),
    (
        "zechariah/14/9",
        "וְהָיָה יְיָ לְמֶֽלֶךְ עַל כָּל הָאָֽרֶץ; בַּיּוֹם הַהוּא יִהְיֶה יְיָ אֶחָד וּשְׁמוֹ אֶחָד.",
        "The Lord shall reign over all the earth; on that day the Lord shall be One, and his name One.",
    ),
    (
        "psalms/33/22",
        "יְהִי חַסְדְּךָ יְיָ עָלֵֽינוּ, כַּאֲשֶׁר יִחַֽלְנוּ לָךְ.",
        "May thy kindness, O Lord, rest on us, as our hope rests in thee.",
    ),
    (
        "psalms/106/47",
        "הוֹשִׁיעֵֽנוּ, יְיָ אֱלֹהֵֽינוּ, וְקַבְּצֵֽנוּ מִן הַגּוֹיִם, לְהֹדוֹת לְשֵׁם קָדְשֶֽׁךָ, לְהִשְׁתַּבֵּֽחַ בִּתְהִלָּתֶֽךָ.",
        "Lord our God, save us; gather us from the nations, that we may give thanks to thy holy name, and triumph in thy praise.",
    ),
    (
        "psalms/86/9",
        "כָּל גּוֹיִם אֲשֶׁר עָשִֽׂיתָ יָבֽוֹאוּ וְיִשְׁתַּחֲווּ לְפָנֶֽיךָ, אֲדֹנָי, וִיכַבְּדוּ לִשְׁמֶֽךָ.",
        "All the nations whom thou hast made shall come and bow down before thee, O Lord, and shall honor thy name;",
    ),
    (
        "psalms/86/10",
        "כִּי גָדוֹל אַתָּה וְעֹשֵׂה נִפְלָאוֹת, אַתָּה אֱלֹהִים לְבַדֶּֽךָ.",
        "for thou art great and doest wonders; thou alone art God.",
    ),
    (
        "psalms/79/13",
        "וַאֲנַֽחְנוּ, עַמְּךָ וְצֹאן מַרְעִיתֶֽךָ, נוֹדֶה לְּךָ לְעוֹלָם, לְדוֹר וָדוֹר נְסַפֵּר תְּהִלָּתֶֽךָ.",
        "We thy people, the flock of thy pasture, will ever praise thee; throughout all generations we will recount thy praise.",
    ),
]
BARUKH = [
    (
        "by_day",
        "בָּרוּךְ יְיָ בַּיּוֹם, בָּרוּךְ יְיָ בַּלָּֽיְלָה; בָּרוּךְ יְיָ בְּשָׁכְבֵֽנוּ, בָּרוּךְ יְיָ בְּקוּמֵֽנוּ; כִּי בְיָדְךָ נַפְשׁוֹת הַחַיִּים וְהַמֵּתִים.",
        "Blessed be the Lord by day; blessed be the Lord by night; blessed be the Lord when we lie down; blessed be the Lord when we rise up. In thy hand are the souls of the living and the dead, {i}as it is written:{/i}",
    ),
    (
        "job/12/10",
        "אֲשֶׁר בְּיָדוֹ נֶֽפֶשׁ כָּל חָי, וְרֽוּחַ כָּל בְּשַׂר אִישׁ.",
        "“In his hand is the soul of every living thing, and the spirit of every human being.”",
    ),
    (
        "psalms/31/6",
        "בְּיָדְךָ אַפְקִיד רוּחִי; פָּדִֽיתָה אוֹתִי, {pb:199}יְיָ אֵל אֱמֶת.",
        "Into thy hand I commit my {pb:200}spirit; O Lord, faithful God, thou savest me.",
    ),
    (
        "eloheinu",
        "אֱלֹהֵֽינוּ שֶׁבַּשָּׁמַֽיִם, יַחֵד שִׁמְךָ וְקַיֵּם מַלְכוּתְךָ תָּמִיד, וּמְלוֹךְ עָלֵֽינוּ לְעוֹלָם וָעֶד.",
        "Our God who art in heaven, reveal thy Oneness and establish thy kingdom forever; do thou reign over us forever and ever.",
    ),
    (
        "yiru",
        "{p}יִרְאוּ עֵינֵֽינוּ וְיִשְׂמַח לִבֵּֽנוּ וְתָגֵל נַפְשֵֽׁנוּ בִּישׁוּעָתְךָ בֶּאֱמֶת, בֶּאֱמֹר לְצִיּוֹן מָלַךְ אֱלֹהָֽיִךְ. יְיָ מֶֽלֶךְ, יְיָ מָלָךְ, יְיָ יִמְלֹךְ לְעוֹלָם וָעֶד.",
        "{p}May our eyes behold, our heart rejoice, and our soul exult in thy true salvation, when it will be said to Zion: “Your God is King.” The Lord is King, the Lord was King, the Lord will be King forever and ever.",
    ),
    (
        "seal",
        "{reader}כִּי הַמַּלְכוּת שֶׁלְּךָ הִיא, וּלְעוֹלְמֵי עַד תִּמְלֹךְ בְּכָבוֹד, כִּי אֵין לָֽנוּ מֶֽלֶךְ אֶלָּא אָֽתָּה. בָּרוּךְ אַתָּה, יְיָ, הַמֶּֽלֶךְ בִּכְבוֹדוֹ תָּמִיד יִמְלֹךְ עָלֵֽינוּ, לְעוֹלָם וָעֶד, וְעַל כָּל מַעֲשָׂיו.",
        "For the kingdom is thine, and to all eternity thou wilt reign in glory; we have no King except thee. Blessed art thou, O Lord, glorious King, who wilt reign over us and over thy entire creation forever and ever.",
    ),
]
CHONANTANU = {
    "he": "אַתָּה חוֹנַנְתָּֽנוּ לְמַדַּע תּוֹרָתֶֽךָ, וַתְּלַמְּדֵֽנוּ לַעֲשׂוֹת חֻקֵּי רְצוֹנֶֽךָ; וַתַּבְדֵּל, יְיָ אֱלֹהֵֽינוּ, בֵּין קֹֽדֶשׁ לְחֹל, בֵּין אוֹר לְחֹֽשֶׁךְ, בֵּין יִשְׂרָאֵל לָעַמִּים, בֵּין יוֹם הַשְּׁבִיעִי לְשֵֽׁשֶׁת יְמֵי הַמַּעֲשֶׂה. אָבִֽינוּ מַלְכֵּֽנוּ, הָחֵל עָלֵֽינוּ הַיָּמִים הַבָּאִים לִקְרָאתֵֽנוּ לְשָׁלוֹם, חֲשׂוּכִים מִכָּל חֵטְא, וּמְנֻקִּים מִכָּל עָוֹן וּמְדֻבָּקִים בְּיִרְאָתֶֽךָ.",
    "en": "Thou hast favored us with a knowledge of thy Torah, and taught us to perform the laws of thy will. Thou hast made a distinction, Lord our God, between the holy and the profane, between light and darkness, between Israel and the nations, between the seventh day and the six days of work. Our Father, our King, grant that the approaching days may begin for us in peace; may we be withheld from all sin, cleansed from all iniquity, and devoted to the veneration of thee.",
}
