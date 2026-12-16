"""Reviewed canonical identities shared by the scanned Heidenheim volumes.

Historical XML stays byte-faithful in its evidence record. After its hash is
verified, its references can be compared under these explicit current identities.
The rules do not change prayer words, source scopes, or service order.
"""

from opensiddur.importer.scan.amendments import remap_text_references

# Final form-based genre review and bounded Amidah-part ownership review.
# Evidence: daytime encoding_amendments/urns_and_sources_20261214/.
REVIEWED_IDENTITIES = {
    "urn:x-opensiddur:text:poem:hayom_teamtseinu": "urn:x-opensiddur:text:prayer:hayom_teamtseinu",
    "urn:x-opensiddur:text:poem:veattah_eloheinu_im_tainu": "urn:x-opensiddur:text:prayer:veattah_eloheinu_im_tainu",
    "urn:x-opensiddur:text:prayer:anna_rachum_kapper": "urn:x-opensiddur:text:poem:anna_rachum_kapper",
    "urn:x-opensiddur:text:prayer:el_erekh_appayim_attah": "urn:x-opensiddur:text:poem:el_erekh_appayim_attah",
    "urn:x-opensiddur:text:prayer:et_lachashi_aneh_na": "urn:x-opensiddur:text:poem:et_lachashi_aneh_na",
    "urn:x-opensiddur:text:prayer:haadderet_vehaemunah_lechay": "urn:x-opensiddur:text:poem:haadderet_vehaemunah_lechay",
    "urn:x-opensiddur:text:prayer:melekh_shokhen_ad": "urn:x-opensiddur:text:poem:melekh_shokhen_ad",
    "urn:x-opensiddur:text:prayer:misod_chakhamim": "urn:x-opensiddur:text:poem:misod_chakhamim",
    "urn:x-opensiddur:text:poem:tainu_meacharekha": "urn:x-opensiddur:text:prayer:tainu_meacharekha",
    "urn:x-opensiddur:text:poem:uvekhen_yitqaddesh": "urn:x-opensiddur:text:prayer:amidah/uvekhen_yitqaddesh",
    "urn:x-opensiddur:text:poem:beein_melitz": "urn:x-opensiddur:text:prayer:amidah/beein_melitz",
    "urn:x-opensiddur:text:poem:or_olam_beotzar_chayyim": "urn:x-opensiddur:text:prayer:or_olam_beotzar_chayyim",
}


# Only these thirteen complete article scopes have been reviewed. Extended,
# combined and translator-specific Yigdal families remain separate.
REVIEWED_EXACT_IDENTITIES = {
    "urn:x-opensiddur:text:poem:yigdal_daniel"
    + suffix: "urn:x-opensiddur:text:poem:yigdal" + suffix
    for suffix in ("", *("/" + str(n) for n in range(1, 14)))
}


def normalize_text_references(root):
    """Normalize reviewed URI metadata; authenticate historical bytes separately."""
    remap_text_references(root, REVIEWED_IDENTITIES)
    remap_text_references(root, REVIEWED_EXACT_IDENTITIES, exact=True)
    return root
