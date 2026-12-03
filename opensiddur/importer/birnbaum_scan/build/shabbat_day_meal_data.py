"""Scan readings, printed 423–436 (IA n447–n460). Bars mark poetic lines."""

BARUKH_YOM = [
    (
        "בָּרוּךְ אֲדֹנָי יוֹם יוֹם, יַעֲמָס־לָֽנוּ יֶֽשַׁע וּפִדְיוֹם, וּבִשְׁמוֹ נָגִיל כָּל הַיּוֹם, וּבִישׁוּעָתוֹ נָרִים רֹאשׁ עֶלְיוֹן, כִּי הוּא מָעוֹז לַדָּל וּמַחְסֶה לָאֶבְיוֹן.",
        "Blessed be the Lord day by day!|He brings us help and redemption;|In his name we rejoice all day;|By his aid we raise our head high;|He is the poor man’s strength and shield.",
    ),
    (
        "שִׁבְטֵי יָהּ לְיִשְׂרָאֵל עֵדוּת, בְּצָרָתָם לוֹ צָר בְּסִבְלוּת וּבְעַבְדוּת, כְּלִבְנַת הַסַּפִּיר הֶרְאָם עֹז יְדִידוּת, וְנִגְלָה לְהַעֲלוֹתָם מֵעֵֽמֶק בּוֹר וָדוּת, כִּי עִם יְיָ הַחֶֽסֶד וְהַרְבֵּה עִמּוֹ פְדוּת.",
        "“God’s tribes” proves Israel’s merit;|He feels their stress while in slavery;|By the sapphire he showed them strong love;|He came to lift them out of the depths;|The Lord is kind and great to save.",
    ),
    (
        "מַה יָּקָר חַסְדּוֹ בְּצִלּוֹ לְגוֹנְנֵֽמוֹ, בְּגָלוּת בָּבֶֽלָה שֻׁלַּח לְמַעֲנֵֽמוֹ, לְהוֹרִיד בָּרִיחִים נִמְנָה בֵינֵֽימוֹ, וַיִּתְּנֵם לְרַחֲמִים לִפְנֵי שׁוֹבֵֽימוֹ, כִּי לֹא יִטֹּשׁ יְיָ אֶת עַמּוֹ, בַּעֲבוּר הַגָּדוֹל שְׁמוֹ.",
        "How precious is his protecting love!|He went to Babylon for their sake;|He was with them in their exile;|He made their captors pity them;|The great Lord forsakes not his people.",
    ),
    (
        "עֵילָם שָׁת כִּסְאוֹ לְהַצִּיל יְדִידָיו, לְהַעֲבִיר מִשָּׁם מָעֻזְנֵי מוֹרְדָיו, מֵעֲבֹר בַּשֶּֽׁלַח פָּדָה אֶת עֲבָדָיו, קֶֽרֶן לְעַמּוֹ יָרִים תְּהִלָּה לְכָל חֲסִידָיו, כִּי אִם הוֹגָה וְרִחַם כְּרַחֲמָיו וּכְרֹב חֲסָדָיו.",
        "In Persia he saved his loved ones,|And destroyed his rebels’ strongholds;|He saved his servants from the sword,|Raising the honor of his people;|Though he wounds, he shows great mercy.",
    ),
    (
        "וּצְפִיר הָעִזִּים הִגְדִּיל עֲצוּמָיו, וְגַם חָזוּת אַרְבַּע עָלוּ לִמְרוֹמָיו, וּבְלִבָּם דִּמּוּ לְהַשְׁחִית אֶת רְחוּמָיו, עַל יְדֵי כֹהֲנָיו מִגֵּר מִתְקוֹמְמָיו, חַסְדֵי יְיָ כִּי לֹא תָֽמְנוּ כִּי לֹא כָלוּ רַחֲמָיו.",
        "The Hellenic power waxed strong;|Four horns pointed against his heights;|They meant to destroy his loved ones;|He cast his foes down by his priests,|For the Lord’s mercies never fail.",
    ),
    (
        "{pb:427}נִסְגַּֽרְתִּי לֶאֱדוֹם בְּיַד רֵעַי מְדָנַי, שֶׁבְּכָל יוֹם מְמַלְאִים כְּרֵסָם מֵעֲדָנַי, עֶזְרָתוֹ עִמִּי לִסְמֹךְ אֶת אֲדָנַי, וְלֹא נְטַשְׁתַּֽנִי כָּל יְמֵי עִדָּנַי, כִּי לֹא יִזְנַח לְעוֹלָם אֲדֹנָי.",
        "{pb:428}I was sold to Rome by my foes,|Who daily gorge themselves with my wealth;|God’s help supports my foundations;|Throughout my life he deserts me not,|For the Lord never abandons.",
    ),
    (
        "בְּבוֹאוֹ מֵאֱדוֹם חֲמוּץ בְּגָדִים, זֶֽבַח לוֹ בְבָצְרָה וְטֶֽבַח לוֹ בְבוֹגְדִים, וְיֵז נִצְחָם מַלְבּוּשָׁיו לְהַאְדִּים, בְּכֹחוֹ הַגָּדוֹל יִבְצֹר רֽוּחַ נְגִידִים, הָגָה בְרוּחוֹ הַקָּשָׁה בְּיוֹם קָדִים.",
        "Coming from Edom all crimsoned,|Having slain the traitors in Bozrah,|Whose lifeblood splashed and stained his robes—|He cut off the breath of princes,|Sweeping them away by his rough blast.",
    ),
    (
        "רְאוֹתוֹ כִּי כֵן אֲדוֹמִי הָעוֹצֵר, יַחְשָׁב־לוֹ בָּצְרָה תִּקְלוֹט כְּבֶֽצֶר, וּמַלְאָךְ כְּאָדָם בְּתוֹכָהּ יִנָּצֵר, וּמֵזִיד כַּשּׁוֹגֵג בְּמִקְלָט יֵעָצֵר, אֶהֱבוּ אֶת יְיָ כָּל חֲסִידָיו אֱמוּנִים נוֹצֵר.",
        "Edom’s guardian lord, on seeing this,|Will think that Bozrah is a refuge,|Like Bezer, for both angel and man,|And that it protects wilful crimes.|Love the Lord who guards the faithful!",
    ),
    (
        "יְצַוֶּה צוּר חַסְדּוֹ קְהִלּוֹתָיו לְקַבֵּץ, מֵאַרְבַּע רוּחוֹת עָדָיו לְהִקָּבֵץ, וּבְהַר מְרוֹם הָרִים אוֹתָֽנוּ לְהַרְבֵּץ, וְאִתָּֽנוּ יָשׁוּב נִדָּחִים קוֹבֵץ, יָשִׁיב לֹא נֶאֱמַר כִּי אִם וְשָׁב וְקִבֵּץ.",
        "May God grant his love to his people|And gather them from all ends to him,|To make them rest on the lofty Mount;|May he return among those gathered,|For it is written: “He will come back...”",
    ),
    (
        "בָּרוּךְ הוּא אֱלֹהֵֽינוּ אֲשֶׁר טוֹב גְּמָלָֽנוּ, כְּרַחֲמָיו וּכְרֹב חֲסָדָיו הִגְדִּיל לָֽנוּ, אֵֽלֶּה וְכָאֵֽלֶּה יוֹסֵף עִמָּֽנוּ, לְהַגְדִּיל שְׁמוֹ הַגָּדוֹל הַגִּבּוֹר וְהַנּוֹרָא שֶׁנִּקְרָא עָלֵֽינוּ.",
        "Praised be our God who deals well with us,|And graciously does great things for us;|May he manifold these things for us,|To magnify his great name which we bear.",
    ),
    (
        "בָּרוּךְ הוּא אֱלֹהֵֽינוּ שֶׁבְּרָאָֽנוּ לִכְבוֹדוֹ, לְהַלְלוֹ וּלְשַׁבְּחוֹ וּלְסַפֵּר הוֹדוֹ, מִכָּל אֹם גָּבַר עָלֵֽינוּ חַסְדּוֹ, לָכֵן בְּכָל לֵב וּבְכָל נֶֽפֶשׁ וּבְכָל מְאוֹד נַמְלִיכוֹ וּנְיַחֲדוֹ.",
        "Praised be our God who created us|For his glory, to recount his praise;|His love to us is greatest of all,|Let us acclaim him with all our might.",
    ),
    (
        "שֶׁהַשָּׁלוֹם שֶׁלּוֹ יָשִׂים עָלֵֽינוּ בְּרָכָה וְשָׁלוֹם; מִשְּׂמֹאל וּמִיָּמִין עַל יִשְׂרָאֵל שָׁלוֹם; הָרַחֲמָן הוּא יְבָרֵךְ אֶת עַמּוֹ בַּשָּׁלוֹם; וְיִזְכּוּ לִרְאוֹת בָּנִים וּבְנֵי בָנִים עוֹסְקִים בַּתּוֹרָה וּבְמִצְוֹת; עַל יִשְׂרָאֵל שָׁלוֹם; יוֹעֵץ אֵל גִּבּוֹר אֲבִי־עַד שַׂר־שָׁלוֹם.",
        "May the Author of peace grant us peace;|Peace be to Israel north and south!|May the Lord bless his people with peace;|May they live to see sons and grandsons|Occupied with Torah and good deeds.|O God, Author and Champion of peace!",
    ),
]
BARUKH_EL = [
    (
        "בָּרוּךְ אֵל עֶלְיוֹן אֲשֶׁר נָתַן מְנוּחָה, לְנַפְשֵֽׁנוּ פִדְיוֹן מִשֵּׁאת וַאֲנָחָה, וְהוּא יִדְרֹשׁ לְצִיּוֹן עִיר הַנִּדָּחָה, עַד אָֽנָה תוֹגְיוּן נֶֽפֶשׁ נֶאֱנָחָה.",
        "Blessed be God Most High who gives repose,|To our soul relief from dismay and woe;|He cares for Zion, the forlorn city:|“How long will you oppress a moaning soul?”",
    ),
    (
        "רוֹכֵב בָּעֲרָבוֹת מֶֽלֶךְ עוֹלָמִים, אֶת עַמּוֹ לִשְׁבֹּת אִזֵּן בַּנְּעִימִים, בְּמַאֲכָלוֹת עֲרֵבוֹת בְּמִינֵי מַטְעַמִּים, בְּמַלְבּוּשֵׁי כָבוֹד זֶֽבַח מִשְׁפָּחָה.",
        "God in heaven, King of the universe,|Bade his people keep Sabbath with delight—|Savory food and all kinds of dainties,|Distinguished clothes and a family feast.",
    ),
    (
        "וְאַשְׁרֵי כָּל חוֹכֶה לְתַשְׁלוּמֵי כֵֽפֶל, מֵאֵת כֹּל סוֹכֶה שׁוֹכֵן בָּעֲרָפֶל, נַחֲלָה לוֹ יִזְכֶּה בָּהָר וּבַשָּֽׁפֶל, נַחֲלָה וּמְנוּחָה כַּשֶּֽׁמֶשׁ לוֹ זָרְחָה.",
        "Happy is he who awaits double reward|From God who sees all and is invisible;|He will merit land on hill and in vale,|A sunlit heritage and a serene mind.",
    ),
    (
        "כָּל שׁוֹמֵר שַׁבָּת כַּדָּת מֵחַלְּלוֹ, הֵן הַכְשֵׁר חִבַּת קֹֽדֶשׁ גּוֹרָלוֹ, וְאִם יֵצֵא חוֹבַת הַיּוֹם אַשְׁרֵי לוֹ, לָאֵל אֲדוֹן מְחוֹלְלוֹ מִנְחָה הִיא שְׁלוּחָה.",
        "Whoever keeps the Sabbath unprofaned|Is qualified to love what is holy;|Happy he who fulfills the day’s precept,|As an offering to his Creator.",
    ),
    (
        "חֶמְדַּת הַיָּמִים קְרָאוֹ אֵלִי צוּר, וְאַשְׁרֵי לִתְמִימִים אִם יִהְיֶה נָצוּר, כֶּֽתֶר הִלּוּמִים עַל רֹאשָׁם יָצוּר, צוּר הָעוֹלָמִים רוּחוֹ בָּם נָֽחָה.",
        "My God has proclaimed it the choicest day;|Happy are the faithful who keep it holy;|God will place a fitting crown on their head,|His divine spirit resting in their midst.",
    ),
    (
        "{pb:431}זָכוֹר אֶת יוֹם הַשַּׁבָּת לְקַדְּשׁוֹ, קַרְנוֹ כִּי גָבְהָה נֵֽזֶר עַל רֹאשׁוֹ, עַל כֵּן יִתֵּן הָאָדָם לְנַפְשׁוֹ עֹֽנֶג וְגַם שִׂמְחָה, בָּהֶם לוֹ לְמָשְׁחָה.",
        "{pb:432}Remember to keep the Sabbath holy;|High its glory, a crown rests on its head;|Hence, let man give himself pleasure and joy,|And let him feel exalted like a prince.",
    ),
    (
        "קֹֽדֶשׁ הִיא לָכֶם שַׁבָּת הַמַּלְכָּה, אֶל תּוֹךְ בָּתֵּיכֶם לְהָנִֽיחַ בְּרָכָה, בְּכָל מוֹשְׁבוֹתֵיכֶם לֹא תַעֲשׂוּ מְלָאכָה, בְּנֵיכֶם וּבְנוֹתֵיכֶם עֶֽבֶד וְגַם שִׁפְחָה.",
        "Let Queen Sabbath be holy unto you,|That she may place a blessing in your house;|You shall do no work in all your dwellings,|Nor your sons and daughters, nor your servants.",
    ),
]
BARUKH_EL_REFRAIN = (
    "הַשּׁוֹמֵר שַׁבָּת הַבֵּן עִם הַבַּת, לָאֵל יֵרָצוּ כְּמִנְחָה עַל מַחֲבַת.",
    "{i}All sons and daughters who keep the Sabbath—|Most pleasing to God is their offering.{/i}",
)
BARUKH_EL_SHORT = (
    BARUKH_EL_REFRAIN[0],
    "{i}All sons and daughters who keep the Sabbath…{/i}",
)
YOM_ZEH = [
    (
        "שֵֽׁשֶׁת יָמִים תַּעֲשֶׂה מְלַאכְתֶּֽךָ, וְיוֹם הַשְּׁבִיעִי לֵאלֹהֶֽיךָ, שַׁבָּת לֹא תַעֲשֶׂה בוֹ מְלָאכָה, כִּי כֹל עָשָׂה שֵֽׁשֶׁת יָמִים.",
        "Six days you are to perform all your work,|But the seventh day is your God’s Sabbath;|On it you must not do any labor,|For in six days he accomplished all things.",
    ),
    (
        "רִאשׁוֹן הוּא לְמִקְרָאֵי קֹֽדֶשׁ, יוֹם שַׁבָּתוֹן שַׁבָּת קֹֽדֶשׁ, עַל כֵּן כָּל אִישׁ בְּיֵינוֹ יְקַדֵּשׁ, עַל שְׁתֵּי לֶֽחֶם יִבְצְעוּ תְמִימִים.",
        "It is foremost among the holy feasts,|The day of rest, the holy Sabbath day;|Hence, let each recite {i}Kiddush{/i} over wine,|Let the faithful say grace over the twin loaves.",
    ),
    (
        "אֱכֹל מַשְׁמַנִּים שְׁתֵה מַמְתַּקִּים, כִּי אֵל יִתֵּן לְכָל בּוֹ דְבֵקִים, בֶּֽגֶד לִלְבֹּשׁ לֶֽחֶם חֻקִּים, בָּשָׂר וְדָגִים וְכָל מַטְעַמִּים.",
        "Come, enjoy the dainties and drink the sweet,|For God provides for all who cling to him|Clothes to wear and portions of nourishment,|Meat and fish and all luxurious foods.",
    ),
    (
        "{pb:433}לֹא תֶחְסַר כֹּל בּוֹ וְאָכַלְתָּ וְשָׂבָֽעְתָּ וּבֵרַכְתָּ אֶת יְיָ אֱלֹהֶֽיךָ אֲשֶׁר אָהַֽבְתָּ, כִּי בֵרַכְךָ מִכָּל עַמִּים.",
        "{pb:434}You shall not be in want of anything;|When you have eaten and are satisfied,|You shall bless the Lord your God whom you love,|For he has blessed you above all people.",
    ),
    (
        "הַשָּׁמַֽיִם מְסַפְּרִים כְּבוֹדוֹ, וְגַם הָאָֽרֶץ מָלְאָה חַסְדּוֹ, רְאוּ כָל אֵֽלֶּה עָשְׂתָה יָדוֹ, כִּי הוּא הַצּוּר פָּעֳלוֹ תָמִים.",
        "The heavens declare his glory,|The earth is full of his kindness;|Lo, his hand has made all these things!|He is God, whose work is perfect!",
    ),
]
YOM_ZEH_REFRAIN = (
    "יוֹם זֶה מְכֻבָּד מִכָּל יָמִים, כִּי בוֹ שָׁבַת צוּר עוֹלָמִים.",
    "This day is the most precious of all days,|Because on it the Eternal ceased from work.",
)
YOM_ZEH_SHORT = (
    YOM_ZEH_REFRAIN[0],
    "{i}This day is the most precious of all days…{/i}",
)
KIDDUSH = [
    (
        "exodus/20/8",
        "זָכוֹר אֶת יוֹם הַשַּׁבָּת לְקַדְּשׁוֹ.",
        "Remember the Sabbath day, to keep it holy.",
    ),
    (
        "exodus/20/9",
        "שֵֽׁשֶׁת יָמִים תַּעֲבֹד וְעָשִֽׂיתָ כָּל מְלַאכְתֶּֽךָ.",
        "Six days you shall labor and do all your work;",
    ),
    (
        "exodus/20/10",
        "וְיוֹם הַשְּׁבִיעִי שַׁבָּת לַיְיָ אֱלֹהֶֽיךָ; לֹא תַעֲשֶׂה כָל מְלָאכָה, אַתָּה וּבִנְךָ וּבִתֶּֽךָ, עַבְדְּךָ וַאֲמָתְךָ וּבְהֶמְתֶּֽךָ, וְגֵרְךָ אֲשֶׁר בִּשְׁעָרֶֽיךָ.",
        "but on the seventh day, which is a day of rest in honor of the Lord your God, you shall not do any work, neither you, nor your son, nor your daughter, nor your male or female servant, nor your cattle, nor the stranger who is within your gates;",
    ),
    (
        "exodus/20/11",
        "כִּי שֵֽׁשֶׁת יָמִים עָשָׂה יְיָ אֶת הַשָּׁמַֽיִם וְאֶת הָאָֽרֶץ, אֶת הַיָּם, וְאֶת כָּל אֲשֶׁר בָּם, וַיָּֽנַח בַּיּוֹם הַשְּׁבִיעִי; עַל כֵּן בֵּרַךְ יְיָ אֶת יוֹם הַשַּׁבָּת וַיְקַדְּשֵֽׁהוּ.",
        "for in six days the Lord made the heavens, the earth, the sea, and all that they contain, and rested on the seventh day; therefore the Lord blessed the Sabbath day and hallowed it.",
    ),
]
# The second printing has these small differences from the Friday-night text.
YAH_VARIANTS_EN = {
    1: "Lord, eternal Master of worlds,|Thou art the Supreme King of kings.|Thy mighty acts and wondrous deeds|It is my pleasure to declare.",
    4: "O God of glory and greatness,|Save thy flock from the lion’s jaws;|Free thy people from captivity,|Thy people chosen from all nations.",
}
TZUR_VARIANT_HE = "רַחֵם בְּחַסְדֶּֽךָ, עַל עַמְּךָ צוּרֵֽנוּ, עַל צִיּוֹן מִשְׁכַּן כְּבוֹדֶֽךָ, זְבֻל בֵּית תִּפְאַרְתֵּֽנוּ, בֶּן דָּוִד עַבְדֶּֽךָ, בָּא וְיִגְאָלֵֽנוּ, רֽוּחַ אַפֵּֽינוּ, מְשִֽׁיחַ יְיָ."
