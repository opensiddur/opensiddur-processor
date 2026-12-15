"""The text URNs of the passages the importer first addressed by their place in the book.

A `siddur:` URN names a place in the book's order and holds no words of its own
(`specs/SIDDUR_URN_SCHEME.md`). The section modules still address many passages by place,
``ROOT + "/text/" + key`` and the like; :data:`RENAME` gives each of those passages, by its old
address, the text URN it is known by, and :func:`rewrite` applies it to everything the build
writes, so the place and the passage keep apart.

The names follow the rite the passage belongs to (`prayer:birkat_hamazon/...`,
`prayer:tashlikh/...`). A verse quoted inside a larger prayer stays part of that prayer and is
named after its reference (`prayer:birkat_halevanah/psalms_148_1`). A passage that the book
prints again with different words keeps its own name under the place that prints it
(`prayer:amidah/musaf_shalosh_regalim/sim_shalom`); one printed again word for word is folded
into its home instead (:mod:`.second_printings`).
"""

import re

PRAYER = "urn:x-opensiddur:text:prayer:"
POEM = "urn:x-opensiddur:text:poem:"
SIDDUR = "urn:x-opensiddur:text:siddur:"

_PLACES = {
    "bayit/qeriat_shema_al_hamittah/psalm3/9": PRAYER
    + "qeriat_shema_al_hamittah/psalms_3_9",
    "bayit/text/bed_angels": PRAYER + "qeriat_shema_al_hamittah/angels",
    "bayit/text/bed_guardian": PRAYER + "qeriat_shema_al_hamittah/psalms_121_4",
    "bayit/text/bed_hashkivenu": PRAYER + "qeriat_shema_al_hamittah/hashkivenu",
    "bayit/text/bed_kohanim/24": PRAYER
    + "qeriat_shema_al_hamittah/kohanim/numbers_6_24",
    "bayit/text/bed_kohanim/25": PRAYER
    + "qeriat_shema_al_hamittah/kohanim/numbers_6_25",
    "bayit/text/bed_kohanim/26": PRAYER
    + "qeriat_shema_al_hamittah/kohanim/numbers_6_26",
    "bayit/text/bed_psalm128/1": PRAYER + "qeriat_shema_al_hamittah/psalms_128_1",
    "bayit/text/bed_psalm128/2": PRAYER + "qeriat_shema_al_hamittah/psalms_128_2",
    "bayit/text/bed_psalm128/3": PRAYER + "qeriat_shema_al_hamittah/psalms_128_3",
    "bayit/text/bed_psalm128/4": PRAYER + "qeriat_shema_al_hamittah/psalms_128_4",
    "bayit/text/bed_psalm128/5": PRAYER + "qeriat_shema_al_hamittah/psalms_128_5",
    "bayit/text/bed_psalm128/6": PRAYER + "qeriat_shema_al_hamittah/psalms_128_6",
    "bayit/text/bed_psalm91_repeat": PRAYER
    + "qeriat_shema_al_hamittah/psalms_91_16_repeat",
    "bayit/text/bed_salvation": PRAYER + "qeriat_shema_al_hamittah/salvation",
    "bayit/text/bed_solomon/7": PRAYER + "qeriat_shema_al_hamittah/song_of_songs_3_7",
    "bayit/text/bed_solomon/8": PRAYER + "qeriat_shema_al_hamittah/song_of_songs_3_8",
    "bayit/text/bed_vihi_noam": PRAYER + "qeriat_shema_al_hamittah/psalms_90_17",
    "bayit/text/bed_yiru": PRAYER + "qeriat_shema_al_hamittah/yiru",
    "bayit/text/child_barukh": PRAYER + "qeriat_shema_al_hamittah/yeladim/barukh",
    "bayit/text/child_guardian": PRAYER
    + "qeriat_shema_al_hamittah/yeladim/psalms_121_4",
    "bayit/text/child_hamappil": PRAYER + "qeriat_shema_al_hamittah/yeladim/hamappil",
    "bayit/text/child_yehi": PRAYER + "qeriat_shema_al_hamittah/yeladim/yehi",
    "bayit/text/grace_chanukah": PRAYER + "birkat_hamazon/chanukah",
    "bayit/text/grace_purim": PRAYER + "birkat_hamazon/purim",
    "bayit/text/grace_verses/jeremiah_17_7": PRAYER
    + "birkat_hamazon/yiru/jeremiah_17_7",
    "bayit/text/grace_verses/psalms_118_1": PRAYER + "birkat_hamazon/yiru/psalms_118_1",
    "bayit/text/grace_verses/psalms_145_16": PRAYER
    + "birkat_hamazon/yiru/psalms_145_16",
    "bayit/text/grace_verses/psalms_29_11": PRAYER + "birkat_hamazon/yiru/psalms_29_11",
    "bayit/text/grace_verses/psalms_34_10": PRAYER + "birkat_hamazon/yiru/psalms_34_10",
    "bayit/text/grace_verses/psalms_34_11": PRAYER + "birkat_hamazon/yiru/psalms_34_11",
    "bayit/text/grace_verses/psalms_37_25": PRAYER + "birkat_hamazon/yiru/psalms_37_25",
    "bayit/text/grace_yaaleh_end": PRAYER + "birkat_hamazon/yaaleh_veyavo/end",
    "bayit/text/grace_yaaleh_open": PRAYER + "birkat_hamazon/yaaleh_veyavo/open",
    "bayit/text/grace_yaaleh_pesach": PRAYER + "birkat_hamazon/yaaleh_veyavo/pesach",
    "bayit/text/grace_yaaleh_rc": PRAYER + "birkat_hamazon/yaaleh_veyavo/rc",
    "bayit/text/grace_yaaleh_rh": PRAYER + "birkat_hamazon/yaaleh_veyavo/rh",
    "bayit/text/grace_yaaleh_shavuot": PRAYER + "birkat_hamazon/yaaleh_veyavo/shavuot",
    "bayit/text/grace_yaaleh_shemini": PRAYER + "birkat_hamazon/yaaleh_veyavo/shemini",
    "bayit/text/grace_yaaleh_sukkot": PRAYER + "birkat_hamazon/yaaleh_veyavo/sukkot",
    "bayit/text/magdil": PRAYER + "birkat_hamazon/migdol",
    "bayit/text/psalm126/1": PRAYER + "birkat_hamazon/psalms_126_1",
    "bayit/text/psalm126/2": PRAYER + "birkat_hamazon/psalms_126_2",
    "bayit/text/psalm126/3": PRAYER + "birkat_hamazon/psalms_126_3",
    "bayit/text/psalm126/4": PRAYER + "birkat_hamazon/psalms_126_4",
    "bayit/text/psalm126/5": PRAYER + "birkat_hamazon/psalms_126_5",
    "bayit/text/psalm126/6": PRAYER + "birkat_hamazon/psalms_126_6",
    "bayit/text/wedding_response": PRAYER + "birkat_hamazon/wedding_response",
    "bayit/text/wedding_zimmun": PRAYER + "birkat_hamazon/wedding_zimmun",
    "berakhot/birkat_halevanah/barukh_yotzerekh": PRAYER
    + "birkat_halevanah/barukh_yotzerekh",
    "berakhot/birkat_halevanah/blessing": PRAYER + "birkat_halevanah/blessing",
    "berakhot/birkat_halevanah/david": PRAYER + "birkat_halevanah/david",
    "berakhot/birkat_halevanah/greetings": PRAYER + "birkat_halevanah/greetings",
    "berakhot/birkat_halevanah/keshem": PRAYER + "birkat_halevanah/keshem",
    "berakhot/birkat_halevanah/kol_dodi": PRAYER + "birkat_halevanah/kol_dodi",
    "berakhot/birkat_halevanah/mi_zot": PRAYER + "birkat_halevanah/mi_zot",
    "berakhot/birkat_halevanah/psalm121/1": PRAYER + "birkat_halevanah/psalms_121_1",
    "berakhot/birkat_halevanah/psalm121/2": PRAYER + "birkat_halevanah/psalms_121_2",
    "berakhot/birkat_halevanah/psalm121/3": PRAYER + "birkat_halevanah/psalms_121_3",
    "berakhot/birkat_halevanah/psalm121/4": PRAYER + "birkat_halevanah/psalms_121_4",
    "berakhot/birkat_halevanah/psalm121/5": PRAYER + "birkat_halevanah/psalms_121_5",
    "berakhot/birkat_halevanah/psalm121/6": PRAYER + "birkat_halevanah/psalms_121_6",
    "berakhot/birkat_halevanah/psalm121/7": PRAYER + "birkat_halevanah/psalms_121_7",
    "berakhot/birkat_halevanah/psalm121/8": PRAYER + "birkat_halevanah/psalms_121_8",
    "berakhot/birkat_halevanah/psalm148/1": PRAYER + "birkat_halevanah/psalms_148_1",
    "berakhot/birkat_halevanah/psalm148/2": PRAYER + "birkat_halevanah/psalms_148_2",
    "berakhot/birkat_halevanah/psalm148/3": PRAYER + "birkat_halevanah/psalms_148_3",
    "berakhot/birkat_halevanah/psalm148/4": PRAYER + "birkat_halevanah/psalms_148_4",
    "berakhot/birkat_halevanah/psalm148/5": PRAYER + "birkat_halevanah/psalms_148_5",
    "berakhot/birkat_halevanah/psalm148/6": PRAYER + "birkat_halevanah/psalms_148_6",
    "berakhot/birkat_halevanah/psalm150/1": PRAYER + "birkat_halevanah/psalms_150_1",
    "berakhot/birkat_halevanah/psalm150/2": PRAYER + "birkat_halevanah/psalms_150_2",
    "berakhot/birkat_halevanah/psalm150/3": PRAYER + "birkat_halevanah/psalms_150_3",
    "berakhot/birkat_halevanah/psalm150/4": PRAYER + "birkat_halevanah/psalms_150_4",
    "berakhot/birkat_halevanah/psalm150/5": PRAYER + "birkat_halevanah/psalms_150_5",
    "berakhot/birkat_halevanah/psalm150/6": PRAYER + "birkat_halevanah/psalms_150_6",
    "berakhot/birkat_halevanah/psalm67/1": PRAYER + "birkat_halevanah/psalms_67_1",
    "berakhot/birkat_halevanah/psalm67/2": PRAYER + "birkat_halevanah/psalms_67_2",
    "berakhot/birkat_halevanah/psalm67/3": PRAYER + "birkat_halevanah/psalms_67_3",
    "berakhot/birkat_halevanah/psalm67/4": PRAYER + "birkat_halevanah/psalms_67_4",
    "berakhot/birkat_halevanah/psalm67/5": PRAYER + "birkat_halevanah/psalms_67_5",
    "berakhot/birkat_halevanah/psalm67/6": PRAYER + "birkat_halevanah/psalms_67_6",
    "berakhot/birkat_halevanah/psalm67/7": PRAYER + "birkat_halevanah/psalms_67_7",
    "berakhot/birkat_halevanah/psalm67/8": PRAYER + "birkat_halevanah/psalms_67_8",
    "berakhot/birkat_halevanah/simman_tov": PRAYER + "birkat_halevanah/simman_tov",
    "berakhot/birkat_halevanah/tana": PRAYER + "birkat_halevanah/tana",
    "berakhot/birkat_halevanah/tippol": PRAYER + "birkat_halevanah/tippol",
    "berakhot/birkat_halevanah/yehi_ratzon": PRAYER + "birkat_halevanah/yehi_ratzon",
    "chol/minchah/avinu_malkenu/tehe": PRAYER + "avinu_malkenu/tehe_hashaah",
    "chol/minchah/ki_shem": PRAYER + "amidah/ki_shem",
    "chol/shacharit/conclusion/aleinu/al_ken": PRAYER + "aleinu/al_ken",
    "chol/shacharit/conclusion/aleinu/aleinu": PRAYER + "aleinu/aleinu",
    "chol/shacharit/conclusion/aleinu/vehayah": PRAYER + "aleinu/vehayah",
    "chol/shacharit/conclusion/aleinu/veneemar": PRAYER + "aleinu/veneemar",
    "chol/shacharit/conclusion/aleinu/yimlokh": PRAYER + "aleinu/yimlokh",
    "chol/shacharit/conclusion/uva_letziyyon/ashrei": PRAYER + "uva_letziyon/ashrei",
    "chol/shacharit/conclusion/uva_letziyyon/barukh_eloheinu": PRAYER
    + "uva_letziyon/barukh_eloheinu",
    "chol/shacharit/conclusion/uva_letziyyon/chafetz": PRAYER + "uva_letziyon/chafetz",
    "chol/shacharit/conclusion/uva_letziyyon/hoshiah": PRAYER + "uva_letziyon/hoshiah",
    "chol/shacharit/conclusion/uva_letziyyon/targum_barukh": PRAYER
    + "uva_letziyon/targum_barukh",
    "chol/shacharit/conclusion/uva_letziyyon/targum_qadosh": PRAYER
    + "uva_letziyon/targum_qadosh",
    "chol/shacharit/conclusion/uva_letziyyon/targum_yimlokh": PRAYER
    + "uva_letziyon/targum_yimlokh",
    "chol/shacharit/conclusion/uva_letziyyon/tzevaot": PRAYER + "uva_letziyon/tzevaot",
    "chol/shacharit/conclusion/uva_letziyyon/vehu": PRAYER + "uva_letziyon/vehu",
    "chol/shacharit/conclusion/uva_letziyyon/yimlokh": PRAYER + "uva_letziyon/yimlokh",
    "chol/shacharit/final_readings/lishuatekha_qivviti/permutation_2": PRAYER
    + "lishuatekha_qivviti_adonai/permutation_2",
    "chol/shacharit/final_readings/lishuatekha_qivviti/permutation_3": PRAYER
    + "lishuatekha_qivviti_adonai/permutation_3",
    "chol/shacharit/final_readings/lishuatekha_qivviti/targum": PRAYER
    + "lishuatekha_qivviti_adonai/targum",
    "chol/shacharit/pesuqei_dezimrah/barukh_adonai/psalms_135_21": PRAYER
    + "pesuqei_dezimrah/barukh_adonai/psalms_135_21",
    "chol/shacharit/pesuqei_dezimrah/hoshiah_et_ammekha/psalms_33_20": PRAYER
    + "pesuqei_dezimrah/hoshiah_et_ammekha/psalms_33_20",
    "chol/shacharit/pesuqei_dezimrah/hoshiah_et_ammekha/psalms_33_21": PRAYER
    + "pesuqei_dezimrah/hoshiah_et_ammekha/psalms_33_21",
    "chol/shacharit/pesuqei_dezimrah/hoshiah_et_ammekha/psalms_33_22": PRAYER
    + "pesuqei_dezimrah/hoshiah_et_ammekha/psalms_33_22",
    "chol/shacharit/pesuqei_dezimrah/romemu/psalms_99_5": PRAYER
    + "pesuqei_dezimrah/romemu/psalms_99_5",
    "chol/shacharit/pesuqei_dezimrah/romemu/psalms_99_9": PRAYER
    + "pesuqei_dezimrah/romemu/psalms_99_9",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/adonai_melekh": PRAYER
    + "yehi_khevod/adonai_melekh",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/psalms_135_13": PRAYER
    + "yehi_khevod/psalms_135_13",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/psalms_135_4": PRAYER
    + "yehi_khevod/psalms_135_4",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/psalms_33_10": PRAYER
    + "yehi_khevod/psalms_33_10",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/psalms_33_11": PRAYER
    + "yehi_khevod/psalms_33_11",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/psalms_33_9": PRAYER
    + "yehi_khevod/psalms_33_9",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/quoted_113_2": PRAYER
    + "yehi_khevod/quoted_113_2",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/quoted_113_3": PRAYER
    + "yehi_khevod/quoted_113_3",
    "chol/shacharit/pesuqei_dezimrah/yehi_khevod/quoted_113_4": PRAYER
    + "yehi_khevod/quoted_113_4",
    "chol/shacharit/psalms/20/10": PRAYER + "shir_shel_yom/20/10",
    "chol/shacharit/psalms/81/11": PRAYER + "shir_shel_yom/81/11",
    "chol/shacharit/psalms/94/1": PRAYER + "shir_shel_yom/94/1",
    "chol/shacharit/psalms/94/14": PRAYER + "shir_shel_yom/94/14",
    "chol/shacharit/psalms/94/2": PRAYER + "shir_shel_yom/94/2",
    "chol/shacharit/psalms/friday/intro": PRAYER + "shir_shel_yom/friday/intro",
    "chol/shacharit/psalms/monday/intro": PRAYER + "shir_shel_yom/monday/intro",
    "chol/shacharit/psalms/sunday/intro": PRAYER + "shir_shel_yom/sunday/intro",
    "chol/shacharit/psalms/sunday/psalm_24/1": PRAYER
    + "shir_shel_yom/sunday/psalms_24_1",
    "chol/shacharit/psalms/sunday/psalm_24/10": PRAYER
    + "shir_shel_yom/sunday/psalms_24_10",
    "chol/shacharit/psalms/sunday/psalm_24/2": PRAYER
    + "shir_shel_yom/sunday/psalms_24_2",
    "chol/shacharit/psalms/sunday/psalm_24/3": PRAYER
    + "shir_shel_yom/sunday/psalms_24_3",
    "chol/shacharit/psalms/sunday/psalm_24/4": PRAYER
    + "shir_shel_yom/sunday/psalms_24_4",
    "chol/shacharit/psalms/sunday/psalm_24/5": PRAYER
    + "shir_shel_yom/sunday/psalms_24_5",
    "chol/shacharit/psalms/sunday/psalm_24/6": PRAYER
    + "shir_shel_yom/sunday/psalms_24_6",
    "chol/shacharit/psalms/sunday/psalm_24/7": PRAYER
    + "shir_shel_yom/sunday/psalms_24_7",
    "chol/shacharit/psalms/sunday/psalm_24/8": PRAYER
    + "shir_shel_yom/sunday/psalms_24_8",
    "chol/shacharit/psalms/sunday/psalm_24/9": PRAYER
    + "shir_shel_yom/sunday/psalms_24_9",
    "chol/shacharit/psalms/thursday/intro": PRAYER + "shir_shel_yom/thursday/intro",
    "chol/shacharit/psalms/tuesday/intro": PRAYER + "shir_shel_yom/tuesday/intro",
    "chol/shacharit/psalms/wednesday/intro": PRAYER + "shir_shel_yom/wednesday/intro",
    "chol/shacharit/psalms/wednesday/psalm_95_opening/psalms_95_1": PRAYER
    + "shir_shel_yom/wednesday/psalm_95_opening/psalms_95_1",
    "chol/shacharit/psalms/wednesday/psalm_95_opening/psalms_95_2": PRAYER
    + "shir_shel_yom/wednesday/psalm_95_opening/psalms_95_2",
    "chol/shacharit/psalms/wednesday/psalm_95_opening/psalms_95_3": PRAYER
    + "shir_shel_yom/wednesday/psalm_95_opening/psalms_95_3",
    "chol/shacharit/tachanun/hatteh/adonai_shemaah": PRAYER
    + "tachanun/hatteh/adonai_shemaah",
    "chol/shacharit/tachanun/hatteh/avinu": PRAYER + "tachanun/hatteh/avinu",
    "chol/shacharit/tachanun/hatteh/chusah": PRAYER + "tachanun/hatteh/chusah",
    "chol/shacharit/tachanun/hatteh/hatteh": PRAYER + "tachanun/hatteh/hatteh",
    "chol/shacharit/tachanun/hatteh/hoshienu": PRAYER + "tachanun/hatteh/hoshienu",
    "chol/shacharit/tachanun/hatteh/veattah": PRAYER + "tachanun/hatteh/veattah",
    "chol/shacharit/tachanun/hatteh/yadanu": PRAYER + "tachanun/hatteh/yadanu",
    "chol/shacharit/tachanun/vaanachnu/al_tizkor": PRAYER
    + "tachanun/vaanachnu/al_tizkor",
    "chol/shacharit/tachanun/vaanachnu/berogez": PRAYER + "tachanun/vaanachnu/berogez",
    "chol/shacharit/tachanun/vaanachnu/chonnenu": PRAYER
    + "tachanun/vaanachnu/chonnenu",
    "chol/shacharit/tachanun/vaanachnu/ki_hu": PRAYER + "tachanun/vaanachnu/ki_hu",
    "chol/shacharit/tachanun/vaanachnu/ozrenu": PRAYER + "tachanun/vaanachnu/ozrenu",
    "chol/shacharit/tachanun/vaanachnu/vaanachnu": PRAYER
    + "tachanun/vaanachnu/vaanachnu",
    "chol/shacharit/tachanun/vaanachnu/yehi": PRAYER + "tachanun/vaanachnu/yehi",
    "chol/shacharit/tachanun/vaanachnu/zekhor": PRAYER + "tachanun/vaanachnu/zekhor",
    "chol/shacharit/tachanun/vehu/adonai": PRAYER + "tachanun/vehu/adonai",
    "chol/shacharit/tachanun/vehu/adonai_hoshiah": PRAYER
    + "tachanun/vehu/adonai_hoshiah",
    "chol/shacharit/tachanun/vehu/attah": PRAYER + "tachanun/vehu/attah",
    "chol/shacharit/tachanun/vehu/avinu": PRAYER + "tachanun/vehu/avinu",
    "chol/shacharit/tachanun/vehu/hoshienu": PRAYER + "tachanun/vehu/hoshienu",
    "chol/shacharit/tachanun/vehu/im_avoneinu": PRAYER + "tachanun/vehu/im_avoneinu",
    "chol/shacharit/tachanun/vehu/im_avonot": PRAYER + "tachanun/vehu/im_avonot",
    "chol/shacharit/tachanun/vehu/ki_immekha": PRAYER + "tachanun/vehu/ki_immekha",
    "chol/shacharit/tachanun/vehu/lo_khataenu": PRAYER + "tachanun/vehu/lo_khataenu",
    "chol/shacharit/tachanun/vehu/veattah": PRAYER + "tachanun/vehu/veattah",
    "chol/shacharit/tachanun/vehu/veattah_shema": PRAYER
    + "tachanun/vehu/veattah_shema",
    "chol/shacharit/tachanun/vehu/vehu_rachum": PRAYER + "tachanun/vehu/vehu_rachum",
    "chol/shacharit/tachanun/vehu/yaanenu": PRAYER + "tachanun/vehu/yaanenu",
    "chol/shacharit/tachanun/vehu/zekhor": PRAYER + "tachanun/vehu/zekhor",
    "chol/shacharit/torah/asher_bachar/text": PRAYER + "qeriat_hatorah/asher_bachar",
    "chol/shacharit/torah/barekhu/call": PRAYER + "qeriat_hatorah/barekhu",
    "chol/shacharit/torah/barekhu/response": PRAYER
    + "qeriat_hatorah/barukh_hamevorakh",
    "chol/shacharit/torah/gaddelu": PRAYER + "gaddelu_ladonai_itti",
    "chol/shacharit/torah/lekha_adonai/lekha": PRAYER + "lekha_adonai_hatzedaqah/lekha",
    "chol/shacharit/torah/lekha_adonai/romemu_hadom": PRAYER
    + "lekha_adonai_hatzedaqah/romemu_hadom",
    "chol/shacharit/torah/lekha_adonai/romemu_har": PRAYER
    + "lekha_adonai_hatzedaqah/romemu_har",
    "chol/shacharit/torah/uvenuchoh/derakheha": PRAYER
    + "uvenuchoh_yomar_shuvah/derakheha",
    "chol/shacharit/torah/uvenuchoh/etz": PRAYER + "uvenuchoh_yomar_shuvah/etz",
    "chol/shacharit/torah/vayehi_binsoa/barukh": PRAYER + "vayehi_binsoa/barukh",
    "chol/shacharit/torah/vayehi_binsoa/ki_mitziyyon": PRAYER
    + "vayehi_binsoa/ki_mitziyyon",
    "chol/shacharit/torah/vetiggaleh/barukh": PRAYER
    + "vetiggaleh_veteraeh_malkhuto/barukh",
    "chol/shacharit/torah/vetiggaleh/psalms_19_8": PRAYER
    + "vetiggaleh_veteraeh_malkhuto/psalms_19_8",
    "chol/shacharit/torah/vetiggaleh/psalms_19_9": PRAYER
    + "vetiggaleh_veteraeh_malkhuto/psalms_19_9",
    "chol/shacharit/torah/vetiggaleh/psalms_29_11": PRAYER
    + "vetiggaleh_veteraeh_malkhuto/psalms_29_11",
    "chol/shacharit/torah/vetiggaleh/vetiggaleh": PRAYER
    + "vetiggaleh_veteraeh_malkhuto/vetiggaleh",
    "chol/shacharit/torah/vezot_hatorah/al_pi": PRAYER + "vezot_hatorah/al_pi",
    "chol/shacharit/torah/yehalelu/congregation": PRAYER
    + "yehalelu_et_shem/congregation",
    "chol/shacharit/torah/yehalelu/reader": PRAYER + "yehalelu_et_shem/reader",
    "chol/shacharit/torah/yehalelu/vayyarem": PRAYER + "yehalelu_et_shem/vayyarem",
    "hosafot/yizkor/text/91_1": PRAYER + "yizkor/psalms_91_1",
    "hosafot/yizkor/text/91_10": PRAYER + "yizkor/psalms_91_10",
    "hosafot/yizkor/text/91_11": PRAYER + "yizkor/psalms_91_11",
    "hosafot/yizkor/text/91_12": PRAYER + "yizkor/psalms_91_12",
    "hosafot/yizkor/text/91_13": PRAYER + "yizkor/psalms_91_13",
    "hosafot/yizkor/text/91_14": PRAYER + "yizkor/psalms_91_14",
    "hosafot/yizkor/text/91_15": PRAYER + "yizkor/psalms_91_15",
    "hosafot/yizkor/text/91_16": PRAYER + "yizkor/psalms_91_16",
    "hosafot/yizkor/text/91_2": PRAYER + "yizkor/psalms_91_2",
    "hosafot/yizkor/text/91_3": PRAYER + "yizkor/psalms_91_3",
    "hosafot/yizkor/text/91_4": PRAYER + "yizkor/psalms_91_4",
    "hosafot/yizkor/text/91_5": PRAYER + "yizkor/psalms_91_5",
    "hosafot/yizkor/text/91_6": PRAYER + "yizkor/psalms_91_6",
    "hosafot/yizkor/text/91_7": PRAYER + "yizkor/psalms_91_7",
    "hosafot/yizkor/text/91_8": PRAYER + "yizkor/psalms_91_8",
    "hosafot/yizkor/text/91_9": PRAYER + "yizkor/psalms_91_9",
    "hosafot/yizkor/text/av_harachamim/doresh": PRAYER + "yizkor/av_harachamim/doresh",
    "hosafot/yizkor/text/av_harachamim/harninu": PRAYER
    + "yizkor/av_harachamim/harninu",
    "hosafot/yizkor/text/av_harachamim/lammah": PRAYER + "yizkor/av_harachamim/lammah",
    "hosafot/yizkor/text/av_harachamim/minachal": PRAYER
    + "yizkor/av_harachamim/minachal",
    "hosafot/yizkor/text/av_harachamim/opening": PRAYER
    + "yizkor/av_harachamim/opening",
    "hosafot/yizkor/text/av_harachamim/prophets": PRAYER
    + "yizkor/av_harachamim/prophets",
    "hosafot/yizkor/text/av_harachamim/veniqqeiti": PRAYER
    + "yizkor/av_harachamim/veniqqeiti",
    "hosafot/yizkor/text/av_harachamim/veomer": PRAYER + "yizkor/av_harachamim/veomer",
    "hosafot/yizkor/text/av_harachamim/veomer_again": PRAYER
    + "yizkor/av_harachamim/veomer_again",
    "hosafot/yizkor/text/av_harachamim/writings": PRAYER
    + "yizkor/av_harachamim/writings",
    "hosafot/yizkor/text/av_harachamim/yadin": PRAYER + "yizkor/av_harachamim/yadin",
    "hosafot/yizkor/text/opening_144_3": PRAYER + "yizkor/opening/psalms_144_3",
    "hosafot/yizkor/text/opening_144_4": PRAYER + "yizkor/opening/psalms_144_4",
    "hosafot/yizkor/text/opening_37_37": PRAYER + "yizkor/opening/psalms_37_37",
    "hosafot/yizkor/text/opening_49_16": PRAYER + "yizkor/opening/psalms_49_16",
    "hosafot/yizkor/text/opening_73_26": PRAYER + "yizkor/opening/psalms_73_26",
    "hosafot/yizkor/text/opening_90_12": PRAYER + "yizkor/opening/psalms_90_12",
    "hosafot/yizkor/text/opening_90_6": PRAYER + "yizkor/opening/psalms_90_6",
    "hosafot/yizkor/text/opening_ecclesiastes_12_7": PRAYER
    + "yizkor/opening/ecclesiastes_12_7",
    "lifecycle/text/burial_kaddish_praise": PRAYER + "kaddish/deitchadata/praise",
    "lifecycle/text/haderekh_kohanim/24": PRAYER
    + "tefillat_haderekh/kohanim/numbers_6_24",
    "lifecycle/text/haderekh_kohanim/25": PRAYER
    + "tefillat_haderekh/kohanim/numbers_6_25",
    "lifecycle/text/haderekh_kohanim/26": PRAYER
    + "tefillat_haderekh/kohanim/numbers_6_26",
    "lifecycle/text/haderekh_psalm91/1": PRAYER + "tefillat_haderekh/psalms_91_1",
    "lifecycle/text/haderekh_psalm91/10": PRAYER + "tefillat_haderekh/psalms_91_10",
    "lifecycle/text/haderekh_psalm91/11": PRAYER + "tefillat_haderekh/psalms_91_11",
    "lifecycle/text/haderekh_psalm91/12": PRAYER + "tefillat_haderekh/psalms_91_12",
    "lifecycle/text/haderekh_psalm91/13": PRAYER + "tefillat_haderekh/psalms_91_13",
    "lifecycle/text/haderekh_psalm91/14": PRAYER + "tefillat_haderekh/psalms_91_14",
    "lifecycle/text/haderekh_psalm91/15": PRAYER + "tefillat_haderekh/psalms_91_15",
    "lifecycle/text/haderekh_psalm91/16": PRAYER + "tefillat_haderekh/psalms_91_16",
    "lifecycle/text/haderekh_psalm91/2": PRAYER + "tefillat_haderekh/psalms_91_2",
    "lifecycle/text/haderekh_psalm91/3": PRAYER + "tefillat_haderekh/psalms_91_3",
    "lifecycle/text/haderekh_psalm91/4": PRAYER + "tefillat_haderekh/psalms_91_4",
    "lifecycle/text/haderekh_psalm91/5": PRAYER + "tefillat_haderekh/psalms_91_5",
    "lifecycle/text/haderekh_psalm91/6": PRAYER + "tefillat_haderekh/psalms_91_6",
    "lifecycle/text/haderekh_psalm91/7": PRAYER + "tefillat_haderekh/psalms_91_7",
    "lifecycle/text/haderekh_psalm91/8": PRAYER + "tefillat_haderekh/psalms_91_8",
    "lifecycle/text/haderekh_psalm91/9": PRAYER + "tefillat_haderekh/psalms_91_9",
    "lifecycle/text/milah_all": PRAYER + "berit_milah/all",
    "lifecycle/text/milah_elijah": PRAYER + "berit_milah/elijah",
    "lifecycle/text/milah_grace_invitation": PRAYER
    + "birkat_hamazon/zimmun/berit_milah/invitation",
    "lifecycle/text/milah_grace_response": PRAYER
    + "birkat_hamazon/zimmun/berit_milah/response",
    "lifecycle/text/milah_name": PRAYER + "berit_milah/name",
    "lifecycle/text/milah_ready": PRAYER + "berit_milah/ready",
    "lifecycle/text/milah_response": PRAYER + "berit_milah/response",
    "lifecycle/text/milah_verses": PRAYER + "berit_milah/verses",
    "lifecycle/text/milah_welcome": PRAYER + "berit_milah/welcome",
    "lifecycle/text/pidyon_answer": PRAYER + "pidyon_haben/answer",
    "lifecycle/text/pidyon_child_blessing": PRAYER + "pidyon_haben/child_blessing",
    "lifecycle/text/pidyon_closing": PRAYER + "pidyon_haben/closing",
    "lifecycle/text/pidyon_exchange": PRAYER + "pidyon_haben/exchange",
    "lifecycle/text/pidyon_present": PRAYER + "pidyon_haben/present",
    "lifecycle/text/pidyon_present/shekel_haqodesh": PRAYER
    + "pidyon_haben/present/shekel_haqodesh",
    "lifecycle/text/pidyon_question": PRAYER + "pidyon_haben/question",
    "lifecycle/text/sick_psalm6/10": PRAYER + "tefillah_lecholeh/psalms_6_10",
    "lifecycle/text/sick_psalm6/11": PRAYER + "tefillah_lecholeh/psalms_6_11",
    "lifecycle/text/sick_psalm6/2": PRAYER + "tefillah_lecholeh/psalms_6_2",
    "lifecycle/text/sick_psalm6/3": PRAYER + "tefillah_lecholeh/psalms_6_3",
    "lifecycle/text/sick_psalm6/4": PRAYER + "tefillah_lecholeh/psalms_6_4",
    "lifecycle/text/sick_psalm6/5": PRAYER + "tefillah_lecholeh/psalms_6_5",
    "lifecycle/text/sick_psalm6/6": PRAYER + "tefillah_lecholeh/psalms_6_6",
    "lifecycle/text/sick_psalm6/7": PRAYER + "tefillah_lecholeh/psalms_6_7",
    "lifecycle/text/sick_psalm6/8": PRAYER + "tefillah_lecholeh/psalms_6_8",
    "lifecycle/text/sick_psalm6/9": PRAYER + "tefillah_lecholeh/psalms_6_9",
    "lifecycle/text/tzidduq_job": PRAYER + "tzidduq_hadin/job_1_21",
    "lifecycle/text/tzidduq_psalm78": PRAYER + "tzidduq_hadin/psalms_78_38",
    "lifecycle/text/tzidduq_psalm92": PRAYER + "tzidduq_hadin/psalms_92_16",
    "rosh_chodesh/musaf/amidah/attah_qadosh": PRAYER
    + "amidah/musaf_rosh_chodesh/attah_qadosh",
    "rosh_chodesh/musaf/amidah/bimei": PRAYER + "amidah/musaf_rosh_chodesh/bimei",
    "rosh_chodesh/musaf/amidah/ledor": PRAYER + "amidah/musaf_rosh_chodesh/ledor",
    "rosh_chodesh/musaf/amidah/modim": PRAYER + "amidah/musaf_rosh_chodesh/modim",
    "rosh_chodesh/musaf/amidah/modim_derabbanan": PRAYER
    + "amidah/musaf_rosh_chodesh/modim_derabbanan",
    "rosh_chodesh/musaf/amidah/offerings": PRAYER
    + "amidah/musaf_rosh_chodesh/offerings",
    "rosh_chodesh/musaf/amidah/sim_shalom": PRAYER
    + "amidah/musaf_rosh_chodesh/sim_shalom",
    "rosh_hashanah/text/isaiah11_9": PRAYER + "tashlikh/isaiah_11_9",
    "rosh_hashanah/text/micah/micah/7/18": PRAYER + "tashlikh/micah_7_18",
    "rosh_hashanah/text/micah/micah/7/19": PRAYER + "tashlikh/micah_7_19",
    "rosh_hashanah/text/micah/micah/7/20": PRAYER + "tashlikh/micah_7_20",
    "rosh_hashanah/text/min_hametzar/psalms/118/5": PRAYER + "tashlikh/psalms_118_5",
    "rosh_hashanah/text/min_hametzar/psalms/118/6": PRAYER + "tashlikh/psalms_118_6",
    "rosh_hashanah/text/min_hametzar/psalms/118/7": PRAYER + "tashlikh/psalms_118_7",
    "rosh_hashanah/text/min_hametzar/psalms/118/8": PRAYER + "tashlikh/psalms_118_8",
    "rosh_hashanah/text/min_hametzar/psalms/118/9": PRAYER + "tashlikh/psalms_118_9",
    "rosh_hashanah/text/modim_derabbanan": PRAYER
    + "amidah/rosh_hashanah/modim_derabbanan",
    "rosh_hashanah/text/psalm130/psalms/130/1": PRAYER + "tashlikh/psalms_130_1",
    "rosh_hashanah/text/psalm130/psalms/130/2": PRAYER + "tashlikh/psalms_130_2",
    "rosh_hashanah/text/psalm130/psalms/130/3": PRAYER + "tashlikh/psalms_130_3",
    "rosh_hashanah/text/psalm130/psalms/130/4": PRAYER + "tashlikh/psalms_130_4",
    "rosh_hashanah/text/psalm130/psalms/130/5": PRAYER + "tashlikh/psalms_130_5",
    "rosh_hashanah/text/psalm130/psalms/130/6": PRAYER + "tashlikh/psalms_130_6",
    "rosh_hashanah/text/psalm130/psalms/130/7": PRAYER + "tashlikh/psalms_130_7",
    "rosh_hashanah/text/psalm130/psalms/130/8": PRAYER + "tashlikh/psalms_130_8",
    "rosh_hashanah/text/psalm33/psalms/33/1": PRAYER + "tashlikh/psalms_33_1",
    "rosh_hashanah/text/psalm33/psalms/33/10": PRAYER + "tashlikh/psalms_33_10",
    "rosh_hashanah/text/psalm33/psalms/33/11": PRAYER + "tashlikh/psalms_33_11",
    "rosh_hashanah/text/psalm33/psalms/33/12": PRAYER + "tashlikh/psalms_33_12",
    "rosh_hashanah/text/psalm33/psalms/33/13": PRAYER + "tashlikh/psalms_33_13",
    "rosh_hashanah/text/psalm33/psalms/33/14": PRAYER + "tashlikh/psalms_33_14",
    "rosh_hashanah/text/psalm33/psalms/33/15": PRAYER + "tashlikh/psalms_33_15",
    "rosh_hashanah/text/psalm33/psalms/33/16": PRAYER + "tashlikh/psalms_33_16",
    "rosh_hashanah/text/psalm33/psalms/33/17": PRAYER + "tashlikh/psalms_33_17",
    "rosh_hashanah/text/psalm33/psalms/33/18": PRAYER + "tashlikh/psalms_33_18",
    "rosh_hashanah/text/psalm33/psalms/33/19": PRAYER + "tashlikh/psalms_33_19",
    "rosh_hashanah/text/psalm33/psalms/33/2": PRAYER + "tashlikh/psalms_33_2",
    "rosh_hashanah/text/psalm33/psalms/33/20": PRAYER + "tashlikh/psalms_33_20",
    "rosh_hashanah/text/psalm33/psalms/33/21": PRAYER + "tashlikh/psalms_33_21",
    "rosh_hashanah/text/psalm33/psalms/33/22": PRAYER + "tashlikh/psalms_33_22",
    "rosh_hashanah/text/psalm33/psalms/33/3": PRAYER + "tashlikh/psalms_33_3",
    "rosh_hashanah/text/psalm33/psalms/33/4": PRAYER + "tashlikh/psalms_33_4",
    "rosh_hashanah/text/psalm33/psalms/33/5": PRAYER + "tashlikh/psalms_33_5",
    "rosh_hashanah/text/psalm33/psalms/33/6": PRAYER + "tashlikh/psalms_33_6",
    "rosh_hashanah/text/psalm33/psalms/33/7": PRAYER + "tashlikh/psalms_33_7",
    "rosh_hashanah/text/psalm33/psalms/33/8": PRAYER + "tashlikh/psalms_33_8",
    "rosh_hashanah/text/psalm33/psalms/33/9": PRAYER + "tashlikh/psalms_33_9",
    "rosh_hashanah/text/fire": PRAYER + "kiddush_rosh_hashanah/borei_meorei_haesh",
    "shabbat/musaf/amidah/qedushah/uvedivrei": PRAYER
    + "amidah/shabbat_musaf/uvedivrei",
    "shabbat/shacharit/amidah/qedushah/neqaddesh": PRAYER
    + "amidah/shabbat_shacharit/neqaddesh",
    "rosh_hashanah/text/savri": PRAYER + "kiddush_rosh_hashanah/savri",
    "rosh_hashanah/text/vattitten_lanu": PRAYER + "amidah/rosh_hashanah/vattitten_lanu",
    "rosh_hashanah/text/vayekhulu/genesis/1/31": PRAYER
    + "kiddush_rosh_hashanah/genesis_1_31",
    "rosh_hashanah/text/vayekhulu/genesis/2/1": PRAYER
    + "kiddush_rosh_hashanah/genesis_2_1",
    "rosh_hashanah/text/vayekhulu/genesis/2/2": PRAYER
    + "kiddush_rosh_hashanah/genesis_2_2",
    "rosh_hashanah/text/vayekhulu/genesis/2/3": PRAYER
    + "kiddush_rosh_hashanah/genesis_2_3",
    "rosh_hashanah/text/yaaleh_veyavo": PRAYER + "amidah/rosh_hashanah/yaaleh_veyavo",
    "shabbat/arvit/amidah/hatov_shimkha": PRAYER + "amidah/shabbat_arvit/hatov_shimkha",
    "shabbat/arvit/blessings_after_shema/emet_seal": PRAYER
    + "emet_veemunah/shabbat_seal",
    "shabbat/qabbalat_shabbat/study_kaddish/yehe_shelama": PRAYER
    + "qabbalat_shabbat/kaddish_derabbanan/yehe_shelama",
    "shabbat/arvit/kiddush/savri": PRAYER + "kiddush/savri_arvit",
    "shabbat/arvit/verses/tiqu/psalms_81_4": PRAYER + "tiqu_vachodesh/psalms_81_4",
    "shabbat/arvit/verses/tiqu/psalms_81_5": PRAYER + "tiqu_vachodesh/psalms_81_5",
    "shabbat/conclusion/havdalah/intro/esther/8/16": PRAYER
    + "havdalah/hinneh_el/esther_8_16",
    "shabbat/conclusion/havdalah/intro/isaiah/12/2": PRAYER
    + "havdalah/hinneh_el/isaiah_12_2",
    "shabbat/conclusion/havdalah/intro/isaiah/12/3": PRAYER
    + "havdalah/hinneh_el/isaiah_12_3",
    "shabbat/conclusion/havdalah/intro/ken_tihyeh": PRAYER
    + "havdalah/hinneh_el/ken_tihyeh",
    "shabbat/conclusion/havdalah/intro/psalms/116/13": PRAYER
    + "havdalah/hinneh_el/psalms_116_13",
    "shabbat/conclusion/havdalah/intro/psalms/20/10": PRAYER
    + "havdalah/hinneh_el/psalms_20_10",
    "shabbat/conclusion/havdalah/intro/psalms/3/9": PRAYER
    + "havdalah/hinneh_el/psalms_3_9",
    "shabbat/conclusion/havdalah/intro/psalms/46/8": PRAYER
    + "havdalah/hinneh_el/psalms_46_8",
    "shabbat/conclusion/havdalah/intro/psalms/84/13": PRAYER
    + "havdalah/hinneh_el/psalms_84_13",
    "shabbat/conclusion/havdalah/savri": PRAYER + "havdalah/savri",
    "shabbat/conclusion/havdalah/wine": PRAYER + "havdalah/borei_peri_hagafen",
    "shabbat/conclusion/kaddish/titqabbal": PRAYER
    + "motzaei_shabbat/kaddish/titqabbal",
    "shabbat/conclusion/kaddish/yitbarakh": PRAYER
    + "motzaei_shabbat/kaddish/yitbarakh",
    "shabbat/conclusion/psalm128/1": PRAYER + "motzaei_shabbat/psalms_128_1",
    "shabbat/conclusion/psalm128/2": PRAYER + "motzaei_shabbat/psalms_128_2",
    "shabbat/conclusion/psalm128/3": PRAYER + "motzaei_shabbat/psalms_128_3",
    "shabbat/conclusion/psalm128/4": PRAYER + "motzaei_shabbat/psalms_128_4",
    "shabbat/conclusion/psalm128/5": PRAYER + "motzaei_shabbat/psalms_128_5",
    "shabbat/conclusion/psalm128/6": PRAYER + "motzaei_shabbat/psalms_128_6",
    "shabbat/conclusion/psalm144/15": PRAYER + "motzaei_shabbat/psalms_144_15",
    "shabbat/conclusion/psalm91/1": PRAYER + "vihi_noam/psalms_91_1",
    "shabbat/conclusion/psalm91/10": PRAYER + "vihi_noam/psalms_91_10",
    "shabbat/conclusion/psalm91/11": PRAYER + "vihi_noam/psalms_91_11",
    "shabbat/conclusion/psalm91/12": PRAYER + "vihi_noam/psalms_91_12",
    "shabbat/conclusion/psalm91/13": PRAYER + "vihi_noam/psalms_91_13",
    "shabbat/conclusion/psalm91/14": PRAYER + "vihi_noam/psalms_91_14",
    "shabbat/conclusion/psalm91/15": PRAYER + "vihi_noam/psalms_91_15",
    "shabbat/conclusion/psalm91/16": PRAYER + "vihi_noam/psalms_91_16",
    "shabbat/conclusion/psalm91/2": PRAYER + "vihi_noam/psalms_91_2",
    "shabbat/conclusion/psalm91/3": PRAYER + "vihi_noam/psalms_91_3",
    "shabbat/conclusion/psalm91/4": PRAYER + "vihi_noam/psalms_91_4",
    "shabbat/conclusion/psalm91/5": PRAYER + "vihi_noam/psalms_91_5",
    "shabbat/conclusion/psalm91/6": PRAYER + "vihi_noam/psalms_91_6",
    "shabbat/conclusion/psalm91/7": PRAYER + "vihi_noam/psalms_91_7",
    "shabbat/conclusion/psalm91/8": PRAYER + "vihi_noam/psalms_91_8",
    "shabbat/conclusion/psalm91/9": PRAYER + "vihi_noam/psalms_91_9",
    "shabbat/conclusion/veattah_qadosh/ashrei": PRAYER + "veattah_qadosh/ashrei",
    "shabbat/conclusion/veattah_qadosh/avraham": PRAYER + "veattah_qadosh/avraham",
    "shabbat/conclusion/veattah_qadosh/barukh": PRAYER + "veattah_qadosh/barukh",
    "shabbat/conclusion/veattah_qadosh/barukh_eloheinu": PRAYER
    + "veattah_qadosh/barukh_eloheinu",
    "shabbat/conclusion/veattah_qadosh/barukh_hagever": PRAYER
    + "veattah_qadosh/barukh_hagever",
    "shabbat/conclusion/veattah_qadosh/bitchu": PRAYER + "veattah_qadosh/bitchu",
    "shabbat/conclusion/veattah_qadosh/chafetz": PRAYER + "veattah_qadosh/chafetz",
    "shabbat/conclusion/veattah_qadosh/hoshiah": PRAYER + "veattah_qadosh/hoshiah",
    "shabbat/conclusion/veattah_qadosh/ki_attah": PRAYER + "veattah_qadosh/ki_attah",
    "shabbat/conclusion/veattah_qadosh/lemaan": PRAYER + "veattah_qadosh/lemaan",
    "shabbat/conclusion/veattah_qadosh/targum_barukh": PRAYER
    + "veattah_qadosh/targum_barukh",
    "shabbat/conclusion/veattah_qadosh/targum_qadosh": PRAYER
    + "veattah_qadosh/targum_qadosh",
    "shabbat/conclusion/veattah_qadosh/targum_yimlokh": PRAYER
    + "veattah_qadosh/targum_yimlokh",
    "shabbat/conclusion/veattah_qadosh/titten": PRAYER + "veattah_qadosh/titten",
    "shabbat/conclusion/veattah_qadosh/tzevaot": PRAYER + "veattah_qadosh/tzevaot",
    "shabbat/conclusion/veattah_qadosh/tzidqatekha": PRAYER
    + "veattah_qadosh/tzidqatekha",
    "shabbat/conclusion/veattah_qadosh/vatissa": PRAYER + "veattah_qadosh/vatissa",
    "shabbat/conclusion/veattah_qadosh/veattah": PRAYER + "veattah_qadosh/veattah",
    "shabbat/conclusion/veattah_qadosh/vehu": PRAYER + "veattah_qadosh/vehu",
    "shabbat/conclusion/veattah_qadosh/veqara": PRAYER + "veattah_qadosh/veqara",
    "shabbat/conclusion/veattah_qadosh/veyivtechu": PRAYER
    + "veattah_qadosh/veyivtechu",
    "shabbat/conclusion/veattah_qadosh/yimlokh": PRAYER + "veattah_qadosh/yimlokh",
    "shabbat/conclusion/veyitten_lekha/deuteronomy/4/4": PRAYER
    + "veyitten_lekha_haelohim/deuteronomy_4_4",
    "shabbat/conclusion/veyitten_lekha/genesis/48/16": PRAYER
    + "veyitten_lekha_haelohim/genesis_48_16",
    "shabbat/conclusion/veyitten_lekha/isaiah/42/21": PRAYER
    + "veyitten_lekha_haelohim/isaiah_42_21",
    "shabbat/conclusion/veyitten_lekha/psalms/29/11": PRAYER
    + "veyitten_lekha_haelohim/psalms_29_11",
    "shabbat/conclusion/vihi_noam/repeat": PRAYER + "vihi_noam/psalms_91_16_repeat",
    "shabbat/conclusion/vihi_noam/text": PRAYER + "vihi_noam/psalms_90_17",
    "shabbat/day_meal/kiddush/exodus_20_10": PRAYER + "kiddush_rabbah/exodus_20_10",
    "shabbat/day_meal/kiddush/exodus_20_11": PRAYER + "kiddush_rabbah/exodus_20_11",
    "shabbat/day_meal/kiddush/exodus_20_8": PRAYER + "kiddush_rabbah/exodus_20_8",
    "shabbat/day_meal/kiddush/exodus_20_9": PRAYER + "kiddush_rabbah/exodus_20_9",
    "shabbat/day_meal/tzur_mishello/3": POEM + "tzur_mishello/day_meal_3",
    "shabbat/day_meal/yah_ribbon/1": POEM + "yah_ribbon/day_meal_1",
    "shabbat/day_meal/yah_ribbon/4": POEM + "yah_ribbon/day_meal_4",
    "shabbat/leil_shabbat/guarding_verses/psalms_91_11": PRAYER
    + "shalom_alekhem/psalms_91_11",
    "shabbat/leil_shabbat/kiddush/opening": PRAYER + "kiddush/vayehi_erev",
    "shabbat/leil_shabbat/kiddush/savri": PRAYER + "kiddush/savri_leil_shabbat",
    "shabbat/minchah/psalms/104/31": PRAYER + "uva_letziyon/minchah_shabbat/104/31",
    "shabbat/minchah/psalms/121/8": PRAYER + "uva_letziyon/minchah_shabbat/121/8",
    "shabbat/minchah/psalms/132/10": PRAYER + "uva_letziyon/minchah_shabbat/132/10",
    "shabbat/minchah/psalms/132/13": PRAYER + "uva_letziyon/minchah_shabbat/132/13",
    "shabbat/minchah/psalms/132/8": PRAYER + "uva_letziyon/minchah_shabbat/132/8",
    "shabbat/minchah/psalms/132/9": PRAYER + "uva_letziyon/minchah_shabbat/132/9",
    "shabbat/minchah/psalms/134/1": PRAYER + "uva_letziyon/minchah_shabbat/134/1",
    "shabbat/minchah/psalms/134/2": PRAYER + "uva_letziyon/minchah_shabbat/134/2",
    "shabbat/minchah/psalms/134/3": PRAYER + "uva_letziyon/minchah_shabbat/134/3",
    "shabbat/minchah/torah/uvenuchoh/ki_leqach": PRAYER
    + "uvenuchoh_yomar_shuvah/ki_leqach",
    "shabbat/minchah/torah/uvenuchoh/kohanekha": PRAYER
    + "uvenuchoh_yomar_shuvah/kohanekha",
    "shabbat/minchah/torah/vezot_hatorah/adonai_chafetz": PRAYER
    + "vezot_hatorah/adonai_chafetz",
    "shabbat/minchah/tzidqatekha/psalms_119_142": PRAYER + "tzidqatekha/psalms_119_142",
    "shabbat/minchah/uva_letziyyon/barukh": PRAYER + "uva_letziyon/barukh",
    "shabbat/musaf/anim_end/chronicles_1_29_11": PRAYER
    + "anim_zemirot_conclusion/chronicles_1_29_11",
    "shabbat/musaf/qavveh/psalms_27_14": PRAYER + "ein_keloheinu/psalms_27_14",
    "shabbat/musaf/shir_shel_yom/introduction": PRAYER + "shir_shel_yom/shabbat/intro",
    "shabbat/musaf/study/elazar/al_tiqra": PRAYER + "pittum_haqetoret/elazar/al_tiqra",
    "shabbat/shacharit/pesuqei_dezimrah/psalm_91_repeat/text": PRAYER
    + "pesuqei_dezimrah/psalms_91_16_repeat",
    "shabbat/shacharit/shema/ahavah_rabbah/ahavah": PRAYER
    + "ahavah_rabbah/shabbat_ahavah",
    "shabbat/shacharit/shema/ahavah_rabbah/vahavienu": PRAYER
    + "ahavah_rabbah/shabbat_vahavienu",
    "shabbat/shacharit/shema/yotzer_or/shabbat_opening/hameir": PRAYER
    + "yotzer_or/shabbat/hameir",
    "shalosh_regalim/kiddush/genesis/1/31": PRAYER
    + "kiddush_shalosh_regalim/genesis_1_31",
    "shalosh_regalim/kiddush/genesis/2/1": PRAYER
    + "kiddush_shalosh_regalim/genesis_2_1",
    "shalosh_regalim/kiddush/genesis/2/2": PRAYER
    + "kiddush_shalosh_regalim/genesis_2_2",
    "shalosh_regalim/kiddush/genesis/2/3": PRAYER
    + "kiddush_shalosh_regalim/genesis_2_3",
    "shalosh_regalim/musaf/text/addir": PRAYER + "amidah/qedushah/addir_adirenu",
    "shalosh_regalim/musaf/text/addir_bamarom": PRAYER
    + "nesiat_kappayim/addir_bamarom",
    "shalosh_regalim/musaf/text/am_qedoshekha": PRAYER
    + "nesiat_kappayim/am_qedoshekha",
    "shalosh_regalim/musaf/text/avinu_malkenu": PRAYER
    + "amidah/musaf_shalosh_regalim/avinu_malkenu",
    "shalosh_regalim/musaf/text/dream": PRAYER
    + "nesiat_kappayim/ribbono_shel_olam_ani_shelakh",
    "shalosh_regalim/musaf/text/elleh_moadei": PRAYER
    + "kiddush_rabbah/shalosh_regalim/leviticus_23_4",
    "shalosh_regalim/musaf/text/elohai_netzor": PRAYER
    + "amidah/musaf_shalosh_regalim/elohai_netzor",
    "shalosh_regalim/musaf/text/kiddush_shabbat/verse/1": PRAYER
    + "kiddush_rabbah/shalosh_regalim/exodus_31_16",
    "shalosh_regalim/musaf/text/kiddush_shabbat/verse/2": PRAYER
    + "kiddush_rabbah/shalosh_regalim/verse_2",
    "shalosh_regalim/musaf/text/kiddush_shabbat/verse/3": PRAYER
    + "kiddush_rabbah/shalosh_regalim/verse_3",
    "shalosh_regalim/musaf/text/kohanim_berakhah": PRAYER + "nesiat_kappayim/berakhah",
    "shalosh_regalim/musaf/text/kohanim_intro": PRAYER + "nesiat_kappayim/intro",
    "shalosh_regalim/musaf/text/kohanim_response_1_1": PRAYER
    + "nesiat_kappayim/response_1_1",
    "shalosh_regalim/musaf/text/kohanim_response_1_2": PRAYER
    + "nesiat_kappayim/response_1_2",
    "shalosh_regalim/musaf/text/kohanim_response_1_3": PRAYER
    + "nesiat_kappayim/response_1_3",
    "shalosh_regalim/musaf/text/kohanim_response_2_1": PRAYER
    + "nesiat_kappayim/response_2_1",
    "shalosh_regalim/musaf/text/kohanim_response_2_2": PRAYER
    + "nesiat_kappayim/response_2_2",
    "shalosh_regalim/musaf/text/kohanim_response_2_3": PRAYER
    + "nesiat_kappayim/response_2_3",
    "shalosh_regalim/musaf/text/kohanim_response_2_4": PRAYER
    + "nesiat_kappayim/response_2_4",
    "shalosh_regalim/musaf/text/kohanim_response_2_5": PRAYER
    + "nesiat_kappayim/response_2_5",
    "shalosh_regalim/musaf/text/kohanim_response_3_1": PRAYER
    + "nesiat_kappayim/response_3_1",
    "shalosh_regalim/musaf/text/kohanim_response_3_1/verse/1": PRAYER
    + "nesiat_kappayim/response_3_1/psalms_24_5",
    "shalosh_regalim/musaf/text/kohanim_response_3_1/verse/2": PRAYER
    + "nesiat_kappayim/response_3_1/verse_2",
    "shalosh_regalim/musaf/text/kohanim_response_3_2": PRAYER
    + "nesiat_kappayim/response_3_2",
    "shalosh_regalim/musaf/text/kohanim_response_3_3": PRAYER
    + "nesiat_kappayim/response_3_3",
    "shalosh_regalim/musaf/text/kohanim_response_3_4": PRAYER
    + "nesiat_kappayim/response_3_4",
    "shalosh_regalim/musaf/text/kohanim_response_3_5": PRAYER
    + "nesiat_kappayim/response_3_5",
    "shalosh_regalim/musaf/text/kohanim_response_3_6": PRAYER
    + "nesiat_kappayim/response_3_6",
    "shalosh_regalim/musaf/text/kohanim_response_3_7": PRAYER
    + "nesiat_kappayim/response_3_7",
    "shalosh_regalim/musaf/text/kohanim_ribbon": PRAYER + "nesiat_kappayim/ribbon",
    "shalosh_regalim/musaf/text/kohanim_yehi": PRAYER + "nesiat_kappayim/yehi",
    "shalosh_regalim/musaf/text/melekh_rachaman": PRAYER
    + "amidah/musaf_shalosh_regalim/melekh_rachaman",
    "shalosh_regalim/musaf/text/miqra": PRAYER + "amidah/musaf_shalosh_regalim/miqra",
    "shalosh_regalim/musaf/text/modim_derabbanan": PRAYER
    + "amidah/musaf_shalosh_regalim/modim_derabbanan",
    "shalosh_regalim/musaf/text/musaf_intro": PRAYER
    + "amidah/musaf_shalosh_regalim/musaf_intro",
    "shalosh_regalim/musaf/text/musaf_pesach": PRAYER
    + "amidah/musaf_shalosh_regalim/musaf_pesach",
    "shalosh_regalim/musaf/text/musaf_shavuot": PRAYER
    + "amidah/musaf_shalosh_regalim/musaf_shavuot",
    "shalosh_regalim/musaf/text/musaf_shemini": PRAYER
    + "amidah/musaf_shalosh_regalim/musaf_shemini",
    "shalosh_regalim/musaf/text/musaf_sukkot": PRAYER
    + "amidah/musaf_shalosh_regalim/musaf_sukkot",
    "shalosh_regalim/musaf/text/naaseh": PRAYER + "amidah/musaf_shalosh_regalim/naaseh",
    "shalosh_regalim/musaf/text/pesach_offering": PRAYER
    + "amidah/musaf_shalosh_regalim/pesach_offering",
    "shalosh_regalim/musaf/text/pesach_opening/verse/1": PRAYER
    + "amidah/musaf_shalosh_regalim/pesach_opening/verse_1",
    "shalosh_regalim/musaf/text/pesach_opening/verse/2": PRAYER
    + "amidah/musaf_shalosh_regalim/pesach_opening/verse_2",
    "shalosh_regalim/musaf/text/pesach_opening/verse/3": PRAYER
    + "amidah/musaf_shalosh_regalim/pesach_opening/verse_3",
    "shalosh_regalim/musaf/text/savri": PRAYER + "kiddush_rabbah/shalosh_regalim/savri",
    "shalosh_regalim/musaf/text/shabbat_offering/verse/1": PRAYER
    + "amidah/musaf_shalosh_regalim/shabbat_offering/numbers_28_9",
    "shalosh_regalim/musaf/text/shabbat_offering/verse/2": PRAYER
    + "amidah/musaf_shalosh_regalim/shabbat_offering/numbers_28_10",
    "shalosh_regalim/musaf/text/shalosh_peamim/verse/1": PRAYER
    + "amidah/musaf_shalosh_regalim/shalosh_peamim/verse_1",
    "shalosh_regalim/musaf/text/shalosh_peamim/verse/2": PRAYER
    + "amidah/musaf_shalosh_regalim/shalosh_peamim/verse_2",
    "shalosh_regalim/musaf/text/shavuot_offering/verse/1": PRAYER
    + "amidah/musaf_shalosh_regalim/shavuot_offering/verse_1",
    "shalosh_regalim/musaf/text/shavuot_offering/verse/2": PRAYER
    + "amidah/musaf_shalosh_regalim/shavuot_offering/verse_2",
    "shalosh_regalim/musaf/text/shemini_offering/verse/1": PRAYER
    + "amidah/musaf_shalosh_regalim/shemini_offering/verse_1",
    "shalosh_regalim/musaf/text/shemini_offering/verse/2": PRAYER
    + "amidah/musaf_shalosh_regalim/shemini_offering/verse_2",
    "shalosh_regalim/musaf/text/sheotekha": PRAYER + "amidah/avodah/sheotekha",
    "shalosh_regalim/musaf/text/sim_shalom": PRAYER
    + "amidah/musaf_shalosh_regalim/sim_shalom",
    "shalosh_regalim/musaf/text/sukkot_day2": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day2",
    "shalosh_regalim/musaf/text/sukkot_day3": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day3",
    "shalosh_regalim/musaf/text/sukkot_day3_repeat": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day3_repeat",
    "shalosh_regalim/musaf/text/sukkot_day4": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day4",
    "shalosh_regalim/musaf/text/sukkot_day4_repeat": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day4_repeat",
    "shalosh_regalim/musaf/text/sukkot_day5": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day5",
    "shalosh_regalim/musaf/text/sukkot_day5_repeat": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day5_repeat",
    "shalosh_regalim/musaf/text/sukkot_day6": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day6",
    "shalosh_regalim/musaf/text/sukkot_day6_repeat": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day6_repeat",
    "shalosh_regalim/musaf/text/sukkot_day7": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_day7",
    "shalosh_regalim/musaf/text/sukkot_opening/verse/1": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_opening/verse_1",
    "shalosh_regalim/musaf/text/sukkot_opening/verse/2": PRAYER
    + "amidah/musaf_shalosh_regalim/sukkot_opening/verse_2",
    "shalosh_regalim/musaf/text/tal_1": PRAYER + "tefillat_tal/1",
    "shalosh_regalim/musaf/text/tal_2": PRAYER + "tefillat_tal/2",
    "shalosh_regalim/musaf/text/tal_3": PRAYER + "tefillat_tal/3",
    "shalosh_regalim/musaf/text/tal_4": PRAYER + "tefillat_tal/4",
    "shalosh_regalim/musaf/text/tal_5": PRAYER + "tefillat_tal/5",
    "shalosh_regalim/musaf/text/tal_6": PRAYER + "tefillat_tal/6",
    "shalosh_regalim/musaf/text/tal_bereshuto": PRAYER + "tefillat_tal/bereshuto",
    "shalosh_regalim/musaf/text/tal_close": PRAYER + "tefillat_tal/close",
    "shalosh_regalim/musaf/text/tal_tehomot": PRAYER + "tefillat_tal/tehomot",
    "shalosh_regalim/musaf/text/umippenei": PRAYER
    + "amidah/musaf_shalosh_regalim/umippenei",
    "shalosh_regalim/musaf/text/vattitten": PRAYER
    + "amidah/musaf_shalosh_regalim/vattitten",
    "shalosh_regalim/musaf/text/vayedaber": PRAYER
    + "kiddush_rabbah/shalosh_regalim/leviticus_23_44",
    "shalosh_regalim/musaf/text/veteerav": PRAYER + "amidah/avodah/veteerav",
    "shalosh_regalim/text/amidah_pesach": PRAYER + "amidah/shalosh_regalim/pesach",
    "shalosh_regalim/text/amidah_shavuot": PRAYER + "amidah/shalosh_regalim/shavuot",
    "shalosh_regalim/text/amidah_shemini": PRAYER + "amidah/shalosh_regalim/shemini",
    "shalosh_regalim/text/amidah_sukkot": PRAYER + "amidah/shalosh_regalim/sukkot",
    "shalosh_regalim/text/attah_qadosh": PRAYER + "amidah/shalosh_regalim/attah_qadosh",
    "shalosh_regalim/text/elohai": PRAYER + "amidah/shalosh_regalim/elohai",
    "shalosh_regalim/text/kiddush_close": PRAYER + "kiddush_shalosh_regalim/close",
    "shalosh_regalim/text/kiddush_open": PRAYER + "kiddush_shalosh_regalim/open",
    "shalosh_regalim/text/kiddush_pesach": PRAYER + "kiddush_shalosh_regalim/pesach",
    "shalosh_regalim/text/kiddush_shavuot": PRAYER + "kiddush_shalosh_regalim/shavuot",
    "shalosh_regalim/text/kiddush_shemini": PRAYER + "kiddush_shalosh_regalim/shemini",
    "shalosh_regalim/text/kiddush_sukkot": PRAYER + "kiddush_shalosh_regalim/sukkot",
    "shalosh_regalim/text/ledor": PRAYER + "amidah/shalosh_regalim/ledor",
    "shalosh_regalim/text/mimeqomekha": PRAYER + "amidah/shalosh_regalim/mimeqomekha",
    "shalosh_regalim/text/miqra": PRAYER + "amidah/shalosh_regalim/miqra",
    "shalosh_regalim/text/savri": PRAYER + "kiddush/savri",
    "shalosh_regalim/text/shalom_rav": PRAYER + "amidah/shalosh_regalim/shalom_rav",
    "shalosh_regalim/text/sim_shalom": PRAYER + "amidah/shalosh_regalim/sim_shalom",
    "shalosh_regalim/text/vattitten": PRAYER + "amidah/shalosh_regalim/vattitten",
    "shalosh_regalim/text/vayehi": PRAYER + "kiddush_shalosh_regalim/vayehi_erev",
    "shalosh_regalim/text/yaaleh_pesach": PRAYER
    + "amidah/shalosh_regalim/yaaleh_pesach",
    "shalosh_regalim/text/yaaleh_shavuot": PRAYER
    + "amidah/shalosh_regalim/yaaleh_shavuot",
    "shalosh_regalim/text/yaaleh_shemini": PRAYER
    + "amidah/shalosh_regalim/yaaleh_shemini",
    "shalosh_regalim/text/yaaleh_sukkot": PRAYER
    + "amidah/shalosh_regalim/yaaleh_sukkot",
    "shalosh_regalim/text/zokhrenu": PRAYER + "amidah/shalosh_regalim/zokhrenu",
}

#: Old `siddur:` address -> text URN.
RENAME = {SIDDUR + old: new for old, new in _PLACES.items()}

_URN_RE = re.compile(r"urn:x-opensiddur:text:siddur:[a-z0-9_/]+")


def rewrite(text):
    """Every old address in ``text`` replaced by its passage's text URN."""
    return _URN_RE.sub(lambda m: RENAME.get(m[0], m[0]), text)
