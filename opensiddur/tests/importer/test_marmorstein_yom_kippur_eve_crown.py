from hashlib import sha256
import json
import pytest
from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_eve.crown import BATCH, _CrownStream, _validate, accepted_data
from opensiddur.importer.marmorstein_yom_kippur_eve.minchah import T


def data():
    return {'rows':[{'he':[{'scan': n}], 'en':[{'scan': n+1}]} for n in range(176,216,2)],
            'kaddish':[{'he':[{'scan':216}]}]}


def test_final_leaf_does_not_take_part_in_facing_alignment():
    d=data()
    _validate(d)
    d['rows'][-1]['en'].append({'scan':216})
    with pytest.raises(ValueError, match='in en'):
        _validate(d)


def test_actual_physical_scan_order_does_not_allow_revisits():
    d=data()
    d['rows'][1]['he'].append({'scan':176})
    with pytest.raises(ValueError, match='in he'):
        _validate(d)


def test_final_unnumbered_leaf_retains_unique_backlink():
    p=etree.Element(T+'p')
    s=_CrownStream({}, 'crown')
    s.mark(p,216)
    s.mark(p,216)
    assert len(p)==1
    assert p[0].get('n') is None
    assert p[0].get('facs').endswith('/page/n215_medium.jpg')


def test_unresolved_body_cannot_pass_import_gate(tmp_path):
    p=tmp_path/BATCH
    p.mkdir(parents=True)
    raw=json.dumps({'status':'adjudicated','pending':[{'scan':176}]}).encode()
    (p/'resolved.json').write_bytes(raw)
    (p/'checklist.json').write_text(json.dumps({'gates':{'adjudication':{'resolved_sha256':sha256(raw).hexdigest()}}}))
    with pytest.raises(ValueError,match='incomplete'):
        accepted_data(tmp_path)
    (p/'resolved.json').write_bytes(raw+b' ')
    with pytest.raises(ValueError,match='Stale'):
        accepted_data(tmp_path)
